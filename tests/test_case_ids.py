"""The model sees a neutral case id, never the CTU-UHB record number."""

from __future__ import annotations

import asyncio

from agent.case_ids import public_case_id
from agent.run import ModelTurn, assess_record_with_guard
from tests.test_agent_run import FakeTools, _assessment_json


def test_public_case_id_does_not_contain_the_record_number() -> None:
    case_id = public_case_id("1004")
    assert case_id.startswith("case-")
    assert "1004" not in case_id
    assert public_case_id("1004") == case_id


def test_model_prompt_and_tool_traffic_use_the_case_id() -> None:
    tools = FakeTools()
    case_id = public_case_id("1004")
    seen_prompts: list[str] = []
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
            tokens_in=4,
            tokens_out=4,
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
            tokens_in=4,
            tokens_out=4,
        ),
        ModelTurn(
            content=[{"type": "text", "text": _assessment_json()}],
            stop_reason="end_turn",
            tokens_in=4,
            tokens_out=4,
        ),
    ]

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        seen_prompts.append(str(messages))
        return turns.pop(0)

    assessment, _dropped = asyncio.run(
        assess_record_with_guard(
            "1004",
            complete=complete,
            tools_client=tools,
            prompt_version="v3",
        )
    )
    blob = " ".join(seen_prompts)
    assert case_id in blob
    assert "1004" not in blob
    assert assessment.record_id == case_id
    assert tools.calls[0][1]["record_id"] == "1004"
