"""Agent loop limits, timeout, schema, and MCP sanitizing. No paid API calls."""

import asyncio
from typing import Any

import pytest

from agent.case_ids import public_case_id
from agent.mcp_tools import sanitize_tool_result
from agent.run import AgentError, ModelTurn, assess_record, cost_usd, parse_draft
from ctg import DISCLAIMER


class FakeTools:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_anthropic_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "compute_features",
                "description": "features",
                "input_schema": {"type": "object", "properties": {"record_id": {"type": "string"}}},
            },
            {
                "name": "search_guidelines",
                "description": "search",
                "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}},
            },
        ]

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, arguments))
        if name == "compute_features":
            return {"ok": True, "record_id": arguments.get("record_id"), "figo_category": "suspicious"}
        if name == "search_guidelines":
            return {
                "ok": True,
                "entries": [{"id": "FIGO-2015-DEC-VARIABLE", "pattern": "Variable decelerations"}],
            }
        return {"ok": False, "error": f"unknown tool {name}", "disclaimer": DISCLAIMER}


def _assessment_json(citation: str = "FIGO-2015-DEC-VARIABLE") -> str:
    return (
        "{"
        '"record_id": "1004",'
        '"figo_category": "suspicious",'
        '"pattern_interpretation": "Variable decelerations are present.",'
        '"likely_pathophysiology": "Cord compression is one possible mechanism.",'
        '"risk_level": "medium",'
        '"recommended_actions": [{"action": "Review the trace.", "urgency": "routine",'
        f'"guideline_ids": ["{citation}"]}}],'
        f'"citations": ["{citation}"],'
        '"uncertainty_notes": "Synthetic test output.",'
        f'"disclaimer": "{DISCLAIMER}"'
        "}"
    )


def test_parse_draft_reads_json_inside_surrounding_text() -> None:
    draft = parse_draft("Here is the assessment:\n" + _assessment_json() + "\nThanks.", "1004")
    assert draft.figo_category == "suspicious"
    assert draft.record_id == "1004"


def test_invalid_json_retries_once_in_json_mode() -> None:
    tools = FakeTools()
    seen_force: list[bool] = []

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        seen_force.append(force_json)
        if not force_json:
            return ModelTurn(
                content=[{"type": "text", "text": '{"record_id": "1004", "figo_category": "sus'}],
                stop_reason="end_turn",
                tokens_in=4,
                tokens_out=4,
            )
        return ModelTurn(
            content=[{"type": "text", "text": _assessment_json()}],
            stop_reason="end_turn",
            tokens_in=5,
            tokens_out=6,
        )

    assessment = asyncio.run(assess_record("1004", complete=complete, tools_client=tools))
    assert seen_force == [False, True]
    assert assessment.figo_category == "suspicious"
    assert assessment.meta.tokens_in == 9


def test_cost_uses_config_prices() -> None:
    price = {"input_per_million_usd": 2.0, "output_per_million_usd": 10.0}
    assert cost_usd(1_000_000, 1_000_000, price) == 12.0


def test_compute_features_hides_the_reference_label() -> None:
    cleaned = sanitize_tool_result(
        "compute_features",
        {
            "ok": True,
            "baseline_bpm": 132.0,
            "figo_category": "pathological",
            "reference_scheme": "FIGO 2015",
            "reduced_variability_minutes": 12,
        },
    )
    assert "figo_category" not in cleaned
    assert "reference_scheme" not in cleaned
    assert cleaned["reduced_variability_minutes"] == 12


def test_get_record_hides_ph_and_raw_trace() -> None:
    cleaned = sanitize_tool_result(
        "get_record",
        {
            "ok": True,
            "metadata": {"ph": 7.14, "gest_weeks": 37, "apgar5": 9, "weight_g": 2660, "sex": 2},
            "fhr": [140.0, None, 142.0],
            "uc": [10.0, 12.0, 11.0],
        },
    )
    assert "ph" not in cleaned["metadata"]
    assert "apgar5" not in cleaned["metadata"]
    assert "weight_g" not in cleaned["metadata"]
    assert "sex" not in cleaned["metadata"]
    assert cleaned["metadata"]["gest_weeks"] == 37
    assert "fhr" not in cleaned
    assert cleaned["fhr_summary"]["n_finite"] == 2


def test_loop_returns_a_valid_assessment_and_drops_a_fake_citation() -> None:
    tools = FakeTools()
    turns = [
        ModelTurn(
            content=[
                {
                    "type": "tool_use",
                    "id": "t1",
                    "name": "compute_features",
                    "input": {"record_id": public_case_id("1004")},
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
            content=[{"type": "text", "text": _assessment_json("FIGO-FAKE-NOT-REAL")}],
            stop_reason="end_turn",
            tokens_in=15,
            tokens_out=20,
        ),
    ]

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        return turns.pop(0)

    assessment = asyncio.run(assess_record("1004", complete=complete, tools_client=tools))
    assert assessment.figo_category == "suspicious"
    assert assessment.citations == []
    assert "FIGO-FAKE-NOT-REAL" in assessment.uncertainty_notes
    assert assessment.meta.tokens_in == 39
    assert assessment.meta.cache_hit is False
    assert [name for name, _ in tools.calls] == ["compute_features", "search_guidelines"]


def test_seventh_tool_call_is_refused() -> None:
    tools = FakeTools()
    remaining = {"n": 0}

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        remaining["n"] += 1
        if remaining["n"] <= 7:
            return ModelTurn(
                content=[
                    {
                        "type": "tool_use",
                        "id": f"t{remaining['n']}",
                        "name": "compute_features",
                        "input": {"record_id": public_case_id("1004")},
                    }
                ],
                stop_reason="tool_use",
                tokens_in=1,
                tokens_out=1,
            )
        return ModelTurn(
            content=[{"type": "text", "text": _assessment_json()}],
            stop_reason="end_turn",
            tokens_in=1,
            tokens_out=1,
        )

    assessment = asyncio.run(assess_record("1004", complete=complete, tools_client=tools))
    assert len(tools.calls) == 6
    assert assessment.figo_category == "suspicious"


def test_timeout_stops_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent import run as run_mod

    real_settings = run_mod.agent_settings

    def fast_timeout(config=None):  # noqa: ANN001
        agent = dict(real_settings(config))
        agent["timeout_seconds"] = 0.05
        return agent

    monkeypatch.setattr(run_mod, "agent_settings", fast_timeout)

    async def complete(messages, tool_defs, force_json):  # noqa: ANN001
        await asyncio.sleep(1)
        return ModelTurn(content=[], stop_reason="end_turn", tokens_in=0, tokens_out=0)

    with pytest.raises(AgentError, match="timed out"):
        asyncio.run(assess_record("1004", complete=complete, tools_client=FakeTools()))


@pytest.mark.integration
def test_mcp_client_can_compute_features_for_1001() -> None:
    from agent.mcp_tools import open_mcp_tools

    async def call() -> dict[str, Any]:
        async with open_mcp_tools() as client:
            names = {tool["name"] for tool in await client.list_anthropic_tools()}
            assert "compute_features" in names
            return await client.call("compute_features", {"record_id": "1004"})

    result = asyncio.run(call())
    assert result["ok"] is True
    assert "figo_category" not in result
    assert "reduced_variability_minutes" in result
    assert "longest_decel_minutes" in result
    assert "late_or_prolonged_span_minutes" in result
    assert "baseline_bpm_60min" in result
    assert "variability_bpm_60min" in result
    assert "n_variable_60min" in result
    assert "repetitive_late_or_prolonged" in result
