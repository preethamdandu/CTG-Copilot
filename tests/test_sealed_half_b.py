"""Half B of the locked records stays closed without its own flag.

The first checks use names that do not exist: without the seal they give
FileNotFoundError, so writing them first could not read a sealed file.
"""

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from ctg.config import repo_root
from evals.split_locked import SMOKE_TEST_ID, split

ROOT = repo_root()
SPLITS = ROOT / "evals" / "splits"
RAW = ROOT / "data" / "raw" / "ctu-uhb-ctgdb"


def _ids(name: str) -> list[str]:
    return (SPLITS / f"{name}.txt").read_text().split()


HALF_A = _ids("test_half_a_record_ids")
HALF_B = _ids("test_half_b_record_ids")


def _child(code: str, **env: str) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if k != "CTG_OPEN_SEALED_HALF_B"}
    return subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env={**clean, **env}, capture_output=True, text=True
    )


def test_the_halves_are_the_committed_split() -> None:
    locked = _ids("test_record_ids")
    assert split(locked) == (HALF_A, HALF_B)
    assert set(HALF_A) | set(HALF_B) == set(locked)
    assert set(HALF_A).isdisjoint(HALF_B)
    assert SMOKE_TEST_ID in HALF_A
    assert len(HALF_A) == len(HALF_B) == 201


def test_the_split_is_not_redone() -> None:
    from evals.split_locked import main

    with pytest.raises(FileExistsError, match="not redone"):
        main()


@pytest.mark.parametrize("suffix", [".hea", ".dat"])
def test_a_half_b_record_cannot_be_opened(suffix: str) -> None:
    with pytest.raises(PermissionError, match="sealed"):
        open(RAW / "no-such-folder" / f"{HALF_B[0]}{suffix}")


def test_numpy_and_the_loader_are_refused_too() -> None:
    from ctg.load import load_record

    with pytest.raises(PermissionError, match="sealed"):
        np.fromfile(RAW / "no-such-folder" / f"{HALF_B[0]}.dat")
    with pytest.raises(PermissionError, match="sealed"):
        load_record(RAW / "no-such-folder" / HALF_B[0])


@pytest.mark.parametrize(
    "name",
    ["evals/results/no-such-folder/risk_model.json", "evals/results/no-such-folder/expert_annotation_summary.json"],
)
def test_older_files_with_half_b_rows_are_refused(name: str) -> None:
    with pytest.raises(PermissionError, match="sealed"):
        open(ROOT / name)


def test_half_b_plots_are_refused() -> None:
    with pytest.raises(PermissionError, match="sealed"):
        open(ROOT / "evals" / "results" / "no-such-folder" / f"both_{HALF_B[0]}.png", "rb")


def test_no_project_code_reads_a_parquet_table() -> None:
    # pyarrow opens files outside Python, so the hook cannot stop it. The two saved tables
    # have a row per record, so no project code may read one.
    for folder in ("agent", "api", "ctg", "evals", "kb", "mcp_server", "scripts", "tests"):
        for path in (ROOT / folder).rglob("*.py"):
            if path != Path(__file__):
                text = path.read_text()
                assert "read_parquet" not in text and "pyarrow" not in text, path


def test_a_real_half_b_record_and_label_stay_closed() -> None:
    from ctg.config import load_config
    from ctg.load import load_record
    from mcp_server.server import compute_features

    assert (RAW / f"{HALF_B[0]}.hea").is_file()
    assert load_config()["data"]["raw_dir"] == "data/raw/ctu-uhb-ctgdb"
    with pytest.raises(PermissionError, match="sealed"):
        load_record(RAW / HALF_B[0])
    assert compute_features(HALF_B[0])["ok"] is False


def test_the_annotation_file_can_only_be_read_through_its_loader() -> None:
    with pytest.raises(PermissionError, match="sealed"):
        open(ROOT / "data" / "raw" / "ExpertAnnCTU-UHB-CTG_no-such-file.csv")


def test_the_annotation_loader_drops_half_b_rows(tmp_path: Path) -> None:
    from ctg.annotations import load_annotations

    path = tmp_path / "annotations.csv"
    path.write_text(f"rec_id,expert_id,eval_step2\n1004,1,1\n{HALF_B[0]},1,2\n{HALF_A[0]},1,3\n")
    assert [row["rec_id"] for row in load_annotations(path)] == ["1004", HALF_A[0]]


def test_unlocking_the_test_set_does_not_open_half_b() -> None:
    from evals.run_evals import refuse_locked_test_ids

    refuse_locked_test_ids([{"record_id": HALF_A[0]}], unlock_test=True)
    with pytest.raises(PermissionError, match="sealed"):
        refuse_locked_test_ids([{"record_id": HALF_B[0]}], unlock_test=True)


def test_other_programs_that_import_the_project_are_refused() -> None:
    path = RAW / "no-such-folder" / f"{HALF_B[0]}.hea"
    code = f"import ctg; open({str(path)!r})"
    assert "PermissionError" in _child(code).stderr
    # Only the exact value opens it.
    assert "PermissionError" in _child(code, CTG_OPEN_SEALED_HALF_B="1").stderr
    assert "FileNotFoundError" in _child(code, CTG_OPEN_SEALED_HALF_B="open-half-b").stderr


def test_dev_and_half_a_names_are_not_sealed() -> None:
    for record_id in ("1004", HALF_A[0]):
        with pytest.raises(FileNotFoundError):
            # No suffix that the locked-record test guard knows.
            open(ROOT / "evals" / "no-such-folder" / f"{record_id}.json")
