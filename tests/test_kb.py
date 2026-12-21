"""Guideline schema, placeholder retrieval, and the recall gate."""

from pathlib import Path

import pytest
import yaml

from ctg.config import repo_root
from kb.retrieve import load_guidelines, recall_at_k, search, validate_guidelines

QUERIES = repo_root() / "kb" / "retrieval_queries.yaml"


def test_placeholder_guidelines_match_the_schema() -> None:
    entries = load_guidelines()
    assert len(entries) == 3
    assert len({entry["id"] for entry in entries}) == 3
    assert all(entry["source"] == "PLACEHOLDER" for entry in entries)


def test_duplicate_ids_are_rejected() -> None:
    entries = load_guidelines()
    duplicate = [entries[0], dict(entries[0])]
    with pytest.raises(ValueError, match="duplicate"):
        validate_guidelines(duplicate)


def test_summary_over_sixty_words_is_rejected() -> None:
    entry = dict(load_guidelines()[0])
    entry["summary"] = " ".join(["word"] * 61)
    with pytest.raises(ValueError, match="60"):
        validate_guidelines([entry])


def test_search_ranks_the_matching_placeholder_first() -> None:
    hits = search("placeholder deceleration", k=3)
    assert hits[0]["id"] == "PLACEHOLDER-DECEL"


def test_recall_gate_waits_for_fifteen_author_queries() -> None:
    loaded = yaml.safe_load(QUERIES.read_text())
    queries = loaded["queries"]
    if len(queries) < 15:
        pytest.skip("author has not written the 15 retrieval queries yet")
    assert recall_at_k(queries, k=5) >= 0.8


def test_recall_counts_a_query_only_when_every_expected_id_is_found(tmp_path: Path) -> None:
    guidelines = tmp_path / "guidelines.yaml"
    guidelines.write_text(
        yaml.safe_dump(
            [
                {
                    "id": "A",
                    "source": "PLACEHOLDER",
                    "section": "0",
                    "pattern": "late deceleration",
                    "summary": "A late deceleration starts after the contraction begins.",
                    "recommended_actions": ["Review the trace."],
                },
                {
                    "id": "B",
                    "source": "PLACEHOLDER",
                    "section": "0",
                    "pattern": "baseline heart rate",
                    "summary": "The baseline is the mean heart rate between periodic changes.",
                    "recommended_actions": ["Record the baseline."],
                },
            ]
        )
    )
    queries = [{"query": "late deceleration", "expected_ids": ["A"]}]
    assert recall_at_k(queries, k=1, path=guidelines) == 1.0
