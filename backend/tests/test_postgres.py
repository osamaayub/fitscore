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
        results = list(pool.map(lambda _: store.take_credits([("c:race-client-000000", 10)]), range(20)))
    assert results.count(True) == 10
    with store.pool.connection() as c:
        assert c.execute("SELECT count FROM usage WHERE client_id = 'c:race-client-000000'").fetchone()["count"] == 10


def test_give_credit_never_goes_below_zero(store):
    store.give_credits(["c:nobody-0000000000"])
    assert store.take_credits([("c:nobody-0000000000", 1)])


def test_multi_key_limit_is_all_or_nothing(store):
    assert store.take_credits([("global-test", 1)])
    assert not store.take_credits([("c:someone-000000000", 5), ("global-test", 1)])  # global is full
    with store.pool.connection() as c:
        row = c.execute("SELECT count FROM usage WHERE client_id = 'c:someone-000000000'").fetchone()
    assert row is None  # the browser counter was rolled back too


def test_results_are_owner_only(store):
    from app.domain.models import Analysis

    store.mark_indexed("r-owner", 1)
    a = Analysis(id="11111111-2222-4333-8444-555555555555", title="t", score=50, capped=False, requirements=[], missing=[], rewrites=[],
                 summary="s", model="m", created_at="2026-01-01T00:00:00+00:00")  # fmt: skip
    store.save(a, "ck-owner", "owner-browser-0000", "r-owner")
    assert store.get(a.id, "owner-browser-0000") is not None
    assert store.get(a.id, "someone-else-00000") is None


def test_pgvector_search_only_returns_that_resume(store):
    from app.rag.index import PgVectorIndex

    idx = PgVectorIndex(URL.replace("postgresql://", "postgresql+psycopg://"), DeterministicFakeEmbedding(size=384))
    idx.add(chunk_resume(RESUME, "resume-a"))
    idx.add(chunk_resume("OTHER PERSON\n\nEXPERIENCE\n- Java and Spring Boot for banks\n- Oracle databases", "resume-b"))
    hits = idx.search("resume-a", "FastAPI", 5)
    assert hits and all(h.metadata["resume_id"] == "resume-a" for h in hits)
