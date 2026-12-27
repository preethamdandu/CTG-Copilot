"""Rerun the two failed v4 development records, once each, into a new file.

The original failed rows stay as they are. These reruns happened after scoring
and do not change the headline score.
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone

from agent.run import agent_settings, load_dotenv
from ctg.config import repo_root
from evals.payload_guard import format_failure, unwrap_exception
from evals.run_dev_v4 import PROMPT_VERSION, _assess, _consensus
from evals.run_evals import INPUT_VERSION, require_inputs4, refuse_locked_test_ids

# The two ids are not in the public copy: with the published totals they show expert labels.
RECORDS: tuple[str, ...] = ()
OUT_NAME = "2026-12-26_v4_inputs4_dev_rerun_failed_nvidia-nemotron-3.5-super-vl-120b-a12b.json"


async def run() -> None:
    require_inputs4()
    out = repo_root() / "evals" / "results" / OUT_NAME
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    refuse_locked_test_ids([{"record_id": i, "case_id": i} for i in RECORDS], unlock_test=False)
    load_dotenv()
    labels = _consensus()
    settings = agent_settings()
    rows = []
    for record_id in RECORDS:
        started_at = datetime.now(timezone.utc).isoformat()
        started = time.monotonic()
        try:
            row = await _assess(record_id, labels[record_id])
        except Exception as exc:  # noqa: BLE001 - one attempt only; the real error is saved
            inner = unwrap_exception(exc)
            row = {
                "record_id": record_id,
                "consensus_step2": labels[record_id],
                "schema_valid": False,
                "error_type": type(inner).__name__,
                "error": str(inner),
                "outer_error": f"{type(exc).__name__}: {exc}",
                "error_traceback": format_failure(exc),
            }
        row["started_at_utc"] = started_at
        row["elapsed_seconds"] = round(time.monotonic() - started, 3)
        rows.append(row)
        print(record_id, "valid" if row["schema_valid"] else row["error_type"], row["elapsed_seconds"], flush=True)
    payload = {
        "note": "Reruns of the two failed rows, one attempt each, made after the run was scored. "
        "The headline score is unchanged. The live floor is now the protocol floor.",
        "prompt_version": PROMPT_VERSION,
        "input_version": INPUT_VERSION,
        "model": settings["model"],
        "settings": {
            key: settings.get(key)
            for key in (
                "timeout_seconds",
                "request_timeout_seconds",
                "max_tool_calls",
                "max_tokens",
                "temperature",
                "enable_thinking",
                "reasoning_effort",
            )
        },
        "cases": rows,
    }
    with out.open("x") as handle:
        handle.write(json.dumps(payload, indent=2) + "\n")


if __name__ == "__main__":
    asyncio.run(run())
