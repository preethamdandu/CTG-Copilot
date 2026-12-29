# v6: a simple model decides, the language model explains

Research and education only — not medical advice. Development results only. v6 has not been tested on sealed records.

## Result

**v6 finds about half of the pathological records, where v4 found 2 of 39. The price is many more false alarms.**

| Same 290 development records | v6, nested cross-validation | v4, saved answers |
| --- | --- | --- |
| Balanced accuracy (95% interval) | **0.591** (0.538 to 0.647) | 0.480 (0.438 to 0.523) |
| Pathological found | 21.0 of 39 (54%) | 2 of 39 (5%) |
| False pathological alarms | 38.4 of 251 (15.3%) | 2 of 251 (0.8%) |

- The gain in balanced accuracy is 0.112, with a paired interval of 0.051 to 0.177.
- v6 numbers are averages over 10 repeats. Balanced accuracy ranged from 0.544 to 0.622 between repeats.
- The false-alarm rate is slightly over the 15% limit that the selection rule used for candidates.
- This is an estimate for the whole selection procedure. It is not a test, and it uses the records on which v4's weakness was found.

| Expert consensus | v6 normal | v6 suspicious | v6 pathological |
| --- | --- | --- | --- |
| Normal, 122 | 91.7 | 24.3 | 6.0 |
| Suspicious, 129 | 34.2 | 62.4 | 32.4 |
| Pathological, 39 | 5.1 | 12.9 | 21.0 |

Suspicious is the weakest class, with 48% right. About 5 of 39 pathological records are called normal, the most serious kind of error. In this version nothing catches them.

The two groups of records differ: balanced accuracy was 0.644 on the first 125 and 0.544 on the 165 from half A. The lower number is a reason not to expect 0.59 on new records.

## The model

Rule, inputs and candidates were committed in `evals/PROTOCOL.md` before any fitting. The inputs are the 25 existing feature values and eight deceleration-shape and trend values.

| Candidate, on all 290 records | Balanced accuracy | Pathological recall | False-alarm rate | Within limits |
| --- | --- | --- | --- | --- |
| Logistic regression, C = 0.01 | 0.605 | 0.564 | 0.155 | no |
| Logistic regression, C = 0.1 | 0.559 | 0.453 | 0.155 | no |
| Logistic regression, C = 1 | 0.554 | 0.436 | 0.149 | yes |
| Logistic regression, C = 10 | 0.548 | 0.444 | 0.158 | no |
| Decision tree, depth 2 / 3 / 4 | 0.454 / 0.498 / 0.501 | 0.359 / 0.462 / 0.496 | 0.169 / 0.193 / 0.219 | no |
| Random forest, depth 3 | 0.596 | 0.581 | 0.165 | no |
| **Random forest, depth 5: the winner** | **0.602** | 0.530 | 0.139 | yes |

**The choice is not stable.** Strongly regularised logistic regression missed the false-alarm limit by about half a percentage point. Across the 50 outer folds the rule picked logistic regression 29 times and a forest 21 times. The two are about equally good here. The rule was followed as written.

**The code's doubt mark carries information.** It marked 44% of the held-out answers. Marked answers were right 52% of the time, and unmarked answers 67%.

## The explanations, on 10 records

Nine completed. Record 1303 failed at the 420-second limit after the provider timed out, and was not retried.

| Check by code, 9 explanations | Checked | Problems |
| --- | --- | --- |
| Listed values equal to the returned value | 77 | 2 |
| Numbers in the text found in tool values or retrieved guidelines | 435 | 3 |
| Cited guidelines retrieved in that run | 28 | 0 |

None of the five problems is a wrong measurement:

- Twice, `False` was given for a count that was 0 (1067, 1488).
- "Over 2.5 minutes" described a value of 2.658 (1488).
- The limits 110 and 160 bpm are correct, but that guideline entry was not retrieved in that run (1165).

I also read all nine against the tool values. Code cannot catch these:

- **What moved the model is sometimes misdescribed.** In 1325, variable decelerations are named as a main driver, but they were not among the model's main inputs. In 1127, slow recovery is given as support for suspicious, although it pushed the model away from suspicious.
- In three records (1382, 1127, 1325), a value is listed on the opposite side from the one it pushed the model to, without saying so.
- In 1127 the text says the trace could be read as "normal or pathological" because the probabilities were close. Only suspicious and pathological were close.
- **The agent's own doubt flag does not separate records.** It flagged all nine: eight "some" and one "strong". The code marked three of them.
- It did not argue for weak categories. In 1211, where two classes were nearly tied, it said the values supported pathological only weakly. No answer tried to give another category.

One answer needed a second attempt because of its format. Completed answers took 69 to 353 seconds.

So the numbers can be trusted in these nine cases, but the reasons are the language model's reading of the values and not always the model's own. For telling doubtful records apart, use the code's mark.

## Limits

- The model was fitted on the ten trial records, so their categories say nothing about accuracy.
- The label is the majority rating of experts who saw 30 minutes. The inputs cover 60.
- All records come from one database and one group of annotators.
- There are 39 pathological records, so their recall is uncertain: 0.41 to 0.67.

## Choices made without asking

- The acidosis risk score is left out. It is built from the same features and was fitted on only part of these records.
- The explainer does not raise a category with the coded safety floor. The floor changed none of v4's answers on half A.
- The failed trial record was left as failed. Its error message was unclear and has been fixed.
- The README now says that the viewer cannot start.

## Suggested next steps, not started

1. Decide whether 15% false alarms is acceptable for finding about half of the pathological records.
2. Let code write the sentence on what moved the model, and let the agent explain only the values.
3. Only then decide whether to use half B, once, for this version.
