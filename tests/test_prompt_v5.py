"""Prompt v5 and its schema. v4 and its schema must not change."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re

import pytest
from pydantic import ValidationError

from agent.run import ModelTurn, assess_record, load_prompt
from agent.schema_v5 import AssessmentDraftV5
from ctg import DISCLAIMER
from ctg.config import repo_root
from evals.compare_figo_field import compare_figo_field
from evals.payload_guard import known_record_ids
from kb.retrieve import load_guidelines

SIDE = {"for": [{"field": "variability_bpm", "value": 4.0, "reason": "below 5"}], "against": []}


def _answer(**overrides: object) -> dict[str, object]:
    return {
        "record_id": "x",
        "pattern_interpretation": "p",
        "signal_limits_judgement": False,
        "signal_limits": "none seen",
        "strict_figo_result": "suspicious",
        "strict_figo_explanation": "s",
        "evidence": {"suspicious": SIDE, "pathological": SIDE},
        "overall_category": "suspicious",
        "difference_explanation": "",
        "likely_pathophysiology": "l",
        "risk_level": "medium",
        "recommended_actions": [],
        "citations": [],
        "uncertainty_notes": "u",
        "disclaimer": DISCLAIMER,
        **overrides,
    }


def test_v4_prompt_and_schema_are_unchanged() -> None:
    expected = {
        "agent/prompts/v4.md": "6f86833d7ea4ebee8799513d16e46d9b631449f39174491ebe55e98be8023cb4",
        "agent/schema.py": "65cfe9281b076591301dfec76f11214f3c3ad3f9e80d3491f71a0f04759bd535",
    }
    for name, digest in expected.items():
        assert hashlib.sha256((repo_root() / name).read_bytes()).hexdigest() == digest, name


def test_a_difference_needs_an_explanation() -> None:
    AssessmentDraftV5.model_validate(_answer())
    with pytest.raises(ValidationError, match="difference_explanation"):
        AssessmentDraftV5.model_validate(_answer(overall_category="pathological"))
    AssessmentDraftV5.model_validate(
        _answer(overall_category="pathological", difference_explanation="because")
    )


def test_undetermined_is_allowed_only_for_the_strict_result() -> None:
    AssessmentDraftV5.model_validate(_answer(strict_figo_result="undetermined", difference_explanation="d"))
    with pytest.raises(ValidationError):
        AssessmentDraftV5.model_validate(_answer(overall_category="undetermined"))


def test_both_serious_categories_need_evidence_lists() -> None:
    with pytest.raises(ValidationError):
        AssessmentDraftV5.model_validate(_answer(evidence={"suspicious": SIDE}))


def _run(prompt_version: str, answer: dict[str, object]):  # noqa: ANN202
    class Tools:
        async def list_anthropic_tools(self) -> list[dict[str, object]]:
            return []

    async def complete(messages, tools, force_json):  # noqa: ANN001, ANN202
        return ModelTurn([{"type": "text", "text": json.dumps(answer)}], "end_turn", 1, 1)

    return asyncio.run(
        assess_record("1004", complete=complete, tools_client=Tools(), prompt_version=prompt_version)
    )


def test_only_the_overall_category_is_scored() -> None:
    result = _run("v5", _answer(overall_category="pathological", difference_explanation="d"))
    assert result.meta.model_figo_category == result.figo_category == "pathological"
    assert result.model_answer.strict_figo_result == "suspicious"
    assert result.model_dump(by_alias=True)["model_answer"]["evidence"]["pathological"]["for"]


def test_v4_rejects_a_v5_answer() -> None:
    from agent.run import AgentError

    with pytest.raises(AgentError):
        _run("v4", _answer())


def test_v5_does_not_carry_dev_information() -> None:
    v5 = load_prompt("v5")
    assert not set(re.findall(r"\b\d{4}\b", v5)) & (known_record_ids() - {"2015"})
    assert "reference-2" not in v5.lower() and "reference2" not in v5.lower()
    assert "%" not in v5 and "percent" not in v5.lower()


def test_every_number_in_v5_has_a_known_origin() -> None:
    """The window lengths, the tool limit, the detector's 3-minute rule, and the names FIGO 2015 and v5."""
    numbers = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\w)", load_prompt("v5")))
    assert numbers <= {"1", "2", "3", "4", "5", "6", "10", "30", "60", "2015"}


def test_v5_names_no_guideline_id() -> None:
    assert not [entry["id"] for entry in load_guidelines() if entry["id"] in load_prompt("v5")]


def test_figo_field_comparison() -> None:
    result = compare_figo_field(
        [("normal", "normal"), ("suspicious", "normal"), ("normal", "undetermined"), ("undetermined", "undetermined")]
    )
    assert (result["n"], result["n_agree"]) == (4, 2)
    assert (result["n_both_determined"], result["n_agree_both_determined"]) == (2, 1)
    assert result["table_reference2_by_model"]["normal"]["suspicious"] == 1
