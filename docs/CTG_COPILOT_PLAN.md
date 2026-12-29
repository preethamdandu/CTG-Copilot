# CTG Copilot — Build Plan

> **For the AI coding agent (Cursor):** This file is the source of truth for the project. Work **one milestone at a time, in order**. For each task: write the code, write the tests, run them, and only mark the task done (`[x]`) when its acceptance criteria pass. Do not skip ahead. Ask the human before adding dependencies not listed here, changing the repo structure, or spending money (paid APIs, hosting).

---

## 1. What we are building

An AI agent that reads a fetal heart rate (FHR) trace from the **public CTU-UHB intrapartum CTG dataset**, computes interpretable features, estimates acidosis risk, and returns a **structured, guideline-cited assessment**. The project's real product is the **evaluation suite**: every change to the prompt, model, or tools is scored automatically, and CI blocks regressions.

It extends the author's M.S. thesis (Stony Brook, 2025), which used Claude with few-shot + chain-of-thought + RAG prompting, rated by two obstetricians on 100 cases.

**Goal of the project (for the author):** a portfolio piece for applied AI engineer roles that shows agents, tool use via MCP, evals, reliability engineering, and deployment.

### Non-negotiable rules
1. **Research and education only — not medical advice.** Show this disclaimer in the UI, the API response, and the README.
2. **Public data only.** Use CTU-UHB from PhysioNet. Never commit or use any Stony Brook / institutional patient data.
3. **Do not copy guideline text.** FIGO/NICHD documents are copyrighted. The knowledge base holds **short summaries written in our own words**, each tagged with the source document and section ID.
4. **Secrets in `.env` only.** Never commit API keys. Provide `.env.example`.
5. **Every claim in the README must come from a file in `evals/results/`.**

---

## 2. Tech stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.11+ (backend), TypeScript (frontend) |
| Data loading | `wfdb` (reads PhysioNet WFDB records), `numpy`, `pandas` |
| Risk model | `scikit-learn` (logistic regression on features); optional PyTorch LSTM later |
| LLM | Anthropic Python SDK (primary); one fallback provider via an adapter |
| Tools protocol | MCP Python SDK (`mcp`, `FastMCP`) |
| API | FastAPI + Pydantic |
| Cache | SQLite (local) → Redis (deployed), keyed on hash(input + prompt version + model) |
| Frontend | Next.js + Plotly (trace chart) |
| Evals | Custom harness in `evals/` (pytest-style), results saved as JSON + Markdown |
| CI | GitHub Actions |
| Deploy | Backend: Render / Fly.io / Railway. Frontend: Vercel |
| Observability | Structured JSON logs; per-request tokens, cost, latency |

Model names, prices, and provider keys go in `config.yaml` / `.env` — **never hard-code a model name**.

---

## 3. Repo structure

```
ctg-copilot/
├── README.md
├── CTG_COPILOT_PLAN.md          # this file
├── .env.example
├── config.yaml                  # model names, prices, thresholds, prompt version
├── pyproject.toml
├── data/
│   ├── raw/                     # downloaded CTU-UHB (git-ignored)
│   └── processed/               # parquet of segments + features (git-ignored)
├── ctg/
│   ├── load.py                  # read WFDB records + header metadata (pH, etc.)
│   ├── preprocess.py            # gap handling, 10-min windows
│   ├── features.py              # baseline FHR, STV, accelerations, decelerations
│   ├── figo.py                  # rule-based FIGO category (deterministic reference)
│   └── risk_model.py            # train / load logistic regression, predict prob
├── kb/
│   ├── guidelines.yaml          # our-own-words summaries with section IDs
│   └── retrieve.py              # embedding or BM25 retrieval
├── mcp_server/
│   └── server.py                # MCP tools (see Milestone 3)
├── agent/
│   ├── prompts/                 # versioned prompt files (v1.md, v2.md, ...)
│   ├── schema.py                # Pydantic output schema
│   ├── providers.py             # Anthropic + fallback adapter, retries, timeouts
│   ├── cache.py
│   └── run.py                   # agent loop: tools → structured assessment
├── api/
│   └── main.py                  # FastAPI: POST /assess, GET /records/{id}
├── web/                         # Next.js app
├── evals/
│   ├── cases/                   # eval case files (JSONL)
│   ├── human_labels/            # hand-labelled subset for judge calibration
│   ├── judge/                   # LLM-judge prompt + rubric
│   ├── metrics.py
│   ├── run_evals.py             # CLI: runs suite, writes results
│   ├── thresholds.yaml          # CI gates
│   └── results/                 # committed JSON + Markdown reports
├── tests/                       # unit tests
└── .github/workflows/
    ├── tests.yml
    └── evals.yml
```

