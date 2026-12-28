"""Tests that need locked records are skipped by default, and nothing else can open them."""

import subprocess
import sys

import pytest

from ctg.config import repo_root

ROOT = repo_root()


def _locked_id() -> str:
    return (ROOT / "evals" / "splits" / "test_record_ids.txt").read_text().split()[0]


@pytest.mark.parametrize("folder", ["data/raw/ctu-uhb-ctgdb"])
def test_opening_a_locked_record_is_refused_before_the_file_is_read(folder: str, locked_guard) -> None:
    # The name does not exist, so without the guard this is FileNotFoundError, not a read.
    with pytest.raises(PermissionError, match="locked|sealed"):
        open(ROOT / folder / f"{_locked_id()}.no-such-file")
    locked_guard.clear()


def test_the_annotation_file_is_refused(locked_guard) -> None:
    with pytest.raises(PermissionError, match="locked|sealed"):
        open(ROOT / "data" / "raw" / "ExpertAnnCTU-UHB-CTG_no-such-file.csv")
    locked_guard.clear()


def test_marked_tests_are_reported_as_skipped_without_the_flag() -> None:
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", "tests/test_pos_missing.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout
    assert "1 skipped" in out
    assert "passed" not in out
    assert "--allow-locked-records" in out
