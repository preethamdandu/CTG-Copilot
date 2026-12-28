"""The local viewer: development records only, no network, and only checked explanations."""

import json
import re

import pytest

from ctg.config import repo_root
from ctg.sealed import HALF_B
from scripts import build_demo

WEB = repo_root() / "web"


def _row(**change) -> dict:
    return {
        "record_id": "1004",
        "status": "completed",
        "category": "normal",
        "class_probabilities": {"normal": 1.0, "suspicious": 0.0, "pathological": 0.0},
        "doubtful": False,
        "doubt_reasons": [],
        "reasons_from_code": [{"field": "stv_ms", "value": 1.0}],
        "explanation": {"summary": "x"},
        "guidelines": [{"id": "g"}],
        "problems": [],
        "messages": ["never shown"],
    } | change


def test_only_a_checked_explanation_is_shown() -> None:
    good = build_demo.demo_row(_row())
    assert good["explanation"] and good["guidelines"] and "messages" not in good
    assert good["reasons_from_code"][0]["unit"] == "ms"
    bad = build_demo.demo_row(_row(problems=["x is missing"]))
    assert bad["explanation"] is None and bad["guidelines"] == []


def test_half_b_is_refused() -> None:
    with pytest.raises(PermissionError):
        build_demo.build([_row(record_id=sorted(HALF_B)[0])])


def test_the_page_carries_the_notice_and_loads_nothing_from_the_network() -> None:
    page = (WEB / "index.html").read_text()
    assert "Research only, not for clinical use." in page
    for name in ("index.html", "app.js", "styles.css"):
        assert not re.search(r"https?://|fetch\(|XMLHttpRequest|innerHTML", (WEB / name).read_text())


def test_the_saved_data_holds_ten_development_records_and_no_outcome() -> None:
    text = (WEB / "demo_data.js").read_text()
    rows = json.loads(text[text.index("=") + 1 :].rstrip().rstrip(";"))
    assert len(rows) == 10
    assert HALF_B.isdisjoint(row["record_id"] for row in rows)
    allowed = {*build_demo.KEEP, "reasons_from_code", "explanation", "guidelines", "trace"}
    assert all(set(row) == allowed and len(row["trace"]["fhr"]) == 3600 for row in rows)
