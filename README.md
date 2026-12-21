# CTG Copilot

Research and education only — not medical advice.

CTG Copilot reads fetal heart-rate traces from the public [CTU-UHB](https://physionet.org/content/ctu-uhb-ctgdb/1.0.0/) intrapartum CTG database (PhysioNet, open data). It computes interpretable features and trains a logistic regression for acidosis risk (umbilical artery pH ≤ 7.15). It does not use institutional or Stony Brook patient data.

Do not use this project for clinical decisions.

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

## Data

CTU-UHB: Chudáček et al., *Open access intrapartum CTG database*, BMC Pregnancy and Childbirth, 2014. 552 records, fetal heart rate and uterine contraction sampled at 4 Hz.

## Milestone 1

Header fields are parsed into `data/processed/records.parquet`. Acidosis-model metrics, once trained, are written to `evals/results/risk_model.json`. This README does not restate those numbers; read them from that file.
