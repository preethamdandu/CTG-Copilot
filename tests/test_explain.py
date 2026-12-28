"""v7: category, directions and doubt come from code, and the wording is checked."""

import asyncio
import json

import pytest

from agent import explain
from agent.case_ids import public_case_id
from agent.category_model import COLUMNS
from agent.providers import ProviderError
from agent.reasons import LABELS, reasons
from agent.run import AgentError, ModelTurn
from ctg import DISCLAIMER

CASE = public_case_id("1004")
DECISION = {
    "category": "suspicious",
    "class_probabilities": {"normal": 0.3, "suspicious": 0.538, "pathological": 0.162},
    "doubt_from_code": True,
    "doubt_from_code_reasons": ["close"],
    "main_model_inputs": [
        {"field": "stv_ms", "value": 4.217, "typical_value": 6.1, "influence": 0.05},
        {"field": "n_late_60min", "value": 3, "typical_value": 0.0, "influence": -0.02},
        {"field": "repetitive_late_or_prolonged", "value": True, "typical_value": 0.0, "influence": 0.01},
    ],
}
ENTRY = {"id": "FIGO-2015-VAR-REDUCED", "source": "FIGO 2015", "summary": "Below 5 bpm for more than 50 minutes."}
SEARCH = {"ok": True, "entries": [ENTRY]}
STATED = reasons(DECISION)
SENT = {"category": "suspicious", "reasons": STATED, "all_values": {"baseline_bpm": 141.62, "deceleration_share": 0.35}}


def _answer(**change) -> dict:
    return {
        "record_id": CASE,
        "summary": "Short-term variability was 4.2 ms. The share was 35%.",
        "towards": [
            {"field": "stv_ms", "value": 4.22, "plain_words": "Lower than the typical 6.1."},
            {"field": "repetitive_late_or_prolonged", "value": True, "plain_words": "They repeat."},
        ],
        "away": [{"field": "n_late_60min", "value": 3, "plain_words": "Three late dips in 60 minutes."}],
        "guideline_points": [{"guideline_id": ENTRY["id"], "point": "The limit is more than 50 minutes."}],
        "disclaimer": DISCLAIMER,
    } | change


def _problems(**change) -> list[str]:
    answer = explain.Explanation.model_validate(_answer(**change))
    return explain.find_problems(answer, STATED, SENT, {ENTRY["id"]: ENTRY})


def test_every_input_has_a_label_and_code_writes_the_direction() -> None:
    assert set(LABELS) == set(COLUMNS)
    assert STATED[0]["text"] == (
        "Short-term variability, last 10 minutes: 4.22 ms (typical 6.1). This pushed the model towards suspicious."
    )
    assert STATED[1]["text"].endswith("3 (typical 0). This pushed the model away from suspicious.")
    assert "yes (typical no)" in STATED[2]["text"]


@pytest.mark.parametrize("name", ["category", "figo_category", "doubt", "doubt_reasons"])
def test_an_answer_with_a_category_or_doubt_is_refused(name: str) -> None:
    with pytest.raises(AgentError):
        explain.parse_explanation(json.dumps(_answer(**{name: "normal"})), CASE)


def test_a_correct_answer_has_no_problems() -> None:
    assert _problems() == []


def test_wrong_answers_are_caught() -> None:
    late = {"field": "n_late_60min", "value": 3, "plain_words": "x"}
    moved = _problems(towards=[*_answer()["towards"], late], away=[])
    assert "n_late_60min is missing from away" in moved and "n_late_60min does not belong in towards" in moved
    assert any("has the value 9" in p for p in _problems(away=[late | {"value": 9}]))
    assert any("152" in p for p in _problems(summary="The baseline was 152 bpm."))
    assert _problems(guideline_points=[]) == ["no guideline entry is cited"]
    assert any("FIGO-2015-ACCEL" in p for p in _problems(guideline_points=[{"guideline_id": "FIGO-2015-ACCEL", "point": "x"}]))


def _setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(explain, "model_values", lambda _record: {"baseline_bpm": 141.62, "deceleration_share": 0.35})
    monkeypatch.setattr(explain, "load_category_model", dict)
    monkeypatch.setattr(explain, "decide", lambda _values, _model: DECISION)


class Tools:
    async def list_anthropic_tools(self):
        return [{"name": n} for n in ("compute_features", "predict_risk", "search_guidelines")]

    async def call(self, name, arguments):
        assert name == "search_guidelines"
        return SEARCH


def _run(monkeypatch: pytest.MonkeyPatch, *answers: dict) -> tuple[dict, list]:
    _setup(monkeypatch)
    turns = iter(
        [
            [{"type": "tool_use", "id": "a", "name": "search_guidelines", "input": {"query": "variability"}},
             {"type": "tool_use", "id": "b", "name": "predict_risk", "input": {"record_id": CASE}}],
            *([{"type": "text", "text": json.dumps(a)}] for a in answers),
        ]
    )
    seen: list = []

    async def complete(messages, tools, force_json):
        assert [t["name"] for t in tools] == ["search_guidelines"]
        assert "1004" not in json.dumps(messages)
        seen.append(json.loads(json.dumps(messages)))
        return ModelTurn(content=next(turns), stop_reason="", tokens_in=0, tokens_out=0)

    return asyncio.run(explain.explain_record("1004", complete=complete, tools_client=Tools())), seen


def test_category_reasons_and_doubt_come_from_code(monkeypatch: pytest.MonkeyPatch) -> None:
    out, seen = _run(monkeypatch, _answer(category="normal"), _answer())
    assert (out["category"], out["doubtful"], out["doubt_reasons"]) == ("suspicious", True, ["close"])
    assert out["reasons_from_code"] == STATED and out["problems"] == []
    assert out["guidelines"] == [ENTRY]
    # The agent is not told about the doubt or the probabilities.
    assert "doubt" not in seen[0][0]["content"] and "0.538" not in seen[0][0]["content"]


def test_a_wrong_direction_is_sent_back_once_and_then_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    bad = _answer(away=[])
    fixed, seen = _run(monkeypatch, bad, _answer())
    assert fixed["problems"] == [] and fixed["first_problems"] == ["n_late_60min is missing from away"]
    assert "n_late_60min is missing from away" in seen[2][-1]["content"]
    still, _seen = _run(monkeypatch, bad, bad)
    assert still["problems"] == ["n_late_60min is missing from away"]


def test_a_timeout_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(monkeypatch)
    settings = explain.agent_settings() | {"timeout_seconds": 0.05}
    monkeypatch.setattr(explain, "agent_settings", lambda: settings)

    async def complete(messages, tools, force_json):
        await asyncio.sleep(5)

    with pytest.raises(ProviderError, match="timed out"):
        asyncio.run(explain.explain_record("1004", complete=complete, tools_client=Tools()))
