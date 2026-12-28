"""Try the v6 explanations on ten development records, one attempt each. No accuracy is measured.

    python -m evals.try_explanations

The model was fitted on these records. Plan: evals/PROTOCOL.md.
Research and education only — not medical advice.
"""

from __future__ import annotations

import asyncio
import json
import random
from typing import Any

from agent.category_model import decide, load_category_model, model_values
from agent.explain import explain_record
from agent.run import _git_commit
from ctg.config import repo_root
from ctg.sealed import refuse_half_b
from evals.payload_guard import PayloadLeak, unwrap_exception

OUT = repo_root() / "evals" / "results" / "explanations_v6_trial10.json"
WANTED = {"normal": 3, "suspicious": 3, "pathological": 4}


def choose(categories: dict[str, str]) -> list[str]:
    """Draw with seed 0 inside each category given by the frozen model."""
    rng = random.Random(0)
    return [
        record_id
        for name, n in WANTED.items()
        for record_id in rng.sample(sorted(i for i, c in categories.items() if c == name), n)
    ]


async def run(ids: list[str]) -> list[dict[str, Any]]:
    rows = []
    for record_id in ids:
        try:
            row = {"status": "completed", **await explain_record(record_id)}
        except Exception as exc:  # noqa: BLE001 - the real error is saved
            inner = unwrap_exception(exc)
            row = {"record_id": record_id, "status": "failed", "error": f"{type(inner).__name__}: {inner}"}
            if isinstance(inner, PayloadLeak):
                raise
        rows.append(row)
        print(len(rows), row["status"], row.get("elapsed_seconds"), row.get("error", ""), flush=True)
    return rows


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    model = load_category_model()
    refuse_half_b(model["training_record_ids"])
    ids = choose({i: decide(model_values(i), model)["category"] for i in model["training_record_ids"]})
    rows = asyncio.run(run(ids))
    with OUT.open("x") as handle:
        handle.write(json.dumps({"git_commit": _git_commit(), "rows": rows}, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
