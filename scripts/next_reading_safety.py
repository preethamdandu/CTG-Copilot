"""What version 3 (viewer/next_reading.py, switched off) would change: on new invented traces, and in the alerts of the saved recordings.

    PYTHONPATH=. python scripts/next_reading_safety.py

Run after the version was frozen. Nothing is tuned to these results. Development recordings only, no expert label. Writes
docs/next_reading_safety.json and prints the tables of docs/next_reading_safety.md. Research only, not for clinical use.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace
from typing import Any

import numpy as np

from ctg.config import load_config, repo_root
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from scripts import measure_accuracy
from scripts.build_demo import OUT as RECORDS
from scripts.build_demo import refuse_test_records
from scripts.invented_traces import SETS
from viewer import display, hour, measure, next_reading

OUT = repo_root() / "docs" / "next_reading_safety.json"
FRESH_SEEDS = 20270103  # used here for the first time
FAMILY = {"fall_5": "fall", "fall_3": "fall", "slow": "slow", "variability_low": "variability", "variability_30": "variability"}
Alert = dict[str, Any]


def _only(*names: str) -> Any:
    """The present reading with only some of the new rules."""
    rules = SimpleNamespace(**vars(next_reading.RULES) | {n: getattr(measure, n) for n in ("baseline_line", "find_falls", "find_accelerations") if n not in names})
    return next_reading._copy("display", measure=rules, hour=next_reading._copy("hour", measure=rules)).read_recording


READERS = {"old": display.read_recording, "new": next_reading.read_recording, "baseline": _only("baseline_line"), "events": _only("find_falls", "find_accelerations")}


def _together(one: Alert, two: Alert) -> bool:
    return min(one["end"], two["end"]) > max(one["start"], two["start"])


def lost_first(old: list[Alert], new: list[Alert]) -> list[Alert]:
    """The alerts of "Look at first" with no alert of the same family in "Look at first" at an overlapping time."""
    left = [alert for alert in new if display.looked_at_first(alert)]
    return [a for a in old if display.looked_at_first(a) and not any(FAMILY[a["kind"]] == FAMILY[b["kind"]] and _together(a, b) for b in left)]


def _span(start: float, end: float) -> str:
    return f"−{60 - start / 60:.0f} to −{60 - end / 60:.0f} min".replace("−0 min", "0 min")


def _mean_line(data: dict[str, Any], alert: Alert) -> float:
    part = [v for v in data["trace"]["baseline"][alert["start"] // 10 : alert["end"] // 10 + 1] if v is not None]
    return float(np.median(part))


def _now(alert: Alert, old: dict[str, Any], new: dict[str, Any]) -> str:
    """What the new version says at the same place."""
    before, after = _mean_line(old, alert), _mean_line(new, alert)
    line = f"baseline there {before:.0f}, now {after:.0f} bpm"
    if FAMILY[alert["kind"]] == "fall":
        here = [m["seconds"] for m in new["marks"] if m["kind"] == "fall" and _together(m, alert)]
        falls = f"{len(here)} falls there, the longest {max(here)} s" if len(here) > 1 else f"one fall of {here[0]} s" if here else "no fall there"
        return f"{falls}; {line}"
    if FAMILY[alert["kind"]] == "variability":
        columns = [sum(c["variability"] is not None and c["variability"] < measure.LOW_VARIABILITY for c in data["columns"]) for data in (old, new)]
        return f"10-minute parts under 5 bpm: {columns[0]}, now {columns[1]}"
    return line


def compare(record_id: str) -> dict[str, Any]:
    refuse_test_records([record_id])
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    try:
        stage_two = stage_two_end_sample(record.metadata, int(record.fhr.size))
    except ValueError:
        stage_two = None
    read = {name: reader(record.fhr, record.uc, record.fs, stage_two) for name, reader in READERS.items()}
    old, new = read["old"]["alerts"], read["new"]["alerts"]
    lost = []
    for alert in lost_first(old, new):
        gone = [name for name in ("baseline", "events") if alert in lost_first(old, read[name]["alerts"])]
        cause = {("baseline",): "new baseline", ("events",): "new rules for falls and accelerations", ("baseline", "events"): "each of the two alone"}.get(tuple(gone), "both together")
        lost.append({"alert": alert["kind"], "when": _span(alert["start"], alert["end"]), "size": alert.get("seconds", alert.get("minutes")), "cause": cause, "now": _now(alert, read["old"], read["new"])})
    return {
        "record_id": record_id,
        "saved": f"{json.dumps(old, separators=(',', ':'))}" in (RECORDS / f"{record_id}.js").read_text(),
        "kinds": [sorted({a["kind"] for a in alerts}) for alerts in (old, new)],
        "numbers": [[a["kind"] for a in alerts] for alerts in (old, new)],
        "first": [any(map(display.looked_at_first, alerts)) for alerts in (old, new)],
        "lost": lost,
        "gained": len(lost_first(new, old)),
    }


def saved_ids() -> list[str]:
    text = (RECORDS / "index.js").read_text()
    return [row["record_id"] for row in json.loads(text[text.index("(") + 1 : text.rindex(")")])]


def invented(seeds: int = FRESH_SEEDS) -> dict[str, Any]:
    return {name: measure_accuracy.measure(seeds, read=read) for name, read in (("old", hour.read_hour), ("new", next_reading.read_hour))}


WORDS = {
    "fall_5": "Fall over 5 minutes", "fall_3": "Fall over 3 minutes", "slow": "Slow rate", "fast": "Fast rate", "close": "Falls close together", "fall_near": "Fall just under 3 minutes",
    "fall_open": "Last fall not recovered", "repeated": "Repeated falls", "variability_low_in_fall": "Low variability inside a fall", "variability_low": "Variability under 5 bpm, over 50 minutes",
    "variability_30": "Variability under 5 bpm, 30 to 50 minutes", "variability_columns": "Variability under 5 bpm in every part", "variability_high": "High variability", "contractions": "Many contractions", "missing": "Missing signal",
}


def alert_rows(saved: dict[str, Any]) -> list[str]:
    return [f"| {WORDS[kind]} | {r['old']} | {r['new']} | {r['lost']} | {r['gained']} |" for kind, r in saved["alerts"].items()]


def lost_rows(saved: dict[str, Any]) -> list[str]:
    def size(row: dict[str, Any]) -> str:
        return "" if row["size"] is None else f", {row['size']} {'min' if row['alert'].startswith('variability') else 's'}"

    return [f"| {row['record_id']} | {WORDS[row['alert']]}{size(row)}, {row['when']} | {row['cause']} | {row['now']} | {'yes' if row['still_first'] else 'no'} |" for row in saved["lost_first"]]


def invented_rows(saved: dict[str, Any]) -> list[str]:
    rows = []
    for name in SETS:
        for label, get in (
            ("falls found", lambda r: f"{r['falls']['found']} of {r['falls']['true']}"), ("falls invented", lambda r: r["falls"]["invented"]),
            ("falls over 3 minutes found", lambda r: f"{r['kinds']['prolonged']['found']} of {r['kinds']['prolonged']['true']}"),
            ("accelerations found", lambda r: f"{r['accelerations']['found']} of {r['accelerations']['true']}"), ("accelerations invented", lambda r: r["accelerations"]["invented"]),
            ("baseline within 5 bpm", lambda r: f"{r['baseline']['within_5_percent']}%"), ("traces with a low variability alert", lambda r: f"{r['low']['alert']} of {r['low']['traces']}"),
        ):
            rows.append(f"| {measure_accuracy.NAMES[name]}, {label} | {get(saved['invented']['old'][name])} | {get(saved['invented']['new'][name])} |")
    return rows


def main() -> None:
    ids = saved_ids()
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as pool:
        rows = list(pool.map(compare, ids, chunksize=4))
    if not all(row["saved"] for row in rows):
        raise ValueError("the present reading is not the one on the website")
    alerts = {}
    for kind in WORDS:
        old, new = ({row["record_id"] for row in rows if kind in row["kinds"][k]} for k in (0, 1))
        alerts[kind] = {"old": len(old), "new": len(new), "lost": len(old - new), "gained": len(new - old)}
    result = {
        "recordings": len(rows),
        "alerts": alerts,
        "with_a_first_alert": [sum(row["first"][k] for row in rows) for k in (0, 1)],
        "lose_a_first_alert": sum(bool(row["lost"]) for row in rows),
        "lose_every_first_alert": sum(row["first"][0] and not row["first"][1] for row in rows),
        "gain_a_first_alert": sum(row["gained"] > 0 for row in rows),
        "lost_first": [{"record_id": row["record_id"], "still_first": row["first"][1], **lost} for row in rows for lost in row["lost"]],
        "invented_seeds": FRESH_SEEDS,
        "invented": invented(),
    }
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print({k: v for k, v in result.items() if k not in ("alerts", "lost_first", "invented")})
    print("\n".join([*alert_rows(result), "", *lost_rows(result), "", *invented_rows(result)]))


if __name__ == "__main__":
    main()
