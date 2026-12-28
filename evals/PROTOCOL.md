# Evaluation protocol

Research and education only — not medical advice.

This protocol is fixed before any scoring on the expert labels. The locked test records are not scored under this protocol until a later decision.

## Label

The label is the step-2 expert consensus.

Step 2 is the 30-minute window beginning at most 30 minutes before the end of the first stage of labour. Consensus is a plurality vote of the experts. A tie is `no consensus` and is excluded. A record with `Pos. II.st. = -1` is excluded, because the stage-two position is missing and the annotation window cannot be placed.

Eligible records are the ones that remain after those two exclusions.

The 46 records with `Pos. II.st. = -1` are not exactly records 2001-2046. Four of those missing-position records are outside that block, and four records in 2001-2046 have a usable position. This protocol therefore does not treat the exclusion as a caesarean-only rule.

## Window

Inputs-4 computes every feature on the 60 minutes ending at `Pos. II.st.`. The short window is the last 10 minutes of that same span. Risk features and the trace summary use that same window. A deceleration is prolonged only after 3 minutes, matching `guidelines.yaml`.

Earlier input versions stay reproducible:

- inputs-1: the original payload, without the later 60-minute rule inputs
- inputs-2: the payload that added the 60-minute rule inputs, on the old end-of-recording window
- inputs-3: inputs-2 plus contraction count and deceleration share, still on the old window
- inputs-4: the inputs-3 fields, computed on the 60 minutes ending at `Pos. II.st.`

## Primary metric

Model-only balanced accuracy against the step-2 consensus. Balanced accuracy is the mean of the three class recalls.

The 95% interval is a bootstrap interval: 2000 resamples of the scored records, with replacement, seed 0. The interval is the 2.5 and 97.5 percentiles of the resampled balanced accuracy.

## Secondary metrics

- quadratic weighted kappa, with class order normal, suspicious, pathological
- 3x3 table of consensus versus prediction, as counts
- recall and precision for each class
- pathological recall and the pathological false-alarm rate
- the same metrics after the safety floor

The safety floor for this protocol uses reference-2 on the inputs-4 window. If reference-2 is `undetermined`, the floor does not change the model category.

Every reported classification metric is named model-only or after-floor.

## Baselines

- Majority class: always predict the most common eligible consensus class on the scored split.
- Reference-2 coded rules on the inputs-4 window. `undetermined` is counted separately and is not placed in the 3x3 table.

## Human benchmark

Each expert is scored against the consensus of the other experts on the same eligible records. The model is also scored against those same leave-one-out labels.

An expert vote is the expert's interpretable step-2 ratings collapsed to one class. Conflicting repeats give that expert no vote. A leave-one-out tie is not scored.

## What the model may see

The model may see the inputs-4 features, the out-of-fold research risk score, guideline text, and a trace summary of the same 60-minute window. It sees a neutral case id, not the CTU-UHB record number. It may not see `Pos. II.st.`, an expert label, umbilical artery pH, Apgar scores, blood gases, delivery outcome, or the coded reference label.

## Eligible records

Counts below come from the locked split files, the expert consensus table, and the header `Pos. II.st.` field.

Development, 150 records: 125 eligible. Normal 47, suspicious 58, pathological 20. Excluded: 12 ties, 11 missing `Pos. II.st.`, 2 both.

Test, 402 records: 336 eligible. Normal 144, suspicious 157, pathological 35. Excluded: 33 ties, 26 missing `Pos. II.st.`, 7 both. These test records stay locked and are not scored here.

## Split

The 150 records in `evals/splits/dev_record_ids.txt` are the development set. The 402 records in `evals/splits/test_record_ids.txt` stay locked. This protocol scores development records only.

## Addendum, 2026-12-26: failed rows and the floor in the v4 dev run

Added after the v4 development run finished and before any v4 score against the expert labels was computed.

Failed rows: an eligible record with no completed assessment stays in the denominator. It counts as a miss for its consensus class in balanced accuracy, recall, and the bootstrap. This is the headline score. The same metrics on completed records only are also reported. Quadratic weighted kappa and the 3x3 table use completed records only, with failures counted beside the table.

