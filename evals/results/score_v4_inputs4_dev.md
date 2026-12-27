# v4 inputs-4 development run, scored on the step-2 expert consensus

Research and education only — not medical advice. N = normal, S = suspicious, P = pathological.

## All 125 eligible records

A failed row is a miss. Kappa for v4 uses the 123 completed records. Reference-2 excludes 11 undetermined records.

| Predictor | n | Balanced accuracy | 95% CI | Weighted kappa | Recall N / S / P | Precision N / S / P | Pathological false alarms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Majority class (suspicious) | 125 | 0.333 | 0.333 to 0.333 | 0.000 | 0.000 / 1.000 / 0.000 | 0.000 / 0.464 / 0.000 | 0.000 |
| Reference-2 | 114 | 0.403 | 0.366 to 0.444 | 0.344 | 0.978 / 0.231 / 0.000 | 0.511 / 0.480 / 0.000 | 0.010 |
| v4 model-only | 125 | 0.465 | 0.399 to 0.533 | 0.417 | 0.553 / 0.793 / 0.050 | 0.743 / 0.541 / 0.333 | 0.019 |
| v4 after-floor | 125 | 0.465 | 0.399 to 0.533 | 0.417 | 0.553 / 0.793 / 0.050 | 0.743 / 0.541 / 0.333 | 0.019 |
| v4 after-floor, as-run, not protocol | 125 | 0.487 | 0.399 to 0.577 | 0.363 | 0.234 / 0.828 / 0.400 | 0.846 / 0.511 / 0.500 | 0.076 |

## The 123 completed records only

| Predictor | n | Balanced accuracy | 95% CI | Weighted kappa | Recall N / S / P | Precision N / S / P | Pathological false alarms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| v4 model-only | 123 | 0.475 | 0.411 to 0.545 | 0.417 | 0.553 / 0.821 / 0.050 | 0.743 / 0.541 / 0.333 | 0.019 |
| v4 after-floor | 123 | 0.475 | 0.411 to 0.545 | 0.417 | 0.553 / 0.821 / 0.050 | 0.743 / 0.541 / 0.333 | 0.019 |
| v4 after-floor, as-run, not protocol | 123 | 0.497 | 0.414 to 0.591 | 0.363 | 0.234 / 0.857 / 0.400 | 0.846 / 0.511 / 0.500 | 0.078 |

## Same 112 records for every row

v4 completed and reference-2 determined.

| Predictor | n | Balanced accuracy | 95% CI | Weighted kappa | Recall N / S / P | Precision N / S / P | Pathological false alarms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Majority class | 112 | 0.333 | 0.333 to 0.333 | 0.000 | 0.000 / 1.000 / 0.000 | 0.000 / 0.446 / 0.000 | 0.000 |
| Reference-2 | 112 | 0.406 | 0.364 to 0.450 | 0.352 | 0.978 / 0.240 / 0.000 | 0.523 / 0.480 / 0.000 | 0.010 |
| v4 model-only | 112 | 0.461 | 0.400 to 0.518 | 0.399 | 0.543 / 0.840 / 0.000 | 0.781 / 0.538 / 0.000 | 0.021 |
| v4 after-floor | 112 | 0.461 | 0.400 to 0.518 | 0.399 | 0.543 / 0.840 / 0.000 | 0.781 / 0.538 / 0.000 | 0.021 |

## 3x3 counts

Rows are consensus N, S, P. Columns are prediction N, S, P.

| Predictor | Consensus N | Consensus S | Consensus P | Not in table |
| --- | --- | --- | --- | --- |
| Majority class | 0 / 47 / 0 | 0 / 58 / 0 | 0 / 20 / 0 | 0 |
| Reference-2 | 45 / 1 / 0 | 39 / 12 / 1 | 4 / 12 / 0 | 11 |
| v4 model-only | 26 / 21 / 0 | 8 / 46 / 2 | 1 / 18 / 1 | 2 |
| v4 after-floor | 26 / 21 / 0 | 8 / 46 / 2 | 1 / 18 / 1 | 2 |
| v4 after-floor, as-run, not protocol | 11 / 35 / 1 | 1 / 48 / 7 | 1 / 11 / 8 | 2 |

## Human benchmark, leave-one-out labels

Each expert, and v4 on the same records, is scored against the consensus of the other experts. These labels differ from the consensus used above, so compare only within this table.

| Predictor | Median balanced accuracy | Min to max | Median pathological recall | Experts v4 scored higher than |
| --- | --- | --- | --- | --- |
| Experts | 0.722 | 0.471 to 0.871 | 0.688 | |
| v4 model-only | 0.470 | 0.449 to 0.482 | 0.062 | 1 of 9 |
| v4 after-floor | 0.470 | 0.449 to 0.482 | 0.062 | 1 of 9 |

## Failures

| Record | Consensus | Error | Cause |
| --- | --- | --- | --- |
| not named | not shown | CancelledError | Cancelled while waiting on the provider. Consistent with the 420 s assessment timeout, but elapsed time was not saved, so the cause is not proven. |
| not named | not shown | JSONDecodeError | Our bug, before any model call. preflight_record replaced the record id inside the digits of variability_bpm and broke the JSON. |

## Where the safety floor helped or hurt

### Protocol floor: reference-2, inputs-4 window

0 rows changed. Net change in correct rows: +0.

| Effect | N | S | P | Records |
| --- | --- | --- | --- | --- |
| helped | 0 | 0 | 0 | none |
| hurt | 0 | 0 | 0 | none |
| still wrong | 0 | 0 | 0 | none |

### As-run floor, not protocol: older reference, end-of-recording window

35 rows changed. Net change in correct rows: -6.

| Effect | N | S | P | Records |
| --- | --- | --- | --- | --- |
| helped | 0 | 7 | 7 | not shown |
| hurt | 15 | 5 | 0 | not shown |
| still wrong | 1 | 0 | 0 | not shown |
