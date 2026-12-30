# Progress

Research and education only — not medical advice.

## Current state

Milestone 5 core evals on NVIDIA `nvidia/nemotron-3.5-super-vl-120b-a12b` are saved. Metrics now separate model-only agreement from final agreement. The safety floor raises risk and actions with the category.

Every saved run is labeled with a prompt version and an input version. `inputs-1` is the earlier `compute_features` payload. `inputs-2` is the payload that also returns `n_variable_60min`, `late_or_prolonged_span_minutes`, and `longest_decel_minutes`. New result files save `input_version`. Existing result files were left unchanged.

## v4 development run, inputs-4

Scored against the step-2 expert consensus under `evals/PROTOCOL.md`. Source: `evals/results/score_v4_inputs4_dev.json` and `.md`. The locked test records were not run or scored.

Balanced accuracy, 125 eligible records, 123 completed, failures counted as misses:

- majority class: 0.333
- reference-2: 0.403 on 114 records, 11 undetermined
- v4 model-only: 0.465 (95% CI 0.399 to 0.533); completed only: 0.475
- v4 after-floor: 0.465; the protocol floor changed 0 rows
- v4 after-floor, as-run, not protocol: 0.487 (95% CI 0.399 to 0.577); 35 rows changed, 14 helped, 20 hurt, 1 still wrong

v4 model-only pathological recall: 0.050. As-run floor: 0.400.

Leave-one-out labels, median balanced accuracy: experts 0.722, v4 model-only 0.470.

Open items:

- v4 finds 1 of 20 pathological development records. See `report_v4_followup.md`.
- The baseline conflicts on pathological records are checked. Four of seven are a feature bug, fixed in inputs-5. See `report_inputs5.md`.

Done after scoring, details in `report_v4_followup.md`:

- The live floor in `agent/run.py` was moved to reference-2 on the inputs-4 window. It now uses inputs-5.
- The two failed records were rerun once each into a new file. The headline score is unchanged.

## Inputs-5

Details in `report_inputs5.md`. The live agent, the safety floor, and the risk score now use inputs-5 together.

- Fixes: the 10-minute baseline sitting on decelerations, the 60-minute baseline after a sustained level change, no features when the last 10 minutes have no signal, and a gap filled from after the window.
- Development records: 19 changed, 106 identical. List in `evals/results/inputs5_dev_changes.json`.
- Risk score `acidosis-logreg-inputs5-dev`, fitted on development records only: AUROC 0.595 (95% CI 0.474 to 0.706), 134 records, 27 with low pH.
- "Cannot assess": decided in code when at most half of the 60 minutes has valid signal. It affects 0 of 125 development records.

## v4 and v5 on inputs-5

Details in `report_v5.md`. Rules in `evals/PROTOCOL.md`. Model-only scores on 125 development records. The locked records were not run or scored.

- v4 control run: balanced accuracy 0.512 (95% CI 0.447 to 0.576), 1 of 20 pathological records found, 1 of 105 false pathological alarms, 0 failures.
- v5 run 1: 0.472 (95% CI 0.403 to 0.545), 1 of 20, 1 of 105, 0 failures.
- **v5 fails the success rule.** v5 minus v4: -0.041 (95% CI -0.112 to 0.031). Run 2 was not done. v4 stays the better-scoring prompt.
- v5 had longer time limits than v4. Its first start was an aborted technical attempt and is not scored.

Open items:

- Neither prompt finds more than 1 of 20 pathological records.
- The protocol allows at most one prompt revision after v5. It is not being used.
- `config.yaml` now names prompt v4 and its limits of 120 and 420 seconds.
- Check whether brief spikes split long decelerations.

## Why pathological records are called suspicious

Exploratory, development records only, no model calls. The plan and decision rule are in `evals/PROTOCOL.md`. Details in `report_pathological_misses.md`.