After-floor: the headline after-floor score recomputes the floor from the saved model category with reference-2 on the inputs-4 window, as this protocol already requires. The live run applied an older reference on the end-of-recording window. Its saved final categories are reported separately as `as-run, not protocol`.

## Addendum, 2026-12-26: locked records used in early design choices

Written before any locked test was run.

The locked set was not used to fit the final model, but some early design choices were made after seeing results that included it. What is known:

- Risk score. Every risk score before `acidosis-logreg-inputs5-dev` was fitted on locked records' traces and umbilical artery pH. The score used in the original v4 run was fitted on 137 development and 369 locked records. No expert labels were used, and each record's own score was out of fold. This was found and fixed before any locked test.
- Risk recipe. The recipe was changed from one 10-minute window and nine features to up to three windows plus entropy after a score on all 552 records, 402 of them locked. The final score goes back to the first recipe, with the inputs-5 calculations. It is fitted on development records only, with the same model settings and no tuning, and it is kept whatever its AUROC is. A record without the nine features gets no score, reported as missing.
- Contraction-signal limits: 30 usable minutes, 5 contractions, 30-second matching, and the flat-signal limits. They feed the contraction fields and the safety floor. They were committed together with label counts for all 552 records under other limits, and 7 of the 21 plots showed locked records. No reason for the values is recorded, so it is not known whether those results influenced them. They were committed before the expert labels were added. They are unchanged.
- Basic feature rules, such as the 20 bpm variability band. Their origin is not recorded. An influence from locked records cannot be ruled out.
- Locked record 1001 was run through an early agent in the five-record smoke test on 20 December 2026, before the split existed. It is also used as an example in unit tests.

Commitment for the final locked test: the main result is on all eligible locked records. A second result without record 1001 is reported beside it.

## Addendum, 2026-12-26: inputs-5 replaces inputs-4

Decided after seeing the v4 development results on inputs-4.

Reason: inputs-4 has confirmed bugs. The 10-minute baseline could sit on decelerations, the 60-minute baseline could miss a sustained level change, a record with no signal in the last 10 minutes lost all its features, and a gap at the window end could be filled from later signal. The change was made because the features are more accurate, not because a score improved. The feature ceiling did not clearly change.

- The live agent, the safety floor, and the risk score move to inputs-5 together. The window and the thresholds are the same as in inputs-4.
- The safety floor uses reference-2 on inputs-5. `undetermined` still changes nothing.
- The risk score is `acidosis-logreg-inputs5-dev`, described in the addendum above.
- The eight extra deceleration features in `evals/NEW_FEATURES.md` are not added.
- The model may see the inputs-5 features in place of the inputs-4 features. Every other limit on what it may see is unchanged.
- The original v4 score and its inputs-4 floor stay as reported.

## Addendum, 2026-12-26: cannot assess

Written before counting how many records it affects.

A record is `cannot assess` when at most half of the 60-minute window has valid heart-rate signal, that is 30 minutes or less. Gaps of up to 15 seconds are filled first, as in the features. Minutes that were never recorded count as missing. The code decides this before any tool or model call. It applies equally to every prompt version.

Reason for the limit: this protocol had no signal rule for the whole window, so the project's existing rule is used. `preprocess.min_valid_fraction` is 0.5 because the CTU-UHB inclusion rule asked for signal in more than half of each quality window. No label or score was used to choose it. Known beforehand: three development records with no signal in the last 10 minutes (1218, 1305, 1309) had more than half of the window valid, so this rule does not remove them.

- In the headline score it is a miss for the consensus class. It is never a pathological call, so it is never a pathological false alarm.
- It is not a failure, is not rerun, and does not count towards the stop after failures in a row.
- The number of affected records and the score on assessed records only are also reported.

## Addendum, 2026-12-26: success rule for prompt v5

Written before any model call on inputs-5 and before v5 was run.

The deciding score is model-only, on all 125 eligible development records. Failures and `cannot assess` count as misses.

v5 passes a run if all three hold:

1. Its balanced accuracy is higher than that of the v4 control run on inputs-5.
2. Its pathological recall is at least 8 of 20.
3. At most 15% of the 105 records with a non-pathological consensus are called pathological. Failures and `cannot assess` stay in the 105 and are not pathological calls.

