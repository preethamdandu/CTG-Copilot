"""Call the local MCP server and keep only labor-time fields for the model."""

from __future__ import annotations

import json
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from ctg import DISCLAIMER
from ctg.config import repo_root

# Fields a clinician could know during labor, at the end of the window.
# Anything not named here is blocked.
GET_RECORD_FIELDS = frozenset(
    {
        "ok",
        "disclaimer",
        "error",
        "record_id",
        "fs_hz",
        "trace_fs_hz",
        "n_samples",
        "metadata",
        "fhr_summary",
        "uc_summary",
        "note",
    }
)
GET_RECORD_METADATA_FIELDS = frozenset(
    {
        "record_id",
        "fs",
        "n_samples",
        "gest_weeks",
        "age",
        "gravidity",
        "parity",
        "diabetes",
        "hypertension",
        "preeclampsia",
        "liq_praecox",
        "pyrexia",
        "meconium",
        "presentation",
        "induced",
        "noprogress",
        "pos_ii_stage_sample",
    }
)
COMPUTE_FEATURES_FIELDS = frozenset(
    {
        "ok",
        "disclaimer",
        "error",
        "record_id",
        "baseline_bpm",
        "stv_ms",
        "variability_bpm",
        "n_accelerations",
        "n_early",
        "n_late",
        "n_variable",
        "n_prolonged",
        "invalid_fraction",
        "feature_window_minutes",
        "summary_window_minutes",
        "baseline_bpm_60min",
        "variability_bpm_60min",
        "reduced_variability_minutes",
        "increased_variability_minutes",
        "n_variable_60min",
        "n_prolonged_60min",
        "n_late_60min",
        "late_or_prolonged_span_minutes",
        "longest_decel_minutes",
        "tachycardia_minutes",
        "bradycardia_minutes",
        "usable_uc_minutes",
        "n_contractions_60min",
        "deceleration_share",
        "n_repetitive_late_or_prolonged",
        "repetitive_late_or_prolonged",
        "uc_missing_reason",
    }
)
PREDICT_RISK_FIELDS = frozenset(
    {
        "ok",
        "disclaimer",
        "error",
        "record_id",
        "probability_acidosis",
        "model_version",
        "estimator",
        "score_source",
    }
)
GUIDELINE_SEARCH_FIELDS = frozenset({"ok", "disclaimer", "error", "query", "k", "entries"})
GUIDELINE_ENTRY_FIELDS = frozenset(
    {"id", "source", "section", "pattern", "summary", "recommended_actions"}
)
GET_GUIDELINE_FIELDS = frozenset({"ok", "disclaimer", "error", "entry"})
ERROR_FIELDS = frozenset({"ok", "error", "disclaimer"})
TOOL_ALLOW_LISTS = {
    "get_record": GET_RECORD_FIELDS,
    "compute_features": COMPUTE_FEATURES_FIELDS,
    "predict_risk": PREDICT_RISK_FIELDS,
    "search_guidelines": GUIDELINE_SEARCH_FIELDS,
    "get_guideline": GET_GUIDELINE_FIELDS,
}


def allowed_model_fields() -> dict[str, list[str]]:
    """Return the full allow-list the model may see, for audits and tests."""
    return {
        "get_record": sorted(GET_RECORD_FIELDS),
        "get_record.metadata": sorted(GET_RECORD_METADATA_FIELDS),
        "compute_features": sorted(COMPUTE_FEATURES_FIELDS),
        "predict_risk": sorted(PREDICT_RISK_FIELDS),
        "search_guidelines": sorted(GUIDELINE_SEARCH_FIELDS),
        "search_guidelines.entries": sorted(GUIDELINE_ENTRY_FIELDS),
        "get_guideline": sorted(GET_GUIDELINE_FIELDS),
        "error": sorted(ERROR_FIELDS),
    }


def _finite_stats(values: object) -> dict[str, float | int | None]:
    if not isinstance(values, list):
        return {"n_points": 0, "n_finite": 0, "min": None, "max": None}
    finite = [float(item) for item in values if isinstance(item, (int, float))]
    return {
        "n_points": len(values),
        "n_finite": len(finite),
        "min": min(finite) if finite else None,
        "max": max(finite) if finite else None,
    }


