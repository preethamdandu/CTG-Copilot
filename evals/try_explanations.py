"""Try the v7 explanations on the ten records of the v6 trial. No accuracy is measured.

    python -m evals.try_explanations

A record that fails because of a timeout or the provider is tried once more, and both attempts
are saved. The model was fitted on these records. Plan: evals/PROTOCOL.md.
Research and education only — not medical advice.
"""

from __future__ import annotations

import asyncio
import json
import random
from typing import Any

from agent.category_model import decide, load_category_model, model_values
from agent.explain import explain_record
from agent.providers import ProviderError
from agent.run import _git_commit
from ctg.config import repo_root
from ctg.sealed import refuse_half_b
from evals.payload_guard import PayloadLeak, unwrap_exception

RESULTS = repo_root() / "evals" / "results"
OUT = RESULTS / "explanations_v7_trial10.json"
V6_TRIAL = RESULTS / "explanations_v6_trial10.json"
WANTED = {"normal": 3, "suspicious": 3, "pathological": 4}


def choose(categories: dict[str, str]) -> list[str]:
    """Draw with seed 0 inside each category given by the frozen model."""
    rng = random.Random(0)
    return [
        record_id
        for name, n in WANTED.items()
        for record_id in rng.sample(sorted(i for i, c in categories.items() if c == name), n)
    ]


async def attempt(record_id: str) -> tuple[dict[str, Any], bool]:
    """One attempt, and whether a failure was technical."""
    try:
        return {"status": "completed", **await explain_record(record_id)}, False
    except Exception as exc:  # noqa: BLE001 - the real error is saved
        inner = unwrap_exception(exc)
        if isinstance(inner, PayloadLeak):
            raise
        row = {"record_id": record_id, "status": "failed", "error": f"{type(inner).__name__}: {inner}"}
        return row, isinstance(inner, ProviderError) or isinstance(exc, ProviderError)


async def run(ids: list[str]) -> list[dict[str, Any]]:
    rows = []
    for record_id in ids:
        row, technical = await attempt(record_id)
        if technical:
            first = row["error"]
            row, _technical = await attempt(record_id)
            row["first_attempt_error"] = first
        rows.append(row)
        print(len(rows), row["status"], row.get("elapsed_seconds"), row.get("error", ""),
              "second attempt" if technical else "", flush=True)
    return rows


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    model = load_category_model()
    refuse_half_b(model["training_record_ids"])
    ids = choose({i: decide(model_values(i), model)["category"] for i in model["training_record_ids"]})
    if ids != [row["record_id"] for row in json.loads(V6_TRIAL.read_text())["rows"]]:
        raise ValueError("not the ten records of the v6 trial")
    rows = asyncio.run(run(ids))
    with OUT.open("x") as handle:
        handle.write(json.dumps({"git_commit": _git_commit(), "rows": rows}, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
