# v4 control run on inputs-5

Research and education only — not medical advice. Development records only. No locked record was run or scored. The previous report is in `report_inputs5.md`.

## v4 on inputs-5, beside the original

Model-only scores on all 125 eligible development records. Failures count as misses.

| | Original, inputs-4 | Control, inputs-5 |
| --- | --- | --- |
| Balanced accuracy | 0.465 | 0.512 |
| 95% interval | 0.399 to 0.533 | 0.447 to 0.576 |
| Recall, normal | 0.553 (0.401 to 0.698) | 0.660 (0.507 to 0.791) |
| Recall, suspicious | 0.793 (0.666 to 0.888) | 0.828 (0.706 to 0.914) |
| Recall, pathological | 0.050 (0.001 to 0.249) | 0.050 (0.001 to 0.249) |
| Pathological records found | 1 of 20 | 1 of 20 |
| False pathological alarms | 2 of 105 | 1 of 105 |
| Failures | 2 | 0 |
| Cannot assess | rule did not exist | 0 |

Recall intervals are exact 95% intervals. The paired difference is 0.047 (95% interval -0.010 to 0.107). The interval includes zero, so the difference is inconclusive. The safety floor changed 0 rows.

Control run on inputs-5:

| Expert consensus | n | normal | suspicious | pathological | no answer |
| --- | --- | --- | --- | --- | --- |
| normal | 47 | 31 | 16 | 0 | 0 |
| suspicious | 58 | 9 | 48 | 1 | 0 |
| pathological | 20 | 1 | 18 | 1 | 0 |

Original run on inputs-4:

| Expert consensus | n | normal | suspicious | pathological | no answer |
| --- | --- | --- | --- | --- | --- |
| normal | 47 | 26 | 21 | 0 | 0 |
| suspicious | 58 | 8 | 46 | 2 | 2 |
| pathological | 20 | 1 | 18 | 1 | 0 |

### Category changes between the two v4 runs

| Expert consensus | Features identical: changed / records | Features changed: changed / records |
| --- | --- | --- |
| normal | 7 / 38 | 4 / 9 |
| suspicious | 7 / 51 | 1 / 5 |
| pathological | 0 / 15 | 0 / 5 |
| **All** | 14 / 104 | 5 / 19 |
| Became correct / became wrong | 8 / 6 | 4 / 1 |

- "Features identical" means the feature payload is the same and only the risk score and its tool description differ. The 14 changes mix the new score's effect with run-to-run variation. They are not a measure of randomness.
- The model writes its own guideline searches, so the guideline text it read can also differ between runs.
- Not compared: the two records that failed in the original run.

## v5: aborted technical attempt

The first start of v5 used the same time limits as v4: 120 seconds per request and 420 seconds per record. It was stopped after three records. It is not scored and not part of run 1. No category from it was looked at.

| Record | Status | Time | Requests cut off at 120 s |
| --- | --- | --- | --- |
| 1004 | completed, valid, leak check passed | 295.7 s | 1 |
| 1007 | **failed** at the 420-second limit | 421.4 s | 3 |
| 1008 | completed, valid, leak check passed | 316.1 s | 1 |

The limits were then raised to 360 and 1200 seconds, because of timing alone. v4 was not rerun, so **v5 had more time than v4**. The rows are kept in `evals/results/aborted_technical_attempt_v5_inputs5_dev_120s_limit.jsonl`.

Prompt v5 was frozen before the v4 scores were calculated. Source: `evals/results/score_v4_inputs5_dev_run1.json`.
