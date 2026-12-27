"""Plot the pathological development records whose two baselines conflict.

Top panel: inputs-4. Bottom panel: inputs-5. No model call. Development records only.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from ctg.config import load_config, repo_root
from ctg.features import PROLONGED_SECONDS_INPUTS4, baseline_fhr, deceleration_events
from ctg.inputs5 import analysis_window
from ctg.load import load_record
from ctg.window import stage_two_end_sample

# The record ids are not in the public copy, because the list shows expert labels.
RECORDS: tuple[str, ...] = ()
BLUE, ORANGE, INK, MUTED = "#257de0", "#f47230", "#191919", "#666666"


def plot_record(record_id: str) -> None:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    window = analysis_window(record.fhr, record.uc, record.fs, end)
    fs, fhr = record.fs, window.fhr
    width = int(600 * fs)
    minutes = (np.arange(fhr.size) - fhr.size) / fs / 60.0
    recent_uc = None if window.uc is None else window.uc[-width:]

    def recent_events(baseline: float) -> list[tuple[int, int, str]]:
        found = deceleration_events(fhr[-width:], recent_uc, fs, baseline, prolonged_seconds=PROLONGED_SECONDS_INPUTS4)
        return [(a + fhr.size - width, b + fhr.size - width, kind) for a, b, kind in found]

    b10, b60 = baseline_fhr(fhr[-width:]), baseline_fhr(fhr)
    old_events = deceleration_events(fhr, window.uc, fs, b60, prolonged_seconds=PROLONGED_SECONDS_INPUTS4)
    panels = (
        ("inputs-4", np.full(fhr.size, b60), b10, old_events, recent_events(b10)),
        (f"inputs-5 ({window.case.replace('_', ' ')})", window.baseline, window.baseline_10min, window.events(), recent_events(window.baseline_10min)),
    )
    figure, axes = plt.subplots(2, 1, figsize=(13, 7), sharex=True, sharey=True)
    lost = ~np.isfinite(fhr)
    for axis, (title, long, short, long_events, short_events) in zip(axes, panels, strict=True):
        axis.fill_between(minutes, 40, 215, where=lost, color="#efefef", lw=0, label="No signal")
        axis.plot(minutes, fhr, color=MUTED, lw=0.7, label="Fetal heart rate")
        axis.plot(minutes, long, color=BLUE, lw=2, label="60-minute baseline")
        axis.plot(minutes[-width:], np.full(width, short), color=ORANGE, lw=2, label="10-minute baseline")
        for events, level, color, name in (
            (long_events, 52, BLUE, "Decelerations, 60-minute"),
            (short_events, 45, ORANGE, "Decelerations, last 10"),
        ):
            for k, (a, b, _kind) in enumerate(events):
                axis.plot([minutes[a], minutes[b - 1]], [level, level], color=color, lw=5, solid_capstyle="butt", label=name if k == 0 else None)
        axis.set_title(
            f"{title}: baselines {short:.0f} (last 10) and {b60:.0f} (60 min); "
            f"decelerations {len(short_events)} (last 10) and {len(long_events)} (60 min)",
            loc="left", fontsize=10, color=INK,
        )
        axis.set_ylim(40, 215)
        axis.set_xlim(minutes[0], 0.3)
        axis.set_ylabel("bpm", color=MUTED)
        axis.grid(axis="y", color="#e6e6e6", lw=0.6)
        axis.tick_params(colors=MUTED)
        for side in ("top", "right"):
            axis.spines[side].set_visible(False)
    axes[1].set_xlabel("Minutes before the end of the window", color=MUTED)
    handles: dict[str, object] = {}
    for axis in axes:
        for handle, name in zip(*axis.get_legend_handles_labels(), strict=True):
            handles.setdefault(name, handle)
    figure.suptitle(f"Record {record_id}", x=0.01, ha="left", fontsize=13, color=INK)
    figure.legend(handles.values(), handles.keys(), loc="lower center", ncol=6, frameon=False, fontsize=9, labelcolor=MUTED)
    figure.tight_layout(rect=(0, 0.04, 1, 0.99))
    path = repo_root() / "evals" / "results" / "baseline_conflict_plots" / f"{record_id}.png"
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    figure.savefig(path, dpi=100)
    plt.close(figure)


if __name__ == "__main__":
    for name in RECORDS:
        plot_record(name)
