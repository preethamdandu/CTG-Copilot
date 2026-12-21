"""Assessment schema accepts FIGO 2015 names and rejects other labels."""

import pytest
from pydantic import ValidationError

from agent.schema import Assessment, AssessmentDraft, AssessmentMeta
from ctg import DISCLAIMER


def _draft(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "record_id": "1001",
        "figo_category": "suspicious",
        "pattern_interpretation": "Baseline is in the usual range; a few variable decelerations are present.",
        "likely_pathophysiology": "Variable decelerations can reflect cord compression. This is a research reading, not a diagnosis.",
        "risk_level": "medium",
        "recommended_actions": [
            {
                "action": "Review the trace again and consider a position change if decelerations continue.",
                "urgency": "routine",
                "guideline_ids": ["FIGO-2015-DEC-VARIABLE"],
            }
        ],
        "citations": ["FIGO-2015-DEC-VARIABLE"],
        "uncertainty_notes": "The feature window is short and the signal has gaps.",
        "disclaimer": DISCLAIMER,
    }
    body.update(overrides)
    return body


def test_valid_draft_and_assessment() -> None:
    draft = AssessmentDraft.model_validate(_draft())
    assert draft.figo_category == "suspicious"
    assessment = Assessment(
        **draft.model_dump(),
        meta=AssessmentMeta(
            model="example-model",
            prompt_version="v1",
            tokens_in=10,
            tokens_out=20,
            cost_usd=0.0,
            latency_ms=5,
            cache_hit=False,
        ),
    )
    assert assessment.meta.prompt_version == "v1"


@pytest.mark.parametrize("label", ["I", "II", "III", "Category II", "normal "])
def test_nichd_or_padded_categories_are_rejected(label: str) -> None:
    with pytest.raises(ValidationError):
        AssessmentDraft.model_validate(_draft(figo_category=label))


def test_wrong_disclaimer_is_rejected() -> None:
    with pytest.raises(ValidationError, match="disclaimer"):
        AssessmentDraft.model_validate(_draft(disclaimer="For clinical use."))


def test_blank_interpretation_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AssessmentDraft.model_validate(_draft(pattern_interpretation="  "))
