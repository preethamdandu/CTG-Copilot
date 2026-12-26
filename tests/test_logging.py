"""Eval rows must save the payload and run accounting fields."""

from __future__ import annotations

import asyncio
import subprocess

from agent.run import assess_record_with_guard
from ctg.config import repo_root
from evals.run_evals import _row_from_assessment
from tests.test_agent_run import FakeTools, _assessment_json
from agent.run import ModelTurn


REQUIRED = (
    "model_payload",
    "prompt_version",
    "input_version",
    "git_commit",
    "model",
    "temperature",
    "attempts",
    "first_attempt_schema_valid",
    "tokens_in",
    "tokens_out",
    "latency_ms",
    "model_latency_ms",
    "tool_latency_ms",
    "retry_wait_ms",
)


def test_success_row_saves_payload_and_accounting() -> None:
    tools = FakeTools()
    turns = [
        ModelTurn(
            content=[
                {
                    "type": "tool_use",
                    "id": "t1",
                    "name": "compute_features",
                    "input": {"record_id": "1004"},
                }
            ],
            stop_reason="tool_use",
            tokens_in=11,
            tokens_out=7,
        ),
        ModelTurn(
            content=[
                {
                    "type": "tool_use",
                    "id": "t2",
                    "name": "search_guidelines",
                    "input": {"query": "variable decelerations"},
                }
            ],
            stop_reason="tool_use",
            tokens_in=13,
            tokens_out=8,
        ),
        ModelTurn(
            content=[{"type": "text", "text": _assessment_json()}],
            stop_reason="end_turn",
            tokens_in=15,
            tokens_out=20,
        ),
    ]

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        return turns.pop(0)

    assessment, dropped = asyncio.run(
        assess_record_with_guard(
            "1004",
            complete=complete,
            tools_client=tools,
            prompt_version="v3",
        )
    )
    row = _row_from_assessment(
        {
            "case_id": "record-1004",
            "kind": "record",
            "record_id": "1004",
            "reference_category": "suspicious",
        },
        assessment,
        dropped,
    )
    for key in REQUIRED:
        assert key in row, key
    assert row["prompt_version"] == "v3"
    assert row["input_version"] == "inputs-3"
    assert row["tokens_in"] == 39
    assert row["tokens_out"] == 35
    assert row["first_attempt_schema_valid"] is True
    assert row["temperature"] is None
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_root(), text=True).strip()
    assert row["git_commit"] == head
    payload = row["model_payload"]
    assert isinstance(payload, list) and payload
    blob = str(payload)
    assert "compute_features" in blob
    assert "search_guidelines" in blob


def test_json_retry_marks_first_attempt_schema_invalid() -> None:
    tools = FakeTools()
    seen = {"n": 0}

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        seen["n"] += 1
        if seen["n"] == 1:
            return ModelTurn(
                content=[{"type": "text", "text": "not json"}],
                stop_reason="end_turn",
                tokens_in=2,
                tokens_out=2,
            )
        return ModelTurn(
            content=[{"type": "text", "text": _assessment_json()}],
            stop_reason="end_turn",
            tokens_in=3,
            tokens_out=3,
        )

    assessment, _dropped = asyncio.run(
        assess_record_with_guard("1004", complete=complete, tools_client=tools, prompt_version="v3")
    )
    assert assessment.meta.first_attempt_schema_valid is False