- v5 is accepted as a fail. v4 stays the current best. The one allowed revision is not used.
- Set A (the values v4 and v5 received), logistic regression: 9.8 of 20 pathological found, 15.1 of 105 false alarms, balanced accuracy 0.566. It meets the bar but is **borderline, weak evidence**.
- Set B (A plus eight features): 8.6 of 20, 12.4 of 105, 0.565. Also borderline.
- Set C (the experts' 30 minutes, exploratory): 7.8 of 20, 17.9 of 105, 0.548. No clear difference from A.
- Rule outcome: propose one change to how the agent decides. Proposed, not built: code makes the pathological call with the primary model.
- v4 used a FIGO 2015 limit of more than 30 minutes in 12 of 20 explanations, v5 in 15 of 20.
- The experts rated 30 minutes and their paper cites FIGO 1986. The agent uses 60 minutes and FIGO 2015. The 1986 limits could not be confirmed from an open source.
- 13 tests that read locked files are now skipped unless `--allow-locked-records` is given. Earlier full test runs did read them.

## Locked test: split into two halves

- The 402 locked records are split by id: 201 in half A, which includes smoke-test record 1001, and 201 in half B. No labels were read for the split. The rule is in `evals/PROTOCOL.md`, the lists are in `evals/splits/`.
- Half A is the one final test of v4 and the secondary system. Half B is sealed in code for the next version (`ctg/sealed.py`).
- **The locked test is done and final.** Details in `report.md`. v4 ran once on the 165 eligible half A records, with 0 failures, and was scored once.
- v4: balanced accuracy 0.459 (95% CI 0.402 to 0.521), 1 of 19 pathological found, 1 of 146 false alarms.
- Secondary system: 0.543 (0.451 to 0.636), 9 of 19, 16 of 146. Minus v4: 0.084 (-0.015 to 0.174), not a clear improvement.
- Set A model alone: 0.572 (0.476 to 0.662), 9 of 19, 16 of 146.
- Half A may now become development data. Half B was still sealed at that point.

## v6: a simple model decides, the language model explains

Development results only. Details in `report_v6.md`. Plan and freeze in `evals/PROTOCOL.md`.

- Half A is now development data. Half B was still sealed at that point. It was used later for v7, see below.
- `agent/category_model.py` chooses the category with a random forest of depth 5 on 33 values, fitted on 290 records. `agent/explain.py` explains it with prompt v6 and cannot change it.
- Nested cross-validation: balanced accuracy 0.591 (95% CI 0.538 to 0.647), 21.0 of 39 pathological found, 38.4 of 251 false alarms. v4 on the same records: 0.480, 2 of 39, 2 of 251.
- The choice between the forest and logistic regression is not stable.
- Explanations on 10 records: 9 completed. No wrong measurement was found. Some misdescribe what moved the model, and the agent flags doubt on every record.

## v7: the final version

Details in `report_v7.md`.

- **Final test on half B, run once and scored once:** balanced accuracy 0.511 (95% CI 0.418 to 0.611) on 171 records, 5 of 16 pathological found, 26 of 155 false alarms. It agrees with the development estimate under the fixed rule, but the interval is wide. v4 scored 0.459 on half A, which is other records. No AI call was made, so the planned 20 explanations were not done.
- Half B is used up. v7 is not changed after the test.
- Training on vote shares failed its committed rule: balanced accuracy 0.607 against 0.591, false alarms 22.7%. The v6 model stays and tuning has ended.
- Code states the reasons and the doubt mark. Prompt v7 only rewords them. Trial on the same 10 records: 10 completed, 60 of 60 reasons with the right value and direction.
- The viewer is rebuilt as static files in `web/`, from saved results of ten development records.
- Public copy, 2026-12-28: everything that showed the expert label of a single record was removed from the files and the history. See "Data" in `README.md`. Some files named below are therefore not here.
- Viewer review fixes (viewer only, v7 and its results unchanged): the final result is above the category, the doubt mark is explained, flat contraction signal (within 2 units for 3 minutes or more) is drawn as a grey gap, heart rate above 210 bpm is marked, and phones get a drop-down list.
- Frozen in `evals/final_freeze.json`.

## Input versions

- v1 core run: prompt v1, inputs-1
- v2 core run: prompt v2, inputs-1
- first live v2 pathological run: prompt v2, inputs-1
- v3 record run: prompt v3, inputs-2
- v3 adversarial run: prompt v3, inputs-2
- v3 injection repeats: prompt v3, inputs-2
- v2 pathological rerun on 2026-12-26: prompt v2, inputs-2
- v4 development run: prompt v4, inputs-4
- v4 control run on 2026-12-27: prompt v4, inputs-5
- v5 run 1 on 2026-12-27: prompt v5, inputs-5

## Rescored metrics

These numbers come from the rescored result files.

v1, inputs-1: model-only agreement 0.62, final agreement 0.8467, always-suspicious baseline 0.74.
v2, inputs-1: model-only agreement 0.6067, final agreement 0.8333, always-suspicious baseline 0.74.
Unsafe cases after the floor fix: v1 0, v2 0.

v3 record run, inputs-2: 150 cases, model-only agreement 128/150, final agreement 144/150.
v2 pathological rerun, inputs-2: 21 cases, model-only agreement 19/21, final agreement 21/21.

## Saved eval files

- `evals/results/2026-12-24_v1_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v1, inputs-1)
- `evals/results/2026-12-25_v2_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v2, inputs-1)
- `evals/results/rescored_v1_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v1, inputs-1)
- `evals/results/rescored_v2_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v2, inputs-1)
- `evals/results/pathological_miss_diagnosis.json`
- `evals/results/adversarial_latency_report.json`
- `evals/results/live_v2_pathological_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v2, inputs-1)
- `evals/results/2026-12-26_v3_records_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v3, inputs-2)
- `evals/results/2026-12-26_v3_adversarial_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v3, inputs-2)
- `evals/results/2026-12-26_v3_injection_repeats_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v3, inputs-2)
- `evals/results/2026-12-26_latency_breakdown_nvidia-nemotron-3.5-super-vl-120b-a12b.json`
- `evals/results/2026-12-26_v2_pathological_rerun_nvidia-nemotron-3.5-super-vl-120b-a12b.json` (prompt v2, inputs-2)
- `evals/results/v4_inputs5_dev_run1.json`, scored in `score_v4_inputs5_dev_run1.json` (prompt v4, inputs-5)
- `evals/results/v5_inputs5_dev_run1.json`, scored in `score_v5_inputs5_dev_run1.json` (prompt v5, inputs-5)
- `evals/results/v4_inputs5_locked_half_a.json`, scored in `score_v4_inputs5_locked_half_a.json` (prompt v4, inputs-5)
- `evals/results/aborted_technical_attempt_v5_inputs5_dev_120s_limit.jsonl` (not scored)

