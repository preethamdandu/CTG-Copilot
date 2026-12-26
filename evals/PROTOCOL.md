# Evaluation protocol

Research and education only — not medical advice.

This protocol is fixed before any scoring on the expert labels. The locked test records are not scored under this protocol until a later decision.

## Label

The label is the step-2 expert consensus.

Step 2 is the 30-minute window beginning at most 30 minutes before the end of the first stage of labour. Consensus is a plurality vote of the experts. A tie is `no consensus` and is excluded. A record with `Pos. II.st. = -1` is excluded, because the stage-two position is missing and the annotation window cannot be placed.

Eligible records are the ones that remain after those two exclusions.

## Window

Inputs-4 computes every feature on the 60 minutes ending at `Pos. II.st.`. The short window is the last 10 minutes of that same span. Risk features and the trace summary use that same window.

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

## Baselines

- Majority class: always predict the most common eligible consensus class on the scored split.
- Reference-2 coded rules on the inputs-4 window. `undetermined` is counted separately and is not placed in the 3x3 table.

## Human benchmark

Each expert is scored against the consensus of the other experts on the same eligible records. The model is also scored against those same leave-one-out consensus labels.

An expert vote is the expert's interpretable step-2 ratings collapsed to one class. Conflicting repeats give that expert no vote. A leave-one-out tie is not scored.

## What the model may see

The model may see the inputs-4 features, the research risk score, guideline text, and a trace summary of the same window. It may not see an expert label, umbilical artery pH, Apgar scores, blood gases, delivery outcome, or the coded reference label.

## Split

The 150 records in `evals/splits/dev_record_ids.txt` are the development set. The 402 records in `evals/splits/test_record_ids.txt` stay locked. This protocol scores development records only.
