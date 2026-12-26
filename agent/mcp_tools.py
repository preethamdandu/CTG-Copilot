"""Call the local MCP server and hide outcome fields from the model."""

from __future__ import annotations

import json
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from ctg.config import repo_root

# These header fields are outcomes or labels. The agent must not see them.
OUTCOME_FIELDS = frozenset(
    {
        "ph",
        "bdecf",
        "pco2",
        "be",
        "apgar1",
        "apgar5",
        "deliv_type",
        "delivery_type",
        "nicu_days",
        "seizures",
        "hie",
        "intubation",
        "main_diag",
        "other_diag",
        "header_json",
    }
)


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


def sanitize_tool_result(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Remove outcome labels and raw traces before a result goes to the model."""
    cleaned = dict(payload)
    if name == "compute_features" and cleaned.get("ok") is True:
        # The reference label is the eval answer key. The model must not see it.
        cleaned.pop("figo_category", None)
        cleaned.pop("figo_category_reference1", None)
        cleaned.pop("figo_category_reference2", None)
        cleaned.pop("reference_scheme", None)
        return cleaned
    if name != "get_record" or cleaned.get("ok") is not True:
        return cleaned
    metadata = cleaned.get("metadata")
    if isinstance(metadata, dict):
        cleaned["metadata"] = {
            key: value for key, value in metadata.items() if key not in OUTCOME_FIELDS
        }
    cleaned["fhr_summary"] = _finite_stats(cleaned.pop("fhr", None))
    cleaned["uc_summary"] = _finite_stats(cleaned.pop("uc", None))
    cleaned["note"] = (
        "Raw samples and outcome fields were omitted. Use compute_features for the analysis window."
    )
    return cleaned


def payload_from_result(result: Any) -> dict[str, Any]:
    """Prefer structured MCP content, then a JSON text block."""
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    content = getattr(result, "content", None) or []
    for block in content:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.strip():
            loaded = json.loads(text)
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
        result = await self._session.call_tool(name, arguments)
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
