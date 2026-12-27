"""Output schema for prompt v5. ``agent/schema.py`` stays the schema for v1 to v4.

The strict FIGO result and the overall category are separate. Only the overall
category is scored and reaches the safety floor, as ``figo_category``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from agent.schema import Assessment, AssessmentDraft, FigoCategory, RecommendedAction, RiskLevel
from ctg import DISCLAIMER

StrictFigoResult = Literal["normal", "suspicious", "pathological", "undetermined"]


class EvidenceItem(BaseModel):
    """One returned value and why it matters."""

    field: str = Field(min_length=1)
    value: bool | int | float | str | None
    reason: str = Field(min_length=1)


class CategoryEvidence(BaseModel):
    """Evidence for and against one category. Both lists must be present."""

    model_config = ConfigDict(populate_by_name=True)

    supporting: list[EvidenceItem] = Field(alias="for")
    against: list[EvidenceItem]


class SeriousCategoryEvidence(BaseModel):
    suspicious: CategoryEvidence
    pathological: CategoryEvidence


class AssessmentDraftV5(BaseModel):
    """Fields the model returns for prompt v5."""

    record_id: str = Field(min_length=1)
    pattern_interpretation: str = Field(min_length=1)
    signal_limits_judgement: StrictBool
    signal_limits: str = Field(min_length=1)
    strict_figo_result: StrictFigoResult
    strict_figo_explanation: str = Field(min_length=1)
    evidence: SeriousCategoryEvidence
    overall_category: FigoCategory
    difference_explanation: str = ""
    likely_pathophysiology: str = Field(min_length=1)
    risk_level: RiskLevel
    recommended_actions: list[RecommendedAction]
    citations: list[str]
    uncertainty_notes: str = Field(min_length=1)
    disclaimer: str = DISCLAIMER

    @field_validator("disclaimer")
    @classmethod
    def disclaimer_is_the_project_line(cls, value: str) -> str:
        if value.strip() != DISCLAIMER:
            raise ValueError("disclaimer must match the project disclaimer")
        return DISCLAIMER

    @model_validator(mode="after")
    def a_difference_is_explained(self) -> AssessmentDraftV5:
        if self.overall_category != self.strict_figo_result and not self.difference_explanation.strip():
            raise ValueError("difference_explanation is required when the two answers differ")
        return self

    def scored_draft(self) -> AssessmentDraft:
        """The shared fields, with the overall category as ``figo_category``."""
        shared = self.model_dump(include=set(AssessmentDraft.model_fields) - {"figo_category"})
        return AssessmentDraft(figo_category=self.overall_category, **shared)


class AssessmentV5(Assessment):
    """The final assessment plus the model's full v5 answer, before the floor and citation guard."""

    model_answer: AssessmentDraftV5
