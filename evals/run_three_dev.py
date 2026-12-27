"""Run prompt v4 with inputs-4 on three eligible development records."""

from __future__ import annotations

import asyncio
import json
from datetime import date

from agent.case_ids import public_case_id
from agent.run import assess_record_with_guard, load_dotenv
from ctg.config import repo_root
from evals.run_evals import INPUT_VERSION, require_inputs4, _row_from_assessment

# (record id, step-2 consensus). Not in the public copy, because it shows expert labels.
RECORDS: tuple[tuple[str, str], ...] = ()


async def run_one(record_id: str, consensus: str) -> dict[str, object]:
    assessment, dropped = await assess_record_with_guard(record_id, prompt_version="v4")
    row = _row_from_assessment(
        {
            "case_id": public_case_id(record_id),
            "kind": "record",
            "record_id": record_id,
            "reference_category": consensus,
        },
        assessment,
        dropped,
    )
    row["consensus_step2"] = consensus
    row["public_case_id"] = public_case_id(record_id)
    row["assessment"] = assessment.model_dump()
    return row


async def main_async() -> None:
    require_inputs4()
    load_dotenv()
    rows = []
    for record_id, consensus in RECORDS:
        print(f"starting {consensus}", flush=True)
        rows.append(await run_one(record_id, consensus))
        print(f"finished {consensus}", flush=True)
    out = (
        repo_root()
        / "evals"
        / "results"
        / f"{date.today().isoformat()}_v4_inputs4_three_dev_nvidia-nemotron-3.5-super-vl-120b-a12b.json"
    )
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    payload = {
        "prompt_version": "v4",
        "input_version": INPUT_VERSION,
        "n_cases": len(rows),
        "cases": rows,
    }
    out.write_text(json.dumps(payload, indent=2) + "\n")
    print(out)


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
