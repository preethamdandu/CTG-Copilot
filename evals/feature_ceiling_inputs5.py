"""Feature ceilings for inputs-4, inputs-5, and inputs-5 plus the new features.

Plan and definitions: evals/NEW_FEATURES.md. Models, folds, seed, and settings are
the ones in evals/feature_ceiling.py. Development records only. No model call.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from agent.mcp_tools import sanitize_tool_result
from ctg.config import load_config, repo_root
from ctg.decel_features import NEW_FEATURE_NAMES, deceleration_features
from ctg.load import load_record
from ctg.window import stage_two_end_sample
from evals.feature_ceiling import FEATURE_NAMES, _as_float, _models, load_dev_matrix
from evals.feature_ceiling_v4_inputs import RISK, _job
from evals.run_evals import require_inputs4
from mcp_server.server import feature_payload, predict_risk


def _rows(record_id: str) -> tuple[list[float], list[float], float]:
    record = load_record(repo_root() / load_config()["data"]["raw_dir"] / record_id)
    payload = feature_payload(
        record_id, record.fhr, record.uc, record.fs, input_version="inputs-5", metadata=record.metadata
    )
    end = stage_two_end_sample(record.metadata, int(record.fhr.size))
    new = deceleration_features(record.fhr, record.uc, record.fs, end)
    risk = sanitize_tool_result("predict_risk", predict_risk(record_id))[RISK]
    return [_as_float(payload[name]) for name in FEATURE_NAMES], [new[n] for n in NEW_FEATURE_NAMES], float(risk)


def main() -> None:
    require_inputs4()
    results = repo_root() / "evals" / "results"
    out = results / "feature_ceiling_dev_inputs5.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    ids, inputs4, labels = load_dev_matrix()
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(_rows, ids, chunksize=8))
        inputs5 = np.asarray([row[0] for row in rows])
        new = np.asarray([row[1] for row in rows])
        risk = np.asarray([row[2] for row in rows])
        sets = {
            "inputs-4": inputs4,
            "inputs-5": inputs5,
            "inputs-5 + new": np.column_stack([inputs5, new]),
        }
        jobs = [
            (model, name + suffix, np.column_stack([matrix, risk]) if suffix else matrix, labels)
            for suffix in ("", " + risk")
            for name, matrix in sets.items()
            for model in _models()
        ]
        models = list(pool.map(_job, jobs))
    # The inputs-4 rows must reproduce the saved ceiling.
    saved = {(m["inputs"], m["model"]): m for m in json.loads((results / "feature_ceiling_dev_v4_inputs.json").read_text())["models"]}
    names = {"inputs-4": "features_25", "inputs-4 + risk": "features_25_plus_risk"}
    for row in models:
        if row["inputs"] in names:
            old = saved[(names[row["inputs"]], row["model"])]
            if row["folds"] != old["folds"] or row["pooled_by_repeat"] != old["pooled_by_repeat"]:
                raise ValueError(f"{row['inputs']} {row['model']} does not reproduce the saved ceiling")
    report = {
        "n_eligible_dev": len(labels),
        "feature_names": [*FEATURE_NAMES, RISK],
        "new_feature_names": list(NEW_FEATURE_NAMES),
        "records_missing_new_features": {
            name: [i for i, value in zip(ids, new[:, k], strict=True) if np.isnan(value)]
            for k, name in enumerate(NEW_FEATURE_NAMES)
        },
        "models": models,
    }
    with out.open("x") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(report["records_missing_new_features"])
    for m in models:
        print(m["model"], "|", m["inputs"], {k: [round(v[s], 3) for s in ("mean", "min", "max")] for k, v in m["pooled_by_repeat"].items()})


if __name__ == "__main__":
    main()
