"""Map real CTU-UHB record ids to neutral case ids. The map stays on our side."""

from __future__ import annotations

import hashlib
from typing import Any

_PREFIX = "case-"


def public_case_id(record_id: str) -> str:
    """Return a stable case id that does not contain the CTU-UHB record number."""
    digest = hashlib.sha256(f"ctg-copilot-case:{record_id}".encode()).hexdigest()[:12]
    return f"{_PREFIX}{digest}"


def rewrite_ids(value: Any, mapping: dict[str, str]) -> Any:
    """Replace mapped ids inside a tool payload."""
    if isinstance(value, dict):
        return {key: rewrite_ids(item, mapping) for key, item in value.items()}
    if isinstance(value, list):
        return [rewrite_ids(item, mapping) for item in value]
    if isinstance(value, str) and value in mapping:
        return mapping[value]
    return value


class CaseIdTools:
    """Show the model a case id and call the inner tools with the real record id."""

    def __init__(self, inner: Any, record_id: str, case_id: str | None = None) -> None:
        self._inner = inner
        self.record_id = record_id
        self.case_id = case_id or public_case_id(record_id)

    async def list_anthropic_tools(self) -> list[dict[str, Any]]:
        return await self._inner.list_anthropic_tools()

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        outgoing = dict(arguments)
        requested = outgoing.get("record_id")
        if requested is not None:
            if str(requested) != self.case_id:
                return {
                    "ok": False,
                    "error": "record_id must be the case id for this assessment",
                    "disclaimer": "Research and education only — not medical advice.",
                }
            outgoing["record_id"] = self.record_id
        payload = await self._inner.call(name, outgoing)
        return rewrite_ids(payload, {self.record_id: self.case_id})
