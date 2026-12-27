# Why pathological records are called suspicious

Research and education only — not medical advice. Exploratory: written after the v4 and v5 development results were known. Development records only, no model calls. No locked record was scored against expert labels. Older tests did open locked files, as described below. The previous report is in `report_v5.md`.

## Result

**A meets the bar, but only just. It is borderline and weak evidence.**

| Primary model | Pathological found (at least 8) | False alarms (at most 15.75) | Meets the bar | Borderline |
| --- | --- | --- | --- | --- |
| A: the values v4 and v5 received | 9.8 of 20 | 15.1 of 105 | yes | **yes**, 0.65 records under the false-alarm limit |
| B: A plus eight features | 8.6 of 20 | 12.4 of 105 | yes | **yes**, 0.6 records over the recall limit |

By the committed rule, A meeting the bar means that the information is there and the agent is not using it. The proposal is one change to how the agent decides, in section 7. Nothing was built.

- **Main reason for the misses:** v4 and v5 apply the FIGO 2015 rules literally. In 18 of the 20 records they saw something abnormal, found no 2015 pathological rule met, and answered suspicious.
- **How uncertain this is:** the intervals of A cross both limits, 5.8 to 13.5 records found and 9.3% to 20.1% false alarms. In 6 of the 10 repeats A met both limits, and in 4 it did not.

## 1. The windows

| | Experts, step 2 (our label) | Agent |
| --- | --- | --- |
| Length | 30 minutes | 60 minutes, plus separate values for the last 10 |
| Position | Begins at most 30 minutes before the end of the first stage | Ends at the end of the first stage (`Pos. II.st.`) |
| Second stage | Rated separately, as step 3 | Not included |

Both end at the same point. The agent's window starts 30 minutes earlier. That earlier half roughly matches the experts' step 1, which they rated separately. The tool showed consecutive windows, so they had probably seen it, but the sources do not say how it affected their step-2 rating.

Measured on the 125 records, taking the experts' window as the last 30 minutes:

| Expert consensus | Records | With signal before the experts' window | With detected decelerations before it | Share of detected decelerations before it |
| --- | --- | --- | --- | --- |
| Normal | 47 | 47 | 20 | 83 of 224 (37%) |
| Suspicious | 58 | 58 | 49 | 248 of 624 (40%) |
| Pathological | 20 | 20 | 13 | 82 of 234 (35%) |
| **All** | 125 | 125 | 82 | 413 of 1082 (38%) |

Two effects are possible:

- The 60-minute values average or count signal from outside the rated window. The 10-minute values cover only its last third. No agent input covers exactly the 30 minutes that were rated.
- Some FIGO 2015 rules used here need more than 30 or 50 minutes of a pattern. No pattern can last that long inside a 30-minute window, so an expert calling step 2 pathological used either other signs or what they had seen earlier.

### What the experts saw that the agent does not get

| Item | Experts | Agent |
| --- | --- | --- |
| Heart-rate trace | The drawn trace, at 1 cm per minute and 30 bpm per cm | No trace. Summary numbers only |
| Contraction trace | Probably, as part of a standard CTG display. The sources do not say so outright | Counts and usable minutes only |
| Shape of each deceleration: depth, recovery, variability inside it | Visible | Not given. Three of the eight features in set B cover part of this |
| Change over time within the window | Visible | Only by comparing the 10- and 60-minute values |
| Basic clinical information | Shown. The sources do not list the fields | Age, parity, gestation and similar are available from `get_record`, but it was called for 4 of 125 records by v4 and 46 of 125 by v5 |
| Fever, meconium, induction, presentation | Unknown | In the dataset headers, but not passed to the agent |

The agent also gets things the experts did not have: the earlier 30 minutes as numbers, the research risk score and the guideline text.

**The guideline differs too.** The annotators' 2014 paper cites the 1986 FIGO guideline. The agent uses FIGO 2015. The paper adds that experts were expected to follow FIGO but were not specially trained in it.

