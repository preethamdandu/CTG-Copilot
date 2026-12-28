"""v7: a simple model chooses the category, code states why, the language model rewords it.

    python -m agent.explain --record 1004

The category, the direction of each reason and the doubt mark come from code. The answer
format has no field for a category or for doubt, and a reason under the wrong direction is
refused. Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent.case_ids import CaseIdTools, public_case_id
from agent.category_model import _shown, decide, load_category_model, model_values
from agent.mcp_tools import open_mcp_tools
from agent.providers import ProviderError, build_complete
from agent.reasons import reasons
from agent.run import AgentError, CannotAssess, agent_settings, load_prompt, require_api_key
from ctg import DISCLAIMER
from ctg.signal_quality import signal_check_for_record
from evals.evidence_check import _compare
from evals.payload_guard import GuardedTools, check_payload

PROMPT = "v7"
TOOLS = frozenset({"search_guidelines", "get_guideline"})
MAX_TOOL_CALLS = 4
_NUMBER = re.compile(r"(?<![\w.])[-−]?\d+(?:\.\d+)?(?![\w]|\.\d)\s*(%?)")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WordedReason(_Strict):
    field: str
    value: bool | int | float | None
    plain_words: str = Field(min_length=1)


class GuidelinePoint(_Strict):
    guideline_id: str = Field(min_length=1)
    point: str = Field(min_length=1)


class Explanation(_Strict):
    """What the language model returns. There is no category and no doubt here on purpose."""

    record_id: str
    summary: str = Field(min_length=1)
    towards: list[WordedReason]
    away: list[WordedReason]
    guideline_points: list[GuidelinePoint]
    disclaimer: Literal["Research and education only — not medical advice."]


def parse_explanation(text: str, case_id: str) -> Explanation:
    start, end = text.find("{"), text.rfind("}")
    try:
        answer = Explanation.model_validate(json.loads(text[start : end + 1]))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise AgentError("the explanation did not match its format") from exc
    if answer.record_id != case_id:
        raise AgentError("the explanation is for another case")
    return answer


def guideline_entries(results: list[tuple[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    """Entries returned in this run, by id."""
    found = [e for _name, body in results if body.get("ok") for e in [*(body.get("entries") or []), body.get("entry")]]
    return {e["id"]: e for e in found if isinstance(e, dict)}


def _numbers(value: Any) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", json.dumps(value, ensure_ascii=False))


def find_problems(
    answer: Explanation, stated: list[dict[str, Any]], sent: dict[str, Any], entries: dict[str, dict[str, Any]]
) -> list[str]:
    """Everything in the answer that code can show to be wrong."""
    problems = []
    for side in ("towards", "away"):
        listed = {item.field: item.value for item in getattr(answer, side)}
        wanted = {r["field"]: r["value"] for r in stated if r["direction"] == side}
        problems += [f"{name} is missing from {side}" for name in wanted if name not in listed]
        problems += [f"{name} does not belong in {side}" for name in listed if name not in wanted]
        problems += [
            f"{name} has the value {listed[name]}, but {wanted[name]} was given"
            for name in wanted
            if name in listed and _compare(listed[name], wanted[name]) is None
        ]
        if len(listed) != len(getattr(answer, side)):
            problems.append(f"an input is listed twice in {side}")
    if not answer.guideline_points:
        problems.append("no guideline entry is cited")
    problems += [
        f"guideline {point.guideline_id} was not returned in this run"
        for point in answer.guideline_points
        if point.guideline_id not in entries
    ]
    known = [*_numbers(sent), *_numbers(list(entries.values()))]
    shares = [str(round(float(n) * 100, 6)) for n in _numbers(sent)]
    texts = [
        answer.summary,
        *(item.plain_words for item in [*answer.towards, *answer.away]),
        *(point.point for point in answer.guideline_points),
    ]
    for text in texts:
        for match in _NUMBER.finditer(re.sub(r"FIGO[- ]2015[-A-Z]*", "", text)):
            number = match.group(0).strip().rstrip("% ").lstrip("-−")
            pool = [*known, *shares] if match.group(1) else known
            if not any(_compare(number, value) for value in pool):
                problems.append(f"the number {match.group(0).strip()} was not given: {text}")
    return problems


async def explain_record(record_id: str, *, complete: Any | None = None, tools_client: Any | None = None) -> dict[str, Any]:
    """The category, reasons and doubt mark from code, and the agent's wording of them."""
    signal = signal_check_for_record(record_id)
    if not signal.can_assess:
        raise CannotAssess(signal)
    values = model_values(record_id)
    decision = decide(values, load_category_model())
    stated = reasons(decision)
    if complete is None:
        require_api_key()
    settings = agent_settings()
    timeout = float(settings["timeout_seconds"])
    case_id = public_case_id(record_id)
    started = time.monotonic()
    sent = {
        "category": decision["category"],
        **{side: [{k: v for k, v in r.items() if k != "direction"} for r in stated if r["direction"] == side]
           for side in ("towards", "away")},
        "all_values": {name: _shown(name, value) for name, value in values.items()},
    }

    async def run_with(inner: Any) -> dict[str, Any]:
        client = GuardedTools(CaseIdTools(inner, record_id, case_id), record_id, case_id)
        caller = complete or build_complete(settings, timeout, load_prompt(PROMPT))
        tools = [tool for tool in await client.list_anthropic_tools() if tool["name"] in TOOLS]
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": f"Put the decision for case {case_id} into plain words.\n" + json.dumps(sent)}
        ]
        check_payload(messages, record_id=record_id, case_id=case_id)
        results: list[tuple[str, dict[str, Any]]] = []
        first_problems: list[str] | None = None
        json_only = False
        while True:
            turn = await caller(messages, tools, json_only)
            messages.append({"role": "assistant", "content": turn.content})
            uses = [block for block in turn.content if block.get("type") == "tool_use"]
            if not uses:
                text = "\n".join(b.get("text", "") for b in turn.content if b.get("type") == "text")
                entries = guideline_entries(results)
                try:
                    answer = parse_explanation(text, case_id)
                    problems = find_problems(answer, stated, sent, entries)
                except AgentError as exc:
                    if first_problems is not None:
                        raise
                    problems, json_only = [str(exc)], True
                if not problems or first_problems is not None:
                    break
                first_problems = problems
                messages.append(
                    {
                        "role": "user",
                        "content": "Correct these problems and return the whole JSON object again, "
                        "with exactly the listed fields:\n- " + "\n- ".join(problems),
                    }
                )
                continue
            replies = []
            for use in uses:
                name = str(use.get("name"))
                if name not in TOOLS or len(results) >= MAX_TOOL_CALLS:
                    body = {"ok": False, "error": "tool not available; return the JSON", "disclaimer": DISCLAIMER}
                else:
                    body = await client.call(name, use.get("input") or {})
                    results.append((name, body))
                replies.append({"type": "tool_result", "tool_use_id": use.get("id"), "content": json.dumps(body)})
            messages.append({"role": "user", "content": replies})
        cited = {point.guideline_id for point in answer.guideline_points}
        return {
            "record_id": record_id,
            "case_id": case_id,
            "category": decision["category"],
            "class_probabilities": decision["class_probabilities"],
            "doubtful": decision["doubt_from_code"],
            "doubt_reasons": decision["doubt_from_code_reasons"],
            "reasons_from_code": stated,
            "explanation": answer.model_dump(),
            "guidelines": [entry for name, entry in entries.items() if name in cited],
            "problems": problems,
            "first_problems": first_problems or [],
            "tools_called": [name for name, _body in results],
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
        raise ProviderError(f"explanation timed out after {timeout:.0f} seconds") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Classify one record with the simple model and explain it.")
    parser.add_argument("--record", required=True, help="4-digit CTU-UHB record id")
    result = asyncio.run(explain_record(parser.parse_args().record))
    print(json.dumps({k: v for k, v in result.items() if k != "messages"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
