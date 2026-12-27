# v5 against v4 on inputs-5

Research and education only — not medical advice. Development records only. No locked record was run or scored. The previous report is in `report_inputs5.md`.

## Result: v5 fails

| Committed condition | v5 run 1 | Result |
| --- | --- | --- |
| Balanced accuracy above v4 (0.512) | 0.472 | **not met** |
| At least 8 of 20 pathological records found | 1 of 20 | **not met** |
| At most 15% false pathological alarms | 1 of 105 | met |

v5 does not replace v4. Run 2 was not done and the prompt was not revised.

The paired difference, v5 minus v4, is -0.041 (95% interval -0.112 to 0.031). It includes zero, so the difference itself is inconclusive. v5 still fails the rule, and it had longer time limits than v4.

## v5 run 1 beside v4

Model-only scores on all 125 eligible development records.

| | v4 | v5 run 1 |
| --- | --- | --- |
| Balanced accuracy | 0.512 | 0.472 |
| 95% interval | 0.447 to 0.576 | 0.403 to 0.545 |
| Recall, normal | 0.660 (0.507 to 0.791) | 0.745 (0.597 to 0.861) |
| Recall, suspicious | 0.828 (0.706 to 0.914) | 0.621 (0.484 to 0.745) |
| Recall, pathological | 0.050 (0.001 to 0.249) | 0.050 (0.001 to 0.249) |
| Pathological records found | 1 of 20 | 1 of 20 |
| False pathological alarms | 1 of 105 | 1 of 105 |
| Failures | 0 | 0 |
| Cannot assess | 0 | 0 |
| First answer not valid, fixed by the built-in retry | 0 | 23 |
| Median time per record | 59.0 s | 205.8 s |
| Time limits, request / record | 120 / 420 s | 360 / 1200 s |

Recall intervals are exact 95% intervals.

v5 run 1:

| Expert consensus | n | normal | suspicious | pathological | no answer |
| --- | --- | --- | --- | --- | --- |
| normal | 47 | 35 | 12 | 0 | 0 |
| suspicious | 58 | 21 | 36 | 1 | 0 |
| pathological | 20 | 1 | 18 | 1 | 0 |

v5 called more records normal than v4 did: 57 against 41. That helped the normal class and cost more in the suspicious class. The 18 pathological records called suspicious are as many as in v4.

The safety floor changed 1 v5 row, a correct change. After the floor, balanced accuracy is 0.478. The rule uses the model-only score.

### Token-cap cut-offs

23 of 493 requests ended at the 16384-token cap, in 23 records. None of those records failed, so none counts as a miss for that reason. In each one the cut-off left an invalid first answer, and the built-in retry, which asks for the JSON alone, gave a valid one. So 23 scored answers came from that retry. v4 did not log finish reasons, so its number is unknown. 2 requests had a connection error and were retried.

### Evidence check

1714 evidence items: 1542 exact, 171 rounded, 1 mismatch. The mismatch rate is 0.06%. The one mismatch differs only in the last digit: `deceleration_share` in record 1488, 0.6666666666666667 against 0.6666666666666666. The check covers fields and values, not whether the reasoning about them is sound.

### Strict FIGO result against reference-2

They agree on 79 of 125 records, or 79 of the 112 where both gave a category.

| reference-2 | v5 normal | v5 suspicious | v5 pathological | v5 undetermined |
| --- | --- | --- | --- | --- |
| normal | 55 | 30 | 1 | 2 |
| suspicious | 2 | 24 | 0 | 0 |
| pathological | 0 | 0 | 0 | 0 |
| undetermined | 3 | 7 | 1 | 0 |

The largest disagreement is 30 records that reference-2 calls normal and v5's strict result calls suspicious.

## v5: aborted technical attempt

The first start of v5 used the same time limits as v4: 120 seconds per request and 420 seconds per record. It was stopped after three records. It is not scored and not part of run 1. No category from it was looked at.

| Record | Status | Time | Requests cut off at 120 s |
| --- | --- | --- | --- |
| 1004 | completed, valid, leak check passed | 295.7 s | 1 |
| 1007 | **failed** at the 420-second limit | 421.4 s | 3 |
| 1008 | completed, valid, leak check passed | 316.1 s | 1 |

The limits were then raised to 360 and 1200 seconds, because of timing alone. v4 was not rerun, so **v5 had more time than v4**. The rows are kept in `evals/results/aborted_technical_attempt_v5_inputs5_dev_120s_limit.jsonl`.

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

## Risk score

The score shown to both prompts was refitted on development records only. Out-of-fold results:

| | Records | Low pH | AUROC | 95% interval |
| --- | --- | --- | --- | --- |
| New score, development only | 134 | 27 | 0.595 | 0.474 to 0.706 |
| Old score, all its records, 369 of them locked | 506 | 98 | 0.633 | 0.571 to 0.692 |
| Old score, the same 134 development records | 134 | 27 | 0.578 | 0.443 to 0.697 |

The new interval includes 0.5, so the score may be no better than chance. The old score's result on 506 records was already reported before this work. No new locked score was calculated. The last row was calculated during this work and is not saved in a result file.

## What did not go to plan

- v5 needed longer time limits than v4. Its first start was set aside, as described above.
- v5 also reached the output-token cap in 23 records. The cap was left unchanged.
- The FIGO wording in v5 was checked against an author manuscript from April 2015, not the final journal version.
- The Mac was on battery again when run 1 was checked. Its log shows no sleep during the run, and all 125 records completed.

## Limits

- One run of v5. v5 changed several things at once, so the result cannot be traced to one of them.
- There are only 20 pathological records, so the recall intervals are wide.
- v5 was designed after seeing v4's errors on these same records.

Sources: `evals/results/score_v5_inputs5_dev_run1.json`, `evals/results/score_v4_inputs5_dev_run1.json`, `evals/results/risk_model_inputs5_dev.json`. The rule is in `evals/PROTOCOL.md`.