If v5 passes its first full run, it is run a second time in full. It replaces v4 only if both runs pass. Both runs are compared with the same v4 control run. Both are reported, never only the better one.

Reported for each v5 run:

- the paired bootstrap 95% interval for v5 minus v4 in balanced accuracy: 2000 resamples of the 125 records, seed 0, the same resampled records for both, 2.5 and 97.5 percentiles
- the exact (Clopper-Pearson) 95% interval for the recall of each class

The word "improved" is used only if the paired interval is above zero in both runs. Otherwise the difference is reported as inconclusive, even if v5 replaces v4.

At most one revision is allowed after v5, under this same rule.

Limits: v5 was designed after seeing development errors, so a pass is not proof that it works on new patients. It says nothing about clinical safety. The locked test is run once, after everything is frozen.

## Addendum, 2026-12-27: prompt v5 frozen

Written after the v4 control run on inputs-5 finished and before any of its scores were calculated. v5 has not been run. It is not edited after this.

SHA-256:

- `agent/prompts/v5.md`: `b845521d94d9a060db458853316013063acf3f3689a56d79b3afa549c747ae81`
- `agent/schema_v5.py`: `45824b4810e6e3df4c3d1bdbee84c6ac5805219e7cd68856410f74f06ff76a9d`

Evidence check: after each v5 run, `evals/evidence_check.py` compares every evidence field and value with the tool results of that record. An item matches when the field was returned and its value is equal, or equal after rounding to the decimals the model wrote. A nonzero value written as 0 does not match. The mismatch count and rate are reported. They never change a category, cause a retry, or fail a row, and they are not part of the success rule.

## Addendum, 2026-12-27: longer time limits for prompt v5

Written after three v5 records had been run and before any v5 category or score was seen.

The time limit goes from 120 to 360 seconds per request, and from 420 to 1200 seconds per record. The reason is timing alone. Under the old limits, each of the first three v5 records had at least one request cut off at 120 seconds, and record 1007 failed at 420 seconds.

- The model, prompt, schema, inputs, output-token limit (16384 per request, reasoning included), and retry count are unchanged.
- v4 completed all 125 records under the shorter limits and is not rerun. So v5 had more time than v4.
- This is not the one allowed prompt revision. v5 stays frozen with the hashes above.
- The three rows are kept unchanged in `evals/results/aborted_technical_attempt_v5_inputs5_dev_120s_limit.jsonl`. They are an aborted technical attempt. They are not scored and not part of run 1.
- Run 1 starts again with all 125 records in a new file. Run 2, if earned, uses the same limits.
- A v5 run stops after 3 failures in a row or 5 in total. Failures still count as misses.

## Addendum, 2026-12-27: why pathological records are called suspicious

Written after seeing the v4 and v5 development results, so this work is **exploratory**. It explains errors already seen. It is not a test of a new method.

v5 failed and v4 stays the current best. v5 is not run again, no prompt is written, and the one allowed revision is not used. No model calls. Development records only: annotation rows are filtered to development ids as they are read, and no locked signal, header or label is used.

Known before this was written:

- The saved ceilings in `feature_ceiling_dev_inputs5.json` use the same models, folds and labels, with the older inputs-4 risk score. For logistic regression, inputs-5 with that score had pathological recall 0.505 and false alarms 0.150. With the eight features added it had 0.460 and 0.132. So the likely answers under the rule below are partly known, and the false-alarm rate for A is close to the limit.
- The published descriptions of the expert ratings had been read. They describe 30-minute windows, while the agent's summary covers 60 minutes. No comparison on the records had been computed.

Analyses:

