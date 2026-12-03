"""Structured output schemas for intermediate Gemini tasks (validated with Pydantic)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

CATEGORIES = ["general", "product", "employer", "career", "comparison", "technology", "pain_points",
              "market", "fact_check", "investment", "trend", "contrarian"]

Category = Literal["general", "product", "employer", "career", "comparison", "technology", "pain_points",
                   "market", "fact_check", "investment", "trend", "contrarian"]


class QuestionClassification(BaseModel):
    primary_category: Category = "general"
    secondary_categories: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    geography: str = ""
    time_sensitive: bool = False
    needs_clarification: bool = False
    clarification_question: str = ""
    confidence: float = 0.5

    @field_validator("secondary_categories")
    @classmethod
    def _sec(cls, v: list[str]) -> list[str]:
        return [c for c in v if c in CATEGORIES][:2]


class PlannedQuery(BaseModel):
    query: str
    platform: str = "web"


class ResearchPlan(BaseModel):
    workflow_id: str = "standard_research"
    objective: str = ""
    sub_questions: list[str] = Field(default_factory=list)
    platforms: list[str] = Field(default_factory=list)
    queries: list[PlannedQuery] = Field(default_factory=list)
    compare_entities: list[str] = Field(default_factory=list)
    language: str = "en"
    time_sensitive: bool = False

    @field_validator("queries")
    @classmethod
    def _q(cls, v: list[PlannedQuery]) -> list[PlannedQuery]:
        seen, out = set(), []
        for q in v:
            text = " ".join(q.query.split())[:200]
            if text and text.lower() not in seen:
                seen.add(text.lower())
                out.append(PlannedQuery(query=text, platform=(q.platform or "web").lower().strip()))
        return out


class FollowupRoute(BaseModel):
    mode: Literal["reuse", "expand", "new"] = "reuse"
    relevant_ids: list[str] = Field(default_factory=list)
    standalone_question: str = ""


class Theme(BaseModel):
    label: str
    summary: str = ""
    stance: Literal["positive", "negative", "mixed", "neutral"] = "mixed"
    source_ids: list[str] = Field(default_factory=list)


class Point(BaseModel):
    point: str
    source_ids: list[str] = Field(default_factory=list)


class Disagreement(BaseModel):
    point: str
    side_a_ids: list[str] = Field(default_factory=list)
    side_b_ids: list[str] = Field(default_factory=list)


class EvidenceAnalysis(BaseModel):
    themes: list[Theme] = Field(default_factory=list)
    consensus: list[Point] = Field(default_factory=list)
    disagreements: list[Disagreement] = Field(default_factory=list)
    firsthand_ids: list[str] = Field(default_factory=list)
    promotional_ids: list[str] = Field(default_factory=list)
    off_topic_ids: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    sufficient: bool = True
    gap_queries: list[str] = Field(default_factory=list)


class CorrectionItem(BaseModel):
    index: int
    action: Literal["keep", "revise", "remove"] = "keep"
    revised: str = ""


class CitationCorrections(BaseModel):
    items: list[CorrectionItem] = Field(default_factory=list)


SCHEMAS: dict[str, type[BaseModel]] = {
    "QuestionClassification": QuestionClassification,
    "ResearchPlan": ResearchPlan,
    "FollowupRoute": FollowupRoute,
    "EvidenceAnalysis": EvidenceAnalysis,
    "CitationCorrections": CitationCorrections,
}
