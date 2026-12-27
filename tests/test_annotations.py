"""Expert-annotation consensus, agreement, and the locked split."""

import pytest

from ctg.annotations import consensus_table, expert_agreement, expert_vote, fleiss_kappa, plurality


def test_expert_vote_ignores_uninterpretable_and_rejects_conflict() -> None:
    assert expert_vote(["-1", "1"]) == "normal"
    assert expert_vote(["2", "2"]) == "suspicious"
    assert expert_vote(["1", "3"]) is None
    assert expert_vote(["-1"]) is None


def test_plurality_marks_a_tie_as_no_consensus() -> None:
    label, split = plurality(["normal", "suspicious"])
    assert label == "no consensus"
    assert split == {"normal": 1, "suspicious": 1, "pathological": 0}
    label, _split = plurality(["pathological", "pathological", "normal"])
    assert label == "pathological"


def test_consensus_uses_one_vote_per_expert() -> None:
    rows = [
        {"rec_id": "1001", "expert_id": "1", "eval_step1": "1", "eval_step2": "1", "eval_step3": "1"},
        {"rec_id": "1001", "expert_id": "1", "eval_step1": "1", "eval_step2": "2", "eval_step3": "1"},
        {"rec_id": "1001", "expert_id": "2", "eval_step1": "1", "eval_step2": "2", "eval_step3": "-1"},
        {"rec_id": "1001", "expert_id": "3", "eval_step1": "2", "eval_step2": "2", "eval_step3": "3"},
    ]
    table = consensus_table(rows)
    assert table["1001"]["eval_step1"]["consensus"] == "normal"
    assert table["1001"]["eval_step1"]["votes"]["normal"] == 2
    assert table["1001"]["eval_step2"]["consensus"] == "suspicious"
    assert table["1001"]["eval_step2"]["n_votes"] == 2


def test_fleiss_kappa_is_one_when_every_rater_agrees() -> None:
    assert fleiss_kappa([["normal", "normal", "normal"], ["suspicious", "suspicious"]]) == 1.0


def test_dev_and_test_splits_are_disjoint_and_cover_552() -> None:
    from ctg.config import repo_root

    root = repo_root()
    dev = [
        line.strip()
        for line in (root / "evals" / "splits" / "dev_record_ids.txt").read_text().splitlines()
        if line.strip()
    ]
    test = [
        line.strip()
        for line in (root / "evals" / "splits" / "test_record_ids.txt").read_text().splitlines()
        if line.strip()
    ]
    assert len(dev) == 150
    assert len(set(dev)) == 150
    assert len(test) == 402
    assert len(set(test)) == 402
    assert set(dev).isdisjoint(test)
    assert len(set(dev) | set(test)) == 552


@pytest.mark.locked_records
def test_pos_ii_st_is_samples_at_4_hz() -> None:
    from ctg.config import load_config, repo_root
    from ctg.load import load_record

    raw = repo_root() / load_config()["data"]["raw_dir"]
    expected = {"1001": 14400, "1057": 16200, "1068": 15423}
    for record_id, samples in expected.items():
        record = load_record(raw / record_id)
        assert record.fs == 4.0
        assert record.metadata["pos_ii_stage_sample"] == samples
        assert record.metadata["pos_ii_stage_sample"] / record.fs == samples / 4.0


def test_expert_agreement_compares_with_the_other_experts() -> None:
    rows = [
        {"rec_id": "1001", "expert_id": "1", "eval_step1": "1", "eval_step2": "1", "eval_step3": "1"},
        {"rec_id": "1001", "expert_id": "2", "eval_step1": "1", "eval_step2": "1", "eval_step3": "1"},
        {"rec_id": "1001", "expert_id": "3", "eval_step1": "2", "eval_step2": "1", "eval_step3": "1"},
    ]
    result = expert_agreement(rows, "eval_step1")
    # Holding out either normal expert leaves a tie, so only expert 3 is scored.
    assert result["scored"] == 1
    assert result["agreed"] == 0
    assert result["skipped_no_consensus"] == 2
    assert result["per_class"]["suspicious"]["agreed"] == 0
