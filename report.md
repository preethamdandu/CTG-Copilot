# The one locked test of v4, on half A

Research and education only — not medical advice. The previous report is in `report_pathological_misses.md`.

## Result

**v4 scored a balanced accuracy of 0.459 (95% interval 0.402 to 0.521) on 165 eligible records. It found 1 of 19 pathological records.** Its development score was 0.512, with 1 of 20 found. This result is final and v4 is not run on these records again.

| System | Balanced accuracy (95% interval) | Normal | Suspicious | Pathological found | False pathological alarms |
| --- | --- | --- | --- | --- | --- |
| **v4, the main result** | **0.459 (0.402 to 0.521)** | 38 of 75 | 58 of 71 | **1 of 19** | 1 of 146 |
| Secondary: code decides pathological, v4 the rest | 0.543 (0.451 to 0.636) | 38 of 75 | 46 of 71 | 9 of 19 | 16 of 146 |
| Set A model alone, no language model | 0.572 (0.476 to 0.662) | 54 of 75 | 37 of 71 | 9 of 19 | 16 of 146 |
| Coded FIGO rules (reference-2), 14 undetermined left out | 0.420 (0.376 to 0.473) | 68 of 69 | 14 of 63 | 1 of 19 | 0 of 132 |
| Coded FIGO rules, undetermined as misses | 0.385 (0.337 to 0.445) | 68 of 75 | 14 of 71 | 1 of 19 | 0 of 146 |
| Always "normal", the largest class | 0.333 | 75 of 75 | 0 of 71 | 0 of 19 | 0 of 146 |

What this supports:

- v4 almost never says pathological. It called the other 18 pathological records suspicious, and none normal. The weakness seen in development is confirmed.
- The secondary system found 9 instead of 1, at the cost of 16 false alarms instead of 1. The gain in balanced accuracy is 0.084, with a paired interval of -0.015 to 0.174. **The interval includes zero, so an overall improvement is not shown.**
- The simple model alone had the highest score of the systems tested. Its difference from v4 is 0.113 (-0.004 to 0.216), which also includes zero. This test gives no evidence that the language model improves the classification over that model.

There was no pass mark. The secondary system and the model alone were chosen as comparisons before the run and do not replace v4's result.

## v4 in detail

| Expert consensus | v4 normal | v4 suspicious | v4 pathological | Recall (exact 95% interval) |
| --- | --- | --- | --- | --- |
| Normal, 75 | 38 | 37 | 0 | 0.507 (0.389 to 0.624) |
| Suspicious, 71 | 12 | 58 | 1 | 0.817 (0.707 to 0.899) |
| Pathological, 19 | 0 | 18 | 1 | 0.053 (0.001 to 0.260) |

- False pathological alarms: 1 of 146, or 0.7% (exact interval 0.02% to 3.8%). Quadratic weighted kappa: 0.400.
- **After the safety floor:** identical. The floor changed no record.
- **Without record 1001:** identical, because it was not in the scored set.
- Exact intervals for 9 of 19 found, the same for the secondary system and the model alone: 24% to 71%. For 16 of 146 false alarms: 6.4% to 17.2%.

## Against the experts

Each expert is scored against the consensus of the others, on 126 to 141 of the records.

| | Median balanced accuracy | Range |
| --- | --- | --- |
| Nine experts | 0.651 | 0.458 to 0.766 |
| v4, on the same labels | 0.464 | |
| Secondary, on the same labels | 0.547 | |
| Set A model alone, on the same labels | 0.571 | |

The experts differ widely too. One found 4 of 17 pathological records with 1 false alarm. Another found all 14, with 73 false alarms among 122.

## The run

- All 165 records completed on their one attempt: no failures, no "cannot assess" and no leaks. One first answer had an invalid format and was corrected by the agent's normal retry. No answer was cut off by the token limit.
- The frozen files were checked before every record and matched. The raw run was committed before scoring, and scoring ran once.
- **Slower than development:** the median was 106.6 s per record, against 59.0 s, and the maximum 319 s. NVIDIA's rate limit caused 78 pauses of 60 seconds. v4's limits of 120 s per request and 420 s per record were kept, and no record reached the 420 s limit.

## Limits

- **Half A was not used to fit the final model, but some early design choices were made after seeing results that included it.**
- Several scripts opened locked expert labels. No evidence was found that one influenced a choice. One point cannot be settled: no reason was recorded for choosing the step-2 rating as the label, and a summary covering all records was committed one minute earlier. See `evals/PROTOCOL.md`.
- There are only 19 pathological records, so recall for that class is very uncertain.
- The experts rated 30 minutes and v4 received 60. They probably used different guidelines as well.
- All records come from one database and one group of annotators. The result does not show how v4 would do elsewhere.

## Choices made without asking

- `config.yaml` now names v4 and its original time limits. It named v1 and the v5 limits.
- After repeated failures the runner would wait and test the provider. This was never needed.
- A record started when the program stopped would have counted as failed. This did not happen.
- "Normal speed" was fixed as at most twice the earlier median of the same 3 development records. It was 108.5 s against 102.2 s.
- If either part of the secondary system had no answer, the record would count as a miss. This did not happen.

## Now

- v4's result is final. Half A may become development data for the next version.
- Half B is still sealed: not run, not scored.

Sources: `evals/results/v4_inputs5_locked_half_a.json` (raw run), `evals/results/score_v4_inputs5_locked_half_a.json` (scores), `evals/locked_freeze.json` (frozen files).
