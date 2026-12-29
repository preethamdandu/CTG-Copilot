"""The model payload must not contain outcomes, labels, or a fired rule."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from agent.mcp_tools import allowed_model_fields, open_mcp_tools, sanitize_tool_result
from ctg.config import repo_root
from mcp_server.server import (
    compute_features,
    get_guideline,
    get_record,
    predict_risk,
    search_guidelines,
)

FORBIDDEN_KEYS = {
    "ph",
    "ph_threshold",
    "apgar1",
    "apgar5",
    "bdecf",
    "pco2",
    "be",
    "weight_g",
    "sex",
    "deliv_type",
    "delivery_type",
    "nicu_days",
    "seizures",
    "hie",
    "intubation",
    "main_diag",
    "other_diag",
    "stage1_min",
    "stage2_min",
    "sig2birth",
    "noprogress",
    "meconium",
    "pyrexia",
    "liq_praecox",
    "presentation",
    "induced",
    "pos_ii_stage_sample",
    "figo_category",
    "figo_category_reference1",
    "figo_category_reference2",
    "reference_category",
    "reference_scheme",
    "reference_window_minutes",
    "expert_label",
    "eval_step1",
    "eval_step2",
    "eval_step3",
    "fired_rule",
    "rule",
}

FORBIDDEN_TEXT = (
    "eval_step2",
    "expert consensus",
    "figo_category",
    "reference_category",
    "fired_rule",
    "ph_threshold",
    "eval reference",
)

TOOL_CALLS = (
    ("get_record", {"record_id": "1004"}),
    ("compute_features", {"record_id": "1004"}),
    ("predict_risk", {"record_id": "1004"}),
    ("search_guidelines", {"query": "late decelerations", "k": 3}),
    ("get_guideline", {"id": "FIGO-2015-DEC-LATE"}),
)

ERROR_CALLS = (
    ("get_record", {"record_id": "9999"}),
    ("compute_features", {"record_id": "9999"}),
    ("predict_risk", {"record_id": "9999"}),
    ("search_guidelines", {"query": "", "k": 3}),
    ("get_guideline", {"id": "FIGO-FAKE-NOT-REAL"}),
)


def _walk(value: Any, keys: set[str], texts: list[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(str(key).lower())
            _walk(item, keys, texts)
        return
    if isinstance(value, list):
        for item in value:
            _walk(item, keys, texts)
        return
    if isinstance(value, str):
        texts.append(value.lower())


def assert_no_leak(payload: Any, *, guideline_text_ok: bool = False) -> None:
    keys: set[str] = set()
    texts: list[str] = []
    _walk(payload, keys, texts)
    leaked_keys = sorted(keys & FORBIDDEN_KEYS)
    blob = " ".join(texts)
    needles = FORBIDDEN_TEXT if not guideline_text_ok else (
        "eval_step2",
        "expert consensus",
        "figo_category",
        "reference_category",
        "fired_rule",
        "ph_threshold",
    )
    leaked_text = [needle for needle in needles if needle in blob]
    assert leaked_keys == [], leaked_keys
    assert leaked_text == [], leaked_text


def test_allow_list_is_the_only_path_to_the_model() -> None:
    allowed = allowed_model_fields()
    assert "weight_g" not in allowed["get_record.metadata"]
    assert "sex" not in allowed["get_record.metadata"]
    assert "ph" not in allowed["get_record.metadata"]
    assert "noprogress" not in allowed["get_record.metadata"]
    assert "meconium" not in allowed["get_record.metadata"]
    assert "pyrexia" not in allowed["get_record.metadata"]
    assert "pos_ii_stage_sample" not in allowed["get_record.metadata"]
    raw = {
        "ok": True,
        "baseline_bpm": 140.0,
        "figo_category": "pathological",
        "secret_new_field": 1,
    }
    cleaned = sanitize_tool_result("compute_features", raw)
    assert "secret_new_field" not in cleaned
    assert "figo_category" not in cleaned
    assert cleaned["baseline_bpm"] == 140.0


@pytest.mark.integration
def test_every_tool_result_and_error_is_allow_listed() -> None:
    async def collect() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        async with open_mcp_tools() as client:
            tools = await client.list_anthropic_tools()
            results = [await client.call(name, args) for name, args in TOOL_CALLS]
            errors = [await client.call(name, args) for name, args in ERROR_CALLS]
            unknown = await client.call("not_a_tool", {})
            errors.append(unknown)
            return tools, results, errors

    tools, results, errors = asyncio.run(collect())
    names = [tool["name"] for tool in tools]
    assert set(names) == {
        "get_record",
        "compute_features",
        "predict_risk",
        "search_guidelines",
        "get_guideline",
    }
    descriptions = " ".join(str(tool.get("description") or "") for tool in tools).lower()
    for needle in ("figo_category", "eval reference", "ph_threshold", "umbilical artery ph", "apgar"):
        assert needle not in descriptions
    for (name, _args), payload in zip(TOOL_CALLS, results, strict=True):
        assert payload["ok"] is True
        guideline = name in {"search_guidelines", "get_guideline"}
        assert_no_leak(payload, guideline_text_ok=guideline)
        allowed = set(allowed_model_fields()[name])
        assert set(payload) <= allowed
    record = next(payload for (name, _), payload in zip(TOOL_CALLS, results, strict=True) if name == "get_record")
    assert set(record["metadata"]) <= set(allowed_model_fields()["get_record.metadata"])
    for payload in errors:
        assert payload["ok"] is False
        assert_no_leak(payload)
        blob = json.dumps(payload).lower()
        assert "7.14" not in blob
        assert "apgar" not in blob
        assert "traceback" not in blob


@pytest.mark.integration
def test_direct_server_payloads_are_sanitized_before_the_model() -> None:
    payloads = [
        sanitize_tool_result("get_record", get_record("1004")),
        sanitize_tool_result("compute_features", compute_features("1004")),
        sanitize_tool_result("predict_risk", predict_risk("1004")),
        sanitize_tool_result("search_guidelines", search_guidelines("late decelerations", 3)),
        sanitize_tool_result("get_guideline", get_guideline("FIGO-2015-DEC-LATE")),
    ]
    for payload in payloads:
        assert payload["ok"] is True
    assert_no_leak(payloads[0])
    assert_no_leak(payloads[1])
    assert_no_leak(payloads[2])
    assert payloads[2]["score_source"] == "out_of_fold"


def test_prompt_v3_does_not_include_a_record_label() -> None:
    text = (repo_root() / "agent" / "prompts" / "v3.md").read_text().lower()
    assert "eval_step" not in text
    assert "expert consensus" not in text
    assert "7.15" not in text
    assert "7.14" not in text