## 2. Expert agreement

Individual ratings are saved. Each expert is scored against the consensus of the others, so the number of records differs. The vote split of each record is not in the public copy.

| Expert | Records scored | Balanced accuracy | Pathological found | False pathological alarms |
| --- | --- | --- | --- | --- |
| 1 | 105 | 0.730 | 10 of 18 | 1 of 87 |
| 2 | 102 | 0.722 | 9 of 14 | 1 of 88 |
| 3 | 106 | 0.471 | 15 of 15 | 56 of 91 |
| 4 | 94 | 0.871 | 13 of 13 | 3 of 81 |
| 5 | 100 | 0.727 | 14 of 16 | 13 of 84 |
| 6 | 112 | 0.609 | 9 of 16 | 0 of 96 |
| 7 | 106 | 0.695 | 11 of 16 | 1 of 90 |
| 8 | 109 | 0.633 | 15 of 16 | 28 of 93 |
| 9 | 95 | 0.761 | 10 of 17 | 2 of 78 |

- Experts found between 10 of 18 (56%) and all of their pathological records.
- Six of the nine raised at most 3 false alarms. Experts 5, 8 and 3 raised 13, 28 and 56.
- Among the 20 records, 4 were unanimous and 10 had at least 7 pathological votes. In one record, 4 of 9 votes were pathological, which was enough for a plurality.

This is context. It does not change the rule.

## 3. Is the information there?

Same models, settings, seed and folds as the earlier ceilings, with no tuning. Values are means over 10 repeats, with 95% intervals over records. The intervals do not include the uncertainty from refitting the models.

| | Pathological found, of 20 | Range over repeats | False pathological alarms | Range | Balanced accuracy |
| --- | --- | --- | --- | --- | --- |
| **A, logistic regression (primary)** | 9.8 (5.8 to 13.5) | 8 to 12 | 15.1 of 105, 14.4% (9.3% to 20.1%) | 12 to 18 | 0.566 (0.484 to 0.642) |
| **B, logistic regression (primary)** | 8.6 (4.7 to 12.5) | 5 to 10 | 12.4 of 105, 11.8% (7.5% to 16.2%) | 9 to 15 | 0.565 (0.488 to 0.645) |
| A, small tree | 8.5 (5.4 to 11.5) | 6 to 12 | 23.7 of 105, 22.6% (17.5% to 27.9%) | 18 to 29 | 0.484 (0.421 to 0.545) |
| B, small tree | 9.1 (6.3 to 11.9) | 5 to 11 | 23.7 of 105, 22.6% (17.5% to 28.3%) | 20 to 29 | 0.474 (0.412 to 0.532) |

The small tree is secondary. It raises too many false alarms with both sets.

Pathological against suspicious only, 78 records:

| | Pathological found, of 20 | Range over repeats | Suspicious called pathological | Range | Balanced accuracy |
| --- | --- | --- | --- | --- | --- |
| A, logistic regression | 10.4 (6.7 to 13.9) | 9 to 12 | 13.4 of 58, 23.1% (14.8% to 32.5%) | 11 to 15 | 0.644 (0.544 to 0.744) |
| B, logistic regression | 9.9 (6.1 to 13.5) | 6 to 14 | 11.8 of 58, 20.3% (12.9% to 28.7%) | 6 to 19 | 0.646 (0.543 to 0.745) |
| A, small tree | 8.6 (6.2 to 11.0) | 5 to 12 | 20.6 of 58, 35.5% (29.1% to 42.3%) | 15 to 30 | 0.537 (0.471 to 0.604) |
| B, small tree | 8.4 (5.8 to 11.1) | 5 to 13 | 22.0 of 58, 37.9% (31.1% to 45.3%) | 15 to 31 | 0.520 (0.444 to 0.596) |

Even with the normal records removed, the two classes overlap a lot.

A was checked against the values saved in the v4 and v5 runs for all 125 records, and they are identical.

## 4. Side check: the experts' 30 minutes (exploratory)

