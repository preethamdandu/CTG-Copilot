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

## MCP server

From the repository root, with this project's virtualenv active:

```bash
npx @modelcontextprotocol/inspector@2.18.0 .venv/bin/python -m mcp_server.server
```

The Inspector prints a local URL. Open it, connect, and use the Tools tab. Record `1027` is one of the FIGO 2015 pathological reference cases.

## Agent

Copy `.env.example` to `.env` and set the key for the provider named in `config.yaml`. The current provider is NVIDIA, so the key is `NVIDIA_API_KEY`. Anthropic remains configured for later. Model names and prices are in `config.yaml`.

```bash
python -m agent.run --record 1001
python -m agent.run --smoke
```

`--smoke` writes one assessment per record under `evals/results/m4_smoke/`. Those files are the source for any later cost or latency numbers.

## Research viewer

```bash
.venv/bin/uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. Pick a record, read the trace, then assess it. Outcome fields stay hidden. The disclaimer stays on the page.

Before a tool result is shown to the model, outcome fields are removed: umbilical artery pH, blood gases, Apgar scores, delivery type, and later newborn outcomes. The agent has to judge the trace. It cannot read the label.

## Data

CTU-UHB: Chudáček et al., *Open access intrapartum CTG database*, BMC Pregnancy and Childbirth, 2014. 552 records, fetal heart rate and uterine contraction sampled at 4 Hz.

Expert annotations for those records are in `ExpertAnnCTU-UHB-CTG_20150203.csv`, from [Jiri Spilka's data page](https://people.ciirc.cvut.cz/~spilkjir/data.html). The file is stored under `data/raw/` and is git-ignored. The annotations are free to use for non-commercial purposes. Any publication that uses them must cite: L. Hruban, J. Spilka, V. Chudáček, P. Janků, et al., Agreement on intrapartum cardiotocogram recordings between expert obstetricians, *Journal of Evaluation in Clinical Practice*, 21(4):694-702, 2015. Steps 1 to 3 are FIGO classes: 1 normal, 2 suspicious, 3 pathological, -1 uninterpretable. Step 1 is the 30-minute window beginning at most one hour before the end of the first stage. Step 2 is the 30-minute window beginning at most 30 minutes before the end of the first stage. Step 3 is the second-stage signal when at least 5 minutes are available.

## Milestone 1

Header fields are parsed into `data/processed/records.parquet`. The FIGO 2015 reference label is computed on up to 60 minutes of usable signal and counted in `evals/results/figo_reference_counts.json`.

The first acidosis model used one 10-minute window and a plain logistic regression, with patient-level stratified 5-fold cross-validation. Its out-of-fold AUROC and 95% interval are in `evals/results/risk_model_single_window.json`. Two later changes, averaging the same features over up to three consecutive 10-minute windows and adding one Shannon-entropy feature, are scored in `evals/results/risk_model.json`. Both files use the same cross-validation setup. The model only supplies a probability to the later agent. It is not the evaluation suite.

This README does not repeat those numbers. Read them from the result files.
