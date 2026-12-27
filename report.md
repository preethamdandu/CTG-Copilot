# Baseline conflicts, missing features, and inputs-5

Research and education only — not medical advice. Development records only. No model call was made, no prompt was written, and no locked record was run or scored. The previous report is in `report_v4_followup.md`.

## Summary

- **The baseline conflicts include a real bug.** In 4 of the 7 pathological records, the 10-minute baseline sat on the decelerations themselves. That hid decelerations and reported recoveries as accelerations, a reassuring sign.
- **The three records without features hit a second bug.** The last 10 minutes really had no signal, but the tool also threw away the usable 60-minute features. The same error explains all 4 locked tool errors, and the fix clears them.
- **Inputs-5 fixes both.** It changes 19 development records and leaves 106 identical. Inputs-4 and all old results are unchanged.
- **The ceiling barely moved.** Logistic regression goes from 0.561 to 0.573 balanced accuracy; the small tree gets worse, 0.494 to 0.477. The new features do not improve balanced accuracy. All of this is inside the spread across repeats.

## 1. Baselines more than 20 bpm apart

| Consensus | Records | Inputs-4 | Inputs-5 |
| --- | --- | --- | --- |
| normal | 47 | 1 | 0 |
| suspicious | 58 | 3 | 2 |
| pathological | 20 | 7 | 3 |
| **All** | 125 | 11 | 5 |

Conflicts are concentrated in pathological records: 7 of 20, against 4 of 105 others. The conflicts left in inputs-5 are real or unconfirmed changes, which it does not hide.

### The 7 pathological records

The plots and the table with one row per record are not in the public copy, because they showed expert labels. The verdicts were:

| Verdict | Records |
| --- | --- |
| Feature bug: the 10-minute baseline sat on the decelerations | 4 |
| Real change of level | 1 |
| Signal loss | 2, one with an unconfirmed change |

Percentages and minutes come from the trace. The verdicts are my reading of the traces, not a clinician's.

## 2. Why three records had no features

The real error is the same for all three: `ValueError: no finite FHR samples for baseline`.

| Record | Valid signal, 60 min | Valid signal, last 10 min | Last valid sample before the window end |
| --- | --- | --- | --- |
| First | 57.5% | 0.0% | 17.6 min |
| Second | 78.6% | 0.0% | 12.5 min |
| Third | 74.5% | 0.0% | 12.2 min |

- **The last 10 minutes are truly unusable.** There is no heart rate there or later in the recording, and the contraction channel is flat at 0.
- **Returning nothing was a bug.** One empty window discarded a usable hour. Inputs-5 returns the 60-minute features, sets the 10-minute ones to null, and says why.

### Proposal: "cannot assess"

Not implemented. No scoring rule is changed.

| Signal | What the agent would report |
| --- | --- |
| Last 10 minutes at most half valid, 60 minutes more than half valid | An assessment marked **limited: no recent signal**, stating how old the last valid signal is |
| 60 minutes at most half valid | **Cannot assess**: no category and no risk level, the reason, the percentage of valid signal, and advice to restore the signal and have a clinician review it |

Code should decide this from signal quality before the model is called, so the model cannot guess. The half-valid limit is the one the project already uses. Under the current protocol a "cannot assess" would count as a miss, like any record with no completed assessment. Changing that would be your decision.

## 3. Locked tool errors

Build-only check on 336 records. Only error types and counts were printed.

| Input version | Records with a tool error | Type |
| --- | --- | --- |
| inputs-4 | 4 | `compute_features`: no finite FHR samples for baseline |
| inputs-5 | 0 | none |

The development fix resolves all 4.

## 4. Inputs-5

Each fix had a failing test first.

1. **Deceleration floor.** If the 10-minute baseline is more than 20 bpm below both the 60-minute baseline and the preceding 10 minutes, and is not sustained, the last 10 minutes are measured against the 60-minute baseline.
2. **Sustained level change.** If at least 10 minutes of signal sit at the new level, the 60-minute decelerations use a local baseline.
3. **No recent signal.** The 60-minute features are kept.
4. **Signal from after the window.** Found along the way: inputs-4 could fill a short gap at the window end using a later sample. This affected 8 development records, with tiny changes in most. Inputs-5 does not do this.

My first version used a local baseline everywhere. It changed all 125 records and invented accelerations in some, so I rejected it after reading the traces and before running any ceiling.

### Development records that changed: 19

| Fix | Records |
| --- | --- |
| Deceleration floor | 6 |
| Sustained level change | 2 |
| No recent signal | 3 |
| Later signal, small shifts only | 8 |

The table with one row per record is not in the public copy, because it showed expert labels.

**What inputs-5 does not change:** the live agent still uses inputs-4, the safety floor still uses reference-2 on inputs-4, and the risk score is still the saved inputs-4 score. Retraining that score would have involved locked records.

## 5. New features

Eight features covering the six ideas were defined in `evals/NEW_FEATURES.md` and committed before any was computed. The definitions did not change. One crash on 15-second decelerations was fixed, with a failing test first, before any result existed.

## 6. Feature ceiling

Same folds, seed, models and settings as before. The inputs-4 rows reproduce the saved ceiling exactly. Values are the mean over 10 repeats, with the lowest and highest repeat in brackets.

