"""The safety rules of part 3 of docs/expert_check_rules.md: long falls and invented accelerations on invented traces, alerts on the saved recordings.

    PYTHONPATH=. python scripts/safety_check.py develop 6     # invented traces with the development seeds, nothing is saved
    PYTHONPATH=. python scripts/safety_check.py final 6       # once for each frozen version: other seeds and the saved recordings

Development recordings only, no expert label. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from typing import Any

import numpy as np

from ctg.config import repo_root
from scripts import measure_accuracy
from scripts.invented_traces import SETS
from scripts.matching import pair
from scripts.safety_traces import DEVELOP, FINAL, OPEN, SHAPES, LongTrace, invent_change, invent_long
from viewer import hour, measure

OUT = repo_root() / "docs" / "safety_check.json"
LONG_TRACES, CHANGE_TRACES = 600, 200
MOST_LOST = 2.0  # percentage points
GROUPS = ("all", "3 to 5 minutes", "5 to 10 minutes", "over 5 minutes", "over 10 minutes", OPEN)
Read = Callable[..., dict[str, Any]]


def groups_of(trace: LongTrace) -> list[str]:
    assert trace.long is not None
    minutes = (trace.long[1] - trace.long[0]) / 60
    names = ["all", *(["over 5 minutes"] if minutes > 5 else ["3 to 5 minutes"]), "over 10 minutes" if minutes > 10 else "5 to 10 minutes" if minutes > 5 else "", *([OPEN] if trace.shape == OPEN else [])]
    return [name for name in names if name]


def _reading(trace: LongTrace, read: Read) -> tuple[dict[str, Any], int]:
    data = read(trace.fhr, trace.uc, trace.fs, trace.fhr.size)
    return data, sum(mark["kind"] == "acceleration" for mark in data["marks"])


def score_long(number: int, seeds: int, read: Read) -> dict[str, Any] | None:
    """Found: shown as over 3 minutes, with at least half of the longer one shared. None: most of the fall has no signal."""
    trace = invent_long(number, seeds)
    assert trace.long is not None
    if (trace.fhr.reshape(-1, trace.fs) > 0).any(axis=1)[trace.long[0] : trace.long[1]].mean() <= 0.5:
        return None
    data, rises = _reading(trace, read)
    shown = [(m["start"], m["end"]) for m in data["marks"] if m["kind"] == "fall" and m["seconds"] > measure.PROLONGED_SECONDS]
    return {"groups": groups_of(trace), "found": bool(pair([trace.long], shown)), "rises": rises}


def score_change(number: int, seeds: int, read: Read) -> dict[str, Any]:
    """How well a lasting change of the baseline is followed, and long falls shown although there is none."""
    trace = invent_change(number, seeds)
    data, rises = _reading(trace, read)
    away = [abs(v - float(trace.baseline[10 * k])) for k, v in enumerate(data["trace"]["baseline"]) if v is not None]
    long = sum(m["kind"] == "fall" and m["seconds"] > measure.PROLONGED_SECONDS for m in data["marks"])
    return {"shape": trace.shape, "near": sum(v <= 5 for v in away), "points": len(away), "long": long, "rises": rises}


def invented(read: Read, seeds: int, accuracy: bool = True) -> dict[str, Any]:
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as pool:
        long = [row for row in pool.map(partial(score_long, seeds=seeds, read=read), range(LONG_TRACES), chunksize=10) if row]
        change = list(pool.map(partial(score_change, seeds=seeds, read=read), range(CHANGE_TRACES), chunksize=10))
    result: dict[str, Any] = {
        "long": {name: {"found": sum(row["found"] for row in long if name in row["groups"]), "true": sum(name in row["groups"] for row in long)} for name in GROUPS},
        "change": {
            shape: {"near_percent": round(100 * sum(r["near"] for r in rows) / sum(r["points"] for r in rows), 1), "long_falls": sum(r["long"] for r in rows), "traces": len(rows)}
            for shape in ("change down", "change up")
            for rows in [[r for r in change if r["shape"] == shape]]
        },
    }
    if accuracy:
        sets = measure_accuracy.measure(seeds, read=read)
        result["accelerations"] = {name: sum(sets[some]["accelerations"][name] for some in SETS) for name in ("true", "found", "invented")}
        result["accelerations"]["traces"] = len(SETS) * measure_accuracy.PER_SET
        result["accelerations"]["invented_other_traces"] = sum(row["rises"] for row in (*long, *change))
        result["accelerations"]["other_traces"] = len(long) + len(change)
    return result


def rises_per_hour(result: dict[str, Any]) -> float:
    a = result["accelerations"]
    return float((a["invented"] + a["invented_other_traces"]) / (a["traces"] + a["other_traces"]))


def percent(some: dict[str, int]) -> float:
    return 100 * some["found"] / some["true"]


def invented_verdict(new: dict[str, Any], old: dict[str, Any]) -> dict[str, bool]:
    """Each safety condition on invented traces, not rounded."""
    return {
        **{f"long falls, {name}": percent(new["long"][name]) >= percent(old["long"][name]) - MOST_LOST for name in GROUPS},
        **{f"{name} followed": new["change"][name]["near_percent"] >= old["change"][name]["near_percent"] - MOST_LOST for name in old["change"]},
        "no more false long falls when the baseline changes": sum(c["long_falls"] for c in new["change"].values()) <= sum(c["long_falls"] for c in old["change"].values()),
    }


def readers() -> dict[str, Read]:
    """How each version reads an hour. A version is added here when it is made."""
    return {"present": hour.read_hour}


def main(mode: str, which: list[str]) -> None:
    seeds = {"develop": DEVELOP, "final": FINAL}[mode]
    old = invented(readers()["present"], seeds)
    print("present", json.dumps(old), rises_per_hour(old))
    for name in which:
        new = invented(readers()[name], seeds)
        print(name, json.dumps(new), rises_per_hour(new), invented_verdict(new, old))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
