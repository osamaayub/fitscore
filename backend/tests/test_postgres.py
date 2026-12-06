"""Runs against a real PostgreSQL with pgvector (set TEST_DATABASE_URL). Skipped otherwise."""

import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding

from app.rag.chunking import chunk_resume
from tests.conftest import RESUME

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture(scope="module")
def store():
    from app.storage.repository import PgStore

    s = PgStore(URL)
    with s.pool.connection() as c:
        c.execute("TRUNCATE usage, analyses, resumes CASCADE")
    return s


def test_daily_limit_holds_under_concurrency(store):
    """20 requests at the same moment, limit 10: exactly 10 get a credit."""
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(lambda _: store.take_credit("race-client-000000", 10), range(20)))
    assert results.count(True) == 10
    with store.pool.connection() as c:
        assert c.execute("SELECT count FROM usage WHERE client_id = 'race-client-000000'").fetchone()["count"] == 10


def test_give_credit_never_goes_below_zero(store):
    store.give_credit("nobody-0000000000")
    assert store.take_credit("nobody-0000000000", 1)


def test_pgvector_search_only_returns_that_resume(store):
    from app.rag.index import PgVectorIndex

    idx = PgVectorIndex(URL.replace("postgresql://", "postgresql+psycopg://"), DeterministicFakeEmbedding(size=384))
    idx.add(chunk_resume(RESUME, "resume-a"))
    idx.add(chunk_resume("OTHER PERSON\n\nEXPERIENCE\n- Java and Spring Boot for banks\n- Oracle databases", "resume-b"))
    hits = idx.search("resume-a", "FastAPI", 5)
    assert hits and all(h.metadata["resume_id"] == "resume-a" for h in hits)
