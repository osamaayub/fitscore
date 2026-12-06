from app.domain.evidence import quote_in, verify
from app.domain.models import JudgedRequirement, Requirement, RequirementResult
from app.domain.scoring import missing_skills, score
from app.rag.chunking import chunk_resume
from tests.conftest import RESUME


def r(importance, verdict, skill="x"):
    return RequirementResult(skill=skill, importance=importance, verdict=verdict, quote=None, reason="", verified=True)


def test_score_weights_must_haves_three_times():
    # 2 musts met (6 of 6) + 1 nice missed (0 of 1) = 6/7
    assert score([r("must", "yes"), r("must", "yes"), r("nice", "no")]) == (86, False)


def test_partial_counts_half():
    assert score([r("must", "partial"), r("must", "yes")]) == (75, False)


def test_missing_must_have_caps_the_score():
    results = [r("must", "yes")] * 5 + [r("must", "no")]  # raw 83
    assert score(results) == (69, True)


def test_low_score_is_not_raised_by_the_cap():
    assert score([r("must", "no"), r("nice", "yes")]) == (25, False)


def test_empty_is_zero():
    assert score([]) == (0, False)


def test_missing_lists_must_haves_first():
    assert missing_skills([r("nice", "no", "AWS"), r("must", "yes", "SQL"), r("must", "no", "Kubernetes")]) == ["Kubernetes", "AWS"]


def test_quote_check_ignores_case_spacing_and_bullets():
    assert quote_in("built rest apis  with FASTAPI", "- Built REST APIs with FastAPI and PostgreSQL")
    assert not quote_in("Deployed on Kubernetes", RESUME)
    assert not quote_in("", RESUME)


def test_invented_quote_turns_into_no():
    reqs = [Requirement(skill="Kubernetes", importance="must")]
    judged = [JudgedRequirement(skill="Kubernetes", verdict="yes", quote="Ran Kubernetes in production", reason="")]
    [out] = verify(reqs, judged, RESUME)
    assert out.verdict == "no" and out.verified is False and out.quote is None


def test_skipped_requirement_counts_as_no():
    reqs = [Requirement(skill="Go", importance="nice")]
    [out] = verify(reqs, [], RESUME)
    assert out.verdict == "no" and out.reason == "Not assessed"


def test_chunks_are_small_and_tagged_with_section():
    docs = chunk_resume(RESUME, "r1")
    assert all(len(d.page_content) <= 320 for d in docs)
    assert {d.metadata["section"] for d in docs} >= {"Experience", "Skills"}
    assert all(d.metadata["resume_id"] == "r1" for d in docs)


def test_hybrid_rerank_lifts_the_keyword_match():
    from langchain_core.documents import Document

    from app.rag.index import hybrid_rerank

    # Vector order as seen on real embeddings: the test bullet ranked last
    ranked = [
        Document(page_content=t)
        for t in [
            "Mentored 3 junior developers through code reviews",
            "BS Computer Science, FAST NUCES (2021)",
            "Cut p95 checkout latency from 900 ms to 180 ms with Redis caching",
            "Added pytest suites, raising test coverage from 35% to 82%",
        ]
    ]
    top = hybrid_rerank("Comfortable writing automated tests", ranked, 2)
    assert top[0].page_content.startswith("Added pytest suites")
