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
