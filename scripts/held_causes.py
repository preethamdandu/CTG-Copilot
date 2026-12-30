"""Why version 6 fails against the experts: what the experts marked inside its long falls that match none of theirs. Totals only.

    PYTHONPATH=. python scripts/held_causes.py

Uses the settings that version 6 gets on all 66 recordings. Research only, not for clinical use.
"""

from __future__ import annotations

import json
from collections import Counter

import numpy as np

from ctg.config import repo_root
from scripts import candidates, new_reading
from scripts import expert_versions as ev
from scripts.expert_causes import hours
from scripts.expert_check import FOLDER, FS, Event, Expert, clean_rate, events_of_lists, experts, match, read_fhr, seconds
from viewer import measure

OUT = repo_root() / "docs" / "held_causes.json"


def settings_of(name: str) -> tuple[ev.Settings, ev.Settings, ev.Settings]:
    """The frozen settings of a version, from their written form."""
    version, chosen = ev.VERSIONS[name], json.loads(ev.OUT.read_text())[name]["chosen_on_all"]
    line, falls, rises = (next(s for s in some if ev.key(s) == text) for some, text in zip((version.lines, version.falls, version.rises), chosen, strict=True))
    return line, falls, rises


def inside(expert: Expert, line: ev.Settings, rule: ev.Settings) -> list[str]:
    """For each long fall without a long fall of the experts: how many falls the experts marked inside it."""
    raw, _uc = read_fhr(FOLDER / "traindata" / expert.name)
    rate = clean_rate(raw, expert.unreliable)
    long: list[Event] = []
    for start, hour in hours(rate):
        points = candidates.line_points(measure.per_second(hour, FS), line)
        base = np.interp(np.arange(hour.size) / FS, np.arange(points.size) * measure.GRID_SECONDS, points)
        falls = new_reading.find_falls(hour, base, FS, **rule) if rule else measure.find_falls(hour, base, FS)
        long += [(start / FS + int(f.start), start / FS + int(np.ceil(f.end))) for f in falls if measure.shown_seconds(f.seconds) > measure.PROLONGED_SECONDS]
    true = seconds(expert.falls)
    mine = events_of_lists({"falls": [], "long": sorted(long)}, rate, expert.not_to_analyse)["long"]
    theirs = [e for e in events_of_lists({"falls": true}, rate, expert.not_to_analyse)["falls"] if e[1] - e[0] > measure.PROLONGED_SECONDS]
    paired = {i for i, _j in match(mine, theirs)}
    words = []
    for k, (a, b) in enumerate(mine):
        if k not in paired:
            count = sum(2 * (min(b, d) - max(a, c)) > d - c for c, d in true)
            words.append("several falls" if count > 1 else "one fall" if count else "no fall")
    return words


def main() -> None:
    marks = experts()
    result = {}
    for name, (line, falls, _rises) in {"present": ({}, {}, {}), "6": settings_of("6")}.items():
        result[name] = dict(sorted(Counter(word for expert in marks for word in inside(expert, line, falls)).items()))
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    print(result)


if __name__ == "__main__":
    main()
