"""Checks that need the downloaded CTU-UHB files."""

from pathlib import Path

import pandas as pd
import pytest
import wfdb

from ctg.config import load_config, repo_root
from ctg.download import download_database, local_record_ids
from ctg.load import build_records_table, load_record, write_records_table

pytestmark = pytest.mark.integration

RAW = repo_root() / "data" / "raw" / "ctu-uhb-ctgdb"


def _require_download() -> None:
    if len(local_record_ids(RAW)) != 552:
        pytest.skip("CTU-UHB is not downloaded; run python scripts/download_data.py")


@pytest.mark.locked_records
@pytest.mark.sealed_half_b
def test_all_552_records_load() -> None:
    _require_download()
    ids = local_record_ids(RAW)
    assert len(ids) == 552
    for record_id in ids:
        record = wfdb.read_record(str(RAW / record_id), layout="uniform")
        assert record.metadata.fs == 4
        assert [signal.name for signal in record.metadata.signals] == ["FHR", "UC"]
        assert record.signals.values.shape[0] == record.metadata.n_frames


def test_download_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    _require_download()

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("dl_database was called even though every record is present")

    monkeypatch.setattr("ctg.download.wfdb.dl_database", fail_if_called)
    ids = download_database(RAW)
    assert len(ids) == 552


@pytest.mark.locked_records
def test_record_1001_ph_from_the_real_header() -> None:
    _require_download()
    record = load_record(RAW / "1001")
    assert record.metadata["ph"] == 7.14
    assert record.metadata["gest_weeks"] == 37
    assert record.fs == 4
    assert record.fhr.shape == record.uc.shape


@pytest.mark.locked_records
@pytest.mark.sealed_half_b
def test_records_parquet_has_one_row_per_record(tmp_path: Path) -> None:
    _require_download()
    frame = write_records_table(RAW, tmp_path / "records.parquet")
    assert len(frame) == 552
    assert frame["record_id"].is_unique
    assert frame["ph"].notna().all()
    row = frame.loc[frame["record_id"] == "1001"].iloc[0]
    assert row["ph"] == 7.14
    assert row["gest_weeks"] == 37
    assert row["delivery_type"] == "vaginal"

    # Published split: 506 vaginal deliveries and 46 cesarean deliveries.
    # The 2001–2046 block is the cesarean group in this database version.
    cesarean = frame[frame["record_id"].astype(int) >= 2000]
    vaginal = frame[frame["record_id"].astype(int) < 2000]
    assert len(cesarean) == 46
    assert len(vaginal) == 506
    assert set(cesarean["deliv_type"]) == {2}
    assert 2 not in set(vaginal["deliv_type"])
    assert (frame["delivery_type"] == "cesarean").sum() == 46
    assert (frame["delivery_type"] == "vaginal").sum() == 506


@pytest.mark.locked_records
@pytest.mark.sealed_half_b
def test_risk_model_results_match_out_of_fold_scores() -> None:
    import json

    import numpy as np
    from sklearn.metrics import roc_auc_score

    path = repo_root() / "evals" / "results" / "risk_model.json"
    if not path.exists():
        pytest.skip("risk model has not been trained; run python -m ctg.risk_model")
    metrics = json.loads(path.read_text())
    labels = np.array([row["label"] for row in metrics["oof"]])
    scores = np.array([row["oof_probability"] for row in metrics["oof"]])
    assert metrics["auroc_source"] == "out_of_fold_predictions"
    assert metrics["auroc"] == pytest.approx(roc_auc_score(labels, scores))
    low, high = metrics["auroc_ci95"]
    assert low <= metrics["auroc"] <= high
    assert "ph" not in metrics["features"]
    assert metrics["n_used"] + metrics["n_excluded"] == 552


@pytest.mark.locked_records
@pytest.mark.sealed_half_b
def test_configured_records_table_can_be_built() -> None:
    _require_download()
    config = load_config()
    out = repo_root() / config["data"]["records_parquet"]
    frame = build_records_table(RAW)
    assert len(frame) == int(config["data"]["expected_records"])
    assert out.name == "records.parquet"
