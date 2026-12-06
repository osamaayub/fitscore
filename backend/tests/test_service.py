import pytest

from app.domain.models import AnalyzeRequest
from app.services.analyzer import AIFailed, LimitReached
from tests.conftest import JOB, RESUME

REQ = AnalyzeRequest(resume=RESUME, job=JOB)


def test_full_flow_scores_in_code_and_rejects_invented_evidence(fakes):
    a, store, index, calls = fakes
    out = a.analyze("client-aaaaaaaaaaaaaaaa", REQ)
    kube = next(x for x in out.requirements if x.skill == "Kubernetes")
    assert kube.verdict == "no" and kube.verified is False  # the AI's quote is not in the resume
    # musts: FastAPI 3 + PostgreSQL 3 + CI/CD 3 + Kubernetes 0 = 9 of 12, nice AWS 0 of 1 -> 69 (and a must is missing)
    assert out.score == 69
    assert out.missing == ["Kubernetes", "AWS"]
    assert [w.before for w in out.rewrites] == ["Set up CI/CD with GitHub Actions and Docker"]  # invented bullet dropped
    assert calls["extract"] == 1 and calls["judge"] == 1  # two LLM calls, whatever the number of requirements


def test_judge_only_sees_retrieved_resume_lines(fakes):
    a, *_, calls = fakes
    a.analyze("client-aaaaaaaaaaaaaaaa", REQ)
    ctx = calls["judge_input"]["context"]
    assert "[must] REST APIs with FastAPI" in ctx and "> Built REST APIs with FastAPI and PostgreSQL serving 40k daily users" in ctx


def test_same_resume_and_job_is_served_from_cache_for_free(fakes):
    a, store, _, calls = fakes
    first = a.analyze("client-aaaaaaaaaaaaaaaa", REQ)
    again = a.analyze("client-aaaaaaaaaaaaaaaa", AnalyzeRequest(resume="  " + RESUME.upper(), job=JOB))  # same text, other spacing/case
    assert again.cached and again.id == first.id
    assert calls["extract"] == 1 and store.used["client-aaaaaaaaaaaaaaaa"] == 1


def test_resume_is_embedded_once_for_many_jobs(fakes):
    a, _, index, _ = fakes
    a.analyze("client-aaaaaaaaaaaaaaaa", REQ)
    a.analyze("client-aaaaaaaaaaaaaaaa", AnalyzeRequest(resume=RESUME, job=JOB + " Also Terraform."))
    assert index.adds == 1


def test_daily_limit(fakes):
    a, *_ = fakes
    for i in range(3):
        a.analyze("client-aaaaaaaaaaaaaaaa", AnalyzeRequest(resume=RESUME, job=f"{JOB} variant {i}"))
    with pytest.raises(LimitReached):
        a.analyze("client-aaaaaaaaaaaaaaaa", AnalyzeRequest(resume=RESUME, job=f"{JOB} variant 4"))


def test_ai_failure_gives_the_credit_back(fakes):
    a, store, *_ = fakes

    class Boom:
        def invoke(self, _):
            raise TimeoutError("provider down")

    a.judge = Boom()
    with pytest.raises(AIFailed):
        a.analyze("client-aaaaaaaaaaaaaaaa", REQ)
    assert store.used["client-aaaaaaaaaaaaaaaa"] == 0 and not store.analyses