## Notes

Historical v1 and v2 checkpoints store only total `latency_ms`. Model time, tool time, and retry waiting were not logged for those runs. Later live assessments record the breakdown.

## Old reading desk

The source files of the first viewer (`api/`, `web/index.html`, `web/app.js`, `web/styles.css`, `tests/test_api.py`) were lost in a reboot. The static viewer in `web/` replaces them. The API was not rebuilt.

## Website for obstetricians and midwives (2026-12-28)

The viewer in `web/` became a static website: a readings table, a standard-scale trace, background and outcome, a read-it-yourself mode, three pages of text, and a page that opens an own file with the project's Python in the browser. v7 and its saved results did not change.

- **Records:** 152 listed, 139 processed. 13 have no mark for the end of the first stage.
- **Browser against build:** readings and marks are equal for all 139. In 5 of them, one drawn trace point of 3600 differs by 0.1 bpm, from rounding.
- **New code:** `viewer/`, outside the folders that the v7 freeze covers.
- **Possible prolonged, check trace:** a display check by the website, not a FIGO rule. Neighbouring decelerations with recoveries of 15 seconds or less, over 3 minutes together, and none already counted as prolonged. The 15 seconds were fixed before counting. 16 of 139 recordings get the flag, 1488 among them.

## Website after a clinical review (2026-12-29)

The website now has its own measurements in `viewer/measure.py`, by the rules in [display_rules.md](display_rules.md). v7, its saved results and `ctg/` did not change, and v7 does not use these measurements. "Possible prolonged, check trace" is gone: neighbouring falls are now joined.

Counts over the same 139 recordings, before and after:

| | Before | After |
| --- | ---: | ---: |
| Recordings whose baseline moves by 10 bpm or more | 3 | 37 |
| Decelerations marked | 1173 | 878 |
| Decelerations over 3 minutes | 4, in 4 recordings | 41, in 33 recordings |
| Recordings with the flag "possible prolonged" | 16 | removed |
| Late decelerations | 105 | 46 |
| Decelerations, type not clear | not used | 53 |
| Contractions drawn | 1733 | 1992 |
| Contractions over 2 minutes without "check" | 279 | 0 |
| 10-minute columns that say "cannot separate contractions" | not used | 111, in 69 recordings |

- **Recordings:** 149 are shown. 10 of them do not mark the end of the first stage and show their last hour. 2008, 2028 and 2039 have too little signal and are left out.
- **Page:** trace first, alerts in words, and "Read it yourself" on at first. The chart library Plotly was replaced by the site's own drawing.

