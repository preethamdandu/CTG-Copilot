"""Run frozen v4 once on half A of the locked records. Nothing is scored here.

    python -m evals.run_locked speed-check             # 3 development records
    python -m evals.run_locked eligible --unlock-test  # list eligible half A ids, print the count
    python -m evals.run_locked run --unlock-test       # the one run; resumes if interrupted
    python -m evals.run_locked check --unlock-test     # completeness and leaks, no categories

Only v4 with the settings of its development run is accepted, and only if every frozen file
matches evals/locked_freeze.json. There is no option for another prompt. Each record gets one
attempt. After 3 failures in a row, or 5 since the last wait, the run waits for the provider
and then continues with records never attempted. Failed records stay failed.
Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any

from agent.case_ids import public_case_id
from agent.providers import build_complete
from agent.run import agent_settings, load_dotenv
from ctg.annotations import annotation_path, consensus_table, load_annotations
from ctg.config import load_config, repo_root
from ctg.load import load_record
from evals.freeze import FreezeError, verify_freeze
from evals.payload_guard import PayloadLeak, check_payload, outbound_payload
from evals.run_dev import RESULTS, SETTINGS, _one_row
from evals.run_evals import INPUT_VERSION, refuse_locked_test_ids

PROMPT = "v4"
STEM = "v4_inputs5_locked_half_a"
SPLITS = repo_root() / "evals" / "splits"
ELIGIBLE = SPLITS / "test_half_a_eligible_ids.txt"
SPEED_IDS = ("1004", "1007", "1008")
# The settings of the v4 development run on inputs-5.
FROZEN_SETTINGS = {
    "provider": "nvidia",
    "prompt_version": PROMPT,
    "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "timeout_seconds": 420,
    "request_timeout_seconds": 120,
    "max_tool_calls": 6,
    "max_tokens": 16384,
    "temperature": 0,
    "enable_thinking": True,
    "reasoning_effort": "low",
}
IN_A_ROW = 3
SINCE_WAIT = 5
SLOW_RECORD_SECONDS = 240.0
PROBE_SECONDS = 60.0
WAIT_SECONDS = 300.0
MAX_WAIT_SECONDS = 3 * 3600.0


class LeakError(RuntimeError):
    """A payload contained a blocked field or a real record id."""


class ProviderDown(RuntimeError):
    """The provider did not recover within three hours of waiting."""


class Files:
    def __init__(self, folder: Path, stem: str) -> None:
        self.result = folder / f"{stem}.json"
        self.checkpoint = folder / f"checkpoint_{stem}.jsonl"
        self.attempts = folder / f"attempts_{stem}.jsonl"


def check_settings(settings: dict[str, Any]) -> None:
    wrong = [k for k, v in FROZEN_SETTINGS.items() if settings.get(k) != v]
    if wrong or INPUT_VERSION != "inputs-5":
        raise FreezeError(f"not the frozen v4 settings: {wrong or INPUT_VERSION}")


def check_ids(ids: list[str], *, unlock_test: bool) -> None:
    refuse_locked_test_ids([{"record_id": i} for i in ids], unlock_test=unlock_test)
    if not set(ids) <= set((SPLITS / "test_half_a_record_ids.txt").read_text().split()):
        raise ValueError("only half A records are run")


def eligible_half_a() -> dict[str, str]:
    """Eligible half A records and their consensus. Callers other than scoring keep ids only."""
    raw = repo_root() / load_config()["data"]["raw_dir"]
    table = consensus_table(load_annotations(annotation_path(raw)))
    found = {}
    for record_id in (SPLITS / "test_half_a_record_ids.txt").read_text().split():
        label = str(table[record_id]["eval_step2"]["consensus"])
        if load_record(raw / record_id).metadata.get("pos_ii_stage_sample") != -1 and label != "no consensus":
            found[record_id] = label
    return found


async def probe() -> float | None:
    """Seconds for a tiny request with no record data, or None if it failed or was slow."""
    settings = {**agent_settings(), "max_tokens": 256}
    started = time.monotonic()
    try:
        caller = build_complete(settings, PROBE_SECONDS, "Reply with one word.")
        await asyncio.wait_for(caller([{"role": "user", "content": "Reply with the word ready."}], [], False), PROBE_SECONDS)
    except Exception:  # noqa: BLE001 - any error means not ready
        return None
    return time.monotonic() - started


async def wait_for_provider(waited: float, sleep_first: bool = True) -> float:
    """Return the total time waited once a probe succeeds."""
    while True:
        if sleep_first:
            if waited >= MAX_WAIT_SECONDS:
                raise ProviderDown("no recovery after 3 hours of waiting")
            print(f"waiting for the provider, {waited / 60:.0f} minutes so far", flush=True)
            await asyncio.sleep(WAIT_SECONDS)
            waited += WAIT_SECONDS
        seconds = await probe()
        if seconds is not None:
            print(f"provider ready, probe {seconds:.1f}s", flush=True)
            return waited
        sleep_first = True


def _append(path: Path, body: dict[str, Any]) -> None:
    with path.open("a") as handle:
        handle.write(json.dumps(body) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _read(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []


def _interrupted(record_id: str) -> dict[str, Any]:
    return {
        "record_id": record_id,
        "case_id": public_case_id(record_id),
        "status": "failed",
        "schema_valid": False,
        "model_category": None,
        "final_category": None,
        "error_type": "Interrupted",
        "error": "the program stopped during this attempt",
        "prompt_version": PROMPT,
        "input_version": INPUT_VERSION,
        "consensus_step2": None,
        "requests": [],
        "elapsed_seconds": None,
    }


async def run_records(ids: list[str], files: Files) -> list[dict[str, Any]]:
    done = {str(row["record_id"]): row for row in _read(files.checkpoint)}
    for attempt in _read(files.attempts):
        record_id = str(attempt["record_id"])
        if record_id not in done:
            done[record_id] = _interrupted(record_id)
            _append(files.checkpoint, done[record_id])
    waited, in_a_row, since_wait, recovering = 0.0, 0, 0, False
    await wait_for_provider(0.0, sleep_first=False)
    for record_id in ids:
        if record_id in done:
            continue
        verify_freeze()
        _append(files.attempts, {"record_id": record_id, "started": time.time()})
        row = await _one_row(record_id, None, PROMPT)
        done[record_id] = row
        _append(files.checkpoint, row)
        # Progress only: no category is printed.
        print(f"{len(done)}/{len(ids)} {row['status']} {row['elapsed_seconds']}s {row.get('error_type') or ''}", flush=True)
        if row.get("error_type") == "PayloadLeak":
            raise LeakError("payload leak; the run is stopped")
        if row["status"] == "failed":
            in_a_row, since_wait = in_a_row + 1, since_wait + 1
            if recovering or in_a_row >= IN_A_ROW or since_wait >= SINCE_WAIT:
                waited = await wait_for_provider(waited)
                in_a_row, since_wait, recovering = 0, 0, True
        else:
            waited, in_a_row, recovering = 0.0, 0, False
            if row["elapsed_seconds"] > SLOW_RECORD_SECONDS:
                await wait_for_provider(0.0, sleep_first=False)
    return [done[record_id] for record_id in ids]


def write_result(files: Files, rows: list[dict[str, Any]], freeze: str, note: str) -> None:
    settings = agent_settings()
    body = {
        "note": note,
        "prompt_version": PROMPT,
        "input_version": INPUT_VERSION,
        "freeze_sha256": freeze,
        "settings": {key: settings.get(key) for key in SETTINGS},
        "n_cases": len(rows),
        "cases": rows,
    }
    with files.result.open("x") as handle:
        handle.write(json.dumps(body, indent=2) + "\n")


def check_run(rows: list[dict[str, Any]], ids: list[str]) -> dict[str, Any]:
    """Completeness and leaks. Reports no category."""
    if [str(row["record_id"]) for row in rows] != ids:
        raise ValueError("the run does not hold every eligible record once, in order")
    if any(row.get("consensus_step2") is not None or row.get("reference_category") is not None for row in rows):
        raise ValueError("a label is in the run file")
    if any(row["prompt_version"] != PROMPT or row["input_version"] != "inputs-5" for row in rows):
        raise ValueError("a row is not v4 on inputs-5")
    completed = [row for row in rows if row["status"] == "completed"]
    for row in completed:
        if not row["schema_valid"] or row["model_category"] not in ("normal", "suspicious", "pathological"):
            raise ValueError("a completed row has no valid answer")
        try:
            check_payload(outbound_payload(row["model_payload"]), record_id=str(row["record_id"]), case_id=row["case_id"])
        except PayloadLeak as exc:
            raise LeakError("a saved payload has a leak") from exc
    seconds = [row["elapsed_seconds"] for row in rows if row["elapsed_seconds"] is not None]
    return {
        "records": len(rows),
        "completed": len(completed),
        "cannot_assess": sum(row["status"] == "cannot_assess" for row in rows),
        "failed": [row["error_type"] for row in rows if row["status"] == "failed"],
        "leaks": 0,
        "median_seconds": statistics.median(seconds),
        "max_seconds": max(seconds),
        "git_commits": sorted({row["git_commit"] for row in rows if row.get("git_commit")}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("action", choices=("speed-check", "eligible", "run", "check"))
    parser.add_argument("--unlock-test", action="store_true")
    args = parser.parse_args()
    freeze = verify_freeze()
    check_settings(agent_settings())
    load_dotenv()
    if args.action == "speed-check":
        files = Files(RESULTS, "v4_inputs5_dev_speed_check")
        rows = asyncio.run(run_records(list(SPEED_IDS), files))
        write_result(files, rows, freeze, "Speed check on 3 development records before the locked run. Not scored.")
        return
    half_a = (SPLITS / "test_half_a_record_ids.txt").read_text().split()
    check_ids(half_a, unlock_test=args.unlock_test)
    if args.action == "eligible":
        ids = list(eligible_half_a())
        with ELIGIBLE.open("x") as handle:
            handle.write("\n".join(ids) + "\n")
        print(f"eligible half A records: {len(ids)}")
        return
    ids = ELIGIBLE.read_text().split()
    check_ids(ids, unlock_test=args.unlock_test)
    files = Files(RESULTS, STEM)
    if args.action == "check":
        print(json.dumps(check_run(json.loads(files.result.read_text())["cases"], ids), indent=2))
        return
    if files.result.exists():
        raise FileExistsError("v4 has already been run on half A and is never rerun")
    rows = asyncio.run(run_records(ids, files))
    write_result(files, rows, freeze, "The one final run of v4 on half A. One attempt per record; failed rows stay failed.")
    print(f"finished: {len(rows)} records")


if __name__ == "__main__":
    main()
