"""The use case: resume + job post -> explainable match. No FastAPI, no SQL, no provider SDK here:
chains, index and store come in as arguments, so the whole flow is unit-tested with fakes."""

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from langchain_core.runnables import Runnable

from app.domain.evidence import normalize, verify
from app.domain.models import Analysis, AnalyzeRequest, ExtractedRequirements, Judgement
from app.domain.scoring import missing_skills, score
from app.llm.chains import PROMPT_VERSION, build_context
from app.rag.chunking import chunk_resume
from app.rag.index import ResumeIndex
from app.security import untrusted
from app.storage.repository import Store

log = logging.getLogger("fitscore")


class LimitReached(Exception):
    pass


class AIFailed(Exception):
    pass


def sha(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


@dataclass
class Analyzer:
    extract: Runnable  # -> ExtractedRequirements
    judge: Runnable  # -> Judgement
    index: ResumeIndex
    store: Store
    model: str
    daily_limit: int
    k: int = 3
    ip_daily_limit: int = 10_000
    global_daily_limit: int = 100_000

    def limits(self, client_id: str, ip: str | None) -> list[tuple[str, int]]:
        keys = [(f"c:{client_id}", self.daily_limit)]
        if ip:
            keys.append((f"ip:{ip}", self.ip_daily_limit))
        keys.append(("global", self.global_daily_limit))
        return keys

    def analyze(self, client_id: str, req: AnalyzeRequest, ip: str | None = None) -> Analysis:
        resume_id = sha(normalize(req.resume))
        cache_key = sha(PROMPT_VERSION, self.model, resume_id, normalize(req.job))

        cached = self.store.find_cached(cache_key)
        if cached:
            return cached.model_copy(update={"cached": True})

        limits = self.limits(client_id, ip)
        if not self.store.take_credits(limits):
            raise LimitReached("Today's limit is reached (per browser, per network or for the whole app). Cached results are still free.")
        try:
            result = self._run(req, resume_id)
        except Exception as e:  # any AI/provider failure: the user is not charged
            self.store.give_credits([k for k, _ in limits])
            log.exception("analysis failed")
            raise AIFailed("The AI request failed. You were not charged. Please try again.") from e
        self.store.save(result, cache_key, client_id, resume_id)
        return result

    def _run(self, req: AnalyzeRequest, resume_id: str) -> Analysis:
        # 1. What does the job ask for?
        extracted: ExtractedRequirements = self.extract.invoke({"job": untrusted(req.job, "job")})
        reqs = extracted.requirements

        # 2. Index the resume once (embeddings are reused for every future job post)
        if not self.store.resume_indexed(resume_id):
            docs = chunk_resume(req.resume, resume_id)
            self.index.add(docs)
            self.store.mark_indexed(resume_id, len(docs))

        # 3. Retrieve the most relevant resume lines for each requirement (the "R" in RAG)
        items = [(r.skill, r.importance, [d.page_content for d in self.index.search(resume_id, r.skill, self.k)]) for r in reqs]

        # 4. Judge all requirements in one grounded call
        judged: Judgement = self.judge.invoke({"title": extracted.title, "context": build_context(items)})

        # 5. Trust, but verify: every quote must really be in the resume. Then score in plain code.
        results = verify(reqs, judged.results, req.resume)
        points, capped = score(results)
        rewrites = [w for w in judged.rewrites if normalize(w.before) in normalize(req.resume)]
        return Analysis(
            id=str(uuid.uuid4()),
            title=extracted.title,
            score=points,
            capped=capped,
            requirements=results,
            missing=missing_skills(results),
            rewrites=rewrites,
            summary=judged.summary,
            model=self.model,
            created_at=datetime.now(UTC).isoformat(),
        )