1. Same view. Compare the time window and the signals the experts saw with what the agent receives. If the windows differ, stop and show the user before the analyses below.
2. Expert agreement. The vote split of each of the 20 pathological records, and each expert against the consensus of the others: balanced accuracy, pathological records found, false pathological alarms. Votes and ties follow the human benchmark above.
3. Is the information there. The models, settings, seed and folds of `evals/feature_ceiling.py`: 5 folds, 10 repeats, no tuning. Imputation and scaling are fitted inside the training folds. These models predict the most probable class and have no separate cut-off, so none is fitted.
   - A: the 25 `compute_features` values and `probability_acidosis` from `acidosis-logreg-inputs5-dev`. Every v4 and v5 record received these.
   - B: A plus the eight features in `evals/NEW_FEATURES.md`.
   - **Primary model: logistic regression.** The small tree is secondary and does not enter the rule.
   - Each repeat gives one out-of-fold answer per record. The result is the mean over the 10 repeats of pathological records found out of 20, false alarms out of 105, and balanced accuracy. The lowest and highest repeat are also shown.
   - 95% intervals: 2000 bootstrap resamples of the records, seed 0, taking the mean over repeats each time. They do not include the uncertainty from refitting the models.
   - Pathological against suspicious: the same models and settings on those 78 records only, reported separately. It does not enter the rule.
4. The 20 records, one row each: v4 and v5 answers, vote split, A and B answers as the number of repeats out of 10 that said pathological, signal loss, main feature values, and the main reason v4 and v5 gave. The reasons are then counted. My own trace readings are marked as not checked by a clinician.

Decision rule, for the primary model. The bar is a mean of at least 8 of 20 found and a mean of at most 15% of the 105 as false alarms (15.75 records).

- A meets it, whatever B does: the information is there but the agent is not using it. Propose one change to how the agent decides.
- Only B meets it: the agent is missing useful inputs. Propose adding those features.
- Neither meets it: recommend stopping development and taking v4 to the locked test, with its weakness on pathological records stated plainly.

Expert agreement is context and does not change the rule. The outcome is a proposal only. Nothing is built.

## Addendum, 2026-12-27: locked files opened by tests, window limits, and side check C

Written after the window mismatch was found and before expert agreement, sets A, B or C, or any reason count was computed. The primary model, sets A and B, and the decision rule above are unchanged.

### Locked files opened by the test suite

- The full test suite read locked record files. 11 tests open locked headers, signals or both. Some read all 552 records, including umbilical artery pH in the headers. Others run feature code or a mocked agent on locked record 1001.
- 2 more tests load older result files with rows for all 402 locked records. One of them recalculates the already published AUROC of the old risk score from its saved scores and pH labels. That is a score that includes locked records, although it gives no new number.
- Earlier full test runs did the same. The first such tests date from 20 December 2026, and no run excluded them.
- The tests did not read locked expert labels, and did not score anything against expert labels. Nothing from them was used in this analysis.
- Outside the tests, two things did touch files with locked expert labels. Earlier scripts loaded the whole annotation file before keeping development records. While this note was prepared, a script searched the saved result files for record ids, including the file with all consensus labels. It printed counts of ids only.
- From here on, tests that need locked files are skipped unless `--allow-locked-records` is given. They are reported as skipped, not passed.

### Known limits

- Window: the experts rated 30 minutes. The agent's summary covers 60 minutes ending at the same point.
- Guideline: the annotators' 2014 paper cites FIGO 1986. The agent uses FIGO 2015.

### Side check, set C (exploratory)

C is A recalculated on the experts' window, taken as the last 30 minutes before `Pos. II.st.`. The signal is cut to those 30 minutes first, then the inputs-5 code runs unchanged. Same primary model, settings, seed and folds. No tuning.

- Left out, with no replacement: `reduced_variability_minutes`, `increased_variability_minutes` and `late_or_prolonged_span_minutes`. They measure how long a pattern lasts against FIGO 2015 limits of more than 50, 30 and 30 minutes, which 30 minutes of signal cannot reach.
- So C has 23 values and A has 26. A difference between them mixes the shorter window with the three missing values.
- `probability_acidosis` keeps its saved value. It is based on the last 10 minutes, which lie inside both windows.
- Counts and minutes cover half the time, so they are smaller. The model is refitted, so this needs no adjustment.
- Reported: A and C side by side, and C minus A with a paired 95% interval from the same resampled records.
- C cannot change the result of the decision rule.

### Borderline results

The limits are applied to the exact means over the 10 repeats, without rounding: at least 80 found in total over the repeats, and at most 157.5 false alarms in total. A mean within one record of either limit is called borderline and weak evidence, even if it passes. No other model, seed or cut-off is tried.

### Reasons given by v4 and v5

