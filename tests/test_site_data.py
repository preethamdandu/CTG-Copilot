"""The recordings on the website: development records only, one file each, and no expert label."""

import json
import re

import pytest

from ctg.config import repo_root
from ctg.sealed import HALF_B
from scripts import build_demo
from tests.site_files import RECORDS, index, record, shown_ids

SPLITS = repo_root() / "evals" / "splits"
DEV = (SPLITS / "dev_record_ids.txt").read_text().split()
TEST = set((SPLITS / "test_record_ids.txt").read_text().split())
EXAMPLES = ["1382", "1417", "1067", "1127", "1325", "1303", "1211", "1450", "1488", "1165"]


def test_only_the_150_ids_and_two_older_examples_are_listed() -> None:
    # 1382 and 1165 were examples before. They come from half A, which evals/PROTOCOL.md counts
    # as development data since 2026-12-27. No other half A record, and no half B record, is used.
    ids = [row["record_id"] for row in index()]
    assert len(DEV) == 150 and len(ids) == len(set(ids)) == 152
    assert set(ids) - set(DEV) == TEST & set(ids) == {"1382", "1165"} == build_demo.HALF_A_EXAMPLES
    assert HALF_B.isdisjoint(ids)
    assert {path.stem for path in RECORDS.glob("*.js")} == {"index", *shown_ids()}


def test_a_test_record_is_refused_before_its_file_is_opened() -> None:
    for record_id in (min(TEST - build_demo.HALF_A_EXAMPLES), min(HALF_B)):
        with pytest.raises(PermissionError):
            build_demo.build_record(record_id, None)


def test_a_record_that_cannot_be_processed_is_listed_with_the_reason() -> None:
    failed = {row["record_id"]: row["problem"] for row in index() if row["problem"]}
    assert len(failed) == 13
    assert all("end of the first stage" in reason for reason in failed.values())


def test_only_the_ten_examples_have_a_v7_category() -> None:
    assert [row["record_id"] for row in index() if row["v7"]] == EXAMPLES
    for record_id in shown_ids():
        assert (record(record_id)["v7"] is not None) == (record_id in EXAMPLES)


def test_the_v7_part_equals_the_saved_result() -> None:
    saved = {str(row["record_id"]): row for row in json.loads(build_demo.TRIAL.read_text())["rows"]}
    for record_id in EXAMPLES:
        assert record(record_id)["v7"] == json.loads(json.dumps(build_demo.demo_row(saved[record_id])))


def test_a_file_has_only_the_expected_fields_and_an_hour_of_signal() -> None:
    for record_id in shown_ids():
        data = record(record_id)
        assert set(data) == build_demo.RECORD_FIELDS
        assert len(data["trace"]["fhr"]) == len(data["trace"]["uc"]) == 3600


def _keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    return {key for item in value for key in _keys(item)} if isinstance(value, list) else set()


def test_no_file_holds_a_label_an_expert_answer_or_a_verdict_on_v7() -> None:
    banned = re.compile(r"expert|label|consensus|vote|correct|wrong|right|truth|agree|miss_|eligible|split", re.I)
    for data in [index(), *map(record, shown_ids())]:
        assert not [key for key in _keys(data) if banned.search(key)]
    # The saved v7 text may use these words for other things ("correct reversible causes").
    for record_id in shown_ids():
        assert not banned.search(json.dumps({**record(record_id), "v7": None}))


def test_building_again_gives_the_same_file() -> None:
    row = next(r for r in json.loads(build_demo.TRIAL.read_text())["rows"] if str(r["record_id"]) == "1417")
    for record_id, saved in (("1417", row), ("1004", None)):
        built = json.loads(json.dumps(build_demo.build_record(record_id, saved)))
        assert built == record(record_id)
