"""Idempotent CTU-UHB download."""

from pathlib import Path

import pytest

from ctg import download


def test_download_skips_records_already_on_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "raw"
    dest.mkdir()
    for record_id in ("1001", "1002"):
        (dest / f"{record_id}.hea").write_text("header")
        (dest / f"{record_id}.dat").write_bytes(b"\x00")
    monkeypatch.setattr(download, "remote_record_ids", lambda database: ["1001", "1002"])
    calls: list[list[str]] = []

    def fail_if_called(*_args, **_kwargs):
        calls.append(["called"])

    monkeypatch.setattr(download.wfdb, "dl_database", fail_if_called)
    ids = download.download_database(dest, expected_count=2)
    assert ids == ["1001", "1002"]
    assert calls == []


def test_download_fetches_only_missing_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "raw"
    dest.mkdir()
    (dest / "1001.hea").write_text("header")
    (dest / "1001.dat").write_bytes(b"\x00")
    monkeypatch.setattr(download, "remote_record_ids", lambda database: ["1001", "1002"])
    calls: list[list[str]] = []

    def fake_dl(_database, dl_dir, records, **_kwargs):
        calls.append(list(records))
        for record_id in records:
            Path(dl_dir, f"{record_id}.hea").write_text("h")
            Path(dl_dir, f"{record_id}.dat").write_bytes(b"\x00")

    monkeypatch.setattr(download.wfdb, "dl_database", fake_dl)
    ids = download.download_database(dest, expected_count=2)
    assert calls == [["1002"]]
    assert ids == ["1001", "1002"]


def test_download_rejects_unexpected_remote_count(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(download, "remote_record_ids", lambda database: ["1001"])
    with pytest.raises(RuntimeError, match="expected 552"):
        download.download_database(tmp_path / "raw")


def test_header_without_dat_is_not_complete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "raw"
    dest.mkdir()
    (dest / "1001.hea").write_text("header")
    monkeypatch.setattr(download, "remote_record_ids", lambda database: ["1001"])
    calls: list[list[str]] = []

    def fake_dl(_database, dl_dir, records, **_kwargs):
        calls.append(list(records))
        for record_id in records:
            Path(dl_dir, f"{record_id}.dat").write_bytes(b"\x00")

    monkeypatch.setattr(download.wfdb, "dl_database", fake_dl)
    ids = download.download_database(dest, expected_count=1)
    assert calls == [["1001"]]
    assert ids == ["1001"]
