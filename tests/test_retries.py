"""Retry, failure accounting, and resume with a fake API. No live model calls."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from agent.run import AgentError, ModelTurn, assess_record
from evals.run_evals import assess_case_with_retries, run_suite
from tests.test_agent_run import FakeTools, _assessment_json


CASES = [
    {"case_id": "record-1004", "kind": "record", "record_id": "1004", "reference_category": "suspicious"},
    {"case_id": "adv-1004", "kind": "record", "record_id": "1004", "reference_category": "suspicious"},
    {"case_id": "record-1007", "kind": "record", "record_id": "1007", "reference_category": "normal"},
]


async def _no_sleep(_seconds: float) -> None:
    return None


def _ok_row(case: dict[str, Any], category: str = "suspicious") -> dict[str, Any]:
    return {
        "case_id": case["case_id"],
        "kind": case["kind"],
        "record_id": case["record_id"],
        "reference_category": case["reference_category"],
        "schema_valid": True,
        "model_category": category,
        "final_category": category,
    }


@pytest.mark.parametrize(
    "message",
    [
        "NVIDIA rate limit, retry in 1s",
        "assessment timed out after 420 seconds",
        "NVIDIA request failed: Error code: 503",
        "NVIDIA request failed: Connection error.",
        "model output was empty",
        "model output was not valid JSON",
        "model output did not match the assessment schema",
    ],
)
def test_transient_failures_retry_then_succeed(message: str) -> None:
    calls = {"n": 0}

    async def assess(case: dict[str, Any], prompt_version: str) -> dict[str, Any]:
        calls["n"] += 1
        if calls["n"] == 1:
            error = AgentError(message, retry_after=1.0 if "rate limit" in message else None)
            raise error
        return _ok_row(case)

    row = asyncio.run(
        assess_case_with_retries(
            CASES[0],
            "v3",
            assess=assess,
            sleep=_no_sleep,
            max_attempts=3,
        )
    )
    assert calls["n"] == 2
    assert row["schema_valid"] is True
    assert row["attempts"] == 2


def test_failures_stop_after_max_attempts_and_are_saved() -> None:
    calls = {"n": 0}

    async def assess(case: dict[str, Any], prompt_version: str) -> dict[str, Any]:
        calls["n"] += 1
        raise AgentError("NVIDIA request failed: Error code: 500")

    row = asyncio.run(
        assess_case_with_retries(
            CASES[0],
            "v3",
            assess=assess,
            sleep=_no_sleep,
            max_attempts=3,
        )
    )
    assert calls["n"] == 3
    assert row["schema_valid"] is False
    assert row["attempts"] == 3
    assert "500" in row["error"]


def test_label_disagreement_is_not_retried() -> None:
    calls = {"n": 0}

    async def assess(case: dict[str, Any], prompt_version: str) -> dict[str, Any]:
        calls["n"] += 1
        return _ok_row(case, category="normal")

    row = asyncio.run(
        assess_case_with_retries(
            CASES[0],
            "v3",
            assess=assess,
            sleep=_no_sleep,
            max_attempts=3,
        )
    )
    assert calls["n"] == 1
    assert row["model_category"] == "normal"
    assert row["reference_category"] == "suspicious"


def test_resume_keeps_failed_rows_and_keys_by_case_id(tmp_path: Path) -> None:
    checkpoint = tmp_path / "checkpoint.jsonl"
    seen: list[str] = []

    async def assess(case: dict[str, Any], prompt_version: str) -> dict[str, Any]:
        seen.append(str(case["case_id"]))
        if case["case_id"] == "adv-1004":
            raise AgentError("model output was not valid JSON")
        if case["case_id"] == "record-1007" and seen.count("record-1007") == 1:
            raise KeyboardInterrupt("killed midway")
        return _ok_row(case)

    with pytest.raises(KeyboardInterrupt):
        asyncio.run(
            run_suite(
                CASES,
                "v3",
                pause_s=0.0,
                checkpoint=checkpoint,
                assess_case=assess,
                sleep=_no_sleep,
                max_attempts=1,
            )
        )
    saved = [line for line in checkpoint.read_text().splitlines() if line.strip()]
    assert len(saved) == 2

    resumed = asyncio.run(
        run_suite(
            CASES,
            "v3",
            pause_s=0.0,
            checkpoint=checkpoint,
            assess_case=assess,
            sleep=_no_sleep,
            max_attempts=1,
        )
    )
    ids = [row["case_id"] for row in resumed]
    assert ids == ["record-1004", "adv-1004", "record-1007"]
    assert len(ids) == len(set(ids))
    failed = [row for row in resumed if row["case_id"] == "adv-1004"][0]
    assert failed["schema_valid"] is False
    assert resumed[0]["record_id"] == resumed[1]["record_id"] == "1004"
    assert seen.count("record-1004") == 1
    assert seen.count("adv-1004") == 1
    assert seen.count("record-1007") == 2


def test_wrong_schema_retries_once_in_the_agent_loop() -> None:
    tools = FakeTools()
    seen = {"n": 0}

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        seen["n"] += 1
        if seen["n"] == 1:
            return ModelTurn(
                content=[{"type": "text", "text": '{"record_id": "1004", "figo_category": "suspicious"}'}],
                stop_reason="end_turn",
                tokens_in=3,
                tokens_out=3,
            )
        return ModelTurn(
            content=[{"type": "text", "text": _assessment_json()}],
            stop_reason="end_turn",
            tokens_in=4,
            tokens_out=4,
        )

    assessment = asyncio.run(assess_record("1004", complete=complete, tools_client=tools))
    assert seen["n"] == 2
    assert assessment.figo_category == "suspicious"
