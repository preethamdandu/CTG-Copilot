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
        "category_explanation": "matches",
        "likely_pathophysiology": "l",
        "risk_level": "medium",
        "recommended_actions": [],
        "citations": [],
        "uncertainty_notes": "u",
        "disclaimer": DISCLAIMER,
        **overrides,
    }


def test_frozen_prompts_and_schemas_are_unchanged() -> None:
    """The v5 hashes are recorded in evals/PROTOCOL.md."""
    expected = {
        "agent/prompts/v5.md": "b845521d94d9a060db458853316013063acf3f3689a56d79b3afa549c747ae81",
        "agent/schema_v5.py": "45824b4810e6e3df4c3d1bdbee84c6ac5805219e7cd68856410f74f06ff76a9d",
        "agent/prompts/v4.md": "6f86833d7ea4ebee8799513d16e46d9b631449f39174491ebe55e98be8023cb4",
        "agent/schema.py": "65cfe9281b076591301dfec76f11214f3c3ad3f9e80d3491f71a0f04759bd535",
    }
    for name, digest in expected.items():
        assert hashlib.sha256((repo_root() / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.parametrize("overall", ["suspicious", "pathological"])
def test_the_category_explanation_is_always_required(overall: str) -> None:
    AssessmentDraftV5.model_validate(_answer(overall_category=overall))
    for blank in ("", "  "):
        with pytest.raises(ValidationError, match="category_explanation"):
            AssessmentDraftV5.model_validate(_answer(overall_category=overall, category_explanation=blank))
    missing = _answer(overall_category=overall)
    del missing["category_explanation"]
    with pytest.raises(ValidationError, match="category_explanation"):
        AssessmentDraftV5.model_validate(missing)


ORDER = ["evidence", "overall_category", "strict_figo_result", "strict_figo_explanation", "category_explanation"]


def test_evidence_comes_first_and_the_explanation_last() -> None:
    assert [name for name in AssessmentDraftV5.model_fields if name in ORDER] == ORDER
    prompt = load_prompt("v5")
    output = prompt[prompt.index("## Output") :]
    places = [output.index(f'"{name}"') for name in ORDER]
    assert places == sorted(places)
    steps = prompt[prompt.index("## Steps") : prompt.index("## Uncertainty")]
    places = [
        steps.index(text)
        for text in ("list the evidence for", "set `overall_category`", "set `strict_figo_result`", "`category_explanation`")
    ]
    assert places == sorted(places)
    assert "difference_explanation" not in prompt


def test_v5_gives_the_published_interpretation() -> None:
    """FIGO 2015 cardiotocography chapter, Table 1, Interpretation row."""
    prompt = load_prompt("v5")
    for line in (
        "- normal: Fetus with no hypoxia/acidosis",
        "- suspicious: Fetus with a low probability of having hypoxia/acidosis",
        "- pathological: Fetus with a high probability of having hypoxia/acidosis",
    ):
        assert line in prompt


def test_v5_has_no_default_category() -> None:
    assert (
        "Do not use suspicious as a default when you are unsure, and do not choose pathological just to be "
        "cautious. Choose the category the evidence supports best, and put the doubt in uncertainty_notes. "
        "Choose normal when the evidence against suspicious outweighs the evidence for it."
    ) in load_prompt("v5")


def test_undetermined_is_allowed_only_for_the_strict_result() -> None:
    AssessmentDraftV5.model_validate(_answer(strict_figo_result="undetermined"))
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
    result = _run("v5", _answer(overall_category="pathological"))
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