Read from the final answers, not the hidden reasoning. For v4: `pattern_interpretation` and `uncertainty_notes`. For v5: `strict_figo_explanation` and `category_explanation`. One v4 answer had been read before these rules were written.

An explanation relied on a long-duration 2015 rule if it uses one of these limits to accept or reject the pathological category: reduced variability over 50 minutes, increased variability over 30, sinusoidal pattern over 30, or repetitive late or prolonged decelerations over 30. The 20-minute limit for late decelerations with reduced variability is counted separately, because 20 minutes fits in the experts' window. The quoted text is saved with each count.

## Addendum, 2026-12-27: the locked test is split into two halves

This changes the earlier plan, which was to run the one locked test on all eligible locked records. The change was made before the agent or any secondary system was run or scored on the locked set, and before any locked prediction was scored against the expert labels. What had already happened with locked records is listed in the addenda "locked records used in early design choices" and "locked files opened by tests".

Reason: a single test on all locked records would leave no unused records in this project for judging the next version. The cost is that **v4's result becomes less precise**. It rests on about half the records, so its intervals are wider, most of all for the few pathological records.

The split:

- All 402 ids in `evals/splits/test_record_ids.txt` are split, not only the eligible ones. Eligibility depends on expert ties, so an eligible-only list cannot be made without reading labels. Eligibility is applied later, inside a half, when that half is scored. The number of eligible records in each half is therefore not known now, and the halves may differ in it.
- `evals/split_locked.py` uses record ids only. Record 1001, from the smoke test on 20 December, goes in half A. A random draw with seed 0 fills the rest of half A. The other records are half B.
- The rule, seed and script are committed before the draw. The split is not redone for any reason, including an uneven number of eligible or pathological records.

Half A is the one final test of v4 and of the secondary system. Wherever this protocol says "all eligible locked records" or "the locked test", it now means the eligible records of half A. The second result without record 1001 is still reported.

- The secondary system is not defined yet. Its exact definition must be committed before half A is run.
- After v4's result on half A is final and committed, half A may become development data for the next version. v4's result is never changed or rerun.

Half B is sealed for the next version. Code refuses to open its record files, its expert labels, and the older result files with rows for it, unless a separate flag is given. The flag that unlocks the test set does not open half B.

What the seal covers: any Python program that imports this project, including the tool server. It does not stop a shell command, git, or a program that does not use the project. The two saved parquet tables, which are not in git, are opened by a library the seal cannot see, so a test checks that no project code reads them. The code is in `ctg/sealed.py`.

SHA-256 of the lists:

- `evals/splits/test_half_a_record_ids.txt`, 201 records: `1ea9a465dffbfa5b0c8fe9c55dfe17d9a623b7db4f1dfc54609aa77d62444bbc`
- `evals/splits/test_half_b_record_ids.txt`, 201 records: `77638593b387d5378e0eb7008d1061a411ff9e87efcf4afb0fca3d6db803247f`

Limits of half B:

- It shares the early design-choice limits and the file-access limits described above. Older risk scores were fitted on its traces and pH. Its files were opened by tests. Its payloads were built in leak checks. The label counts of all 402 locked records together were published here.
- It comes from the same database, hospital and annotators as the rest. A good result on it would not show that the system works elsewhere.
- It is not used to fit or tune anything while it is sealed.

## Addendum, 2026-12-27: which scripts opened locked expert labels

Checked from the code, the commit history and the saved session record, before the freeze and before half A was run.

Scripts that used the labels of locked records:

- The summary `evals/results/expert_annotation_summary.json` (commit e66abda) was made for all 552 records. It holds the consensus, votes and agreement of locked records.
- `evals/audit_consensus_independent.py` (4c57396) rebuilt the step-2 consensus of all 552 records and compared it with that summary.
- `evals/check_locked_payloads.py` (63822e8) and `evals/locked_tool_errors.py` (1203282) used locked labels only to pick eligible records. They print no labels.
- The label counts of all eligible locked records together were computed and published in this file (c8f7155).

