# Test plan for half B

Research and education only — not medical advice. **Status, 2026-12-27: approved by the owner, run once and scored once.** Part 4 of the run, the explanations, was not done because no AI calls were allowed. The result is in `report_v7.md`. The rest of this plan is unchanged since before the test.

## What is tested

The final version, v7: the frozen category model, code's reasons and doubt mark, and the explanations with prompt v7. The hashes are in `evals/final_freeze.json`. The category comes from code alone, so accuracy needs no AI call.

Half B is the 201 records in `evals/splits/test_half_b_record_ids.txt`. A record is eligible if it has a usable end of the first stage (`Pos. II.st.`) and the experts' step-2 ratings are not tied. The class counts of all 336 eligible locked records and those of half A are both published, so half B's follow by subtraction: 171 eligible, with 69 normal, 86 suspicious and 16 pathological. No half B label was opened for this. Which record has which label is not known.

## Before opening it

1. Get the owner's explicit approval.
2. Write the runner and scorer. They must refuse any changed frozen file, must take no option for another model, and must be tested on development records and made-up rows only. Commit them with their hashes.
3. Run the full test suite. Commit everything. Nothing in the system changes after this step.

## The run

1. Open half B with its own flag, for the runner and scorer only.
2. Apply the frozen model once to every eligible record. Save the categories, class scores and doubt marks without labels, and commit that file.
3. Score once. The score file is never overwritten.
4. Explanations: 20 eligible records drawn with seed 0, without looking at labels. One attempt each, and one more only after a timeout or provider error. Report the checks by code. This part cannot change the accuracy result.

"Cannot assess" and any error count as misses. The run stops for a data leak or a changed file.

## Measures

**Main result:** balanced accuracy against the step-2 consensus, with a 95% bootstrap interval over records (2000 resamples, seed 0).

Also reported:

- Recall per class and false pathological alarms, with exact 95% intervals, and the 3x3 table.
- How many pathological records are called normal, listed by record.
- How often answers are right with and without the doubt mark.
- Always "normal", the coded FIGO rules, and each expert against the others, on the same records.

v4 is not run again. Its result on half A is on other records, so the two are not compared directly.

## How the result will be read

Fixed now, so that it cannot be adjusted later:

- The development estimate is balanced accuracy 0.591, with 54% of pathological records found and 15.3% false alarms. If 0.591 lies inside the interval, the result **agrees with the estimate**. If the interval lies wholly below it, the estimate was **too optimistic**, and the README will say so.
- The accepted false-alarm rate is about 15%. If the exact interval lies wholly above 15%, the accepted rate was **exceeded**.
- With 16 pathological records, recall will be very uncertain. No claim about it goes beyond its interval.
- There is no pass mark for clinical use. No result here supports clinical use.

The result is final. After it, half B is used up: it may become development data, and any later version needs new records.

## Limits known now

- Some early design choices were made after seeing results that included half B records, and older risk scores were fitted on them. The disclosures are in `evals/PROTOCOL.md`. It is not an unseen set in the strict sense.
- It comes from the same hospital database and the same experts as the training records. A good result would not show that the system works elsewhere.