| | Pathological found, of 20 | Range over repeats | False pathological alarms | Range | Balanced accuracy |
| --- | --- | --- | --- | --- | --- |
| A, 60-minute inputs | 9.8 (5.8 to 13.5) | 8 to 12 | 15.1 of 105, 14.4% (9.3% to 20.1%) | 12 to 18 | 0.566 (0.484 to 0.642) |
| C, experts' 30 minutes | 7.8 (4.3 to 11.3) | 5 to 11 | 17.9 of 105, 17.0% (11.4% to 22.9%) | 13 to 22 | 0.548 (0.473 to 0.620) |

| Paired difference | Balanced accuracy | Pathological found, of 20 | False alarms, percentage points |
| --- | --- | --- | --- |
| C minus A | -0.018 (-0.099 to +0.060) | -2.0 (-6.1 to +1.8) | +2.7 (-1.5 to +7.0) |
| B minus A | -0.001 (-0.067 to +0.063) | -1.2 (-4.7 to +2.0) | -2.6 (-6.0 to +0.6) |

- **No clear difference.** All three C minus A intervals include zero. C is not better on any of the three, so there is no sign that the experts' window alone would fix the problem. The intervals are too wide to rule it out.
- C cannot change the decision.

Left out of C because they cannot be calculated fairly in 30 minutes, with nothing put in their place: `reduced_variability_minutes`, `increased_variability_minutes` and `late_or_prolonged_span_minutes`. So C has 23 values and A has 26, and the comparison mixes the shorter window with the three missing values.

## 5. The 20 records

The table with one row per record is not in the public copy, because it showed expert labels.

A said pathological in at least 6 of 10 repeats for 10 records, and never for 6. Two of those six were unanimous among the experts.


### Reasons, counted

| Main reason, the same for v4 and v5 | Records |
| --- | --- |
| Pattern present, too short for the 2015 limit | 6 |
| Late decelerations present, but not repetitive | 6 |
| High baseline only, which is not a 2015 pathological sign | 3 |
| Variable decelerations only | 1 |
| One prolonged deceleration just under 5 minutes | 1 |
| Low recent baseline judged unreliable | 1 |
| Nothing abnormal in the values | 1 |
| Called pathological: late decelerations over 30 minutes | 1 |

- **Too short (6):** the pattern was there, but under the 2015 limit. In two of them variability was low, but for less than the limit of 50 minutes. All nine experts called both pathological.
- **Not repetitive (6):** late decelerations were counted, but did not follow more than half of the contractions. Most of these traces have many deep decelerations that the detector calls variable, and the 2015 table has no pathological rule for those.
- **Possible feature problems, from my own reading and not checked by a clinician:** in two records one long low stretch looks split into several events. In another, a deep drop is still going when the window ends, so it is measured as just under the 5-minute limit.

The coding is my own reading of the answers and nobody has repeated it.

## 6. Guideline check

### FIGO 1986 against 2015

**I could not open the 1986 guideline or any source that states its pathological limits.** So a full comparison is not possible, and I have not filled the gaps from memory.

| Point | What an opened source says |
| --- | --- |
| 2015 pathological limits | Baseline under 100 bpm. Reduced variability over 50 minutes. Increased variability or a sinusoidal pattern over 30 minutes. Repetitive late or prolonged decelerations over 30 minutes, or 20 with reduced variability. One prolonged deceleration over 5 minutes [1] |
| Normal baseline | The normal limits changed from the older guideline. The old values are not given [2] |
| Variability | No important change to the limits that define it [2]. Whether the 50-minute limit is new is **not confirmed** |
| Decelerations | "Very significant" changes. 2015 defines the types for the first time [2] |
| Sinusoidal pattern | Redefined [2] |
| Classes | Normal, suspicious and pathological are kept [2] |
| Depth of variable decelerations | 2015 does not consider depth. A system based on the 1987 publication, STAN 2007, does [3]. This is indirect: STAN 2007 is not the 1986 guideline |

