"""Stop a run if a model payload contains a blocked field or a real record id."""

from __future__ import annotations

import json
import re
from typing import Any

from agent.mcp_tools import sanitize_tool_result
from mcp_server.server import compute_features, get_record, predict_risk

BLOCKED_KEYS = frozenset(
    {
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
        "eval_step1",
        "eval_step2",
        "eval_step3",
        "fired_rule",
    }
)
_RECORD_ID = re.compile(r"\b\d{4}\b")


class PayloadLeak(RuntimeError):
    """The model payload contained a blocked field or a real record id."""


def _walk_keys(value: Any, keys: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(str(key))
            _walk_keys(item, keys)
        return
    if isinstance(value, list):
        for item in value:
            _walk_keys(item, keys)


def check_payload(payload: Any, *, record_id: str, case_id: str) -> None:
    """Raise if ``payload`` contains a blocked field or a real record id."""
    keys: set[str] = set()
    _walk_keys(payload, keys)
    leaked = sorted(keys & BLOCKED_KEYS)
    blob = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    ids = set(_RECORD_ID.findall(blob))
    # Case ids are hex-like and must not be treated as record numbers.
    ids.discard(case_id)
    if record_id in blob or leaked or record_id in ids:
        reasons = []
        if leaked:
            reasons.append("blocked fields: " + ", ".join(leaked))
        if record_id in blob or record_id in ids:
            reasons.append(f"real record id {record_id}")
        raise PayloadLeak("; ".join(reasons) or "payload leak")


def preflight_record(record_id: str, case_id: str) -> None:
    """Check the sanitized tool payloads that a run would send."""
    check_payload(f"Assess case {case_id}.", record_id=record_id, case_id=case_id)
    for name, raw in (
        ("get_record", get_record(record_id)),
        ("compute_features", compute_features(record_id)),
        ("predict_risk", predict_risk(record_id)),
    ):
        cleaned = sanitize_tool_result(name, raw)
        rewritten = json.loads(json.dumps(cleaned).replace(record_id, case_id))
        check_payload(rewritten, record_id=record_id, case_id=case_id)


class GuardedTools:
    """Check every tool result after case-id rewriting."""

    def __init__(self, inner: Any, record_id: str, case_id: str) -> None:
        self._inner = inner
        self._record_id = record_id
        self._case_id = case_id

    async def list_anthropic_tools(self) -> list[dict[str, Any]]:
        tools = await self._inner.list_anthropic_tools()
        check_payload(tools, record_id=self._record_id, case_id=self._case_id)
        return tools

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        check_payload(arguments, record_id=self._record_id, case_id=self._case_id)
        payload = await self._inner.call(name, arguments)
        check_payload(payload, record_id=self._record_id, case_id=self._case_id)
        return payload
