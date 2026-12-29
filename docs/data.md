# Data, expert labels and licenses

**CTG recordings.** 552 records, fetal heart rate and uterine contraction sampled at 4 Hz. This repository contains information from the [CTU-CHB Intrapartum Cardiotocography Database v1.0.0](https://physionet.org/content/ctu-uhb-ctgdb/1.0.0/), which is made available under the [Open Data Commons Attribution License v1.0](https://opendatacommons.org/licenses/by/1-0/). The raw recordings are not included. The one-hour traces, readings and header values in `web/records/`, the trace plots, and the values measured from the recordings in `evals/` are derived from that database, were changed by this project, and stay under the same license. Please cite:

- V. Chudáček, J. Spilka, M. Burša, P. Janků, L. Hruban, M. Huptych, L. Lhotská. Open access intrapartum CTG database. *BMC Pregnancy and Childbirth*, 14:16, 2014.
- T. Pollard, B. E. Moody, L. Lehman, B. Gow, C. Fernandes, C. Xie, A. Johnson, R. G. Mark, T. Heldt. PhysioNet as a global platform for biomedical research. *Nature Health*, 2026. https://doi.org/10.1038/s44360-026-00096-z

**Libraries in `web/vendor/`.** For the page that opens your own file: [Pyodide](https://github.com/pyodide/pyodide) 314.0.8 (Mozilla Public License 2.0), with NumPy 2.4.6 (BSD) and PyYAML 6.0.3 (MIT). They are unchanged copies of the published files.

## Expert labels

**Expert labels are not in this repository.** Their terms allow free non-commercial use with a citation, but do not say whether the labels may be republished. So everything that showed the expert label of a single record was removed, from the current files and from the whole history.

## What was removed

- **Run files with the label beside each answer:** the v4 and v5 development runs and their checkpoints. The raw v4 run on its test records was removed with them.
- **Label summary:** the majority label and vote counts of all records (`expert_annotation_summary.json`).
- **Two models trained on the labels,** because labels could be worked out from them: `category_model_v6.joblib`, which v7 needs, and `secondary_model_set_a`.
- **Parts of files and reports:** rows, record IDs, vote tables and seven plots that showed which records the experts called pathological.

Total scores, confusion tables, code, plans and reports are kept. v7's own answers are kept too, without any mark for right or wrong. It is still visible which records had a majority label at all, and the totals combined with the coded rules may give away an odd record.

## Where to get the labels

Download `ExpertAnnCTU-UHB-CTG_20150203.csv` from [Jiří Spilka's data page](https://people.ciirc.cvut.cz/~spilkjir/data.html) and put it in `data/raw/`, which git ignores. Any publication that uses the labels must cite:

- L. Hruban, J. Spilka, V. Chudáček, P. Janků, et al. Agreement on intrapartum cardiotocogram recordings between expert obstetricians. *Journal of Evaluation in Clinical Practice*, 21(4):694-702, 2015.

Steps 1 to 3 are FIGO classes: 1 normal, 2 suspicious, 3 pathological, -1 uninterpretable. Step 1 is the 30-minute window beginning at most one hour before the end of the first stage. Step 2, used here, begins at most 30 minutes before the end of the first stage. Step 3 is the second-stage signal when at least 5 minutes are available.

## How to rebuild the files

- **The two models:** after `python scripts/download_data.py`, run `PYTHONPATH=. python scripts/rebuild_label_files.py`. It checks each file against its frozen SHA-256. `agent.explain` works again after this.
- **Majority labels and votes:** `consensus_table(load_annotations(path))` in `ctg/annotations.py`. Records of the second test set stay sealed unless opened on purpose (`ctg/sealed.py`).
- **The v4 and v5 runs:** these cannot be rebuilt exactly, because they are answers from a language model. `evals/run_dev.py` makes a new run.

Do not publish the rebuilt files. Tests that need a removed file are skipped and say why.

## Commit IDs

The history was rewritten twice on 2026-12-28, so every commit ID changed. Commit dates and authors' names did not.

- **Before this repository was published:** the files above were removed, the author's email address was replaced, and one commit message was reworded.
- **After it was published:** the co-author lines of the coding tools were removed from the commit messages. No file changed. IDs seen on GitHub before this no longer match.

Saved results and notes may quote the original IDs. [COMMIT_ID_MAP.tsv](COMMIT_ID_MAP.tsv) lists each original ID with the current one. Commits made after the first rewrite have no original ID and are not listed.

## FHRMA, for the check against human experts

The site's readings were compared with the FHRMA dataset (https://github.com/utsb-fmm/FHRMA, commit `407a279`, GPL-3.0). Its recordings, expert marks and code are **not** in this
repository, only the totals in [expert_check.json](expert_check.json). The papers to cite are in [expert_check_rules.md](expert_check_rules.md). To repeat the check, without the blind test files:

```bash
git clone --filter=blob:none --no-checkout https://github.com/utsb-fmm/FHRMA data/external/fhrma
git -C data/external/fhrma sparse-checkout set --no-cone '/*.m' '/README*' '/LICENSE*' '/FHRMAdataset/analyses/' '/FHRMAdataset/traindata/'
git -C data/external/fhrma checkout 407a279
PYTHONPATH=. python scripts/expert_check.py && PYTHONPATH=. python scripts/expert_madi.py
```
