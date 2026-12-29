"""What version 3 would change in the alerts, on invented alerts, and the saved list."""

import json

from ctg.config import repo_root
from scripts import next_reading_safety as safety


def _alert(kind: str, start: int, end: int, **more: int) -> dict:
    return {"kind": kind, "start": start, "end": end, **more}


def test_an_alert_is_lost_when_no_first_alert_of_its_family_is_left_there() -> None:
    old = [_alert("fall_5", 100, 500, seconds=400), _alert("variability_low", 0, 3600, minutes=55), _alert("slow", 0, 700), _alert("fall_3", 900, 1100, seconds=200)]
    new = [_alert("fall_3", 100, 380, seconds=280), _alert("variability_30", 600, 3000, minutes=35), _alert("fall_5", 2000, 2400, seconds=400)]
    assert [alert["kind"] for alert in safety.lost_first(old, new)] == ["fall_5", "slow"]
    assert safety.lost_first(old, old) == []


def test_the_saved_list_and_the_document_agree() -> None:
    saved = json.loads(safety.OUT.read_text())
    text = (repo_root() / "docs" / "next_reading_safety.md").read_text()
    assert saved["recordings"] == 149 and saved["invented_seeds"] not in (20261228, 20261229)
    for row in safety.lost_rows(saved) + safety.alert_rows(saved) + safety.invented_rows(saved):
        assert row in text, row
