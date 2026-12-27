"""The live agent must use the protocol floor: reference-2 on inputs-5."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from agent.run import ModelTurn, assess_record, reference_for_record
from agent.safety import apply_safety_floor
from ctg import DISCLAIMER


class _Tools:
    async def list_anthropic_tools(self) -> list[dict[str, Any]]:
        return []

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        raise AssertionError("no tool call expected")


def _assess(record_id: str, category: str) -> Any:
    text = (
        f'{{"record_id": "x", "figo_category": "{category}", "pattern_interpretation": "p",'
        '"likely_pathophysiology": "l", "risk_level": "low", "recommended_actions": [],'
        f'"citations": [], "uncertainty_notes": "u", "disclaimer": "{DISCLAIMER}"}}'
    )

    async def complete(messages, tools, force_json):  # noqa: ANN001
        return ModelTurn(
            content=[{"type": "text", "text": text}], stop_reason="end_turn", tokens_in=1, tokens_out=1
        )

    return asyncio.run(assess_record(record_id, complete=complete, tools_client=_Tools()))


# Development records. 1364 was pathological on inputs-4. 1031 was suspicious under the older end-of-recording reference.
@pytest.mark.parametrize(
    ("record_id", "expected"),
    [("1031", "normal"), ("1007", "suspicious"), ("1364", "suspicious"), ("1021", "undetermined")],
)
def test_live_reference_is_reference2_on_inputs5(record_id: str, expected: str) -> None:
    assert reference_for_record(record_id) == expected


@pytest.mark.parametrize(
    ("record_id", "final", "raised"),
    [("1031", "normal", False), ("1007", "suspicious", True), ("1364", "suspicious", True), ("1021", "normal", False)],
)
def test_live_agent_applies_the_protocol_floor(record_id: str, final: str, raised: bool) -> None:
    assessment = _assess(record_id, "normal")
    assert assessment.figo_category == final
    assert assessment.meta.safety_override is raised
    assert assessment.meta.model_figo_category == "normal"


def test_undetermined_reference_leaves_every_category_unchanged() -> None:
    for category in ("normal", "suspicious", "pathological"):
        assert apply_safety_floor(category, "undetermined") == (category, False)
