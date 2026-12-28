# v7: the final version

Research and education only — not medical advice. v7 was run once and scored once on half B. That result is final.

## Final test on half B

171 eligible records, all answered. No AI call was made. The rules for reading the result were fixed in `evals/HALF_B_PLAN.md` before half B was opened.

| | v7 on half B | v4 on half A |
| --- | --- | --- |
| Records | 171 | 165 |
| **Balanced accuracy (95% interval)** | **0.511 (0.418 to 0.611)** | 0.459 (0.402 to 0.521) |
| Pathological found (exact 95% interval) | 5 of 16, 31% (11% to 59%) | 1 of 19, 5% (0% to 26%) |
| False pathological alarms (exact 95% interval) | 26 of 155, 16.8% (11.3% to 23.6%) | 1 of 146, 0.7% (0.0% to 3.8%) |
| Normal right | 49 of 69 | 38 of 75 |
| Suspicious right | 44 of 86 | 58 of 71 |

**These are different records.** The two columns are not a paired comparison, and their accuracy intervals overlap. This test does not show that v7 is more accurate than v4.

**How it reads under the fixed rules**

- **Accuracy agrees with the development estimate:** 0.591 lies inside the interval. But the interval is wide and the result itself is 0.08 lower, so this is weak support for the estimate.
- **False alarms are not shown to exceed the accepted 15%.** The measured rate, 16.8%, is slightly above it.
- **Pathological recall is very uncertain.** 5 of 16 is below the 54% of the estimate, which still lies inside the interval.

**What v7 got wrong**

| Experts' label | v7: normal | v7: suspicious | v7: pathological |
| --- | --- | --- | --- |
| Normal (69) | 49 | 13 | 7 |
| Suspicious (86) | 23 | 44 | 19 |
| Pathological (16) | 3 | 8 | 5 |

- Eleven of 16 pathological records were missed. Three of them were called normal, the most serious error. v4 made no such error on half A.
- Of 31 pathological answers, 5 were right.

**The doubt mark carried information.** Marked answers were right in 29 of 72 records (40%), unmarked answers in 69 of 99 (70%).

**Other systems on the same half B records**

| | Balanced accuracy | Pathological found | False alarms |
| --- | --- | --- | --- |
| v7 | 0.511 | 5 of 16 | 26 of 155 |
| Always "normal" | 0.333 | 0 of 16 | 0 of 155 |
| Coded FIGO rules, 23 records without an answer counted as misses | 0.384 | 1 of 16 | 1 of 155 |

The median expert, scored against the other experts, reached 0.659 (range 0.457 to 0.793). On those same labels v7 reached 0.555.

**Limits.** Some early design choices were made after seeing results that included half B records, and older risk scores were fitted on them. The records come from the same database and the same experts as the training records. No result here supports clinical use.

The 20 explanations in the plan were not made, because the owner allowed no AI calls. The explanations are therefore tested only on the 10 development records below.

## What v7 is

v7 keeps the v6 category model and has new explanations and a local viewer. A false-alarm rate of about 15% was accepted for this research prototype.

## 1. Training on vote shares did not pass

The rule was committed first: replace v6 only if balanced accuracy rises by at least 0.02 **and** false alarms are at most 15%. Same 290 records, folds, inputs and candidates.

| Nested cross-validation | v6, majority label | Vote shares | Needed |
| --- | --- | --- | --- |
| Balanced accuracy (95% interval) | 0.591 (0.538 to 0.647) | 0.607 (0.553 to 0.659) | at least 0.611 |
| False pathological alarms | 38.4 of 251 (15.3%) | 57.1 of 251 (22.7%) | at most 15% |
| Pathological found | 21.0 of 39 | 28.1 of 39 | not in the rule |

Both conditions failed. The gain of 0.016 has a paired interval of -0.015 to 0.048. Vote shares mainly moved the balance: more pathological records found, and more false alarms. Suspicious records got worse, from 48% right to 36%. **v6 stays, and tuning has ended.**

## 2. Explanations

Code now writes which inputs moved the model and in which direction. The agent only rewords this and links it to guideline entries. An answer with a category, a doubt statement field, a wrong direction, or a missing or extra input is refused or sent back once.

| Same 10 records | v6 | v7 |
| --- | --- | --- |
| Explanations completed | 9 | 10 |
| Reasons under the wrong direction, or not a main input | in 3 of 9 | none in 60 reasons |
| Listed values that differ from the tool value | 2 of 77, both harmless | 0 of 60 |
| Numbers not found in the tool values or guidelines | 3 of 435 | 0 |
| Doubt mark | on all 9 (agent) | on 3 of 10 (code) |

No answer had to be sent back. I also read all ten against code's statements. Remaining weak points:

- Four answers (1325, 1211, 1488, 1165) say that no input pushed the model away. That is true only of the six strongest inputs. The viewer says that only the strongest inputs are listed.
- In 1211, the text says a guideline limit for a slow heart rate is not met because of the baseline of the last 10 minutes. The record also had 14 minutes of slow heart rate, which the text does mention.
- The model sometimes uses a value against medical intuition. In 1127, slow recovery pushed it away from suspicious. The agent now says so instead of hiding it.

Ten records are a small trial. The model was trained on them, so this says nothing about accuracy.

## 3. Viewer

`web/index.html` opens in a browser without a server, network or AI call. It shows the trace, category, class scores, reasons, wording, guideline entries, code's doubt mark and the notice "Research only, not for clinical use". It holds the ten trial records, all development records. The agent's words are shown only if every check passed.

## 4. Frozen

`evals/final_freeze.json` lists the hashes, and a test fails if a frozen file changes. v7 was not changed after the test. Half B is used up as a test set, so any later version needs new records.

Answers: `evals/results/v7_half_b.json`. Scores: `evals/results/score_v7_half_b.json`.

## Choices made without asking

- The minimum leaf size of the trees counts a record once per class with a vote, as stated in the plan.
- The agent no longer sees the class scores or the doubt mark, so it cannot comment on them.
- The old viewer needed a server. The new one is static files, so `api/` was not rebuilt.
