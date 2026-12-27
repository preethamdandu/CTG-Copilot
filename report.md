# v4 development run: follow-up report

Research and education only — not medical advice. Development records only. No locked record was run through a model or scored.

## Summary

- The record-id bug changed nothing in the 123 completed rows.
- The headline stays **0.465** balanced accuracy, model-only, on 125 records.
- v4 calls 1 of 20 pathological records pathological. In its stated reasons, most of the others have concerning features that fall short of a FIGO duration or repetition threshold.
- Simple models on the same inputs find more of them (0.440 recall for logistic regression against 0.050 for v4), with more false alarms (0.145 against 0.019).
- The live agent now uses the protocol floor. On this run that floor changes no row.

## 1. Impact of the record-id bug

**Affected records: none.** All 518 tool results sent in the 123 completed rows were checked. 513 succeeded, and each equals a payload rebuilt with the correct id replacement. The other 5 were error messages.

The bug was only in the check that runs before a record starts. It could stop a record, but its output was never sent.

The check also showed that 3 completed rows never received any features, because the last 10 minutes had no usable heart-rate signal. They remain in the score.

## 2. Payload guard checks

- **Record 2015:** this had not been done, and it exposed a bug. For record 2015 the guard read `FIGO-2015-...` and `FIGO 2015` as a leaked record id. A failing test was added first, then the fix. A real use of id 2015 is still caught.
- **336 locked records, build-only:** leak guard pass 336, fail 0, both before and after the fix. All payloads built without a tool error: pass 332, fail 4.

## 3. Live safety floor

The live agent now uses reference-2 on the inputs-4 window, and `undetermined` leaves the category unchanged. Five new checks failed before the change and pass after it. The saved scores still reproduce exactly.

A record with no `Pos. II.st.` now raises an error instead of getting a floor from the older window. The protocol already excludes those records.

## 4. Reruns of the two failed records

One attempt each, with the same model, prompt v4 and settings. The only code differences are the fixed preflight check, the guard's year fix and the protocol floor. The original failed rows are unchanged.

| Records | Result | Elapsed seconds | Model calls |
| --- | --- | --- | --- |
| 2 | both completed | 96.4 and 79.2 | 3 each |

| Score, 125 records | Balanced accuracy | 95% CI | Suspicious recall | Pathological recall |
| --- | --- | --- | --- | --- |
| **Headline: original run, failures as misses** | **0.465** | 0.399 to 0.533 | 0.793 | 0.050 |
| Separate: with reruns, model-only | 0.477 | 0.410 to 0.548 | 0.828 | 0.050 |
| Separate: with reruns, after-floor | 0.477 | 0.410 to 0.548 | 0.828 | 0.050 |

The reruns happened after the run was scored, so they do not replace the headline. The original time-out failure is consistent with the 420-second timeout, but that is unproven: its elapsed time was not saved, and the rerun cannot show what happened the first time.

## 5. Where v4 misses pathological records

Model-only, 123 completed records. The two failures are not in the table.

| Consensus | Predicted normal | Predicted suspicious | Predicted pathological |
| --- | --- | --- | --- |
| normal | 26 | 21 | 0 |
| suspicious | 8 | 46 | 2 |
| pathological | 1 | 18 | 1 |

The 20 pathological records. "Main reason" is a short paraphrase of v4's own explanation. Features are the values v4 was sent.

The table with one row per record is not in the public copy, because it showed expert labels.

What stands out:

- **The coded rules miss them too.** Reference-2 labels these 20 as 12 suspicious, 4 undetermined, 4 normal, and none as pathological. By its own explanations, v4 is largely applying the written thresholds: it found one met in one record and none in the other 19, which the experts still called pathological.
- **The two baselines often conflict.** The 10-minute and 60-minute baselines differ by more than 20 bpm in 7 of the 20. This could be a real change or a baseline-estimation problem. It has not been checked against the traces.

## 6. Feature ceiling

A ceiling on the 25 `compute_features` fields was already saved, before v4 was scored. v4 also received the risk score on every completed record, so a second version adds it. The models and settings are the ones already fixed: 5 folds, 10 repeats, seed 0, balanced class weights, tree depth 3 with at least 5 records per leaf. Imputation, scaling and fitting are inside the folds. The saved result reproduced exactly.

All rows cover the same 125 records. Model values are the mean over 10 repeats, with the lowest and highest repeat in brackets.

| Predictor | Balanced accuracy | Pathological recall | False pathological alarms |
| --- | --- | --- | --- |
| **v4 model-only** | 0.465 (95% CI 0.399 to 0.533) | 0.050 | 0.019 |
| Logistic regression, 25 features | 0.561 (0.518 to 0.603) | 0.460 (0.350 to 0.550) | 0.155 (0.124 to 0.190) |
| Small tree, 25 features | 0.494 (0.439 to 0.532) | 0.450 (0.300 to 0.550) | 0.239 (0.152 to 0.295) |
| Logistic regression, 25 features + risk score | 0.570 (0.502 to 0.619) | 0.440 (0.300 to 0.500) | 0.145 (0.105 to 0.190) |
| Small tree, 25 features + risk score | 0.492 (0.429 to 0.532) | 0.440 (0.300 to 0.550) | 0.238 (0.152 to 0.286) |

How to read this:

- The inputs carry some signal about pathological records that v4 does not use. They still miss more than half of them on average, so the features are a limit as well.
- The brackets are not confidence intervals. They show variation between fold splits only, and no significance test was run. With 20 pathological records, one record is 0.05 of recall.
- These models trained on expert labels from the other folds. v4 did not, so this shows what the inputs can support, not a like-for-like contest.
- The risk score was fitted to pH outside these folds, though never on expert labels. The 25-feature rows have no such exception.
- 13 completed rows also requested `get_record`, which adds a few header fields. Those are left out because most rows never saw them.

## Files

- `evals/results/score_v4_inputs4_dev.json`: headline scores, unchanged
- `evals/results/2026-12-26_v4_inputs4_dev_rerun_failed_nvidia-nemotron-3.5-super-vl-120b-a12b.json`: reruns with elapsed time
- `evals/results/feature_ceiling_dev_inputs4.json` and `feature_ceiling_dev_v4_inputs.json`: feature ceilings