Scripts that loaded the whole annotation file into memory and then kept development rows only: `human_benchmark.py`, `score_baselines.py`, `feature_ceiling.py`, `run_dev_v4.py`, `score_v4_dev.py`, and the scripts that import them: `run_dev.py`, `score_dev_run.py`, `feature_ceiling_v4_inputs.py`, `feature_ceiling_inputs5.py`. Their results are for development records only. `pathological_misses.py` dropped other rows while reading. Searches for record ids on 27 December also opened result files that contain locked labels, and printed ids and counts only.

Did a locked label influence a choice? No evidence of it was found. The prompts, inputs, risk score, secondary system and decision rules have recorded reasons, and those reasons use development results. **One point cannot be settled:** the summary of all 552 records was committed one minute before this protocol fixed step 2 as the label (e66abda, then 175b8bb), and no reason for choosing step 2 was recorded. That work was done in another tool, and its record is not in this project. This is a gap in the evidence, not proof that the choice was independent.

Half A is therefore described as: not used to fit the final model, but some early design choices were made after seeing results that included it. It is not called unseen.

## Addendum, 2026-12-27: definitions for the one locked test on half A

Written before any half A record is run by the frozen system or scored.

**v4.** Prompt v4, the shared schema, inputs-5, the development-only risk score, and the settings of its development run on inputs-5, including 120 seconds per request and 420 seconds per record. `config.yaml` still named prompt v1 and the longer v5 limits. It now names v4 and v4's limits. `evals/run_locked.py` has no option for another prompt and checks the settings and every frozen file before each record.

**Set A model alone.** The primary model of the pathological-miss analysis, fitted once on the 125 eligible development records: median imputation, standard scaling, and logistic regression with balanced class weights, on the 25 feature values and the risk score that v4 receives. Its answer is its most likely class. Nothing was tuned. It is a comparison.

**Secondary system.** If the set A model says pathological, the answer is pathological. Otherwise v4's answer stands, except that a v4 "pathological" becomes suspicious. If v4 gave no answer, the secondary system has none, and the record is a miss. It was chosen after seeing development results and cannot replace v4's result.

**The run.** One attempt per eligible record. The file holds no expert label. A failed record stays a miss and is not rerun. After 3 failures in a row, or 5 since the last wait, the run waits for the provider, tests it with a request that holds no record data, and continues with records never attempted. This replaces the earlier rule of stopping for good at 5 failures. A record that was started when the program stopped counts as failed. The run ends without a result after 3 hours of waiting with no completed record in between, or at once on a data leak or a changed file.

**Speed check.** Development records 1004, 1007 and 1008 are run first. Speed is normal if all three complete and their median time is at most twice their median in the development run. These rows are not scored.

**Scoring.** Once, by `evals/score_locked.py`, after the raw run is committed. The main result is v4's model-only balanced accuracy on all eligible half A records, with failures and "cannot assess" as misses, and the bootstrap interval defined above. Also reported: exact intervals for each recall, false pathological alarms, the 3x3 table, after-floor scores, and results without record 1001. Comparisons: majority class, reference-2, each expert against the others, the set A model alone, and paired differences from v4. There is no pass mark.

### The freeze

`evals/locked_freeze.json` lists the SHA-256 of every code file, prompt, guideline text, setting, record list and model file used, and the package versions. Its own SHA-256 is `647e89d6e882bcc9e62e41aa04262099270651a544a6d408fa6d2084ec60f3d8`. The runner and the scoring script stop if anything differs. This file is not in the list, because it holds that hash.

## Addendum, 2026-12-27: half A is now development data

v4's result on half A is final (`report.md`) and is never changed or rerun. From now on the 201 half A records are development data. No later result on them is a test result. Half B stays sealed. The next version is not run on it without a new decision.

## Addendum, 2026-12-27: plan for the next version (v6)

Written after seeing all v4 results, including half A, and before any model below was fitted on half A.

**System.** Code chooses normal, suspicious or pathological with a simple model. The language model receives that category, explains it with returned values and guideline entries, and flags doubt. Its answer format has no category field, and an extra field is refused, so it cannot change the category.

**Data.** The 125 eligible development records and the 165 eligible half A records, 290 in total. The label is the step-2 consensus, as before.

