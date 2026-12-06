"""Data shapes. The LLM fills the *Extracted*/*Judged* models (structured output);
everything after that is plain, tested Python."""

from typing import Literal

from pydantic import BaseModel, Field

Importance = Literal["must", "nice"]
Verdict = Literal["yes", "partial", "no"]


# ---------- input ----------
class AnalyzeRequest(BaseModel):
    resume: str = Field(min_length=200, max_length=20_000, description="Resume as plain text")
    job: str = Field(min_length=100, max_length=12_000, description="Job post as plain text")


# ---------- step 1: what the job asks for (LLM) ----------
class Requirement(BaseModel):
    skill: str = Field(description="One concrete requirement, 2-8 words, e.g. 'REST APIs with FastAPI'")
    importance: Importance = Field(description="'must' if required, 'nice' if preferred/bonus")


class ExtractedRequirements(BaseModel):
    title: str = Field(description="Job title from the post")
    requirements: list[Requirement] = Field(min_length=1, max_length=15)


# ---------- step 2: does the resume show it? (LLM, grounded on retrieved chunks) ----------
class JudgedRequirement(BaseModel):
    skill: str
    verdict: Verdict = Field(description="yes = clearly shown, partial = related or weaker, no = not shown")
    quote: str | None = Field(default=None, description="Exact words copied from the resume context that prove it, or null")
    reason: str = Field(description="One short sentence")


class Rewrite(BaseModel):
    before: str = Field(description="An existing resume bullet, copied exactly")
    after: str = Field(description="The same experience rewritten for this job, no invented facts")


class Judgement(BaseModel):
    results: list[JudgedRequirement]
    rewrites: list[Rewrite] = Field(default_factory=list, max_length=3)
    summary: str = Field(description="Two sentences: overall fit and the single most important gap")


# ---------- output ----------
class RequirementResult(BaseModel):
    skill: str
    importance: Importance
    verdict: Verdict
    quote: str | None
    reason: str
    verified: bool = Field(description="False when the AI's quote was not found in the resume (verdict forced to 'no')")


class Analysis(BaseModel):
    id: str
    title: str
    score: int = Field(ge=0, le=100)
    capped: bool = Field(description="True when a missing must-have capped the score")
    requirements: list[RequirementResult]
    missing: list[str]
    rewrites: list[Rewrite]
    summary: str
    model: str
    cached: bool = False
    created_at: str
