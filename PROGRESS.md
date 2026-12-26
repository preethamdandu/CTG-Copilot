# Progress

Research and education only — not medical advice.

## Current state

Milestone 5 core evals on NVIDIA `nvidia/nemotron-3.5-super-vl-120b-a12b` are saved. Metrics now separate model-only agreement from final agreement. The safety floor raises risk and actions with the category.

## Rescored metrics

These numbers come from the rescored result files.

v1 model-only agreement 0.62, final agreement 0.8467, always-suspicious baseline 0.74.
v2 model-only agreement 0.6067, final agreement 0.8333, always-suspicious baseline 0.74.
Unsafe cases after the floor fix: v1 0, v2 0.

## Saved eval files

- `evals/results/2026-12-24_v1_nvidia-nemotron-3.5-super-vl-120b-a12b.json`
- `evals/results/2026-12-25_v2_nvidia-nemotron-3.5-super-vl-120b-a12b.json`
- `evals/results/rescored_v1_nvidia-nemotron-3.5-super-vl-120b-a12b.json`
- `evals/results/rescored_v2_nvidia-nemotron-3.5-super-vl-120b-a12b.json`
- `evals/results/pathological_miss_diagnosis.json`
- `evals/results/adversarial_latency_report.json`
- `evals/results/live_v2_pathological_nvidia-nemotron-3.5-super-vl-120b-a12b.json`

## Notes

Historical v1 and v2 checkpoints store only total `latency_ms`. Model time, tool time, and retry waiting were not logged for those runs. Later live assessments record the breakdown.

## Missing reading-desk files

These source files were lost in the reboot and have not been recreated.

- `api/__init__.py`: package marker for the viewer API.
- `api/main.py`: FastAPI app for `/`, `/records`, `/guidelines`, and `/assess`.
- `api/records.py`: chart, feature, and hidden-outcome payload for one record.
- `web/index.html`: reading-desk page.
- `web/app.js`: chart, record loading, and assessment rendering.
- `web/styles.css`: reading-desk layout.
- `tests/test_api.py`: API tests for the viewer.

Still present: `web/vendor/plotly.min.js` and `api/__pycache__` bytecode.

The agent, MCP tools, and evals do not need these files. The README viewer cannot start without `api/main.py` and the web sources. Current pytest does not collect the missing API tests.
