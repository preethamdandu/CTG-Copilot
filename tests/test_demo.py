"""The local viewer: development records only, no network, and only checked explanations."""

import json
import re

import pytest

from ctg.config import repo_root
from ctg.sealed import HALF_B
from scripts import build_demo
from tests.site_files import WEB, index, record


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
        build_demo.build_record(sorted(HALF_B)[0], _row())


def test_the_page_carries_the_notice_and_loads_nothing_from_the_network() -> None:
    page = (WEB / "index.html").read_text()
    assert "Research only, not for clinical use." in page
    link = '<a href="https://github.com/preethamdandu/CTG-Copilot">'
    assert page.count(link) == 1
    for name in ("index.html", "app.js", "common.js", "trace.js", "readings.js", "styles.css"):
        text = (WEB / name).read_text()
        text = re.sub(r'<a href="https://[^"]+">', "", text)  # a link loads nothing until it is clicked
        text = text.replace('"http://www.w3.org/2000/svg"', "")  # the name of the SVG format, never loaded
        assert not re.search(r"https?://|fetch\(|XMLHttpRequest|innerHTML", text)


def test_the_final_result_is_above_the_category_and_equals_the_saved_scores() -> None:
    page = (WEB / "index.html").read_text()
    score = json.loads((repo_root() / "evals" / "results" / "score_v7_half_b.json").read_text())
    v7 = score["v7"]
    low, high = v7["all_eligible"]["model_only_balanced_accuracy_ci95"]
    found = v7["counts"]["pathological"]
    alarms, others = v7["false_alarms"]
    line = page[page.index('id="final-result"') : page.index('id="category"')]
    for text in (
        f"balanced accuracy {v7['all_eligible']['model_only_balanced_accuracy']:.3f} ({low:.3f} to {high:.3f})",
        f"{found['pathological']} of {found['n']} pathological records found",
        f"{alarms} false alarms in {others}",
        f"Below the typical expert ({score['human']['expert_median_balanced_accuracy']:.3f})",
    ):
        assert text in line
    marked, unmarked = (100 * right / n for right, n in (score["doubt"]["marked"], score["doubt"]["not_marked"]))
    doubt = page[page.index('id="doubt"') :]
    assert f"unmarked answers were right {unmarked:.0f}% of the time and marked ones {marked:.0f}%" in doubt
    assert f"scored {score['human']['system_median_on_the_same_labels']['v7']:.3f}" in page


def test_the_note_on_listed_inputs_gives_the_saved_number_of_inputs() -> None:
    examples = [record(row["record_id"])["v7"] for row in index() if row["v7"]]
    assert {len(v7["reasons_from_code"]) for v7 in examples} == {6}
    assert "Only the six strongest of 33 inputs are listed" in (WEB / "app.js").read_text()
