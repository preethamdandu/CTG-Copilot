"""Run one prompt on every eligible development record with the configured input version.

    python -m evals.run_dev --prompt v4 --limit 3   # first rows, kept in the checkpoint
    python -m evals.run_dev --prompt v4             # continues to all records
    python -m evals.run_dev --prompt v4 --rerun-failed

Each record gets one attempt. A failed record stays failed in the run file. It may be
rerun once, into a separate file that never changes the headline score. A completed
answer is never rerun. Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent.case_ids import public_case_id
from agent.mcp_tools import open_mcp_tools
from agent.providers import recording_requests
from agent.run import CannotAssess, _git_commit, agent_settings, assess_record_with_guard, load_dotenv
from ctg.config import repo_root
from evals.payload_guard import (
    PayloadLeak,
    check_payload,
    format_failure,
    outbound_payload,
    preflight_record,
    review_model_output,
    unwrap_exception,
)
from evals.run_dev_v4 import _consensus, _load_checkpoint, consecutive_failure_limit_reached
from evals.run_evals import INPUT_VERSION, _row_from_assessment, refuse_locked_test_ids

RESULTS = repo_root() / "evals" / "results"
MAX_TOTAL_FAILURES = 5
SETTINGS = (
    "model",
    "timeout_seconds",
    "request_timeout_seconds",
    "max_tool_calls",
    "max_tokens",
    "temperature",
    "enable_thinking",
    "reasoning_effort",
)


def _stem(prompt: str, run_number: int) -> str:
    return f"{prompt}_{INPUT_VERSION.replace('-', '')}_dev_run{run_number}"


def checkpoint_path(prompt: str, run_number: int) -> Path:
    return RESULTS / f"checkpoint_{_stem(prompt, run_number)}.jsonl"


def result_path(prompt: str, run_number: int) -> Path:
    return RESULTS / f"{_stem(prompt, run_number)}.json"


def rerun_path(prompt: str, run_number: int) -> Path:
    return RESULTS / f"{_stem(prompt, run_number)}_rerun_failed.json"


async def _assess(record_id: str, consensus: str, prompt: str) -> dict[str, Any]:
    case_id = public_case_id(record_id)
    preflight_record(record_id, case_id)
    async with open_mcp_tools() as client:
        assessment, dropped = await assess_record_with_guard(
            record_id, tools_client=client, prompt_version=prompt, payload_guard=True
        )
    payload = assessment.meta.model_payload
    check_payload(outbound_payload(payload), record_id=record_id, case_id=case_id)
    row = _row_from_assessment(
        {"case_id": case_id, "kind": "record", "record_id": record_id, "reference_category": consensus},
        assessment,
        dropped,
    )
    if hasattr(assessment, "model_answer"):
        row["model_answer"] = assessment.model_answer.model_dump(by_alias=True)
    review = review_model_output(payload, record_id=record_id, case_id=case_id)
    if review:
        row["payload_review"] = review
    return row


async def _one_row(record_id: str, consensus: str, prompt: str) -> dict[str, Any]:
    """One attempt. The row always has a status, a start time, and an elapsed time."""
    started_at = datetime.now(timezone.utc).isoformat()
    started = time.monotonic()
    with recording_requests() as requests:
        try:
            row = {**await _assess(record_id, consensus, prompt), "status": "completed"}
        except Exception as exc:  # noqa: BLE001 - the real error is saved
            inner = unwrap_exception(exc)
            row = {"schema_valid": False, "model_category": None, "final_category": None}
            if isinstance(inner, CannotAssess):
                row |= {"status": "cannot_assess", "valid_minutes": inner.check.valid_minutes}
            else:
                row |= {
                    "status": "failed",
                    "error_type": type(inner).__name__,
                    "error": str(inner),
                    "outer_error": f"{type(exc).__name__}: {exc}",
                    "error_traceback": format_failure(exc),
                }
                if isinstance(inner, PayloadLeak):
                    row["payload_matches"] = inner.matches
    return {
        "git_commit": _git_commit(),
        **row,
        "case_id": public_case_id(record_id),
        "record_id": record_id,
        "consensus_step2": consensus,
        "prompt_version": prompt,
        "input_version": INPUT_VERSION,
        "requests": requests,
        "started_at_utc": started_at,
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }


def _write_checkpoint(path: Path, rows: list[dict[str, Any]]) -> None:
    """Replace the checkpoint in one step, so an interruption cannot truncate it."""
    partial = path.with_suffix(".partial")
    partial.write_text("".join(json.dumps(row) + "\n" for row in rows))
    partial.replace(path)


def _write_result(path: Path, prompt: str, rows: list[dict[str, Any]], note: str) -> None:
    settings = agent_settings()
    body = {
        "note": note,
        "prompt_version": prompt,
        "input_version": INPUT_VERSION,
        "settings": {key: settings.get(key) for key in SETTINGS},
        "n_cases": len(rows),
        "cases": rows,
    }
    with path.open("x") as handle:
        handle.write(json.dumps(body, indent=2) + "\n")


async def _assess_all(
    record_ids: list[str],
    labels: dict[str, str],
    prompt: str,
    done: dict[str, dict[str, Any]],
    save: Callable[[], None],
) -> None:
    failures = 0
    total = sum(row["status"] == "failed" for row in done.values())
    for record_id in record_ids:
        case_id = public_case_id(record_id)
        if case_id in done:
            continue
        row = await _one_row(record_id, labels[record_id], prompt)
        done[case_id] = row
        save()
        detail = f" {row['error_type']}: {row['error']}" if row["status"] == "failed" else ""
        print(f"{len(done)} {record_id} {row['status']} {row['elapsed_seconds']}s{detail}", flush=True)
        if row.get("error_type") == "PayloadLeak":
            raise RuntimeError(f"stopping: payload leak on {record_id}")
        failures = failures + 1 if row["status"] == "failed" else 0
        total += row["status"] == "failed"
        if consecutive_failure_limit_reached(failures):
            raise RuntimeError(f"stopping after {failures} failures in a row: {row['error']}")
        if total >= MAX_TOTAL_FAILURES:
            raise RuntimeError(f"stopping after {total} failures in total: {row['error']}")


async def run(prompt: str, run_number: int, limit: int | None = None) -> Path | None:
    """Assess the records in order. With ``limit``, stop early and keep the checkpoint."""
    out = result_path(prompt, run_number)
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    load_dotenv()
    labels = _consensus()
    record_ids = list(labels)
    refuse_locked_test_ids([{"record_id": record_id} for record_id in record_ids], unlock_test=False)
    path = checkpoint_path(prompt, run_number)
    done = _load_checkpoint(path)
    selected = record_ids if limit is None else record_ids[:limit]
    await _assess_all(selected, labels, prompt, done, lambda: _write_checkpoint(path, list(done.values())))
    if limit is not None:
        return None
    rows = [done[public_case_id(record_id)] for record_id in record_ids]
    _write_result(out, prompt, rows, "One attempt per record. Failed rows are not replaced.")
    return out


async def rerun_failed(prompt: str, run_number: int) -> Path | None:
    """Rerun each failed record once, into a separate file."""
    saved = json.loads(result_path(prompt, run_number).read_text())["cases"]
    failed = [row for row in saved if row["status"] == "failed"]
    out = rerun_path(prompt, run_number)
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    if not failed:
        print("no failed records")
        return None
    refuse_locked_test_ids(failed, unlock_test=False)
    load_dotenv()
    rows = []
    for row in failed:
        rows.append(await _one_row(str(row["record_id"]), row["consensus_step2"], prompt))
        print(f"rerun {row['record_id']} {rows[-1]['status']} {rows[-1]['elapsed_seconds']}s", flush=True)
    _write_result(out, prompt, rows, "One rerun of each failed record. The headline score does not use it.")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--rerun-failed", action="store_true")
    args = parser.parse_args()
    action = (
        rerun_failed(args.prompt, args.run)
        if args.rerun_failed
        else run(args.prompt, args.run, limit=args.limit)
    )
    print(asyncio.run(action))


if __name__ == "__main__":
    main()