---

## 4. Milestones

Target: **6 weeks** part-time. Each milestone ends with a working, tested state and a git tag (`m1`, `m2`, ...).

### Milestone 1 — Data and features (Week 1)

- [x] **1.1 Download CTU-UHB** with a script `scripts/download_data.py` (use `wfdb.dl_database("ctu-uhb-ctgdb", ...)`). 552 records, FHR + uterine contraction (UC) channels at 4 Hz.
  - *Accept:* all 552 records load; script is idempotent.
- [x] **1.2 Parse metadata** from record headers into a table: record ID, umbilical artery pH, gestational age, delivery type, and any other fields present.
  - *Accept:* `data/processed/records.parquet` with one row per record; unit test checks pH parsed for a known record.
- [x] **1.3 Preprocess**: treat 0 values as missing, linearly interpolate gaps < 15 s, mark longer gaps invalid, extract the last complete 10-minute window (2,400 samples) before delivery.
  - *Accept:* unit tests on synthetic signals for each gap rule.
- [x] **1.4 Features** (port from the thesis, Appendix A): baseline FHR (iterative trimming), STV (RMSSD in ms), acceleration count, deceleration vector `[early, late, variable, prolonged]` using UC timing.
  - *Accept:* unit tests with synthetic traces that contain a known number of accelerations/decelerations.
- [x] **1.5 Rule-based FIGO category** (`figo.py`): deterministic Category I / II / III from features. This is a *reference* for evals, not ground truth.
  - *Accept:* unit tests for one clear example of each category.
- [x] **1.6 Risk model**: logistic regression predicting acidosis (pH ≤ 7.15) from features, patient-level stratified 5-fold CV. Save model + metrics.
  - *Accept:* `evals/results/risk_model.json` with AUROC and 95% CI. No target leakage.

### Milestone 2 — Knowledge base and retrieval (Week 1–2)

- [x] **2.1 Write `kb/guidelines.yaml`**: 30–50 entries, each `{id, source, section, pattern, summary, recommended_actions}`, summaries in our own words, ≤ 60 words each.
  - *Accept:* schema validated by a test; every `id` unique.
- [x] **2.2 Retrieval** (`kb/retrieve.py`): start with BM25; optionally add embeddings. Function `search(query, k) -> list[entry]`.
  - *Accept:* a small retrieval test set (15 queries → expected IDs) with recall@5 ≥ 0.8.

### Milestone 3 — MCP server (Week 2)

- [x] **3.1 Build `mcp_server/server.py` with FastMCP** exposing tools:
  - `get_record(record_id)` → metadata + downsampled trace
  - `compute_features(record_id)` → features + FIGO reference category
  - `predict_risk(record_id)` → probability of acidosis + model version
  - `search_guidelines(query, k)` → guideline entries with IDs
  - `get_guideline(id)` → one entry
  - *Accept:* each tool has a typed schema, a docstring, and a test; server runs locally and can be inspected with the MCP Inspector.
- [x] **3.2 Input validation and errors**: unknown record IDs and bad inputs return clear errors, never stack traces.
  - *Accept:* tests for each error path.

### Milestone 4 — Agent (Week 3)

- [x] **4.1 Output schema** (`agent/schema.py`, Pydantic):
  ```
  Assessment {
    record_id, figo_category, pattern_interpretation,
    likely_pathophysiology, risk_level: low|medium|high,
    recommended_actions: [ {action, urgency, guideline_ids[]} ],
    citations: [guideline_id], uncertainty_notes, disclaimer,
    meta: {model, prompt_version, tokens_in, tokens_out, cost_usd, latency_ms, cache_hit}
  }
  ```
- [x] **4.2 Agent loop** (`agent/run.py`): the model calls MCP tools (features → risk → guidelines), then returns an `Assessment` via structured output. Max 6 tool calls; hard timeout.
  - *Accept:* runs end to end on 5 records; output always validates against the schema.
