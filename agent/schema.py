"""Pydantic models for one research assessment.

FIGO 2015 names are normal, suspicious, and pathological. NICHD category
numbers are not used. Meta fields are filled by the runner, not the model.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ctg import DISCLAIMER

FigoCategory = Literal["normal", "suspicious", "pathological"]
RiskLevel = Literal["low", "medium", "high"]
Urgency = Literal["immediate", "urgent", "routine"]


class RecommendedAction(BaseModel):
    """One suggested action, with the guideline ids that support it."""

    action: str
    urgency: Urgency
    guideline_ids: list[str] = Field(default_factory=list)

    @field_validator("action")
    @classmethod
    def action_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("action must be a non-empty string")
        return value.strip()


class AssessmentMeta(BaseModel):
    """Run accounting. These values come from the runner and the provider."""

    model: str
    prompt_version: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: int
    cache_hit: bool = False
    safety_override: bool = False
    model_figo_category: FigoCategory | None = None
    model_risk_level: RiskLevel | None = None
    model_recommended_actions: list[RecommendedAction] = Field(default_factory=list)
    reference_category: FigoCategory | Literal["undetermined"] | None = None
    model_latency_ms: int | None = None
    tool_latency_ms: int | None = None
    retry_wait_ms: int | None = None
    reasoning_tokens: int | None = None
    model_calls: int | None = None
    call_latency_ms: list[int] | None = None
    temperature: float | None = None
    first_attempt_schema_valid: bool | None = None
    model_payload: list[dict[str, object]] | None = None
    git_commit: str | None = None


class AssessmentDraft(BaseModel):
    """Fields the model is allowed to return. Meta is added afterwards."""

    record_id: str
    figo_category: FigoCategory
    pattern_interpretation: str
    likely_pathophysiology: str
    risk_level: RiskLevel
    recommended_actions: list[RecommendedAction]
    citations: list[str]
    uncertainty_notes: str
    disclaimer: str = DISCLAIMER

    @field_validator(
        "record_id",
        "pattern_interpretation",
        "likely_pathophysiology",
        "uncertainty_notes",
    )
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("text fields must be non-empty strings")
        return value.strip()

    @field_validator("disclaimer")
    @classmethod
    def disclaimer_is_the_project_line(cls, value: str) -> str:
        if value.strip() != DISCLAIMER:
            raise ValueError("disclaimer must match the project disclaimer")
        return DISCLAIMER


class Assessment(AssessmentDraft):
    """A validated assessment plus the run metadata."""

    meta: AssessmentMeta


def assessment_json_schema() -> dict[str, object]:
    """JSON schema for the model draft, without runner-only meta fields."""
    return AssessmentDraft.model_json_schema()
