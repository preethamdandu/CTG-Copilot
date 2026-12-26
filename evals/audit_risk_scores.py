"""Compare in-sample and out-of-fold acidosis scores. No language model is called."""

from __future__ import annotations

import json

import numpy as np
from sklearn.metrics import roc_auc_score

from ctg.config import load_config, repo_root
from ctg.features import compute_model_features
from ctg.load import load_record
from ctg.risk_model import load_model, predict_probability
from mcp_server.server import probability_for_record


def main() -> None:
    config = load_config()
    metrics = json.loads((repo_root() / config["risk_model"]["results_json"]).read_text())
    oof_rows = metrics["oof"]
    model = load_model(repo_root() / config["risk_model"]["model_path"])
    raw = repo_root() / config["data"]["raw_dir"]
    labels = []
    in_sample = []
    served = []
    sources = set()
    for row in oof_rows:
        record_id = str(row["record_id"])
        record = load_record(raw / record_id)
        features = compute_model_features(record.fhr, record.uc, record.fs)
        labels.append(int(row["label"]))
        in_sample.append(predict_probability(model, features))
        probability, source = probability_for_record(record_id, model, features)
        served.append(probability)
        sources.add(source)
    y = np.asarray(labels, dtype=int)
    report = {
        "n_trained": int(metrics["n_used"]),
        "n_oof": len(oof_rows),
        "n_excluded": int(metrics["n_excluded"]),
        "old_in_sample_auroc": float(roc_auc_score(y, in_sample)),
        "new_out_of_fold_auroc": float(roc_auc_score(y, served)),
        "saved_oof_auroc": float(metrics["auroc"]),
        "score_sources": sorted(sources),
        "n_scores_changed": int(
            sum(abs(old - new) > 1e-12 for old, new in zip(in_sample, served, strict=True))
        ),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
