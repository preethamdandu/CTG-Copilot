# CTG Copilot

**Research only, not for clinical use.** Nothing here is medical advice.

CTG Copilot reads recordings of a baby's heart rate during labour and sorts each one as normal, suspicious or pathological. A simple model chooses the category, code states what moved it and whether the answer is doubtful, and a language model puts those reasons into plain words.

**[Open the live demo](https://preethamdandu.github.io/CTG-Copilot/web/)**: readings of 139 recordings, saved v7 results for ten of them, and a page to open your own file, all in your browser.

![The readings table: six 10-minute columns and the full hour](docs/viewer-readings.png)

**Final result (v7):** balanced accuracy 0.511 (95% interval 0.418 to 0.611) on 171 test recordings, below the typical expert (0.659); it found only 5 of 16 pathological recordings and raised 26 false alarms in the other 155, so it is not good enough to rely on.

## About

The recordings come from the public [CTU-UHB](https://physionet.org/content/ctu-uhb-ctgdb/1.0.0/) intrapartum CTG database (PhysioNet, open data). The categories are those of the FIGO guideline. A separate logistic regression estimates acidosis risk (umbilical artery pH ≤ 7.15). The project does not use institutional or Stony Brook patient data.

## Results so far

The task is to give each trace one of three FIGO categories: normal, suspicious or pathological. The label is the majority rating of nine expert obstetricians. Balanced accuracy is the mean of the three class recalls, so always giving the same answer scores 0.333.

### v4: a language model decides (final test)

v4 was frozen, then run once on 165 records that were not used to fit it. All 165 runs completed.

| System, same 165 records | Balanced accuracy (95% interval) | Pathological records found | False pathological alarms |
| --- | --- | --- | --- |
| **v4, language model with tools** | **0.459 (0.402 to 0.521)** | **1 of 19** | 1 of 146 |
| Simple model on the same values, no language model | 0.572 (0.476 to 0.662) | 9 of 19 | 16 of 146 |
| Always "normal" | 0.333 | 0 of 19 | 0 of 146 |

**v4 did not do the job.** It missed 18 of 19 pathological records and called all 18 suspicious. The median expert, scored against the other experts, reached 0.651. On those same labels v4 reached 0.464.

Some early design choices were made after seeing results that included these records, so the test set was not completely unseen. Full details and limits are in [report.md](report.md).

### What v4 taught us

- **The language model added no measurable accuracy.** Logistic regression on the values v4 received scored higher, though the difference was not clear (0.113, interval -0.004 to 0.216).
- **Applying the written rules literally misses what experts call pathological.** On development records, v4 usually saw the abnormal findings, found no FIGO 2015 pathological rule met, and answered suspicious. The coded FIGO rules also found only 1 of 19.
- **A new prompt did not fix it.** v5 separated the strict rule from the overall judgement and still found 1 of 20 pathological development records.
- **Finding more pathological records costs false alarms.** No system tested here avoids that trade.
- **The experts disagree too.** Their own scores against each other ranged from 0.458 to 0.766, which limits what any system can reach on these labels.

### v7, the final version: a simple model decides, the language model explains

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

Full results are in [report_v7.md](report_v7.md), the test plan in [evals/HALF_B_PLAN.md](evals/HALF_B_PLAN.md), and details of the model in [report_v6.md](report_v6.md).

## Website

Use the [live demo](https://preethamdandu.github.io/CTG-Copilot/web/), or open `web/index.html` in a browser. It has no server, needs no key and makes no AI call. **Research only, not for clinical use.**

- **Recordings:** the readings table, the trace, the background and, on request, the outcome. 152 development records are listed: the 150 in `evals/splits/dev_record_ids.txt`, plus 1382 and 1165 from half A, which became development data on 2026-12-27. 13 could not be processed, because their files do not mark the end of the first stage. Ten records show a saved v7 category. The others are readings only.
- **Read it yourself first:** hides every answer until you choose a category. Nothing is saved or sent.
- **Open your own:** a CSV file or a PhysioNet `.hea` and `.dat` pair, read by the code in `ctg/` inside your browser, with [Pyodide](https://pyodide.org/). The file is never sent. This page needs the website or a local server: run `python -m http.server` in this folder and open `http://localhost:8000/web/open.html`.
- **Definitions, Results, How it works:** FIGO 2015, NICE NG229 and ACOG 2025 side by side, the final test with its misses first, and the limits.

The trace at the standard scale, 1 cm/min and 20 bpm/cm:

![One hour of heart rate and contractions on a centimetre grid, with decelerations marked](docs/viewer-trace.png)

A recording opened from a file:

![The page for an own recording: privacy notice, file choice, and the readings](docs/viewer-open.png)

Code lists what moved the model. The language model puts the same list into plain words:

![The reasons from code beside the wording by the language model](docs/viewer-reasons.png)

Each explanation shows the guideline entry it refers to:

![A guideline entry with its source and how the record compares with it](docs/viewer-guideline.png)

To rebuild the website's data, after downloading the records: `PYTHONPATH=. python scripts/build_demo.py`

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python scripts/download_data.py
pytest
```

The download is idempotent: records already present under `data/raw/` are not fetched again. Raw signals and processed tables are git-ignored.

## MCP server

From the repository root, with this project's virtualenv active:

```bash
npx @modelcontextprotocol/inspector@2.18.0 .venv/bin/python -m mcp_server.server
```

The Inspector prints a local URL. Open it, connect, and use the Tools tab. Record `1027` is one of the FIGO 2015 pathological reference cases.

## Agent

Copy `.env.example` to `.env` and set the key for the provider named in `config.yaml`. The current provider is NVIDIA, so the key is `NVIDIA_API_KEY`. Anthropic remains configured for later. Model names and prices are in `config.yaml`.

v7 also needs `category_model_v6.joblib`, which is not in this repository. See [How to rebuild the files](#how-to-rebuild-the-files).

```bash
python -m agent.explain --record 1004   # v7: the simple model decides, the language model explains
python -m agent.run --record 1004       # v4: the language model decides
python -m agent.run --smoke
```

`--smoke` writes one assessment per record under `evals/results/m4_smoke/`. Those files are the source for any later cost or latency numbers.

## What the language model sees

Before a tool result is shown to the model, outcome fields are removed: umbilical artery pH, blood gases, Apgar scores, delivery type, and later newborn outcomes. The model cannot read the label.

## Data

**CTG recordings.** 552 records, fetal heart rate and uterine contraction sampled at 4 Hz. This repository contains information from the [CTU-CHB Intrapartum Cardiotocography Database v1.0.0](https://physionet.org/content/ctu-uhb-ctgdb/1.0.0/), which is made available under the [Open Data Commons Attribution License v1.0](https://opendatacommons.org/licenses/by/1-0/). The raw recordings are not included. The one-hour traces, readings and header values in `web/records/`, the trace plots, and the values measured from the recordings in `evals/` are derived from that database, were changed by this project, and stay under the same license. Please cite:

- V. Chudáček, J. Spilka, M. Burša, P. Janků, L. Hruban, M. Huptych, L. Lhotská. Open access intrapartum CTG database. *BMC Pregnancy and Childbirth*, 14:16, 2014.
- T. Pollard, B. E. Moody, L. Lehman, B. Gow, C. Fernandes, C. Xie, A. Johnson, R. G. Mark, T. Heldt. PhysioNet as a global platform for biomedical research. *Nature Health*, 2026. https://doi.org/10.1038/s44360-026-00096-z

**Libraries in `web/vendor/`.** Plotly.js (MIT). For the page that opens your own file: [Pyodide](https://github.com/pyodide/pyodide) 314.0.8 (Mozilla Public License 2.0), with NumPy 2.4.6 (BSD) and PyYAML 6.0.3 (MIT). They are unchanged copies of the published files.

**Expert labels are not in this repository.** Their terms allow free non-commercial use with a citation, but do not say whether the labels may be republished. So everything that showed the expert label of a single record was removed, from the current files and from the whole history.

### What was removed

- **Run files with the label beside each answer:** the v4 and v5 development runs and their checkpoints. The raw v4 run on its test records was removed with them.
- **Label summary:** the majority label and vote counts of all records (`expert_annotation_summary.json`).
- **Two models trained on the labels,** because labels could be worked out from them: `category_model_v6.joblib`, which v7 needs, and `secondary_model_set_a`.
- **Parts of files and reports:** rows, record IDs, vote tables and seven plots that showed which records the experts called pathological.

Total scores, confusion tables, code, plans and reports are kept. v7's own answers are kept too, without any mark for right or wrong. It is still visible which records had a majority label at all, and the totals combined with the coded rules may give away an odd record.

### Where to get the labels

Download `ExpertAnnCTU-UHB-CTG_20150203.csv` from [Jiří Spilka's data page](https://people.ciirc.cvut.cz/~spilkjir/data.html) and put it in `data/raw/`, which git ignores. Any publication that uses the labels must cite:

- L. Hruban, J. Spilka, V. Chudáček, P. Janků, et al. Agreement on intrapartum cardiotocogram recordings between expert obstetricians. *Journal of Evaluation in Clinical Practice*, 21(4):694-702, 2015.

Steps 1 to 3 are FIGO classes: 1 normal, 2 suspicious, 3 pathological, -1 uninterpretable. Step 1 is the 30-minute window beginning at most one hour before the end of the first stage. Step 2, used here, begins at most 30 minutes before the end of the first stage. Step 3 is the second-stage signal when at least 5 minutes are available.

### How to rebuild the files

- **The two models:** after `python scripts/download_data.py`, run `PYTHONPATH=. python scripts/rebuild_label_files.py`. It checks each file against its frozen SHA-256. `agent.explain` works again after this.
- **Majority labels and votes:** `consensus_table(load_annotations(path))` in `ctg/annotations.py`. Records of the second test set stay sealed unless opened on purpose (`ctg/sealed.py`).
- **The v4 and v5 runs:** these cannot be rebuilt exactly, because they are answers from a language model. `evals/run_dev.py` makes a new run.

Do not publish the rebuilt files. Tests that need a removed file are skipped and say why.

## Commit IDs

The history was rewritten on 2026-12-28, before this repository was published. It removed the files above and replaced the author's email address, so every commit ID changed. Commit dates did not, and one commit message was reworded. Saved results and notes may quote the old IDs. [COMMIT_ID_MAP.tsv](COMMIT_ID_MAP.tsv) lists the old and new ID of each commit.

## Milestone 1

Header fields are parsed into `data/processed/records.parquet`. The FIGO 2015 reference label is computed on up to 60 minutes of usable signal and counted in `evals/results/figo_reference_counts.json`.

The first acidosis model used one 10-minute window and a plain logistic regression, with patient-level stratified 5-fold cross-validation. Its out-of-fold AUROC and 95% interval are in `evals/results/risk_model_single_window.json`. Two later changes, averaging the same features over up to three consecutive 10-minute windows and adding one Shannon-entropy feature, are scored in `evals/results/risk_model.json`. Both files use the same cross-validation setup. The model only supplies a probability to the later agent. It is not the evaluation suite.

This README does not repeat the risk-model numbers. Read them from the result files.