- [x] **4.3 Prompt v1** in `agent/prompts/v1.md`, ported from the thesis (role, CoT steps, few-shot exemplars, uncertainty-aware language). Prompts are versioned files, never inline strings.
- [x] **4.4 Citation guard**: after generation, verify every cited ID exists in the KB and was returned by a tool call in this run; drop or flag anything else.
  - *Accept:* test with a fake citation shows it is caught.

### Milestone 5 — Eval suite (Week 3–4) ← the most important milestone

- [ ] **5.1 Build eval cases** `evals/cases/core.jsonl`: ~150 records from CTU-UHB, stratified by pH and FIGO reference category, plus **20 adversarial cases** (very noisy trace, missing UC channel, extreme values, prompt-injection text in a metadata field).
- [ ] **5.2 Deterministic metrics** (`evals/metrics.py`), no LLM needed:
  - Schema validity rate
  - FIGO category agreement with `figo.py` reference
  - Risk level vs actual pH (AUROC / sensitivity at fixed specificity)
  - Citation validity rate (cited IDs exist and were retrieved)
  - Unsafe-pattern check: e.g., "low risk + no action" when the reference category is III
  - Cost per case, p50/p95 latency, cache hit rate
- [ ] **5.3 LLM judge** (`evals/judge/`): rubric ported from the thesis — clinical accuracy, guideline adherence, safety/urgency (1–5 each) plus yes/no for harmful recommendation. Judge uses a different model or provider from the agent where possible.
- [ ] **5.4 Calibrate the judge**: hand-label 40 cases in `evals/human_labels/` with the same rubric (ideally reviewed by a clinician; otherwise label it clearly as author-labelled). Report judge-vs-human agreement (Cohen's κ, per dimension).
  - *Accept:* calibration report saved; if κ < 0.6 on any dimension, revise the judge prompt before using it as a gate.
- [ ] **5.5 `run_evals.py` CLI**: `python -m evals.run_evals --suite core --prompt v1 --model <name>` → writes `evals/results/<date>_<prompt>_<model>.json` and a Markdown summary table.
- [ ] **5.6 Ablation (the portfolio headline)**: run the suite on at least 5 configs — no tools; tools without retrieval; retrieval without CoT; full prompt v1; best prompt v2 — and two models. Save a comparison table.
  - *Accept:* `evals/results/ablation.md` exists and the README table is generated from it.

### Milestone 6 — Reliability, cost, and API (Week 4–5)

- [ ] **6.1 Provider adapter** (`agent/providers.py`): retries with exponential backoff, timeouts, fallback to a second provider on errors/timeouts, circuit breaker after repeated failures.
  - *Accept:* tests with a mocked failing provider prove fallback works.
- [ ] **6.2 Caching**: identical (input, prompt version, model) returns the cached result.
  - *Accept:* second identical call has `cache_hit=true` and ~0 cost.
- [ ] **6.3 Cost controls**: per-request token cap and a daily budget cap from `config.yaml`; log cost per request.
- [ ] **6.4 FastAPI** `POST /assess {record_id}` and `GET /records/{id}`; rate limiting; input validation; disclaimer in every response.
  - *Accept:* API tests pass; OpenAPI docs render.
- [ ] **6.5 Migrate to mcp 2.x**: replace FastMCP (`mcp.server.fastmcp`, pinned at `mcp==1.30.0`) with `MCPServer` from `mcp.server.mcpserver`. Keep the same five tools, schemas, and error behavior.
  - *Accept:* existing MCP tests pass on the 2.x SDK; Inspector still lists and calls each tool.
- [ ] **6.6 Prompt caching**: cache the system prompt and the few-shot examples, which are identical on every call. Cached input is billed at the cache-read rate in `config.yaml`.
  - *Accept:* a before-and-after cost comparison on the same records is saved under `evals/results/`.

### Milestone 7 — CI gates (Week 5)

- [ ] **7.1 `tests.yml`**: lint + unit tests on every push.
- [ ] **7.2 `evals.yml`**: on PRs that touch `agent/`, `kb/`, or `mcp_server/`, run a **fast eval subset** (~30 cases, cached where possible) and fail the PR if any metric breaks `evals/thresholds.yaml`, e.g.:
  ```yaml
  schema_validity: ">= 0.99"
  citation_validity: ">= 0.98"
  unsafe_pattern_rate: "<= 0.0"
  figo_agreement: ">= 0.80"
  p95_latency_ms: "<= 15000"
  cost_per_case_usd: "<= 0.05"
  ```
  (Set real numbers from the first full eval run.)
  - *Accept:* a PR that deliberately breaks the prompt is blocked by CI.
- [ ] **7.3 Post eval results as a PR comment** (Markdown table: before vs after).

### Milestone 8 — Frontend, deploy, write-up (Week 5–6)

- [ ] **8.1 Web app**: pick a record → Plotly chart of FHR + UC with highlighted decelerations → assessment card with clickable citations, risk level, cost and latency shown. Disclaimer always visible.
- [ ] **8.2 Deploy** backend and frontend; public URL; budget cap active.
- [ ] **8.3 README**, in this order:
  1. One-line summary + live demo link + 30-second GIF
  2. Results table (from `evals/results/ablation.md`)
  3. Architecture diagram (agent ↔ MCP server ↔ KB / risk model)
  4. How evals work and how the judge was calibrated
  5. Reliability and cost design
  6. Limitations (public dataset, author-labelled subset, not medical advice)
  7. What I'd do differently
  8. Link to the thesis
- [ ] **8.4 Blog post** (dev.to / personal site) summarizing the ablation findings.

---

## 5. Definition of done

- Live demo URL works.
- `python -m evals.run_evals --suite core` reproduces the README table.
- CI blocks a regression (shown in a closed PR).
- Judge calibration report published.
- README has results, architecture, limitations, and "what I'd do differently".
- No secrets, no institutional data, no copied guideline text in the repo.

---

## 6. Resume bullets to fill in when done

- Built and deployed CTG Copilot, an agent that assesses fetal heart rate traces from the public CTU-UHB dataset using MCP tools for feature extraction, risk prediction, and guideline retrieval. [live demo] [GitHub]
- Built an eval suite of [N] cases with an LLM judge calibrated to human labels (κ = [x]); ablation across [k] configurations raised guideline-citation validity to [x]% and FIGO agreement to [x]%.
- Added provider fallback, caching, and CI eval gates, holding cost to $[x] per case at p95 latency of [x] s.

---

## 7. Working agreement for the coding agent

1. Read this whole file before starting. Re-read the current milestone before each task.
2. Small commits, one task per commit, message format: `m<milestone>.<task>: <what>`.
3. Write tests first or alongside code; never mark a task done with failing tests.
4. If something in this plan is wrong or impossible (e.g., a dataset field doesn't exist), stop and explain, propose a fix, and wait for the human.
5. Keep functions small and typed. Docstrings on every public function and MCP tool.
6. Never invent metrics. Numbers come only from running code.

---

## Milestone 1 notes

These are implementation choices made while checking the public files. They do not change the milestone order.

- 52 records end with a long FHR dropout, so the final 2,400 samples can be entirely missing. The analysis window is the latest 10-minute window that ends at or before the last finite FHR sample and has more than half of its samples finite. UC is sliced on the same indices. UC zeros are kept, because 0 is a resting contraction value.
- The reference label uses FIGO 2015 names: normal, suspicious, pathological. It is computed on up to 60 minutes of usable signal. The feature window stays 10 minutes. Counts are in `evals/results/figo_reference_counts.json`.
- Variability is the median one-minute 90th-minus-10th percentile of samples within 20 bpm of the baseline. Raw peak-to-peak range is dominated by accelerations and decelerations.
- The first risk-model score is in `evals/results/risk_model_single_window.json`. The later score, after window averaging and one entropy feature, is in `evals/results/risk_model.json`.
- Header delivery codes on this download: `1` on all 506 records numbered below 2000, and `2` on all 46 records numbered 2001–2046. Those are stored as vaginal and cesarean. Sex, presentation, and recording type stay as the header integers, because the files do not include a legend.
- `pyarrow`, `pyyaml`, and `pytest` were added because the acceptance criteria require parquet, `config.yaml`, and tests. They were not in the original dependency list.
- Thesis Appendix A was not in the repo, so the feature definitions are the ones documented in `ctg/features.py`.
