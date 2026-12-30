# CTG Copilot

[![Tests](https://github.com/preethamdandu/CTG-Copilot/actions/workflows/tests.yml/badge.svg)](https://github.com/preethamdandu/CTG-Copilot/actions/workflows/tests.yml)

**Research only, not for clinical use.** Nothing here is medical advice.

A website where obstetricians and midwives can read recordings of a baby's heart rate during labour (CTG), next to what code measures. For ten recordings it also shows the category from the research model (v7), a small model whose reasons a language model puts into plain words.

**[Open the website](https://preethamdandu.github.io/CTG-Copilot/web/)**

**Final result of v7:** it missed 11 of 16 pathological recordings and raised 26 false alarms in the other 155. Balanced accuracy was 0.511 (95% interval 0.418 to 0.611) on 171 test recordings, below the typical expert (0.659). It is not good enough to rely on.

![What stands out, in words, and the readings table with six 10-minute columns and the full hour](docs/viewer-readings.png)

![The trace at 1 cm/min and 20 bpm/cm, with a fall of over 5 minutes highlighted and the whole hour below it](docs/viewer-trace.png)

## What the website does

- **Recordings:** traces, what stands out, readings, background and, on request, the outcome of 149 development recordings.
- **Read it yourself:** on at first. It hides everything the code found until you give your own reading.
- **Replay and trace tools:** the hour unfolds minute by minute from the signal so far, with a cursor, a caliper and links to a moment.
- **Practice:** 10 recordings read one by one, then agreement with the code. It is not a score.
- **Clinician study:** clinicians mark one fixed 10-minute window in each of 20 recordings, in about 32 minutes (planned, not measured), and download their file. `scripts/compare_marks.py` compares the files. There are no clinician results yet.
- **One-page report:** an A4 page at the standard scale, made in the browser.
- **Against human experts:** accelerations are the weakest, and long falls are marked too often. On 66 real recordings of the [FHRMA dataset](https://github.com/utsb-fmm/FHRMA), the baseline has MADI 11.70% (the best published method 6.42%; lower is better), with F1 0.708 for falls and 0.465 for accelerations. The site marks 80 falls over 3 minutes, the experts 44. These recordings are the set released for building methods. They were released by a research team in Lille, France. Their exact origin was not checked. See the [rules and sources](docs/expert_check_rules.md).
- **What we tried to improve:** nothing on the site changed. In 41 of the 52 long falls that fitted no long fall of the experts, the baseline was too high there. 233 of 342 missed accelerations were lost because only time at 15 bpm or more counts. Of [seven new versions](docs/expert_versions.md), version 3 met the rule written before. It stays switched off, because on new invented traces it found 16 of 61 falls over 3 minutes, and the present code finds 60 ([safety check](docs/next_reading_safety.md)). Under stricter safety rules, written after versions 1 to 4, versions 6 and 7 failed: version 6 marks 84 long falls that do not fit the experts (now 52), and version 7 loses a "Look at first" alert in 20 of 149 recordings. **Version 5 passed, but it is off until the blind test.** It changes only the accelerations: it marks 806 on the 149 recordings instead of 438, which can make a trace look more reassuring than it is ([safety check of versions 5 to 7](docs/safety_check.md)).
- **Accuracy on invented traces:** measured on [invented traces](docs/accuracy_rules.md), which are easier than real ones. A second, stricter test was run once with the rules frozen; both results are on the Results page. The site does not name the type of fall, because only 94 of 749 early and late ones got the right name. It shows length, lowest rate, depth and timing.
- **Rules in writing:** how the baseline, decelerations, contractions and alerts are found is in [docs/display_rules.md](docs/display_rules.md). v7 does not use these measurements.
- **Open your own:** reads a CSV file or a PhysioNet `.hea` and `.dat` pair inside your browser. The file is never sent.
- **Definitions, Results, How it works:** FIGO 2015, NICE NG229 and ACOG 2025 side by side, the final test with its misses first, and the limits.

![A recording opened from a file: privacy notice, file choice and trace](docs/viewer-open.png)

## Architecture

```mermaid
flowchart TD
    A["Public CTG recordings"] --> V["Python code in viewer/<br>measures the hour"]
    A --> B["Older measurements<br>in ctg/"]
    V --> C["Trace, alerts, readings"]
    B --> D["v7: random forest<br>picks the category"]
    D --> E["Code states the reasons<br>and the doubt mark"]
    E --> F["Language model rewords them,<br>code checks the text"]
    C --> G["Saved files in web/records/"]
    D --> G
    F --> G
    G --> H["Static website<br>no server, no AI call"]
    I["Your own file"] --> J["The same viewer/ code<br>inside your browser"]
    J --> K["No category,<br>nothing is sent"]
```

| Folder | What it holds |
| --- | --- |
| `ctg/` | Reading a recording, and the measurements that v7 uses |
| `viewer/` | The measurements, alerts and readings of the website, and opening a file |
| `web/` | The website |
| `agent/`, `mcp_server/`, `kb/` | The language model, its tools and the guideline summaries |
| `evals/` | The test protocol, scoring code and saved results |
| `docs/` | [Reports, history and data notes](docs/README.md) |

## Run it

Python 3.12 is the tested version.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                              # skips what needs the recordings
python scripts/download_data.py     # public recordings, for the other tests
python -m http.server               # then open http://localhost:8000/web/
```

- **Rebuild the website's data:** `PYTHONPATH=. python scripts/build_demo.py`
- **Assess a record with v7:** `python -m agent.explain --record 1004`. This needs a key in `.env` (see `.env.example`) and a model file that is [not in this repository](docs/data.md#how-to-rebuild-the-files).
- **Inspect the tools:** `npx @modelcontextprotocol/inspector@2.18.0 .venv/bin/python -m mcp_server.server`

Outcome fields such as umbilical artery pH and Apgar scores are removed before the language model sees a tool result.

## Data

**Recordings.** This repository contains information from the [CTU-CHB Intrapartum Cardiotocography Database v1.0.0](https://physionet.org/content/ctu-uhb-ctgdb/1.0.0/), which is made available under the [Open Data Commons Attribution License v1.0](https://opendatacommons.org/licenses/by/1-0/). The values and traces derived from it were changed by this project and stay under the same license.

### Expert labels

Expert labels are not in this repository, because their terms do not say whether they may be republished. Tests that need a removed file are skipped.

Citations, library licenses, what was removed and how to rebuild it are in [docs/data.md](docs/data.md).
