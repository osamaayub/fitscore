"""Hallucination guard: the AI must quote the resume. If its quote is not really in the
resume, we don't trust the verdict."""

import re

from .models import JudgedRequirement, Requirement, RequirementResult

_SPACE = re.compile(r"\s+")
_PUNCT = re.compile(r"[\"'“”‘’`•·\-–—]")


def normalize(text: str) -> str:
    return _SPACE.sub(" ", _PUNCT.sub(" ", text.lower())).strip()


def quote_in(quote: str | None, source: str) -> bool:
    q = normalize(quote or "")
    return len(q) >= 3 and q in normalize(source)


def verify(requirements: list[Requirement], judged: list[JudgedRequirement], resume: str) -> list[RequirementResult]:
    """Joins the AI's verdicts to the requirements (by order, falling back to name) and checks every quote.

    - A positive verdict without a real quote becomes 'no' with verified=False.
    - A requirement the AI skipped becomes 'no'.
    """
    by_name = {normalize(j.skill): j for j in judged}
    out: list[RequirementResult] = []
    for i, req in enumerate(requirements):
        j = judged[i] if i < len(judged) and normalize(judged[i].skill) == normalize(req.skill) else by_name.get(normalize(req.skill))
        if j is None:
            out.append(RequirementResult(skill=req.skill, importance=req.importance, verdict="no", quote=None, reason="Not assessed", verified=True))
            continue
        if j.verdict == "no":
            out.append(RequirementResult(skill=req.skill, importance=req.importance, verdict="no", quote=None, reason=j.reason, verified=True))
            continue
        ok = quote_in(j.quote, resume)
        out.append(
            RequirementResult(
                skill=req.skill,
                importance=req.importance,
                verdict=j.verdict if ok else "no",
                quote=j.quote if ok else None,
                reason=j.reason if ok else "The AI's quote was not found in your resume, so it doesn't count",
                verified=ok,
            )
        )
    return out
