"""Run the CTG assessment agent against the local MCP server.

Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent.case_ids import CaseIdTools, public_case_id
from agent.citations import guard_citations, retrieved_ids_from_tool
from agent.mcp_tools import open_mcp_tools
from agent.providers import ProviderError, build_complete, require_provider_key
from agent.safety import apply_assessment_floor
from agent.schema import Assessment, AssessmentDraft, AssessmentMeta, RecommendedAction
from agent.schema_v5 import AssessmentDraftV5, AssessmentV5
from ctg import DISCLAIMER
from ctg.config import load_config, repo_root
from ctg.features import PROLONGED_SECONDS_INPUTS4, reference2_summary
from ctg.inputs5 import inputs5_summaries
from ctg.load import load_record
from ctg.signal_quality import SignalCheck, signal_check_for_record
from ctg.window import stage_two_end_sample
from kb.retrieve import load_guidelines

# Development records only. The 20 December run used 1001, which is now locked.
SMOKE_RECORDS = ("1004", "1027", "1042", "2019", "2045")

CompleteFn = Callable[[list[dict[str, Any]], list[dict[str, Any]], bool], Awaitable["ModelTurn"]]


class AgentError(RuntimeError):
    """The run could not produce a valid assessment."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class CannotAssess(AgentError):
    """Too little signal in the whole window. Raised before any tool or model call."""

    def __init__(self, check: SignalCheck) -> None:
        super().__init__(
            f"cannot assess: {check.valid_minutes:.1f} valid heart-rate minutes in the 60-minute window"
        )
        self.check = check


@dataclass
class ModelTurn:
    """One provider response, already reduced to the fields the loop needs."""

    content: list[dict[str, Any]]
    stop_reason: str
    tokens_in: int
    tokens_out: int
    retry_wait_ms: int = 0
    reasoning_tokens: int | None = None
    call_latency_ms: int | None = None


def require_api_key() -> None:
    """Fail before any tool or model call if the selected provider key is missing."""
    load_dotenv()
    provider = str(load_config().get("agent", {}).get("provider", ""))
    try:
        require_provider_key(provider)
    except ProviderError as exc:
        raise AgentError(str(exc), retry_after=exc.retry_after) from exc


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env without overriding the process environment."""
    env_path = path if path is not None else repo_root() / ".env"
    if not env_path.is_file():
        return
    for raw in env_path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def load_prompt(version: str) -> str:
    """Read a versioned prompt file. Prompts are never inline strings."""
    path = repo_root() / "agent" / "prompts" / f"{version}.md"
    if not path.is_file():
        raise AgentError(f"prompt file is missing: {path.name}")
    return path.read_text()


def agent_settings(config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return the agent block and check that the model and prices are present."""
    loaded = config if config is not None else load_config()
    agent = loaded.get("agent")
    if not isinstance(agent, dict):
        raise AgentError("config.yaml is missing the agent section")
    provider = agent.get("provider")
    if not isinstance(provider, str) or not provider:
        raise AgentError("config.yaml agent.provider is missing")
    block = agent.get(provider)
    if not isinstance(block, dict):
        raise AgentError(f"config.yaml is missing the {provider} section")
    model = block.get("model")
    prices = block.get("prices")
    if not isinstance(model, str) or not model:
        raise AgentError(f"config.yaml {provider}.model is missing")
    if not isinstance(prices, dict) or model not in prices:
        raise AgentError(f"config.yaml has no prices for model {model}")
    price = prices[model]
    if not isinstance(price, dict):
        raise AgentError(f"prices for {model} must be a mapping")
    for key in ("input_per_million_usd", "output_per_million_usd"):
        if key not in price:
            raise AgentError(f"prices for {model} are missing {key}")
    merged = dict(agent)
    merged.update(block)
    merged["provider"] = provider
    merged["model"] = model
    merged["prices"] = prices
    return merged


def _git_commit() -> str | None:
    """Return the current git commit, or None if git is unavailable."""
    import subprocess

    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root(),
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    commit = completed.stdout.strip()
    return commit or None


def cost_usd(tokens_in: int, tokens_out: int, price: dict[str, Any]) -> float:
    """Price one run from the per-million rates in config.yaml."""
    return (
        tokens_in * float(price["input_per_million_usd"])
        + tokens_out * float(price["output_per_million_usd"])
    ) / 1_000_000


