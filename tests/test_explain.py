"""v6: the language model cannot change the category, and its numbers are checked."""

import asyncio
import json

import pytest

from agent import explain
from agent.case_ids import public_case_id
from agent.run import AgentError, ModelTurn
from ctg import DISCLAIMER

CASE = public_case_id("1004")
DECISION = {
    "category": "suspicious",
    "class_probabilities": {"normal": 0.3, "suspicious": 0.538, "pathological": 0.162},
    "doubt_from_code": False,
    "doubt_from_code_reasons": [],
    "main_model_inputs": [{"field": "stv_ms", "value": 4.217, "typical_value": 6.1, "influence": 0.05}],
    "deceleration_shape": {"decel_depth_mean_bpm": 31.25, "half_change_baseline_bpm": -5.0},
}
ENTRY = {"id": "FIGO-2015-VAR-REDUCED", "summary": "Below 5 bpm for more than 50 minutes."}
RESULTS = [
    ("compute_features", {"ok": True, "baseline_bpm": 141.62, "n_late_60min": 3, "feature_window_minutes": 10.0}),
    ("search_guidelines", {"ok": True, "entries": [ENTRY]}),
]


def _answer(**change) -> dict:
    return {
        "record_id": CASE,
        "explanation": "The baseline is 141.6 bpm and the probability is 53.8%. The baseline fell by 5 bpm.",
        "supporting": [{"field": "stv_ms", "value": 4.2, "reason": "Low against 6.1."}],
        "against": [{"field": "n_late_60min", "value": 3, "reason": "Few."}],
        "guideline_points": [{"guideline_id": ENTRY["id"], "point": "The limit is more than 50 minutes."}],
        "doubt": "some",
        "doubt_reasons": ["Few late decelerations."],
        "disclaimer": DISCLAIMER,
    } | change


def _check(**change) -> dict:
    return explain.check_explanation(explain.Explanation.model_validate(_answer(**change)), DECISION, RESULTS)


@pytest.mark.parametrize("name", ["category", "figo_category", "overall_category"])
def test_an_answer_with_a_category_is_refused(name: str) -> None:
    with pytest.raises(AgentError):
        explain.parse_explanation(json.dumps(_answer(**{name: "normal"})), CASE)


def test_correct_values_pass_and_wrong_ones_are_listed() -> None:
    good = _check()
    assert (good["values_not_matching"], good["numbers_not_found"], good["guidelines_not_retrieved"]) == ([], [], [])
    assert good["n_numbers_in_text"] == 5
    bad = _check(
        explanation="The baseline is 152 bpm.",
        supporting=[{"field": "stv_ms", "value": 9.9, "reason": "x"}, {"field": "made_up", "value": 1, "reason": "x"}],
        guideline_points=[{"guideline_id": "FIGO-2015-ACCEL", "point": "x"}],
    )
    assert [w["field"] for w in bad["values_not_matching"]] == ["stv_ms", "made_up"]
    assert [n["number"] for n in bad["numbers_not_found"]] == ["152"]
    assert bad["guidelines_not_retrieved"] == ["FIGO-2015-ACCEL"]


def test_doubt_needs_a_reason() -> None:
    with pytest.raises(AgentError):
        explain.parse_explanation(json.dumps(_answer(doubt_reasons=[])), CASE)


def test_the_category_and_the_code_doubt_survive_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    decision = DECISION | {"doubt_from_code": True, "doubt_from_code_reasons": ["close"]}
    monkeypatch.setattr(explain, "model_values", lambda _record: {})
    monkeypatch.setattr(explain, "load_category_model", dict)
    monkeypatch.setattr(explain, "decide", lambda _values, _model: decision)
    seen = []

    class Tools:
        async def list_anthropic_tools(self):
            return [{"name": n} for n in ("compute_features", "predict_risk", "search_guidelines")]

        async def call(self, name, arguments):
            seen.append((name, arguments))
            return dict(RESULTS)[name]

    turns = iter(
        [
            [{"type": "tool_use", "id": "a", "name": "compute_features", "input": {"record_id": CASE}},
             {"type": "tool_use", "id": "b", "name": "search_guidelines", "input": {"query": "variability"}},
             {"type": "tool_use", "id": "c", "name": "predict_risk", "input": {"record_id": CASE}}],
            # First answer tries to set a category and is refused; the second is valid.
            [{"type": "text", "text": json.dumps(_answer(category="normal"))}],
            [{"type": "text", "text": json.dumps(_answer(doubt="none", doubt_reasons=[]))}],
        ]
    )

    async def complete(messages, tools, force_json):
        assert "predict_risk" not in [t["name"] for t in tools]
        assert "1004" not in json.dumps(messages)
        return ModelTurn(content=next(turns), stop_reason="", tokens_in=0, tokens_out=0)

    out = asyncio.run(explain.explain_record("1004", complete=complete, tools_client=Tools()))
    assert out["category"] == "suspicious" and out["doubtful"] is True and out["format_retry"] is True
    assert out["check"]["doubt_from_code_ignored"] is True
    assert seen == [("compute_features", {"record_id": "1004"}), ("search_guidelines", {"query": "variability"})]


def test_a_timeout_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(explain, "model_values", lambda _record: {})
    monkeypatch.setattr(explain, "load_category_model", dict)
    monkeypatch.setattr(explain, "decide", lambda _values, _model: DECISION)
    settings = explain.agent_settings() | {"timeout_seconds": 0.05}
    monkeypatch.setattr(explain, "agent_settings", lambda: settings)

    class Tools:
        async def list_anthropic_tools(self):
            return []

    async def complete(messages, tools, force_json):
        await asyncio.sleep(5)

    with pytest.raises(AgentError, match="timed out"):
        asyncio.run(explain.explain_record("1004", complete=complete, tools_client=Tools()))
