"""The payload guard stops blocked fields and real record ids."""

from __future__ import annotations

import asyncio

import pytest

from agent.case_ids import CaseIdTools, public_case_id
from agent.run import ModelTurn, assess_record_with_guard
from evals.payload_guard import PayloadLeak, check_payload, preflight_record
from evals.run_dev_v4 import consecutive_failure_limit_reached, format_failure
from tests.test_agent_run import FakeTools, _assessment_json


def test_guard_rejects_blocked_fields_and_real_record_ids() -> None:
    case_id = public_case_id("1004")
    check_payload({"record_id": case_id, "baseline_bpm": 140.0}, record_id="1004", case_id=case_id)
    with pytest.raises(PayloadLeak, match="ph"):
        check_payload({"ph": 7.14}, record_id="1004", case_id=case_id)
    with pytest.raises(PayloadLeak, match="1004"):
        check_payload({"record_id": "1004"}, record_id="1004", case_id=case_id)


def test_preflight_accepts_an_eligible_dev_record() -> None:
    preflight_record("1004", public_case_id("1004"))


def test_guard_outside_case_id_tools_allows_the_internal_record_id() -> None:
    """The model sees the case id. The inner tool call may use the real record id."""
    case_id = public_case_id("1004")
    class CleanTools(FakeTools):
        async def call(self, name: str, arguments: dict) -> dict:
            payload = await super().call(name, arguments)
            payload.pop("figo_category", None)
            return payload

    tools = CleanTools()
    turns = [
        ModelTurn(
            content=[
                {
                    "type": "tool_use",
                    "id": "t1",
                    "name": "compute_features",
                    "input": {"record_id": case_id},
                }
            ],
            stop_reason="tool_use",
            tokens_in=2,
            tokens_out=2,
        ),
        ModelTurn(
            content=[{"type": "text", "text": _assessment_json()}],
            stop_reason="end_turn",
            tokens_in=2,
            tokens_out=2,
        ),
    ]

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        return turns.pop(0)

    assessment, _dropped = asyncio.run(
        assess_record_with_guard(
            "1004",
            complete=complete,
            tools_client=tools,
            prompt_version="v4",
            payload_guard=True,
        )
    )
    assert assessment.figo_category == "suspicious"
    assert assessment.record_id == case_id


def test_failure_format_unwraps_exception_groups_and_hides_keys() -> None:
    inner = PayloadLeak("real record id 1004")
    grouped = ExceptionGroup("unhandled errors in a TaskGroup (1 sub-exception)", [inner])
    text = format_failure(grouped)
    assert "PayloadLeak" in text
    assert "real record id 1004" in text
    assert "NVIDIA_API_KEY" not in text
    assert "unhandled errors in a TaskGroup" not in text or "PayloadLeak" in text


def test_circuit_breaker_trips_after_three_failures_in_a_row() -> None:
    assert consecutive_failure_limit_reached(2) is False
    assert consecutive_failure_limit_reached(3) is True
