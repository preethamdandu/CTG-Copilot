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

from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from scripts import candidates, measure_accuracy
from scripts import next_reading_safety as safety
from scripts.build_demo import refuse_test_records
from scripts.expert_versions import settings_of
from scripts.invented_traces import SETS
from scripts.matching import pair
from scripts.safety_traces import DEVELOP, FINAL, OPEN, SHAPES, LongTrace, invent_change, invent_long
from viewer import display, hour, measure

OUT = repo_root() / "docs" / "safety_check.json"
LONG_TRACES, CHANGE_TRACES = 600, 200
NEW = ("5", "6", "7")
FAMILY = safety.FAMILY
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
    """How each version reads an hour, with the settings chosen on all 66 recordings."""
    return {"present": hour.read_hour, **{name: partial(candidates.read_hour, **_rules(name)) for name in NEW}}


def _rules(name: str) -> dict[str, Any]:
    return dict(zip(("line", "falls", "rises"), settings_of(name), strict=True))


# ---- the saved recordings


def _falls(data: dict[str, Any]) -> list[Any]:
    return [mark for mark in data["marks"] if mark["kind"] == "fall"]


def recording(record_id: str, rules: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The alerts of one recording now and with each version."""
    refuse_test_records([record_id])
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    try:
        stage_two = stage_two_end_sample(record.metadata, int(record.fhr.size))
    except ValueError:
        stage_two = None
    old = display.read_recording(record.fhr, record.uc, record.fs, stage_two)
    result: dict[str, Any] = {"record_id": record_id, "present": sorted({a["kind"] for a in old["alerts"]}), "present_first": any(map(display.looked_at_first, old["alerts"]))}
    for name, settings in rules.items():
        new = candidates.read_recording(record.fhr, record.uc, record.fs, stage_two, **settings)
        lost = [
            {"alert": a["kind"], "when": safety._span(a["start"], a["end"]), "size": a.get("seconds", a.get("minutes")), "now": safety._now(a, old, new)}
            for a in safety.lost_first(old["alerts"], new["alerts"])
        ]
        result[name] = {
            "kinds": sorted({a["kind"] for a in new["alerts"]}),
            "first": any(map(display.looked_at_first, new["alerts"])),
            "lost": lost,
            "gained": len(safety.lost_first(new["alerts"], old["alerts"])),
            "same_baseline_and_falls": new["trace"]["baseline"] == old["trace"]["baseline"] and _falls(new) == _falls(old),
        }
    return result


def saved_recordings(names: list[str]) -> dict[str, Any]:
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as pool:
        rows = list(pool.map(partial(recording, rules={name: _rules(name) for name in names}), safety.saved_ids(), chunksize=4))
    result = {}
    for name in names:
        lost = [{"record_id": r["record_id"], "still_first": r[name]["first"], **some} for r in rows for some in r[name]["lost"]]
        result[name] = {
            "recordings": len(rows),
            "alerts": {
                kind: {"old": len(a), "new": len(b), "lost": len(a - b), "gained": len(b - a)}
                for kind in safety.WORDS
                for a, b in [({r["record_id"] for r in rows if kind in r["present"]}, {r["record_id"] for r in rows if kind in r[name]["kinds"]})]
            },
            "with_a_first_alert": [sum(r["present_first"] for r in rows), sum(r[name]["first"] for r in rows)],
            "lost_first": lost,
            "lose_a_first_alert": len({some["record_id"] for some in lost}),
            "gain_a_first_alert": [r["record_id"] for r in rows if r[name]["gained"]],
            "same_baseline_and_falls": sum(r[name]["same_baseline_and_falls"] for r in rows),
        }
    return result


def safe_verdict(new: dict[str, Any], old: dict[str, Any], alerts: dict[str, Any]) -> dict[str, bool]:
    return invented_verdict(new, old) | {
        "accelerations invented per hour": rises_per_hour(new) <= rises_per_hour(old),
        "no long fall lost in Look at first": not any(FAMILY[some["alert"]] == "fall" for some in alerts["lost_first"]),
    }


def final(which: list[str]) -> None:
    saved = json.loads(OUT.read_text()) if OUT.is_file() else {}
    if done := [name for name in which if name in saved]:
        raise SystemExit(f"already checked, once is enough: {done}")
    read = readers()
    if "present" not in saved:
        saved["present"] = {"seeds": FINAL, "invented": invented(read["present"], FINAL)}
    alerts = saved_recordings(which)
    for name in which:
        new = invented(read[name], FINAL)
        saved[name] = {"invented": new, "recordings": alerts[name], "verdict": safe_verdict(new, saved["present"]["invented"], alerts[name])}
    OUT.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(saved, ensure_ascii=False))


def tables(saved: dict[str, Any]) -> dict[str, list[str]]:
    """The rows of docs/safety_check.md."""
    old = saved["present"]["invented"]

    def cells(get: Callable[[dict[str, Any]], Any]) -> str:
        return " | ".join(str(get(saved[name]["invented"])) for name in ("present", *NEW))

    def found(name: str) -> Callable[[dict[str, Any]], str]:
        return lambda r: f"{r['long'][name]['found']} of {r['long'][name]['true']} ({percent(r['long'][name]):.1f}%)"

    invented_rows = [f"| Long falls found, {name} | {cells(found(name))} |" for name in GROUPS]
    for name in old["change"]:
        invented_rows.append(f"| Baseline within 5 bpm, {name} | {cells(lambda r, name=name: str(r['change'][name]['near_percent']) + '%')} |")
    invented_rows += [
        f"| False long falls when the baseline changes | {cells(lambda r: sum(c['long_falls'] for c in r['change'].values()))} |",
        f"| Accelerations found | {cells(lambda r: '{found} of {true}'.format(**r['accelerations']))} |",
        f"| Accelerations invented | {cells(lambda r: r['accelerations']['invented'] + r['accelerations']['invented_other_traces'])} |",
        f"| Accelerations invented per hour | {cells(lambda r: f'{rises_per_hour(r):.3f}')} |",
    ]
    alert_rows = []
    for kind, words in safety.WORDS.items():
        some = [saved[name]["recordings"]["alerts"][kind] for name in NEW]
        alert_rows.append(f"| {words} | {some[0]['old']} | " + " | ".join(f"{a['new']} (−{a['lost']}, +{a['gained']})" for a in some) + " |")
    lost_rows = [
        f"| {name} | {a['record_id']} | {safety.WORDS[a['alert']]}, {a['size']} s, {a['when']} | {a['now']} |" for name in NEW for a in saved[name]["recordings"]["lost_first"]
    ]
    return {"invented": invented_rows, "alerts": alert_rows, "lost": lost_rows}


def main(mode: str, which: list[str]) -> None:
    if mode == "final":
        return final(which)
    seeds = {"develop": DEVELOP}[mode]
    old = invented(readers()["present"], seeds)
    print("present", json.dumps(old), rises_per_hour(old))
    for name in which:
        new = invented(readers()[name], seeds)
        print(name, json.dumps(new), rises_per_hour(new), invented_verdict(new, old))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