**Inputs.** 33 values: the 25 inputs-5 feature values and the eight deceleration-shape and trend features already defined in `NEW_FEATURES.md`. The risk score is left out: it is made from the same features, was fitted on pH, and was fitted on the development records only, so it would mean different things in the two groups.

**Candidates**, simplest first, all with median imputation and balanced class weights:

1. Logistic regression on standardised values, C = 0.01, 0.1, 1 or 10.
2. Decision tree, depth 2, 3 or 4, at least 10 records per leaf.
3. Random forest, 200 trees, depth 3 or 5, at least 5 records per leaf.

**Rule for picking the winner**, applied by code:

1. Score every candidate by stratified 5-fold cross-validation with 3 repeats. Balanced accuracy, pathological recall and false-alarm rate are computed on all held-out answers of a repeat together, then averaged over repeats.
2. Keep candidates with pathological recall of at least 0.40 and a false-alarm rate of at most 0.15. These are the limits used on 27 December. If none qualifies, keep all and say so.
3. Find the best balanced accuracy among those kept. Pick the first candidate in the order above, with the smallest C or depth first, that is within 0.01 of it.

**Honest estimate.** Nested cross-validation: 5 outer folds, 10 repeats, seed 0. The whole rule, including the choice of model, is repeated inside each outer training part. The outer answers give the headline: balanced accuracy with a 95% bootstrap interval over records (2000 resamples, seed 0), recall per class, and false alarms. The same records are used to compare it with v4's saved answers, as a paired difference. The estimate is for the procedure, not for one fitted model. It is a development result, not a test.

Then the rule is applied once to all 290 records, and the winner is fitted on them and frozen. No other candidate, feature or limit is tried after the results are seen.

**Doubt set by code.** The category is marked doubtful if the two highest class probabilities differ by less than 0.15, or if the last 10 minutes have no usable signal. The nested estimate reports how often marked and unmarked answers are right. The language model can add doubt but cannot remove this mark.

**Trial of the explanations.** Ten records only, drawn with seed 0 by the frozen model's category: 3 normal, 3 suspicious, 4 pathological. The prompt is committed first. One attempt each. Code checks that every listed value equals a returned value, that every number in the text is a returned value or is in a retrieved guideline entry, and that every cited guideline was retrieved. All mismatches are reported. The model was fitted on these records, so the trial says nothing about its accuracy.

## Addendum, 2026-12-27: v6 is frozen

The rule picked the random forest with depth 5. It was fitted once on the 290 records. SHA-256:

- `evals/results/category_model_v6.joblib`: `f3996e3016c8993967c9f1cfee0c42be42b10c677bb7f8c8657b2c918511f5c7`
- `agent/prompts/v6.md`: `214abc2a360ab89f79968770488edf12b1b3db9b9e5728220905c092ba224404`

The nested estimate is in `evals/results/category_model_v6_nested_cv.json`, the trial of ten explanations in `evals/results/explanations_v6_trial10.json`, and both are described in `report_v6.md`. After the trial, only the error message of a timeout was changed. The freeze of v4 in `locked_freeze.json` belongs to commit d4ae309, the code that ran v4. The project code has changed since, so the v4 runner now refuses to start, as intended.

## Addendum, 2026-12-27: last accuracy attempt, training on vote shares

Written after the v6 result and before any model below is fitted. A false-alarm rate of about 15% is accepted for a research prototype.

**What changes.** v6 learns only the majority label. Here each training record teaches every class by the share of expert step-2 votes it received. A record with 6 votes suspicious and 3 pathological counts as two thirds suspicious and one third pathological. Class weights are balanced on the summed shares of the training part, so each class has the same total weight.

**What stays the same.** The 290 records, the 33 inputs, the nine candidates and their settings, the outer and inner folds, seed 0, and the inner selection rule. Imputation and scaling are fitted once per training record. A record becomes one weighted row for each class with a vote, so the minimum leaf size of the trees counts these rows. Answers are always scored against the majority label. Votes of held-out records are never used in training.

**Rule.** The vote-share version replaces the v6 model only if, in the nested cross-validation:

1. its balanced accuracy is at least 0.02 higher than that of v6, and
2. its false-alarm rate is at most 0.15.

Both are applied to the unrounded means over the 10 repeats. Otherwise v6 stays. Nothing is tuned after this, whatever the result.

