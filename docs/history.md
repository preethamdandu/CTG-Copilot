# How the project got here

**Research only, not for clinical use.** The final result is in the [README](../README.md). This page keeps the longer history.

The task is to give each trace one of three FIGO categories: normal, suspicious or pathological. The label is the majority rating of nine expert obstetricians. Balanced accuracy is the mean of the three class recalls, so always giving the same answer scores 0.333.

## v4: a language model decides (final test)

v4 was frozen, then run once on 165 records that were not used to fit it. All 165 runs completed.

| System, same 165 records | Balanced accuracy (95% interval) | Pathological records found | False pathological alarms |
| --- | --- | --- | --- |
| **v4, language model with tools** | **0.459 (0.402 to 0.521)** | **1 of 19** | 1 of 146 |
| Simple model on the same values, no language model | 0.572 (0.476 to 0.662) | 9 of 19 | 16 of 146 |
| Always "normal" | 0.333 | 0 of 19 | 0 of 146 |

**v4 did not do the job.** It missed 18 of 19 pathological records and called all 18 suspicious. The median expert, scored against the other experts, reached 0.651. On those same labels v4 reached 0.464.

Some early design choices were made after seeing results that included these records, so the test set was not completely unseen. Full details and limits are in [report.md](reports/report.md).

## What v4 taught us

- **The language model added no measurable accuracy.** Logistic regression on the values v4 received scored higher, though the difference was not clear (0.113, interval -0.004 to 0.216).
- **Applying the written rules literally misses what experts call pathological.** On development records, v4 usually saw the abnormal findings, found no FIGO 2015 pathological rule met, and answered suspicious. The coded FIGO rules also found only 1 of 19.
- **A new prompt did not fix it.** v5 separated the strict rule from the overall judgement and still found 1 of 20 pathological development records.
- **Finding more pathological records costs false alarms.** No system tested here avoids that trade.
- **The experts disagree too.** Their own scores against each other ranged from 0.458 to 0.766, which limits what any system can reach on these labels.

## v7, the final version: a simple model decides, the language model explains

- **Category:** a small random forest chooses it from 33 measured values.
- **Reasons and doubt:** code states what moved the model, in which direction, and whether the result is doubtful.
- **Words:** the language model rewords those reasons and links them to guideline entries. It cannot change the category, the directions or the doubt mark.

**Final test.** v7 was frozen, then run once and scored once on 171 other records that were not used to fit it:

| System | Records | Balanced accuracy (95% interval) | Pathological records found | False pathological alarms |
| --- | --- | --- | --- | --- |
| **v7** | second test set, 171 | **0.511 (0.418 to 0.611)** | **5 of 16** | 26 of 155 (17%) |
| v4 | first test set, 165 | 0.459 (0.402 to 0.521) | 1 of 19 | 1 of 146 (1%) |

**The two rows are different records, and their accuracy intervals overlap.** This test does not show that v7 is more accurate than v4.

**v7 is not good enough to rely on.** It missed 11 of 16 pathological records and called three of them normal. Only 5 of its 31 pathological answers were right. The median expert, scored against the other experts, reached 0.659. On those same labels v7 reached 0.555. No result here supports clinical use.

- **Against the estimate:** the test agrees with the development estimate of 0.591 under the rule fixed in advance, but only because the interval is wide. The result itself is lower.
- **Doubt mark:** marked answers were right 40% of the time (29 of 72) and unmarked answers 70% (69 of 99).
- **Limits:** some early design choices were made after seeing results that included these records. They come from the same database and experts as the training records.

**Development estimate, before the test.** Nested cross-validation on 290 development records, which include v4's 165:

| Same 290 records | Balanced accuracy (95% interval) | Pathological records found | False pathological alarms |
| --- | --- | --- | --- |
| v7, average of 10 repeats | 0.591 (0.538 to 0.647) | 21 of 39 | 38 of 251 |
| v4 | 0.480 (0.438 to 0.523) | 2 of 39 | 2 of 251 |

A false-alarm rate of about 15% was accepted for a research prototype.

- **Last attempt:** training on the experts' vote shares found more pathological records (28 of 39) but raised false alarms to 23%. It failed a rule fixed in advance and was not used.
- **Explanations:** in a trial on 10 records, all 60 reasons had the right value and direction.

Full results are in [report_v7.md](reports/report_v7.md), the test plan in [evals/HALF_B_PLAN.md](../evals/HALF_B_PLAN.md), and details of the model in [report_v6.md](reports/report_v6.md).

## The explanations of v7

Code lists what moved the model. The language model puts the same list into plain words:

![The reasons from code beside the wording by the language model](viewer-reasons.png)

Each explanation shows the guideline entry it refers to:

![A guideline entry with its source and how the record compares with it](viewer-guideline.png)

## First milestone: reference labels and acidosis risk

Header fields are parsed into `data/processed/records.parquet`. The FIGO 2015 reference label is computed on up to 60 minutes of usable signal and counted in `evals/results/figo_reference_counts.json`.

The first acidosis model used one 10-minute window and a plain logistic regression, with patient-level stratified 5-fold cross-validation. Its out-of-fold AUROC and 95% interval are in `evals/results/risk_model_single_window.json`. Two later changes, averaging the same features over up to three consecutive 10-minute windows and adding one Shannon-entropy feature, are scored in `evals/results/risk_model.json`. Both files use the same cross-validation setup. The model only supplies a probability to the later agent. It is not the evaluation suite.

This page does not repeat the risk-model numbers. Read them from the result files.
