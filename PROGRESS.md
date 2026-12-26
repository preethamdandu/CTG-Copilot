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

The reading-desk source files were missing after an earlier reboot and are still not restored.