## Addendum, 2026-12-27: plan for the final explanations (v7)

- Code states which inputs moved the model, in which direction, and whether the result is doubtful. These statements are shown as written by code.
- The agent puts them into plain words and links them to guideline entries. Its answer has no category and no doubt field. It must list exactly the inputs that code listed, each under the direction that code gave.
- An answer with a wrong direction, a missing or extra input, a value that was not returned, or a guideline that was not retrieved is sent back once with the list of problems. If problems remain, they are saved with the answer.
- Trial on the same 10 records, prompt v7 committed first. One attempt each. A record that fails because of a timeout or the provider may be tried once more, and both attempts are reported.

## Addendum, 2026-12-27: the final version, v7, is frozen

- **The vote-share attempt failed its rule.** Balanced accuracy 0.607 against 0.591, a gain of 0.016 where 0.02 was needed. False alarms 22.7%, where at most 15% was allowed. The v6 model stays. No further tuning is done.
- **v7 is the v6 category model with the new explanations.** Code states the reasons and the doubt mark, and prompt v7 rewords them. The trial on the same 10 records is in `evals/results/explanations_v7_trial10.json`.
- `evals/final_freeze.json` lists the SHA-256 of every file that v7 uses, and the package versions. Its own SHA-256 is `b1eb678c6c2b0f58c6f67df108220560def01e78a5cd3a33f0adda2d57e1c90a`. `python -m evals.freeze_final` checks it.
- The test plan for half B is in `evals/HALF_B_PLAN.md`. Half B stays sealed. Because the class counts of half A are now published, those of half B follow by subtraction. No half B label was opened.

## Addendum, 2026-12-27: the owner approves the half B test

Written before half B is opened. The test follows `evals/HALF_B_PLAN.md`, with one change by the owner: **no AI calls**. So part 4 of the run, the 20 explanations, is not done. It could not have changed the accuracy result.

- `python -m evals.run_half_b run` applies v7 once and saves the answers without labels. That file is committed. Then `python -m evals.score_half_b score` scores it once.
- Both refuse to start unless the freeze is the one of v7, no frozen file or package version differs, the files below match, and everything is committed. The runner writes a marker before opening half B, so it cannot run twice.
- Tested on development records only: the 290 eligible ids and the 10 saved v7 answers reproduce. The scorer reproduces v4's published half A scores exactly.
- If the interval for balanced accuracy lies wholly above 0.591, the plan has no wording. It will be reported as "above the estimate".
- v7 is not changed after this, whatever the result.

SHA-256 of the test tools:

- `evals/run_half_b.py`: `7ffbd517c150e291c52a808b04a2bbe9b03e81cbb50ef8a7f24e6bea69a79176`
- `evals/score_half_b.py`: `4ce7cf583e9c8fc2e235de90836fe30b5db21871fbb171d15f39594f92a85608`
- `evals/freeze.py`: `71986d111be45c086a8203ee97aec60e8714b066e17e2162f5804b25adb1e20f`
- `evals/freeze_final.py`: `93a6ab360bbb8ba291424068f19dfc6666bd5b2112f78b9eed1c871a4eb62a6e`
- `evals/score_locked.py`: `a579bf71f977eaa3a89fab7b479600565f6b71d146c360006e9af7f60cfcaad6`
- `evals/score_dev_run.py`: `ff6c51ed35fa196508535423bdc465c891ce40e124b77c04a90df9926115dc9c`
- `evals/metrics.py`: `6e91a0c1c0ae0660809bc382f2d97b209ddf6b2bab80a5200dfabb9407a8d3ee`
- `evals/human_benchmark.py`: `d631b83bbc1775116865cd6803558e03b8c2364b07b54aaea549781fc6764c90`

## Addendum, 2026-12-27: the half B result is final

v7 was run once on the 171 eligible half B records (commit 7469b76) and scored once: balanced accuracy 0.511 (95% interval 0.418 to 0.611), 5 of 16 pathological records found, 26 of 155 false alarms. By the wording fixed in the plan, the result agrees with the estimate, and the accepted false-alarm rate is not shown to be exceeded. No AI call was made. Half B is used up as a test set. v7 is not changed.
