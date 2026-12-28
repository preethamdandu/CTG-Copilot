# v7: the final version

Research and education only — not medical advice. Development results only. Half B is still sealed, so v7 has not been tested on it.

## Result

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

## 4. Frozen, and what comes next

`evals/final_freeze.json` lists the hashes, and a test fails if a frozen file changes. The plan for half B is in `evals/HALF_B_PLAN.md`. Running it needs a separate decision. Its runner and scorer are not written yet: the plan requires them to be tested and committed before half B is opened.

## Choices made without asking

- The minimum leaf size of the trees counts a record once per class with a vote, as stated in the plan.
- The agent no longer sees the class scores or the doubt mark, so it cannot comment on them.
- The old viewer needed a server. The new one is static files, so `api/` was not rebuilt.