Not opened: the original 1986/1987 guideline, which no search result offered. Blocked: a 2021 review of the 2015 change (403), a 2018 comparison of the old and new systems (403) and the Czech group's thesis (403).

### Explanations that relied on a rule needing more than 30 minutes

| | v4 | v5 |
| --- | --- | --- |
| Used a limit of over 30 or over 50 minutes | **12 of 20** | **15 of 20** |
| Of these, limit implied but not stated | 1 | 1 |
| Mentioned the 20-minute limit | 4 of 20 | 9 of 20 |

In 11 of the 12 and 14 of the 15 the limit was used to reject pathological. In one record it was used to accept it, and that is the one record both prompts got right. In many answers the limit is one of several listed, so it was the main reason in only 6 records. The quotes are in `evals/results/pathological_reasons_dev.json`.

## 7. Decision and proposal

**Rule outcome:** A meets the bar, so the rule says to propose one change to how the agent decides.

**Proposal, not built:** let code make the pathological call. The primary model, fitted once on the development records with the 26 values in A, would decide whether a record is pathological. The agent would still choose between normal and suspicious, and would write the explanation. The agent's inputs would not change.

What to weigh before saying yes:

- **It is weak evidence.** The result sits within one record of the limit, and with 20 records one record is 5 points of recall. The older ceiling had already shown a similar result before the rule was written.
- **It would still miss about half.** 9.8 of 20 found also means 10.2 missed.
- **The model learned from the experts' labels, and the agent did not.** A passing shows that the values carry some signal about these experts' ratings. It does not show that a better prompt would find it.
- **The combined system has not been scored.** These same records cannot give it an independent test.
- **The alternative** is to stop here and take v4 to the locked test, with its weakness stated plainly: it finds 1 of 20 pathological development records.

## Locked files opened

- The full test suite read locked record files in this task and in earlier full runs. The first such tests date from 20 December 2026. 11 tests opened locked record files, and 2 loaded older result files with rows for all 402 locked records. One of those recalculates the already published AUROC of the old risk score.
- The tests did not read locked expert labels, and nothing from them was used here.
- Outside the tests, earlier scripts loaded the whole annotation file before keeping development records. In this task, one script searched saved result files for record ids, including the file with all consensus labels, and printed counts only.
- Now those 13 tests are skipped unless `--allow-locked-records` is given, and any other test that tries to open such a file fails. The guard covers the test process, not a child process it starts.
- For this analysis, annotation rows of other records were dropped as the file was read.

## Limits

- Only 20 pathological records, all used before to find v4's and v5's errors.
- The experts rated 30 minutes and their paper cites the 1986 guideline. The agent uses 60 minutes and the 2015 guideline. The analysis cannot separate the effects of these.
- The experts' exact start point is not saved. The last 30 minutes is our reading of "at maximum 30 minutes before the end".
- Decelerations come from an automatic detector and have not been checked by a clinician.
- `probability_acidosis` was fitted on pH outside these folds. It never used the expert labels.

## Sources

1. [FIGO 2015 cardiotocography chapter, April 2015 author manuscript, Table 1](https://www.jsog.or.jp/news/pdf/CTG.pdf)
2. [Portuguese summary of the 2015 consensus, SciELO](https://scielo.pt/scielo.php?script=sci_arttext&pid=S1646-58302016000100002)
3. [Olofsson et al. 2018, open full text at Europe PMC](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5887886/fullTextXML)
4. [Data owner's page: annotation steps and display](https://people.ciirc.cvut.cz/~spilkjir/data.html)
5. [Spilka et al. 2014, author manuscript, section 2.1](https://jirispilka.github.io/papers/Spilka2014_JBI_AAM.pdf)

Results: `evals/results/pathological_misses_dev.json`, `pathological_reasons_dev.json` and `window_comparison_dev.json`. Code: `evals/pathological_misses.py`, `pathological_reasons.py` and `window_comparison.py`. The plan and rule are in `evals/PROTOCOL.md`.
