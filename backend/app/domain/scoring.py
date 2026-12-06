"""The score is computed here, not by the AI. Same inputs, same score, every time,
and every point can be explained to the user."""

from .models import RequirementResult

WEIGHT = {"must": 3, "nice": 1}
CREDIT = {"yes": 1.0, "partial": 0.5, "no": 0.0}
MISSING_MUST_CAP = 69  # a resume missing a required skill can't look like a strong match


def score(results: list[RequirementResult]) -> tuple[int, bool]:
    """Weighted share of requirements met. Returns (score 0-100, capped)."""
    total = sum(WEIGHT[r.importance] for r in results)
    if total == 0:
        return 0, False
    earned = sum(WEIGHT[r.importance] * CREDIT[r.verdict] for r in results)
    raw = round(100 * earned / total)
    missing_must = any(r.importance == "must" and r.verdict == "no" for r in results)
    if missing_must and raw > MISSING_MUST_CAP:
        return MISSING_MUST_CAP, True
    return raw, False


def missing_skills(results: list[RequirementResult]) -> list[str]:
    """Must-haves first, then nice-to-haves."""
    gaps = [r for r in results if r.verdict == "no"]
    return [r.skill for r in sorted(gaps, key=lambda r: r.importance != "must")]
