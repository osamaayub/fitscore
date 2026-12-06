import os
import re

# Settings are read at import time: give tests a valid, key-free config before the app is imported.
os.environ.setdefault("DATABASE_URL", os.environ.get("TEST_DATABASE_URL", "postgresql://test:test@localhost:5432/test"))
os.environ["LLM_PROVIDER"] = "ollama"

import pytest  # noqa: E402
from langchain_core.documents import Document  # noqa: E402
from langchain_core.runnables import RunnableLambda  # noqa: E402

from app.domain.models import Analysis, ExtractedRequirements, Judgement  # noqa: E402
from app.services.analyzer import Analyzer  # noqa: E402

RESUME = """Sara Khan
Backend Developer

EXPERIENCE
Senior Python Developer, Acme (2021-2025)
- Built REST APIs with FastAPI and PostgreSQL serving 40k daily users
- Cut p95 latency from 900 ms to 180 ms with Redis caching
- Set up CI/CD with GitHub Actions and Docker

SKILLS
Python, FastAPI, PostgreSQL, Redis, Docker, Git
"""

JOB = """Backend Engineer (Python). We need someone who has built REST APIs with FastAPI and knows PostgreSQL well.
You will own CI/CD. Kubernetes is required. Experience with AWS is a plus. You will work with product and design."""


class MemoryStore:
    def __init__(self):
        self.analyses: dict[str, tuple[Analysis, str, str]] = {}
        self.resumes: dict[str, int] = {}
        self.used: dict[str, int] = {}

    def find_cached(self, cache_key):
        return next((a for a, k, _ in self.analyses.values() if k == cache_key), None)

    def save(self, a, cache_key, client_id, resume_id):
        self.analyses[a.id] = (a, cache_key, client_id)

    def get(self, analysis_id, client_id):
        hit = self.analyses.get(analysis_id)
        return hit[0] if hit and hit[2] == client_id else None

    def history(self, client_id, limit=20):
        return [{"id": a.id, "title": a.title, "score": a.score} for a, _, c in self.analyses.values() if c == client_id]

    def resume_indexed(self, resume_id):
        return resume_id in self.resumes

    def mark_indexed(self, resume_id, chunks):
        self.resumes[resume_id] = chunks

    def take_credits(self, limits):
        if any(self.used.get(k, 0) >= lim for k, lim in limits):
            return False
        for k, _ in limits:
            self.used[k] = self.used.get(k, 0) + 1
        return True

    def give_credits(self, keys):
        for k in keys:
            self.used[k] = max(0, self.used.get(k, 0) - 1)


class KeywordIndex:
    """Stand-in for the vector index: ranks chunks by shared words. Deterministic, no model download."""

    def __init__(self):
        self.docs: list[Document] = []
        self.adds = 0

    def add(self, docs):
        self.adds += 1
        self.docs += docs

    def search(self, resume_id, query, k):
        words = set(re.findall(r"\w+", query.lower()))
        mine = [d for d in self.docs if d.metadata["resume_id"] == resume_id]
        return sorted(mine, key=lambda d: -len(words & set(re.findall(r"\w+", d.page_content.lower()))))[:k]


EXTRACTED = ExtractedRequirements.model_validate(
    {
        "title": "Backend Engineer (Python)",
        "requirements": [
            {"skill": "REST APIs with FastAPI", "importance": "must"},
            {"skill": "PostgreSQL", "importance": "must"},
            {"skill": "CI/CD", "importance": "must"},
            {"skill": "Kubernetes", "importance": "must"},
            {"skill": "AWS", "importance": "nice"},
        ],
    }
)

JUDGED = Judgement.model_validate(
    {
        "results": [
            {"skill": "REST APIs with FastAPI", "verdict": "yes", "quote": "Built REST APIs with FastAPI and PostgreSQL", "reason": "Direct match"},
            {"skill": "PostgreSQL", "verdict": "yes", "quote": "FastAPI and PostgreSQL serving 40k daily users", "reason": "Used in production"},
            {"skill": "CI/CD", "verdict": "yes", "quote": "Set up CI/CD with GitHub Actions and Docker", "reason": "Owned CI/CD"},
            {"skill": "Kubernetes", "verdict": "partial", "quote": "Deployed apps on Kubernetes clusters", "reason": "Invented by the AI"},
            {"skill": "AWS", "verdict": "no", "quote": None, "reason": "Not mentioned"},
        ],
        "rewrites": [
            {"before": "Set up CI/CD with GitHub Actions and Docker", "after": "Owned CI/CD pipelines with GitHub Actions and Docker"},
            {"before": "Managed a Kubernetes migration", "after": "Invented bullet that must be dropped"},
        ],
        "summary": "Strong backend fit. Kubernetes is the main gap.",
    }
)


@pytest.fixture
def fakes():
    calls = {"extract": 0, "judge": 0, "judge_input": None}

    def extract(inp):
        calls["extract"] += 1
        calls["extract_input"] = inp
        return EXTRACTED

    def judge(inp):
        calls["judge"] += 1
        calls["judge_input"] = inp
        return JUDGED

    store, index = MemoryStore(), KeywordIndex()
    a = Analyzer(extract=RunnableLambda(extract), judge=RunnableLambda(judge), index=index, store=store, model="fake:model", daily_limit=3)
    return a, store, index, calls
