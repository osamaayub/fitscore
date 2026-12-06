"""Vector index for resume chunks.

Production: pgvector through langchain-postgres, so vectors live in the same PostgreSQL as
everything else (one database to run, back up and pay for). A resume is embedded once and
reused for every job post it is matched against.
Tests: the same interface over LangChain's in-memory store."""

from functools import lru_cache
from typing import Protocol

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

COLLECTION = "resume_chunks"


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
        return self._store.similarity_search(query, k=k, filter={"resume_id": {"$eq": resume_id}})


class MemoryIndex:
    def __init__(self, embeddings: Embeddings):
        self._store = InMemoryVectorStore(embeddings)

    def add(self, docs: list[Document]) -> None:
        self._store.add_documents(docs)

    def search(self, resume_id: str, query: str, k: int) -> list[Document]:
        return self._store.similarity_search(query, k=k, filter=lambda d: d.metadata.get("resume_id") == resume_id)


@lru_cache
def local_embeddings(provider: str, model_name: str, ollama_url: str = "http://localhost:11434") -> Embeddings:
    """Free, local embeddings: no API key, no per-call cost.
    fastembed: ONNX model downloaded once, runs in-process. ollama: uses your local Ollama server."""
    if provider == "ollama":
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(model=model_name, base_url=ollama_url)
    from langchain_community.embeddings.fastembed import FastEmbedEmbeddings

    return FastEmbedEmbeddings(model_name=model_name)
