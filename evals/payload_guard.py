"""Stop a run if a model payload contains a blocked field or a real record id."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from agent.case_ids import rewrite_ids
from agent.mcp_tools import sanitize_tool_result
from ctg.config import load_config, repo_root
from ctg.download import local_record_ids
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
_ID_FIELDS = frozenset({"record_id", "case_id", "id"})
_TOOL_CALL_ID = re.compile(
    r"^(?:call-)?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    r"|^call-[0-9A-Za-z_-]+$"
)
_HASH_TOKEN = re.compile(r"^(?:case-)?[0-9a-fA-F]{8,}$")
_SECRET_MARKERS = ("NVIDIA_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "Bearer ")


class PayloadLeak(RuntimeError):
    """The model payload contained a blocked field or a real record id."""

    def __init__(self, message: str, matches: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.matches = matches or []


@lru_cache(maxsize=1)
def known_record_ids() -> frozenset[str]:
    """Return the 552 CTU-UHB record ids."""
    raw = repo_root() / load_config()["data"]["raw_dir"]
    return frozenset(local_record_ids(raw))


def unwrap_exception(exc: BaseException) -> BaseException:
    """Return the innermost exception inside TaskGroup or ExceptionGroup wrappers."""
    current: BaseException = exc
    seen: set[int] = set()
    while id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, BaseExceptionGroup) and current.exceptions:
            current = current.exceptions[0]
            continue
        cause = current.__cause__ or current.__context__
        if cause is not None and cause is not current:
            current = cause
            continue
        break
    return current


def format_failure(exc: BaseException) -> str:
    """Return the real error type, message, and traceback, without API keys."""
    import traceback

    inner = unwrap_exception(exc)
    text = "".join(traceback.format_exception(type(inner), inner, inner.__traceback__))
    if not inner.__traceback__:
        text = f"{type(inner).__name__}: {inner}"
    matches = getattr(inner, "matches", None)
    if matches:
        text = text.rstrip() + "\nmatches: " + json.dumps(matches, default=str)
    for marker in _SECRET_MARKERS:
        if marker in text:
            text = text.replace(marker, "[redacted]")
    return text.strip()


def _window(text: str, start: int, end: int) -> str:
    return text[max(0, start - 40) : min(len(text), end + 40)]


def _token_around(text: str, start: int, end: int) -> str:
    left = start
    while left > 0 and (text[left - 1].isalnum() or text[left - 1] in "-_"):
        left -= 1
    right = end
    while right < len(text) and (text[right].isalnum() or text[right] in "-_"):
        right += 1
    return text[left:right]


def embedded_kind(text: str, start: int, end: int, path: str = "") -> str | None:
    """Return why a digit span is not a standalone record id, if it is embedded."""
    if path.endswith(".id") or path.endswith("tool_use_id"):
        return "tool-call ID"
    token = _token_around(text, start, end)
    if _TOOL_CALL_ID.match(token) or token.startswith("call-"):
        return "tool-call ID"
    if token.startswith("case-") or (
        _HASH_TOKEN.match(token) and any(char.isalpha() for char in token)
    ):
        return "hash"
    if start >= 2 and text[start - 2 : start] == "\\u":
        return "hash"
    if text[start:end] == "2015" and text[max(0, start - 5) : start] in {"FIGO-", "FIGO "}:
        return "guideline year"
    left = text[start - 1] if start else ""
    right = text[end] if end < len(text) else ""
    if left.isdigit() or right.isdigit():
        number_left = start
        while number_left > 0 and (text[number_left - 1].isdigit() or text[number_left - 1] == "."):
            number_left -= 1
        number_right = end
        while number_right < len(text) and (
            text[number_right].isdigit() or text[number_right] == "."
        ):
            number_right += 1
        number = text[number_left:number_right]
        if "." in number:
            return "decimal"
        return "longer number"
    if (left == "." and start >= 2 and text[start - 2].isdigit()) or (
        right == "." and end + 1 < len(text) and text[end + 1].isdigit()
    ):
        return "decimal"
    return None


def producer_for_path(path: str, payload: Any) -> str:
    """Name who produced the field at ``path`` inside a model payload."""
    lowered = path.lower()
    if path.endswith(".id") or path.endswith("tool_use_id"):
        return "tool-call ID"
    if isinstance(payload, list) and payload and isinstance(payload[0], dict) and "role" in payload[0]:
        message_match = re.match(r"\$\[(\d+)\]", path)
        if message_match:
            message = payload[int(message_match.group(1))]
            role = message.get("role")
            content = message.get("content")
            if role == "user" and isinstance(content, str):
                return "our prompt"
            if role == "user":
                return "tool result"
            if role == "assistant":
                block_match = re.search(r"content\[(\d+)\]", path)
                if block_match and isinstance(content, list):
                    block = content[int(block_match.group(1))]
                    if isinstance(block, dict):
                        kind = block.get("type")
                        if kind == "reasoning":
                            return "model reasoning"
                        if kind == "text":
                            return "model text"
                        if kind == "tool_use" and path.endswith(".id"):
                            return "tool-call ID"
                return "model text"
    if "error" in lowered:
        return "tool result"
    return "metadata"


def _walk(value: Any, path: str = "$") -> list[tuple[str, Any]]:
    found = [(path, value)]
    if isinstance(value, dict):
        for key, item in value.items():
            found.extend(_walk(item, f"{path}.{key}"))
        return found
    if isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_walk(item, f"{path}[{index}]"))
    return found


def find_record_id_matches(
    payload: Any,
    *,
    record_id: str,
    case_id: str,
    include_embedded: bool = False,
) -> list[dict[str, Any]]:
    """Return every match of ``record_id``, with path, producer, and a 40-character window."""
    matches: list[dict[str, Any]] = []
    known = known_record_ids()
    for path, value in _walk(payload):
        key = path.rsplit(".", 1)[-1]
        if isinstance(value, dict):
            continue
        if key in _ID_FIELDS and str(value) in known and str(value) != case_id:
            text = str(value)
            matches.append(
                {
                    "record_id": str(value),
                    "path": path,
                    "producer": producer_for_path(path, payload),
                    "kind": "id_field",
                    "window": text,
                    "standalone": True,
                }
            )
            continue
        if isinstance(value, str):
            text = value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            text = str(value)
        else:
            continue
        start = 0
        while True:
            index = text.find(record_id, start)
            if index < 0:
                break
            end = index + len(record_id)
            embedded = embedded_kind(text, index, end, path)
            if embedded is None or include_embedded:
                matches.append(
                    {
                        "record_id": record_id,
                        "path": path,
                        "producer": producer_for_path(path, payload),
                        "kind": embedded or "standalone",
                        "window": _window(text, index, end),
                        "standalone": embedded is None,
                    }
                )
            start = index + 1
    return matches


def _blocked_matches(payload: Any) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    for path, value in _walk(payload):
        if not isinstance(value, dict):
            continue
        for key in value:
            if str(key) in BLOCKED_KEYS:
                matches.append(
                    {
                        "record_id": None,
                        "path": f"{path}.{key}",
                        "producer": "metadata",
                        "kind": "blocked_field",
                        "window": str(key),
                        "standalone": True,
                    }
                )
    return matches


def check_payload(payload: Any, *, record_id: str, case_id: str) -> None:
    """Raise if ``payload`` contains a blocked field or a standalone real record id."""
    matches = _blocked_matches(payload)
    matches.extend(
        match
        for match in find_record_id_matches(payload, record_id=record_id, case_id=case_id)
        if match["standalone"]
    )
    if not matches:
        return
    reasons = []
    blocked = sorted({str(match["window"]) for match in matches if match["kind"] == "blocked_field"})
    if blocked:
        reasons.append("blocked fields: " + ", ".join(blocked))
    id_matches = [match for match in matches if match["kind"] != "blocked_field"]
    if id_matches:
        first = id_matches[0]
        reasons.append(
            f"real record id {record_id} at {first['path']} ({first['producer']}): {first['window']}"
        )
    raise PayloadLeak("; ".join(reasons) or "payload leak", matches=matches)


def review_model_output(payload: Any, *, record_id: str, case_id: str) -> list[dict[str, Any]]:
    """Return model-output matches. These flag a row and do not fail the assessment."""
    matches = []
    for match in find_record_id_matches(payload, record_id=record_id, case_id=case_id):
        if match["producer"] in {"model text", "model reasoning", "tool-call ID"}:
            matches.append(match)
    return matches


def outbound_payload(payload: Any) -> Any:
    """Return only the parts of a model conversation that we send to the model."""
    if not isinstance(payload, list):
        return payload
    outbound: list[Any] = []
    for message in payload:
        if not isinstance(message, dict):
            outbound.append(message)
            continue
        if message.get("role") == "assistant":
            continue
        outbound.append(message)
    return outbound


def preflight_record(record_id: str, case_id: str) -> None:
    """Check the sanitized tool payloads that a run would send."""
    check_payload(f"Assess case {case_id}.", record_id=record_id, case_id=case_id)
    for name, raw in (
        ("get_record", get_record(record_id)),
        ("compute_features", compute_features(record_id)),
        ("predict_risk", predict_risk(record_id)),
    ):
        cleaned = sanitize_tool_result(name, raw)
        rewritten = rewrite_ids(cleaned, {record_id: case_id})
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