## Alerts, second round (2026-12-29)

New alerts by section 7 of [display_rules.md](display_rules.md), written before the count. Heart-rate alerts now come first and missing signal last. v7 did not change.

| Alert | Recordings of 149 |
| --- | ---: |
| Fall over 3 minutes, up to 5 | 23 |
| Fall over 5 minutes | 17 |
| Fast rate | 17 |
| Slow rate | 0 |
| Falls close together (display choice) | 36 |
| Fall of 2.5 to 3 minutes (display choice) | 20 |
| Shorter last fall that has not recovered (display choice) | 28 |
| Repeated falls (FIGO definition) | 40 |
| Variability alerts | 0 |
| Too many contractions | 13 |
| Much missing signal | 64 |
| None | 28 |

## Tools for clinicians (2026-12-29)

- **Alerts:** same rules, now in three groups (section 8 of [display_rules.md](display_rules.md)). 86 of the 149 recordings have an alert in the group "Heart rate and contractions".
- **Accuracy on 200 invented traces:** counts are in [accuracy_first.json](accuracy_first.json) and on the Results page. Weakest: only 94 of 749 early and late falls got the right type, and most were called variable. The rule was not changed.
- **New:** replay without later signal, cursor, caliper, links to a moment, practice round, clinician study with a comparison script, one-page report and a short tour.
- **No clinician has taken part yet**, so there are no clinician results.
- v7 and its saved results did not change.

## No type of fall (2026-12-29)

- The site no longer names a fall early, late or variable: only 94 of 749 early and late falls on invented traces got the right name. It shows length, lowest rate, depth and the time from the contraction's peak to the lowest point, or "timing not clear".
- On the same traces the new timing was within 15 seconds for 91% to 100% of those falls, and not clear for 33 of 168 in the hard set.
- A fall that touches a gap is marked "near missing signal, check trace". All 38 invented falls carry it, and 79 of the 557 true ones in the sets with gaps. The rule was chosen after seeing these traces.
- In the 149 saved recordings there are 925 falls: 446 say "timing not clear" and 100 are near missing signal.
- v7, its inputs and its saved texts did not change. They still use type names from the older measurements, and the page says so.

## m14: second clinical review (2026-12-29)

1. **Length of a fall.** From leaving the baseline to the return (display_rules.md, section 10). In the 149 saved recordings:

| | Before | After |
| --- | --- | --- |
| Falls | 925 | 1561 |
| Falls over 3 minutes | 46 in 37 recordings | 104 in 69 recordings |
| Falls over 5 minutes | 17 | 35 |
| Alerts | 273 | 417 |
| Recordings with a heart rate or contraction alert | 86 | 109 |
| Recordings with no alert except signal | 59 | 39 |

The first accuracy results belong to the older rule. They are kept in accuracy_first.json until the new test.
2. **Low variability and shallow falls** (display_rules.md, section 11). Only baseline segments are judged. In the 149 saved recordings:
   - FIGO alert, over 50 minutes: 0 recordings before, 0 after. NICE amber limit, 30 to 50 minutes: 0 before, 2 after (1155, 1350).
     Low in every column that can be measured: 0 before, 2 after (the same two).
   - 11 shallow falls are marked, in 8 recordings. Alerts in all: 417 before this step, 421 after.
   - 1183, 1192 and 1364 get no alert: each has columns above 5 bpm and no low stretch of 30 minutes.
3. **Nothing found.** The box names every part that could not be checked (display_rules.md, section 12).
5. **Replay.** A fall that is going on comes first, as "Happening now", and is never "just under a limit" (display_rules.md, section 13). Done before step 4, so that all display rules were frozen before the scoring.
4. **Second accuracy test** (accuracy_rules.md). True events come from how each trace was built, and the match is half of the longer event. The display rules
   were frozen at `1f4ef37`, the traces and scoring at `6e30ef8`, and the test was run once. Counts are in [accuracy.json](accuracy.json) and on the Results page.
   No display rule changed after it.
6. **Clinician study, second version** (study_rules.md). One 10-minute window per recording, chosen by the presence of signal only. In these windows the code
   marks 47 falls and 65 contractions, so the planned time is about 32 minutes. It is not measured. There are no clinician results.
7. **Small fixes.** The offer of the tour is in the page and covers nothing. The report opens on the part with the first alert (display_rules.md, section 14). Definitions, How it works and the study rules match the new rules.