| Model | Inputs | Balanced accuracy | Pathological recall | False pathological alarms |
| --- | --- | --- | --- | --- |
| Logistic regression | inputs-4 | 0.561 (0.518 to 0.603) | 0.460 (0.350 to 0.550) | 0.155 (0.124 to 0.190) |
| Logistic regression | inputs-5 | 0.573 (0.507 to 0.632) | 0.500 (0.400 to 0.600) | 0.146 (0.105 to 0.171) |
| Logistic regression | inputs-5 + new | 0.571 (0.457 to 0.635) | 0.460 (0.250 to 0.550) | 0.123 (0.086 to 0.143) |
| Small tree | inputs-4 | 0.494 (0.439 to 0.532) | 0.450 (0.300 to 0.550) | 0.239 (0.152 to 0.295) |
| Small tree | inputs-5 | 0.477 (0.432 to 0.553) | 0.435 (0.300 to 0.600) | 0.232 (0.171 to 0.267) |
| Small tree | inputs-5 + new | 0.472 (0.420 to 0.535) | 0.445 (0.250 to 0.600) | 0.224 (0.162 to 0.286) |
| Logistic regression | inputs-4 + risk | 0.570 (0.502 to 0.619) | 0.440 (0.300 to 0.500) | 0.145 (0.105 to 0.190) |
| Logistic regression | inputs-5 + risk | 0.581 (0.490 to 0.632) | 0.505 (0.350 to 0.600) | 0.150 (0.105 to 0.181) |
| Logistic regression | inputs-5 + new + risk | 0.576 (0.487 to 0.653) | 0.460 (0.300 to 0.550) | 0.132 (0.076 to 0.171) |
| Small tree | inputs-4 + risk | 0.492 (0.429 to 0.532) | 0.440 (0.300 to 0.550) | 0.238 (0.152 to 0.286) |
| Small tree | inputs-5 + risk | 0.479 (0.432 to 0.536) | 0.440 (0.300 to 0.600) | 0.231 (0.171 to 0.276) |
| Small tree | inputs-5 + new + risk | 0.468 (0.390 to 0.524) | 0.430 (0.200 to 0.600) | 0.220 (0.143 to 0.286) |

For reference, v4 model-only scored 0.465, 0.050 and 0.019 on inputs-4.

### Repeat-by-repeat change

Mean change over the 10 repeats, and how many went up or down. For false alarms, down is better. These average the five folds within each repeat, so they can differ slightly from the table above.

| Model | Comparison | Balanced accuracy | Pathological recall | False pathological alarms |
| --- | --- | --- | --- | --- |
| Logistic regression | inputs-5 vs inputs-4 | +0.013 (up 7, down 3) | +0.040 (up 6, down 2) | -0.010 (up 3, down 6) |
| Logistic regression | inputs-5 + new vs inputs-5 | -0.003 (up 5, down 5) | -0.040 (up 4, down 6) | -0.023 (up 1, down 9) |
| Logistic regression | inputs-5 + new vs inputs-4 | +0.010 (up 5, down 5) | +0.000 (up 5, down 4) | -0.032 (up 0, down 8) |
| Small tree | inputs-5 vs inputs-4 | -0.015 (up 4, down 6) | -0.015 (up 2, down 4) | -0.007 (up 4, down 5) |
| Small tree | inputs-5 + new vs inputs-5 | -0.005 (up 5, down 5) | +0.010 (up 5, down 4) | -0.009 (up 5, down 5) |
| Small tree | inputs-5 + new vs inputs-4 | -0.020 (up 4, down 6) | -0.005 (up 5, down 4) | -0.015 (up 4, down 4) |
| Logistic regression | inputs-5 + risk vs inputs-4 + risk | +0.010 (up 8, down 2) | +0.065 (up 9, down 1) | +0.005 (up 6, down 3) |
| Logistic regression | inputs-5 + new + risk vs inputs-5 + risk | -0.005 (up 4, down 6) | -0.045 (up 2, down 5) | -0.017 (up 1, down 6) |
| Logistic regression | inputs-5 + new + risk vs inputs-4 + risk | +0.005 (up 6, down 4) | +0.020 (up 6, down 3) | -0.012 (up 2, down 5) |
| Small tree | inputs-5 + risk vs inputs-4 + risk | -0.012 (up 4, down 6) | +0.000 (up 3, down 3) | -0.007 (up 4, down 6) |
| Small tree | inputs-5 + new + risk vs inputs-5 + risk | -0.012 (up 4, down 6) | -0.010 (up 5, down 4) | -0.011 (up 4, down 5) |
| Small tree | inputs-5 + new + risk vs inputs-4 + risk | -0.023 (up 5, down 5) | -0.010 (up 6, down 4) | -0.018 (up 2, down 5) |

### What this shows

- **Inputs-5, logistic regression:** slightly better on balanced accuracy and pathological recall, with and without the risk score.
- **Inputs-5, small tree:** worse on balanced accuracy, and no better on recall.
- **New features:** lower balanced accuracy than inputs-5 alone in all four comparisons. For logistic regression they cut false alarms but also lose pathological recall.
- **No clear winner.** The differences are small next to the spread across repeats. The repeats reuse the same 125 records, so up and down counts are not independent evidence, and no significance test was run. With 20 pathological records, one record is 0.05 of recall.

Inputs-5 is worth keeping because it is more correct, not because it scores better. The new features have not earned a place.

## Still open

- A brief spike can split one long deceleration into several. This could hide prolonged decelerations. I have not confirmed it as a bug, so nothing was changed.
- No clinician has checked the seven verdicts.
