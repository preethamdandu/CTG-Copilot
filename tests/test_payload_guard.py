"""The payload guard stops blocked fields and real record ids."""

from __future__ import annotations

import asyncio
import json

import pytest

from agent.case_ids import public_case_id, rewrite_ids
from agent.run import ModelTurn, assess_record_with_guard
from ctg.config import repo_root
from evals.payload_guard import (
    PayloadLeak,
    check_payload,
    find_record_id_matches,
    outbound_payload,
    preflight_record,
    review_model_output,
)
from evals.run_dev_v4 import consecutive_failure_limit_reached, format_failure
from tests.label_files import THREE_DEV, needs
from tests.test_agent_run import FakeTools, _assessment_json


def test_guard_rejects_blocked_fields_and_real_record_ids() -> None:
    case_id = public_case_id("1004")
    check_payload({"record_id": case_id, "baseline_bpm": 140.0}, record_id="1004", case_id=case_id)
    with pytest.raises(PayloadLeak, match="ph"):
        check_payload({"ph": 7.14}, record_id="1004", case_id=case_id)
    with pytest.raises(PayloadLeak, match="1004"):
        check_payload({"record_id": "1004"}, record_id="1004", case_id=case_id)


@pytest.mark.integration
def test_preflight_accepts_an_eligible_dev_record() -> None:
    preflight_record("1004", public_case_id("1004"))


def test_preflight_keeps_numbers_that_contain_the_record_id_digits() -> None:
    """One record's variability_bpm ended in its own id. The record is not named in the public copy."""
    case_id = public_case_id("1004")
    sent = rewrite_ids({"record_id": "1004", "variability_bpm": 16.90357141004}, {"1004": case_id})
    assert sent == {"record_id": case_id, "variability_bpm": 16.90357141004}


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


def test_real_id_in_prompt_tool_result_and_error_is_caught() -> None:
    case_id = public_case_id("1004")
    with pytest.raises(PayloadLeak, match="1004") as prompt_error:
        check_payload("Assess case 1004.", record_id="1004", case_id=case_id)
    assert prompt_error.value.matches[0]["path"] == "$"
    assert prompt_error.value.matches[0]["window"]
    with pytest.raises(PayloadLeak, match="1004"):
        check_payload(
            {"ok": True, "record_id": case_id, "note": "loaded record 1004"},
            record_id="1004",
            case_id=case_id,
        )
    with pytest.raises(PayloadLeak, match="1004"):
        check_payload(
            {"ok": False, "error": "record 1004 could not be assessed"},
            record_id="1004",
            case_id=case_id,
        )


def test_embedded_digits_are_not_treated_as_record_ids() -> None:
    case_id = public_case_id("1004")
    check_payload({"probability_acidosis": 0.31004}, record_id="1004", case_id=case_id)
    check_payload({"n_samples": 10042}, record_id="1004", case_id=case_id)
    check_payload({"record_id": "case-aa1004bbccdd"}, record_id="1004", case_id=case_id)
    check_payload(
        {"type": "tool_use", "id": "call-ab1004cd-9711-42d8-9bc2-c2a0be191d6b"},
        record_id="1004",
        case_id=case_id,
    )


def test_match_location_includes_path_producer_and_window() -> None:
    case_id = public_case_id("1004")
    payload = [
        {"role": "user", "content": "Assess case case-e6c520535df4."},
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "call-1",
                    "content": "features for record 1004 are ready",
                }
            ],
        },
    ]
    matches = find_record_id_matches(payload, record_id="1004", case_id=case_id)
    assert len(matches) == 1
    match = matches[0]
    assert match["path"] == "$[1].content[0].content"
    assert match["producer"] == "tool result"
    assert "record 1004 are ready" in match["window"]
    assert match["window"].startswith("features for record 1004")


def test_model_output_match_is_review_only() -> None:
    case_id = public_case_id("1004")
    payload = [
        {"role": "user", "content": f"Assess case {case_id}."},
        {
            "role": "assistant",
            "content": [{"type": "text", "text": "This looks like record 1004."}],
        },
    ]
    check_payload(outbound_payload(payload), record_id="1004", case_id=case_id)
    review = review_model_output(payload, record_id="1004", case_id=case_id)
    assert len(review) == 1
    assert review[0]["producer"] == "model text"
    assert review[0]["path"] == "$[1].content[0].text"


@needs(THREE_DEV)
def test_saved_v4_payloads_have_no_outbound_record_id_leak() -> None:
    path = (
        repo_root()
        / "evals"
        / "results"
        / "2026-12-26_v4_inputs4_three_dev_nvidia-nemotron-3.5-super-vl-120b-a12b.json"
    )
    saved = json.loads(path.read_text())
    assert saved["cases"]
    for case in saved["cases"]:
        record_id = str(case["record_id"])
        case_id = str(case["case_id"])
        payload = case["model_payload"]
        check_payload(outbound_payload(payload), record_id=record_id, case_id=case_id)
        matches = find_record_id_matches(
            payload,
            record_id=record_id,
            case_id=case_id,
            include_embedded=True,
        )
        assert matches == []


def test_figo_2015_is_not_record_2015() -> None:
    """The guideline year is not a leak. A real use of record id 2015 still is."""
    case_id = public_case_id("2015")
    for value in (
        {"citations": ["FIGO-2015-CLASS-NORMAL"]},
        {"source": "FIGO 2015 intrapartum monitoring consensus"},
        "Use `FIGO-2015-DEC-VARIABLE` and FIGO 2015.",
    ):
        check_payload(value, record_id="2015", case_id=case_id)
    for value in (
        {"record_id": "2015"},
        {"error": "record 2015 could not be assessed"},
        "FIGO 2015 was applied to record 2015",
        {"n": 2015},
    ):
        with pytest.raises(PayloadLeak, match="2015"):
            check_payload(value, record_id="2015", case_id=case_id)
