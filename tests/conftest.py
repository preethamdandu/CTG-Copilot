"""Skip tests that need locked records, and refuse any other attempt to open them.

A test that needs a locked file carries ``@pytest.mark.locked_records``. It is skipped
unless ``--allow-locked-records`` is given. Without the flag, an audit hook also refuses
to open a locked file, so an unmarked test fails instead of reading it.
The hook covers this process only, not a child process.

``--allow-locked-records`` does not open half B. Tests that also need half B carry
``@pytest.mark.sealed_half_b`` and need ``--open-sealed-half-b`` as well.
"""

from __future__ import annotations

import os
import sys

import pytest

from ctg.config import repo_root
from ctg.sealed import FLAG as SEAL_VARIABLE
from ctg.sealed import FLAG_VALUE

FLAG = "--allow-locked-records"
HALF_B_FLAG = "--open-sealed-half-b"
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
# The public recordings are not in the repository. A test that fails because they were never
# downloaded is reported as skipped, with this reason. With the folder in place nothing changes.
DATA = os.path.join(ROOT, "data") + os.sep
NO_RECORDINGS = not any((repo_root() / "data" / "raw").rglob("*.dat"))
_wanted: list[str] = []
NEEDS = "needs the public recordings; run python scripts/download_data.py"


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
    if NO_RECORDINGS and os.path.realpath(path).startswith(DATA):
        _wanted.append(path)
    if is_locked(path):
        _attempts.append(os.path.basename(path))
        raise PermissionError(f"locked file refused: {os.path.basename(path)}")


sys.addaudithook(_refuse)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(FLAG, action="store_true", help="run tests that read locked records")
    parser.addoption(HALF_B_FLAG, action="store_true", help="also run tests that read sealed half B")


def pytest_configure(config: pytest.Config) -> None:
    global _enabled
    _enabled = not config.getoption(FLAG)
    # A variable left in the shell must not open half B during tests.
    os.environ.pop(SEAL_VARIABLE, None)
    if config.getoption(HALF_B_FLAG):
        os.environ[SEAL_VARIABLE] = FLAG_VALUE


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if NO_RECORDINGS and item.get_closest_marker("integration"):
            item.add_marker(pytest.mark.skip(reason=NEEDS))
        needed = [
            flag
            for marker, flag in (("locked_records", FLAG), ("sealed_half_b", HALF_B_FLAG))
            if item.get_closest_marker(marker) and not config.getoption(flag)
        ]
        if needed:
            item.add_marker(pytest.mark.skip(reason=f"reads locked records; needs {' and '.join(needed)}"))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    if call.when == "setup" and call.excinfo is None:
        _wanted.clear()
    report = (yield).get_result()
    if NO_RECORDINGS and report.failed and (_wanted or DATA in str(report.longrepr)):
        report.outcome = "skipped"
        report.longrepr = (str(item.path), item.location[1] or 0, f"Skipped: {NEEDS}")


@pytest.fixture(autouse=True)
def locked_guard():
    """Fail a test that tried to open a locked file, even if the code hid the error."""
    _attempts.clear()
    yield _attempts
    if _attempts:
        pytest.fail(f"tried to open locked files: {sorted(set(_attempts))}")
