"""v6: code chooses the category, the language model explains it and flags doubt.

    python -m agent.explain --record 1004

The model's answer has no category field and extra fields are refused, so it cannot change
the category. Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from agent.case_ids import CaseIdTools, public_case_id
from agent.category_model import decide, load_category_model, model_values
from agent.citations import retrieved_ids_from_tool
from agent.mcp_tools import open_mcp_tools
from agent.providers import build_complete
from agent.run import AgentError, CannotAssess, agent_settings, load_prompt, require_api_key
from agent.schema_v5 import EvidenceItem
from ctg import DISCLAIMER
from ctg.signal_quality import signal_check_for_record
from evals.evidence_check import _compare, _leaves
from evals.payload_guard import GuardedTools, check_payload

PROMPT = "v6"
TOOLS = frozenset({"compute_features", "search_guidelines", "get_guideline", "get_record"})
_NUMBER = re.compile(r"(?<![\w.])[-−]?\d+(?:\.\d+)?(?![\w]|\.\d)\s*(%?)")


class GuidelinePoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guideline_id: str = Field(min_length=1)
    point: str = Field(min_length=1)


class Explanation(BaseModel):
    """What the language model returns. There is no category here on purpose."""

    model_config = ConfigDict(extra="forbid")

    record_id: str
    explanation: str = Field(min_length=1)
    supporting: list[EvidenceItem]
    against: list[EvidenceItem]
    guideline_points: list[GuidelinePoint]
    doubt: Literal["none", "some", "strong"]
    doubt_reasons: list[str]
    disclaimer: Literal["Research and education only — not medical advice."]

    @model_validator(mode="after")
    def doubt_has_a_reason(self) -> Explanation:
        if self.doubt != "none" and not any(reason.strip() for reason in self.doubt_reasons):
            raise ValueError("doubt needs a reason")
        return self


def parse_explanation(text: str, case_id: str) -> Explanation:
    start, end = text.find("{"), text.rfind("}")
    try:
        answer = Explanation.model_validate(json.loads(text[start : end + 1]))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise AgentError("the explanation did not match its format") from exc
    if answer.record_id != case_id:
        raise AgentError("the explanation is for another case")
    return answer


def _known(decision: dict[str, Any], results: list[tuple[str, dict[str, Any]]]) -> dict[str, list[Any]]:
    """Every returned value by field name. Guideline text is kept apart."""
    known: dict[str, list[Any]] = {}
    bodies = [body for name, body in results if name in {"compute_features", "get_record"}]
    for path, value in [leaf for body in [decision, *bodies] for leaf in _leaves(body)]:
        for name in {path, path.rsplit(".", 1)[-1]}:
            known.setdefault(name, []).append(value)
    for item in decision["main_model_inputs"]:
        known.setdefault(item["field"], []).append(item["value"])
    return known


def _matches(claimed: Any, values: list[Any]) -> bool:
    return any(_compare(claimed, value) for value in values)


def check_explanation(
    answer: Explanation, decision: dict[str, Any], results: list[tuple[str, dict[str, Any]]]
) -> dict[str, Any]:
    """Compare the answer with what was returned in this run. Nothing is corrected here."""
    known = _known(decision, results)
    entries: dict[str, str] = {}
    for name, body in results:
        found = body.get("entries") or [body.get("entry")] if name in {"search_guidelines", "get_guideline"} else []
        entries |= {e["id"]: json.dumps(e, ensure_ascii=False) for e in found if isinstance(e, dict)}
    retrieved = set().union(*(retrieved_ids_from_tool(name, body) for name, body in results), set())
    items = [*answer.supporting, *answer.against]
    wrong = [
        {"field": item.field, "value": item.value, "returned": known.get(item.field)}
        for item in items
        if not _matches(item.value, known.get(item.field, []))
    ]
    numbers = [v for values in known.values() for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    guideline_numbers = [m.group(0) for text in entries.values() for m in re.finditer(r"\d+(?:\.\d+)?", text)]
    texts = [
        answer.explanation,
        *answer.doubt_reasons,
        *(item.reason for item in items),
        *(point.point for point in answer.guideline_points),
    ]
    unknown = []
    n_numbers = 0
    for text in texts:
        for match in _NUMBER.finditer(re.sub(r"FIGO[- ]2015[-A-Z]*", "", text)):
            raw = match.group(0).replace("−", "-").strip()
            n_numbers += 1
            if match.group(1):
                raw = raw.rstrip("% ")
                pool = [*numbers, *(round(v * 100, 6) for v in numbers), *guideline_numbers]
            else:
                pool = [*numbers, *guideline_numbers]
            # A fall written as "-5" or "fell by 5" is the same value.
            if not _matches(raw, pool) and not _matches(raw.lstrip("-"), [abs(float(v)) for v in pool]):
                unknown.append({"number": match.group(0).strip(), "text": text})
    cited = [point.guideline_id for point in answer.guideline_points]
    return {
        "n_values": len(items),
        "values_not_matching": wrong,
        "n_numbers_in_text": n_numbers,
        "numbers_not_found": unknown,
        "n_guidelines_cited": len(cited),
        "guidelines_not_retrieved": sorted(set(cited) - retrieved),
        "doubt_from_code_ignored": decision["doubt_from_code"] and answer.doubt == "none",
    }


async def explain_record(record_id: str, *, complete: Any | None = None, tools_client: Any | None = None) -> dict[str, Any]:
    """Return the category from code, the explanation, the doubt mark and the check."""
    signal = signal_check_for_record(record_id)
    if not signal.can_assess:
        raise CannotAssess(signal)
    decision = decide(model_values(record_id), load_category_model())
    if complete is None:
        require_api_key()
    settings = agent_settings()
    timeout = float(settings["timeout_seconds"])
    case_id = public_case_id(record_id)
    started = time.monotonic()

    async def run_with(inner: Any) -> dict[str, Any]:
        client = GuardedTools(CaseIdTools(inner, record_id, case_id), record_id, case_id)
        caller = complete or build_complete(settings, timeout, load_prompt(PROMPT))
        tools = [tool for tool in await client.list_anthropic_tools() if tool["name"] in TOOLS]
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": f"Explain the category of case {case_id}. The decision, which is fixed:\n"
                + json.dumps(decision),
            }
        ]
        check_payload(messages, record_id=record_id, case_id=case_id)
        results: list[tuple[str, dict[str, Any]]] = []
        retried = False
        while True:
            turn = await caller(messages, tools, retried)
            messages.append({"role": "assistant", "content": turn.content})
            uses = [block for block in turn.content if block.get("type") == "tool_use"]
            if not uses:
                text = "\n".join(b.get("text", "") for b in turn.content if b.get("type") == "text")
                try:
                    answer = parse_explanation(text, case_id)
                    break
                except AgentError:
                    if retried:
                        raise
                    retried = True
                    messages.append(
                        {"role": "user", "content": "Return only the JSON object, with exactly the listed fields."}
                    )
                    continue
            replies = []
            for use in uses:
                name = str(use.get("name"))
                if name not in TOOLS or len(results) >= int(settings["max_tool_calls"]):
                    body = {"ok": False, "error": "tool not available; return the JSON", "disclaimer": DISCLAIMER}
                else:
                    body = await client.call(name, use.get("input") or {})
                    results.append((name, body))
                replies.append({"type": "tool_result", "tool_use_id": use.get("id"), "content": json.dumps(body)})
            messages.append({"role": "user", "content": replies})
        return {
            "record_id": record_id,
            "case_id": case_id,
            "category": decision["category"],
            "doubtful": decision["doubt_from_code"] or answer.doubt != "none",
            "decision": decision,
            "explanation": answer.model_dump(),
            "check": check_explanation(answer, decision, results),
            "tools_called": [name for name, _body in results],
            "format_retry": retried,
            "prompt_version": PROMPT,
            "model": settings["model"],
            "elapsed_seconds": round(time.monotonic() - started, 1),
            "messages": messages,
            "disclaimer": DISCLAIMER,
        }

    async def bounded() -> dict[str, Any]:
        if tools_client is not None:
            return await run_with(tools_client)
        async with open_mcp_tools() as client:
            return await run_with(client)

    try:
        return await asyncio.wait_for(bounded(), timeout)
    except TimeoutError as exc:
        raise AgentError(f"explanation timed out after {timeout:.0f} seconds") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Classify one record with the simple model and explain it.")
    parser.add_argument("--record", required=True, help="4-digit CTU-UHB record id")
    result = asyncio.run(explain_record(parser.parse_args().record))
    print(json.dumps({k: v for k, v in result.items() if k != "messages"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
