"""Write web/demo_data.js for the local viewer from saved development results. No AI call.

    python scripts/build_demo.py

Research only, not for clinical use.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from agent.reasons import LABELS
from ctg.config import load_config, repo_root
from ctg.inputs5 import analysis_window
from ctg.load import load_record
from ctg.sealed import refuse_half_b
from ctg.window import stage_two_end_sample

TRIAL = repo_root() / "evals" / "results" / "explanations_v7_trial10.json"
OUT = repo_root() / "web" / "demo_data.js"
KEEP = ("record_id", "category", "class_probabilities", "doubtful", "doubt_reasons")


def _series(values: np.ndarray, step: int) -> list[float | None]:
    return [None if math.isnan(v) else round(float(v), 1) for v in values[::step]]


def trace(record_id: str) -> dict[str, Any]:
    """The 60 minutes that the model used, one point per second, with detected decelerations."""
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    fs = int(record.fs)
    window = analysis_window(record.fhr, record.uc, fs, stage_two_end_sample(record.metadata, int(record.fhr.size)))
    uc = np.full(window.fhr.size, np.nan) if window.uc is None else window.uc
    return {
        "fhr": _series(window.fhr, fs),
        "uc": _series(uc, fs),
        "baseline": _series(window.baseline, fs * 15),
        "decelerations": [
            {"start": round(a / fs), "end": round(b / fs), "kind": kind} for a, b, kind in window.events()
        ],
    }


def demo_row(row: dict[str, Any]) -> dict[str, Any]:
    """The agent's words are included only if every check passed."""
    passed = row["status"] == "completed" and not row["problems"]
    return {
        **{key: row[key] for key in KEEP},
        "reasons_from_code": [r | {"unit": LABELS[r["field"]][1]} for r in row["reasons_from_code"]],
        "explanation": row["explanation"] if passed else None,
        "guidelines": row["guidelines"] if passed else [],
    }


def from_code(record_id: str) -> dict[str, Any]:
    """For a record whose explanation failed: everything that code states."""
    from agent.category_model import decide, load_category_model, model_values
    from agent.reasons import reasons

    decision = decide(model_values(record_id), load_category_model())
    return {
        "record_id": record_id,
        "status": "failed",
        "category": decision["category"],
        "class_probabilities": decision["class_probabilities"],
        "doubtful": decision["doubt_from_code"],
        "doubt_reasons": decision["doubt_from_code_reasons"],
        "reasons_from_code": reasons(decision),
    }


def build(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ids = [str(row["record_id"]) for row in rows]
    refuse_half_b(ids)
    full = [row if row["status"] == "completed" else from_code(str(row["record_id"])) for row in rows]
    return [{**demo_row(row), "trace": trace(record_id)} for record_id, row in zip(ids, full, strict=True)]


def write(rows: list[dict[str, Any]], out: Path) -> None:
    body = json.dumps(build(rows), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    out.write_text("// Written by scripts/build_demo.py. Development records only.\nwindow.DEMO = " + body + ";\n")


if __name__ == "__main__":
    write(json.loads(TRIAL.read_text())["rows"], OUT)
    print(f"wrote {OUT.relative_to(repo_root())}")
