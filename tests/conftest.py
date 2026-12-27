"""Skip tests that need locked records, and refuse any other attempt to open them.

A test that needs a locked file carries ``@pytest.mark.locked_records``. It is skipped
unless ``--allow-locked-records`` is given. Without the flag, an audit hook also refuses
to open a locked file, so an unmarked test fails instead of reading it.
The hook covers this process only, not a child process.
"""

from __future__ import annotations

import os
import sys

import pytest

from ctg.config import repo_root

FLAG = "--allow-locked-records"
ROOT = os.path.realpath(repo_root())
LOCKED_IDS = frozenset((repo_root() / "evals" / "splits" / "test_record_ids.txt").read_text().split())
# Files with rows for every record, locked ones included.
LOCKED_FILES = frozenset(
    {
        "records.parquet",
        "features.parquet",
        "expert_annotation_summary.json",
        "reference2_labels.json",
        "risk_model.json",
        "risk_model_inputs4.json",
        "risk_model_single_window.json",
        "usable_uc_summary.json",
    }
)
_enabled = False
_attempts: list[str] = []


def is_locked(path: str) -> bool:
    real = os.path.realpath(path)
    if not real.startswith(ROOT + os.sep):
        return False
    name = os.path.basename(real)
    if os.sep + "raw" + os.sep in real and name.split(".")[0] in LOCKED_IDS:
        return True
    return name.startswith("ExpertAnnCTU-UHB") or name in LOCKED_FILES


def _refuse(event: str, args: tuple) -> None:
    if not _enabled or event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    path = os.fsdecode(args[0])
    if is_locked(path):
        _attempts.append(os.path.basename(path))
        raise PermissionError(f"locked file refused: {os.path.basename(path)}")


sys.addaudithook(_refuse)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(FLAG, action="store_true", help="run tests that read locked records")


def pytest_configure(config: pytest.Config) -> None:
    global _enabled
    _enabled = not config.getoption(FLAG)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption(FLAG):
        return
    for item in items:
        if item.get_closest_marker("locked_records"):
            item.add_marker(pytest.mark.skip(reason=f"reads locked records; needs {FLAG}"))


@pytest.fixture(autouse=True)
def locked_guard():
    """Fail a test that tried to open a locked file, even if the code hid the error."""
    _attempts.clear()
    yield _attempts
    if _attempts:
        pytest.fail(f"tried to open locked files: {sorted(set(_attempts))}")