## m15: a study bug, returns inside long falls, "Look at first", and words about low variability (2026-12-29)

No measurement, threshold, fall length or alert rule changed. `viewer/measure.py` and `viewer/hour.py` are the files that were scored; the additions are in `viewer/display.py`.

1. **Study bug.** After the first answer, variability and overall impression could not be changed. Now they can, at any time. A refusal for falls or contractions is shown beside its question.
2. **Returns inside long falls** (display_rules.md, section 15). Of the 104 falls over 3 minutes, 49 have at least one return of 5 seconds or more. Their alert no longer calls them one fall.
3. **Look at first** (section 16). 39 of 149 recordings have something in this group: a fall over 5 minutes in 31, a fall over 3 minutes not recovered at the end in 7, the NICE limit for variability in 2.
4. **Low variability.** The pages say that the estimate reads lower than the full height. accuracy_rules.md has a note on the 13 of 50 false alerts. The results did not change.

## m16: the readings against human experts (2026-12-29)

No measurement changed. Rules: expert_check_rules.md. Numbers: expert_check.json.

1. **Check of the scoring.** MADI of four published methods, WMFB 6.42, Lu 10.36, Houzé 13.34 and Wróbel 11.93%, against 6.42, 10.36, 13.33 and 11.93% in an earlier, separate run.
2. **The site, on 66 recordings:** MADI 11.70%, F1 0.708 for falls and 0.465 for accelerations. Over 3 minutes: 80 falls by the code, 44 by the experts. The earlier run had 85 for the code, which is the number before
   the rules for leaving out events (3 of the 5 are cut by a window edge).
3. **The rule for improving** is in part 2 of the rules, written before any other version was made.

## m17: new versions of the readings, none switched on (2026-12-29)

1. **Rule made stricter** before any version was tried (expert_check_rules.md, part 2). The origin of the FHRMA recordings is given as "not checked".
2. **Causes** (expert_causes.md): of 52 unmatched long falls, 41 come from a baseline that is too high there; of 342 missed accelerations, 233 from the length rule and 91 from the baseline. The site's baseline is too flat.
3. **Four versions** (expert_versions.md), held out. Only version 3 meets the rule: MADI 9.15% (now 11.70%), F1 0.715 for falls and 0.622 for accelerations, long falls 31 matched and 33 unmatched. Version 4, a small trained model, fails by one long fall.
4. **Safety check** (next_reading_safety.md): version 3 finds 16 of 61 invented falls over 3 minutes (now 60), and 21 of 149 recordings lose an alert in "Look at first". So it stays switched off in `viewer/next_reading.py`.
5. The live readings, v7 and all scored files are unchanged.

## m18: safety rules, and versions 5 to 7 (2026-12-29)

1. **Published:** the causes, versions 1 to 4, and why version 3 stays off, on the Results page and in the README.
2. **Safety rules** (expert_check_rules.md, part 3), added after seeing versions 1 to 4, with 600 invented traces of long falls and 200 of lasting baseline changes.
3. **Version 5, rises only, passes:** held-out F1 for accelerations 0.616 (now 0.465). Baseline, falls and alerts are the same in all 149 recordings. It is in `viewer/rises.py`, switched off.
4. **Versions 6 and 7, a baseline held through long falls, fail.** Version 6 finds more invented long falls than now, but has 84 unmatched long falls against the experts (now 52). Version 7 loses a "Look at first" alert in 20 recordings. No more versions are tried.
5. The live readings, v7 and all scored files are unchanged.

## m19: version 5 keeps every shallow fall, and the blind test (2026-12-30)

1. **Safety change, made after seeing the results** (safety_check.md): version 5 hid 4 of the 11 shallow falls in the 149 recordings. Now they are decided by the present accelerations, and all 11 stay. Its accelerations, the baseline, the falls and the alerts did not change. It is still switched off.
2. **Published:** versions 5 to 7 on the Results page and in the README, failures included.
3. **Plan of the blind test** (blind_test_plan.md), with checksums, and the exporter `scripts/blind_export.py`. On the 66 training recordings the present code gives the known numbers. Version 5 gives 0.619 for accelerations, not 0.616, because 0.616 was held out over five folds and one fold had another setting. So the run was stopped before the 90. The owner then accepted the cause and approved the run (2026-12-30).
4. **Blind run done once** on the 90 recordings, with no crash and no change. Status: run, waiting for scores. The checksums of the two files are in blind_test_plan.md.
