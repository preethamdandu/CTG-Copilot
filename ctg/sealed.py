"""Keep half B of the locked records closed until the next version is tested.

Importing any project package installs an audit hook that refuses to open, for reading or
writing, a file with half B data: record files, plots, older result files with a row per
record, and the expert annotation file. ``ctg.annotations.load_annotations`` is the only
reader of that file, and it drops half B rows.

To open half B, set the environment variable ``CTG_OPEN_SEALED_HALF_B=open-half-b``.
``--unlock-test`` does not open it. The MCP client does not pass this variable to the
server process, so the server stays sealed until that is changed on purpose.

The hook covers Python programs that import this project. It does not stop a shell
command, git, another program, or a library that opens files outside Python.
Parquet readers are one such case: a test checks that no project code uses one.
See evals/PROTOCOL.md. Research and education only — not medical advice.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager

FLAG = "CTG_OPEN_SEALED_HALF_B"
FLAG_VALUE = "open-half-b"
ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), os.pardir))
IDS_PATH = os.path.join(ROOT, "evals", "splits", "test_half_b_record_ids.txt")
# Files with a row for every record, half B included. Names are compared in lower case.
SEALED_FILES = frozenset(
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
SEALED_PATHS = (os.path.join("reference_overlap_validation", "summary.json"),)
ANNOTATION_PREFIX = "expertannctu-uhb"
_ID = re.compile(r"(?<!\d)\d{4}(?!\d)")
_reading_annotations = False
_installed = False


def _load_ids() -> frozenset[str]:
    # A missing or short list must stop the program, not open the records.
    with open(IDS_PATH) as handle:
        ids = frozenset(handle.read().split())
    if len(ids) != 201:
        raise RuntimeError(f"{IDS_PATH} must list the 201 half B records")
    return ids


HALF_B = _load_ids()


def half_b_is_open() -> bool:
    return os.environ.get(FLAG) == FLAG_VALUE


def is_sealed_path(path: str) -> bool:
    """True for a file inside the project that holds half B data."""
    real = os.path.realpath(path)
    if not real.startswith(ROOT + os.sep):
        return False
    name = os.path.basename(real).lower()
    stem, suffix = os.path.splitext(name)
    if name.split(".")[0] in HALF_B:
        return True
    if suffix == ".png" and not HALF_B.isdisjoint(_ID.findall(stem)):
        return True
    if name.startswith(ANNOTATION_PREFIX):
        return not _reading_annotations
    return name in SEALED_FILES or real.lower().endswith(SEALED_PATHS)


def refuse_half_b(record_ids: object) -> None:
    """Stop a run or score that lists a half B record."""
    found = {str(record_id) for record_id in record_ids} & HALF_B  # type: ignore[attr-defined]
    if found and not half_b_is_open():
        raise PermissionError(f"{len(found)} half B records are sealed; see ctg/sealed.py")


@contextmanager
def annotation_reader() -> Iterator[None]:
    """Let ``load_annotations`` open the annotation file. Do not use it elsewhere."""
    global _reading_annotations
    _reading_annotations = True
    try:
        yield
    finally:
        _reading_annotations = False


def _hook(event: str, args: tuple) -> None:
    if event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)) or half_b_is_open():
        return
    path = os.fsdecode(args[0])
    if is_sealed_path(path):
        raise PermissionError(f"sealed half B file refused: {os.path.basename(path)}; see ctg/sealed.py")


def install() -> None:
    global _installed
    if not _installed:
        sys.addaudithook(_hook)
        _installed = True