def _keep(payload: dict[str, Any], allowed: frozenset[str]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key in allowed}


def _sanitize_entries(entries: object) -> list[dict[str, Any]]:
    if not isinstance(entries, list):
        return []
    cleaned = []
    for entry in entries:
        if isinstance(entry, dict):
            cleaned.append(_keep(entry, GUIDELINE_ENTRY_FIELDS))
    return cleaned


def sanitize_tool_result(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Keep only allow-listed fields. Unknown tools and fields are blocked."""
    if payload.get("ok") is not True:
        return _keep(payload, ERROR_FIELDS)
    if name == "get_record":
        cleaned = dict(payload)
        if "fhr" in cleaned:
            cleaned["fhr_summary"] = _finite_stats(cleaned.pop("fhr"))
        elif not isinstance(cleaned.get("fhr_summary"), dict):
            cleaned["fhr_summary"] = _finite_stats(None)
        if "uc" in cleaned:
            cleaned["uc_summary"] = _finite_stats(cleaned.pop("uc"))
        elif not isinstance(cleaned.get("uc_summary"), dict):
            cleaned["uc_summary"] = _finite_stats(None)
        cleaned["note"] = (
            "Raw samples and outcome fields were omitted. Use compute_features for the analysis window."
        )
        metadata = cleaned.get("metadata")
        if isinstance(metadata, dict):
            cleaned["metadata"] = {
                key: value for key, value in metadata.items() if key in GET_RECORD_METADATA_FIELDS
            }
        return _keep(cleaned, GET_RECORD_FIELDS)
    if name == "compute_features":
        cleaned = dict(payload)
        if "summary_window_minutes" not in cleaned and "reference_window_minutes" in cleaned:
            cleaned["summary_window_minutes"] = cleaned["reference_window_minutes"]
        return _keep(cleaned, COMPUTE_FEATURES_FIELDS)
    if name == "predict_risk":
        return _keep(payload, PREDICT_RISK_FIELDS)
    if name == "search_guidelines":
        cleaned = _keep(payload, GUIDELINE_SEARCH_FIELDS)
        cleaned["entries"] = _sanitize_entries(cleaned.get("entries"))
        return cleaned
    if name == "get_guideline":
        cleaned = _keep(payload, GET_GUIDELINE_FIELDS)
        entry = cleaned.get("entry")
        if isinstance(entry, dict):
            cleaned["entry"] = _keep(entry, GUIDELINE_ENTRY_FIELDS)
        return cleaned
    return {"ok": False, "error": f"unknown tool {name}", "disclaimer": payload.get("disclaimer")}


def payload_from_result(result: Any) -> dict[str, Any]:
    """Prefer structured MCP content, then a JSON text block."""
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    content = getattr(result, "content", None) or []
    for block in content:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            try:
                loaded = json.loads(text)
            except json.JSONDecodeError:
                return {"ok": False, "error": "The tool returned no readable result."}
            if isinstance(loaded, dict):
                return loaded
    return {"ok": False, "error": "The tool returned no readable result."}


class McpToolClient:
    """One stdio session with mcp_server.server."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session

    async def list_anthropic_tools(self) -> list[dict[str, Any]]:
        """Return MCP tools in the Anthropic tool schema."""
        listed = await self._session.list_tools()
        tools = []
        for tool in listed.tools:
            tools.append(
                {
                    "name": tool.name,
                    "description": tool.description or tool.name,
                    "input_schema": tool.inputSchema,
                }
            )
        return tools

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call one tool and return a sanitized dictionary."""
        try:
            result = await self._session.call_tool(name, arguments)
        except Exception:
            return {
                "ok": False,
                "error": "The request could not be completed.",
                "disclaimer": DISCLAIMER,
            }
        return sanitize_tool_result(name, payload_from_result(result))


@asynccontextmanager
async def open_mcp_tools() -> AsyncIterator[McpToolClient]:
    """Start the MCP server on stdio and yield a client."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        cwd=str(repo_root()),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield McpToolClient(session)
