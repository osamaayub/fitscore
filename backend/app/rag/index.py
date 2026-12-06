"""Vector index for resume chunks.

Production: pgvector through langchain-postgres, so vectors live in the same PostgreSQL as
everything else (one database to run, back up and pay for). A resume is embedded once and
reused for every job post it is matched against.
Tests: the same interface over LangChain's in-memory store."""

import os
import re
import tempfile
from functools import lru_cache
from typing import Protocol

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

COLLECTION = "resume_chunks"
CANDIDATES = 4  # vector search fetches k * CANDIDATES lines, then hybrid re-ranking keeps the best k
_WORD = re.compile(r"[a-z0-9+#]+")
_STOP = {
    "a", "an", "and", "the", "of", "to", "in", "on", "for", "with", "or", "like", "be", "is", "are",
    "your", "you", "our", "we", "will", "end", "experience", "strong", "solid", "comfortable",
}  # fmt: skip


def _terms(text: str) -> set[str]:
    """Lowercase words with a light stem ('tests' -> 'test'), so 'automated tests' meets 'pytest ... test coverage'."""
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in _WORD.findall(text.lower()) if w not in _STOP}


def hybrid_rerank(query: str, ranked: list[Document], k: int) -> list[Document]:
    """Hybrid retrieval with Reciprocal Rank Fusion (RRF).

    Two rankings of the same candidate lines: by vector similarity (meaning: "CI/CD" ~ "deploys") and by
    keyword overlap (exact skills small embedding models miss: "automated tests" ~ "pytest ... test coverage").
    RRF adds 1 / (60 + rank) from each list, so a line near the top of either list rises."""
    q = _terms(query)

    def overlap(d: Document) -> int:
        words = _terms(d.page_content)
        return sum(1 for t in q if t in words or (len(t) >= 4 and any(t in w for w in words)))

    keyword = sorted((d for d in ranked if overlap(d) > 0), key=overlap, reverse=True)
    fused: dict[int, float] = {}
    for i, d in enumerate(ranked):
        fused[id(d)] = 1 / (60 + i + 1)
    for i, d in enumerate(keyword):
        fused[id(d)] += 1 / (60 + i + 1)
    return sorted(ranked, key=lambda d: fused[id(d)], reverse=True)[:k]


class ResumeIndex(Protocol):
    def add(self, docs: list[Document]) -> None: ...
    def search(self, resume_id: str, query: str, k: int) -> list[Document]: ...


class PgVectorIndex:
    def __init__(self, sqlalchemy_url: str, embeddings: Embeddings):
        from langchain_postgres import PGVector  # imported here so tests don't need a database driver

        self._store = PGVector(
            embeddings=embeddings,
            collection_name=COLLECTION,
            connection=sqlalchemy_url,
            use_jsonb=True,
            create_extension=True,
        )

    def add(self, docs: list[Document]) -> None:
        ids = [f"{d.metadata['resume_id']}:{d.metadata['n']}" for d in docs]
        self._store.add_documents(docs, ids=ids)

    def search(self, resume_id: str, query: str, k: int) -> list[Document]:
        ranked = self._store.similarity_search(query, k=k * CANDIDATES, filter={"resume_id": {"$eq": resume_id}})
        return hybrid_rerank(query, ranked, k)


class MemoryIndex:
    def __init__(self, embeddings: Embeddings):
        self._store = InMemoryVectorStore(embeddings)

    def add(self, docs: list[Document]) -> None:
        self._store.add_documents(docs)

    def search(self, resume_id: str, query: str, k: int) -> list[Document]:
        ranked = self._store.similarity_search(query, k=k * CANDIDATES, filter=lambda d: d.metadata.get("resume_id") == resume_id)
        return hybrid_rerank(query, ranked, k)


class LazyFastEmbed(Embeddings):
    """FastEmbed (free, local ONNX model) behind LangChain's Embeddings interface.

    Serverless-friendly: the model downloads into /tmp (the only writable folder on Vercel/Lambda) and
    only on the first embed call, so cold starts and /api/health stay fast."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None

    def _load(self):
        if self._model is None:
            cache = os.environ.get("FASTEMBED_CACHE_PATH") or os.path.join(tempfile.gettempdir(), "fastembed_cache")
            os.environ.setdefault("HF_HOME", os.path.join(tempfile.gettempdir(), "hf"))  # huggingface_hub writes here too
            from fastembed import TextEmbedding

            self._model = TextEmbedding(self.model_name, cache_dir=cache)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._load().embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._load().query_embed(text))).tolist()


@lru_cache
def local_embeddings(provider: str, model_name: str, ollama_url: str = "http://localhost:11434") -> Embeddings:
    """Free, local embeddings: no API key, no per-call cost.
    fastembed: ONNX model downloaded once into /tmp, runs in-process. ollama: uses your local Ollama server."""
    if provider == "ollama":
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(model=model_name, base_url=ollama_url)
    return LazyFastEmbed(model_name)
