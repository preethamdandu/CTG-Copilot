# CTG Copilot: permanent rules

- Never push. Commit locally after each step.
- Never edit existing prompts or overwrite files in `evals/results/`.
- Never run or score the locked test records.
- Never print or commit `.env`, API keys or the expert annotation CSV.
- Report only numbers produced by running code. Never estimate.
- For any bug: write a failing test first, then fix.
