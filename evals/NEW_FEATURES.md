# New deceleration features: definitions fixed before testing

Research and education only — not medical advice.

Committed before any of these features was computed on a record or tested in a model. The definitions will not be changed after seeing results. Every result will be reported, including worse ones.

## Shared rules

- Window: the inputs-5 window, 60 minutes ending at `Pos. II.st.`. No sample outside it is used. A gap that touches the window start or end stays missing.
- `b(t)`: the inputs-5 60-minute baseline at each sample. It is constant except for a sustained level change.
- Deceleration: an inputs-5 60-minute event. FHR at least 15 bpm below `b(t)` for at least 15 seconds and under 10 minutes.
- Nadir: the lowest FHR sample in the event, the first one if tied.
- Missing samples never count toward a time or an average.

## Features

| Name | Definition | With no deceleration |
| --- | --- | --- |
| `decel_depth_mean_bpm` | Mean over events of `b(nadir) - FHR(nadir)` | 0 |
| `decel_duration_mean_seconds` | Mean over events of event length: samples in the event divided by the sampling rate | 0 |
| `decel_recovery_mean_seconds` | Mean over events of the time from the nadir to the first later sample with FHR at least `b(t) - 5`. If a missing sample or the window end comes first, the time up to that point is used | 0 |
| `minutes_below_baseline` | Total minutes with FHR at least 15 bpm below `b(t)`, whatever the run length | total as measured |
| `decel_variability_bpm` | For each event, subtract from FHR its centered 15-second moving mean, computed inside the event only. Take the 90th minus the 10th percentile. The feature is the median over events | missing, imputed inside the fold |
| `half_change_baseline_bpm` | Baseline of the second 30 minutes minus baseline of the first 30, each by the inputs-4 iterative trimming on that half | same |
| `half_change_variability_bpm` | `variability_bpm` of the second half minus the first, each against its own half's baseline | same |
| `half_change_minutes_below` | `minutes_below_baseline` in the second half minus the first | same |

The halves split the window at its midpoint in time. If a half has no valid sample, its three change features are missing.

## Test plan

- Models, folds, seed and settings: unchanged from `evals/feature_ceiling.py`.
- Input sets: inputs-4, inputs-5, and inputs-5 plus all eight features together. Each with and without the risk score, as before. No feature is selected or dropped.
- The risk score stays the saved inputs-4 out-of-fold score in every set.
- Reported: balanced accuracy, pathological recall, false pathological alarms, and the lowest and highest of the 10 repeats.
