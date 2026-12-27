"""Run prompt v4 with inputs-4 on every eligible development record."""

from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path
from typing import Any

from agent.case_ids import public_case_id
from agent.mcp_tools import open_mcp_tools
from agent.run import assess_record_with_guard, load_dotenv
from ctg.annotations import annotation_path, consensus_table, load_annotations
from ctg.config import load_config, repo_root
from evals.human_benchmark import eligible_dev_ids
from evals.payload_guard import (
    PayloadLeak,
    check_payload,
    format_failure,
    outbound_payload,
    preflight_record,
    review_model_output,
    unwrap_exception,
)
from evals.run_evals import INPUT_VERSION, require_inputs4, _row_from_assessment, refuse_locked_test_ids

PROMPT_VERSION = "v4"
MAX_CONSECUTIVE_FAILURES = 3


def consecutive_failure_limit_reached(n_failures: int) -> bool:
    """True when the run must stop after repeated failures."""
    return n_failures >= MAX_CONSECUTIVE_FAILURES


def _consensus() -> dict[str, str]:
    raw = repo_root() / load_config()["data"]["raw_dir"]
    table = consensus_table(load_annotations(annotation_path(raw)))
    return {record_id: str(table[record_id]["eval_step2"]["consensus"]) for record_id in eligible_dev_ids()}


def _checkpoint_path() -> Path:
    return repo_root() / "evals" / "results" / "checkpoint_v4_inputs4_dev.jsonl"


def _load_checkpoint(path: Path) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return rows
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        case_id = str(row["case_id"])
        if case_id in rows:
            raise ValueError(f"duplicate checkpoint row for case_id {case_id}")
        rows[case_id] = row
    return rows


def _write_checkpoint(path: Path, rows: dict[str, dict[str, Any]], order: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        for case_id in order:
            if case_id in rows:
                handle.write(json.dumps(rows[case_id]) + "\n")


async def _assess(record_id: str, consensus: str) -> dict[str, Any]:
    case_id = public_case_id(record_id)
    preflight_record(record_id, case_id)
    async with open_mcp_tools() as client:
        assessment, dropped = await assess_record_with_guard(
            record_id,
            tools_client=client,
            prompt_version=PROMPT_VERSION,
            payload_guard=True,
        )
    review_matches: list[dict[str, Any]] = []
    if assessment.meta.model_payload is not None:
        check_payload(
            outbound_payload(assessment.meta.model_payload),
            record_id=record_id,
            case_id=case_id,
        )
        review_matches = review_model_output(
            assessment.meta.model_payload,
            record_id=record_id,
            case_id=case_id,
        )
    row = _row_from_assessment(
        {
            "case_id": case_id,
            "kind": "record",
            "record_id": record_id,
            "reference_category": consensus,
        },
        assessment,
        dropped,
    )
    row["consensus_step2"] = consensus
    row["public_case_id"] = case_id
    if review_matches:
        row["payload_review"] = review_matches
        print(
            "review "
            + case_id
            + " "
            + json.dumps(review_matches, default=str),
            flush=True,
        )
    return row


async def run(limit: int | None = None) -> Path:
    require_inputs4()
    load_dotenv()
    labels = _consensus()
    record_ids = list(labels)
    if limit is not None:
        record_ids = record_ids[:limit]
        labels = {record_id: labels[record_id] for record_id in record_ids}
    refuse_locked_test_ids(
        [{"record_id": record_id, "case_id": public_case_id(record_id)} for record_id in record_ids],
        unlock_test=False,
    )
    checkpoint = _checkpoint_path()
    rows = _load_checkpoint(checkpoint)
    consecutive_failures = 0
    order = [public_case_id(record_id) for record_id in record_ids]
    for record_id in record_ids:
        case_id = public_case_id(record_id)
        if case_id in rows:
            continue
        try:
            row = await _assess(record_id, labels[record_id])
        except PayloadLeak as exc:
            row = {
                "case_id": case_id,
                "kind": "record",
                "record_id": record_id,
                "reference_category": labels[record_id],
                "consensus_step2": labels[record_id],
                "public_case_id": case_id,
                "schema_valid": False,
                "error_type": "PayloadLeak",
                "error": str(exc),
                "payload_matches": exc.matches,
                "prompt_version": PROMPT_VERSION,
                "input_version": INPUT_VERSION,
            }
            rows[case_id] = row
            _write_checkpoint(checkpoint, rows, order)
            print(format_failure(exc), flush=True)
            print(f"saved {len(rows)}/{len(record_ids)} {case_id}", flush=True)
            raise
        except Exception as exc:  # noqa: BLE001 - failed cases are saved with the real error
            inner = unwrap_exception(exc)
            detail = format_failure(exc)
            print(detail, flush=True)
            row = {
                "case_id": case_id,
                "kind": "record",
                "record_id": record_id,
                "reference_category": labels[record_id],
                "consensus_step2": labels[record_id],
                "public_case_id": case_id,
                "schema_valid": False,
                "error_type": type(inner).__name__,
                "error": str(inner),
                "error_traceback": detail,
                "prompt_version": PROMPT_VERSION,
                "input_version": INPUT_VERSION,
            }
            consecutive_failures += 1
        else:
            consecutive_failures = 0
        rows[case_id] = row
        _write_checkpoint(checkpoint, rows, order)
        print(f"saved {len(rows)}/{len(record_ids)} {case_id}", flush=True)
        if consecutive_failure_limit_reached(consecutive_failures):
            raise RuntimeError(
                f"stopping after {consecutive_failures} failures in a row: {row.get('error_type')}: {row.get('error')}"
            )
    suffix = "" if limit is None else f"_limit{limit}"
    out = (
        repo_root()
        / "evals"
        / "results"
        / f"{date.today().isoformat()}_v4_inputs4_dev{suffix}_nvidia-nemotron-3.5-super-vl-120b-a12b.json"
    )
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    payload = {
        "prompt_version": PROMPT_VERSION,
        "input_version": INPUT_VERSION,
        "n_cases": len(record_ids),
        "cases": [rows[case_id] for case_id in order],
    }
    out.write_text(json.dumps(payload, indent=2) + "\n")
    return out


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Run prompt v4 on eligible development records.")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    path = asyncio.run(run(limit=args.limit))
    print(path)


if __name__ == "__main__":
    main()