def _text_from_content(content: list[dict[str, Any]]) -> str:
    parts = [block.get("text", "") for block in content if block.get("type") == "text"]
    return "\n".join(part for part in parts if isinstance(part, str)).strip()


def _tool_uses(content: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [block for block in content if block.get("type") == "tool_use"]


# Prompts whose answer is not the shared schema.
DRAFT_SCHEMAS = {"v5": AssessmentDraftV5}


def parse_draft(
    text: str, record_id: str, prompt_version: str = "v4"
) -> AssessmentDraft | AssessmentDraftV5:
    """Parse the model JSON into the prompt's schema and require the requested record id."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.startswith("json"):
            stripped = stripped[4:]
        stripped = stripped.strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        stripped = stripped[start : end + 1]
    try:
        loaded = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise AgentError("model output was not valid JSON") from exc
    if not isinstance(loaded, dict):
        raise AgentError("model output must be a JSON object")
    loaded["record_id"] = record_id
    loaded["disclaimer"] = DISCLAIMER
    try:
        return DRAFT_SCHEMAS.get(prompt_version, AssessmentDraft).model_validate(loaded)
    except Exception as exc:
        raise AgentError("model output did not match the assessment schema") from exc


def reference_for_record(record_id: str, input_version: str | None = None) -> str:
    """Return reference-2, the protocol floor. Not shown to the model.

    It uses the configured input version. ``inputs-4`` reproduces the original v4 floor.
    The value may be ``undetermined``, which leaves the model category unchanged.
    """
    config = load_config()
    raw = repo_root() / config["data"]["raw_dir"]
    record = load_record(raw / record_id)
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    version = input_version or config["eval"]["input_version"]
    if version == "inputs-5":
        summary = inputs5_summaries(record.fhr, record.uc, record.fs, end)[2]
    elif version == "inputs-4":
        summary = reference2_summary(
            record.fhr, record.uc, record.fs, end=end, prolonged_seconds=PROLONGED_SECONDS_INPUTS4
        )
    else:
        raise ValueError(f"no protocol floor for {version}")
    return str(summary["figo_category_reference2"])


async def assess_record(
    record_id: str,
    *,
    complete: CompleteFn | None = None,
    tools_client: Any | None = None,
    prompt_version: str | None = None,
) -> Assessment:
    """Assess one record with MCP tools, a tool-call cap, and a hard timeout."""
    assessment, _dropped = await assess_record_with_guard(
        record_id,
        complete=complete,
        tools_client=tools_client,
        prompt_version=prompt_version,
    )
    return assessment


async def assess_record_with_guard(
    record_id: str,
    *,
    complete: CompleteFn | None = None,
    tools_client: Any | None = None,
    prompt_version: str | None = None,
    payload_guard: bool = False,
) -> tuple[Assessment, list[str]]:
    """Same as ``assess_record``, and also return the citation ids the guard dropped.

    Raises ``CannotAssess`` first if the whole window has too little signal, for every prompt.
    """
    check = signal_check_for_record(record_id)
    if not check.can_assess:
        raise CannotAssess(check)
    if complete is None:
        require_api_key()
    config = load_config()
    agent = agent_settings(config)
    if prompt_version is not None:
        agent = dict(agent)
        agent["prompt_version"] = prompt_version
    timeout_s = float(agent["timeout_seconds"])
    max_calls = int(agent["max_tool_calls"])
    started = time.monotonic()
    case_id = public_case_id(record_id)

    async def run_with(client: Any) -> tuple[Assessment, list[str]]:
        client = CaseIdTools(client, record_id, case_id)
        if payload_guard:
            from evals.payload_guard import GuardedTools

            # Check the model-facing payload. The guard sits outside CaseIdTools
            # so it sees the case id, not the internal record id.
            client = GuardedTools(client, record_id, case_id)
        caller = (
            complete
            if complete is not None
            else build_complete(agent, timeout_s, load_prompt(str(agent["prompt_version"])))
        )
        tools = await client.list_anthropic_tools()
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": (
                    f"Assess case {case_id}. "
                    "Call the tools, then return the assessment JSON."
                ),
            }
        ]
        retrieved: set[str] = set()
        tokens_in = 0
        tokens_out = 0
        reasoning_tokens = 0
        reasoning_tokens_known = True
        model_latency_ms = 0
        tool_latency_ms = 0
        retry_wait_ms = 0
        model_calls = 0
        call_latency_ms: list[int] = []
        calls = 0
        draft: AssessmentDraft | AssessmentDraftV5 | None = None
        json_retry = False
        first_attempt_schema_valid: bool | None = None

        while True:
            remaining = timeout_s - (time.monotonic() - started)
            if remaining <= 0:
                raise AgentError(f"assessment timed out after {timeout_s:.0f} seconds")
            model_started = time.monotonic()
            try:
                turn = await asyncio.wait_for(
                    caller(messages, tools, json_retry),
                    timeout=remaining,
                )
            except TimeoutError as exc:
                raise AgentError(f"assessment timed out after {timeout_s:.0f} seconds") from exc
            call_ms = int((time.monotonic() - model_started) * 1000)
            model_latency_ms += call_ms
            model_calls += 1
            call_latency_ms.append(
                int(turn.call_latency_ms) if turn.call_latency_ms is not None else call_ms
            )
            retry_wait_ms += int(getattr(turn, "retry_wait_ms", 0) or 0)
            tokens_in += turn.tokens_in
            tokens_out += turn.tokens_out
            if turn.reasoning_tokens is None:
                reasoning_tokens_known = False
            else:
                reasoning_tokens += int(turn.reasoning_tokens)
            messages.append({"role": "assistant", "content": turn.content})
            uses = _tool_uses(turn.content)
            if not uses:
                text = _text_from_content(turn.content)
                try:
                    if not text:
                        raise AgentError("model output was empty")
                    draft = parse_draft(text, case_id, str(agent["prompt_version"]))
                    if first_attempt_schema_valid is None:
                        first_attempt_schema_valid = True
                    break
                except AgentError:
                    if first_attempt_schema_valid is None:
                        first_attempt_schema_valid = False
                    if json_retry:
                        raise
                    json_retry = True
                    messages.append(
                        {
                            "role": "user",
                            "content": "Return only the assessment JSON object.",
                        }
                    )
                    continue
            results = []
            for use in uses:
                name = str(use.get("name", ""))
                arguments = use.get("input") if isinstance(use.get("input"), dict) else {}
                if calls >= max_calls:
                    payload = {
                        "ok": False,
                        "error": f"tool call limit of {max_calls} reached; return the assessment JSON",
                        "disclaimer": DISCLAIMER,
                    }
                else:
                    tool_started = time.monotonic()
                    payload = await client.call(name, arguments)
                    tool_latency_ms += int((time.monotonic() - tool_started) * 1000)
                    calls += 1
                    retrieved |= retrieved_ids_from_tool(name, payload)
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": use.get("id"),
                        "content": json.dumps(payload),
                    }
                )
            messages.append({"role": "user", "content": results})

        if draft is None:
            raise AgentError("model did not return an assessment")

        answer_v5 = draft if isinstance(draft, AssessmentDraftV5) else None
        if isinstance(draft, AssessmentDraftV5):
            draft = draft.scored_draft()
        kb_ids = {entry["id"] for entry in load_guidelines()}
        draft, dropped = guard_citations(draft, retrieved_ids=retrieved, kb_ids=kb_ids)
        model_category = draft.figo_category
        model_risk = draft.risk_level
        model_actions = [action.model_dump() for action in draft.recommended_actions]
        reference = reference_for_record(record_id)
        floored = apply_assessment_floor(
            model_category=model_category,
            reference_category=reference,
            risk_level=model_risk,
            actions=model_actions,
            citations=list(draft.citations),
        )
        overridden = bool(floored["safety_override"])
        if overridden:
            notes = (
                draft.uncertainty_notes.rstrip()
                + " The deterministic reference was more severe than the model category, "
                "so the final category was raised to the reference."
            )
            draft = draft.model_copy(
                update={
                    "figo_category": floored["figo_category"],
                    "risk_level": floored["risk_level"],
                    "recommended_actions": [
                        RecommendedAction.model_validate(action)
                        for action in floored["recommended_actions"]
                    ],
                    "citations": floored["citations"],
                    "uncertainty_notes": notes,
                }
            )
        price = agent["prices"][agent["model"]]
        latency_ms = int((time.monotonic() - started) * 1000)
        assessment = Assessment(
            **draft.model_dump(),
            meta=AssessmentMeta(
                model=str(agent["model"]),
                prompt_version=str(agent["prompt_version"]),
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_usd=cost_usd(tokens_in, tokens_out, price),
                latency_ms=latency_ms,
                cache_hit=False,
                safety_override=overridden,
                model_figo_category=model_category,
                model_risk_level=model_risk,  # type: ignore[arg-type]
                model_recommended_actions=model_actions,
                reference_category=reference,  # type: ignore[arg-type]
                model_latency_ms=model_latency_ms,
                tool_latency_ms=tool_latency_ms,
                retry_wait_ms=retry_wait_ms,
                reasoning_tokens=reasoning_tokens if reasoning_tokens_known else None,
                model_calls=model_calls,
                call_latency_ms=call_latency_ms,
                temperature=agent.get("temperature"),
                first_attempt_schema_valid=first_attempt_schema_valid,
                model_payload=messages,
                git_commit=_git_commit(),
            ),
        )
        if answer_v5 is not None:
            assessment = AssessmentV5(**dict(assessment), model_answer=answer_v5)
        return assessment, dropped

    async def bounded() -> tuple[Assessment, list[str]]:
        if tools_client is not None:
            return await run_with(tools_client)
        async with open_mcp_tools() as client:
            return await run_with(client)

    try:
        return await asyncio.wait_for(bounded(), timeout=timeout_s)
    except TimeoutError as exc:
        raise AgentError(f"assessment timed out after {timeout_s:.0f} seconds") from exc
    except ProviderError as exc:
        raise AgentError(str(exc), retry_after=exc.retry_after) from exc


def write_assessment(assessment: Assessment, path: Path) -> None:
    """Write one assessment as JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(assessment.model_dump_json(indent=2) + "\n")


async def run_smoke(out_dir: Path) -> dict[str, Any]:
    """Run the five smoke records and save outputs plus a cost summary."""
    rows = []
    for record_id in SMOKE_RECORDS:
        assessment, dropped = await assess_record_with_guard(record_id)
        write_assessment(assessment, out_dir / f"{record_id}.json")
        rows.append(
            {
                "record_id": record_id,
                "figo_category": assessment.figo_category,
                "reference_category": assessment.meta.reference_category,
                "risk_level": assessment.risk_level,
                "citations_kept": assessment.citations,
                "citations_dropped": dropped,
                "tokens_in": assessment.meta.tokens_in,
                "tokens_out": assessment.meta.tokens_out,
                "cost_usd": assessment.meta.cost_usd,
                "latency_ms": assessment.meta.latency_ms,
            }
        )
    settings = agent_settings()
    summary = {
        "prompt_version": settings["prompt_version"],
        "provider": settings["provider"],
        "model": settings["model"],
        "records": rows,
        "disclaimer": DISCLAIMER,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    """CLI: assess one record, or run the Milestone 4 smoke set."""
    parser = argparse.ArgumentParser(description="Run the CTG Copilot agent.")
    parser.add_argument("--record", help="4-digit CTU-UHB record id")
    parser.add_argument("--smoke", action="store_true", help="run the five Milestone 4 records")
    parser.add_argument(
        "--out",
        default="evals/results/m4_smoke",
        help="directory for smoke outputs",
    )
    args = parser.parse_args()
    try:
        require_api_key()
        if args.smoke:
            summary = asyncio.run(run_smoke(repo_root() / args.out))
            print(json.dumps(summary, indent=2))
            return
        if not args.record:
            parser.error("pass --record or --smoke")
        assessment = asyncio.run(assess_record(args.record))
        print(assessment.model_dump_json(indent=2))
    except AgentError as exc:
        raise SystemExit(str(exc)) from exc
    except BaseExceptionGroup as exc:
        agent_errors = [item for item in exc.exceptions if isinstance(item, AgentError)]
        if len(agent_errors) == 1 and len(exc.exceptions) == 1:
            raise SystemExit(str(agent_errors[0])) from agent_errors[0]
        raise


if __name__ == "__main__":
    main()
