"""Load guideline entries and rank them with BM25.

BM25 is implemented here so retrieval does not need another dependency.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from ctg.config import repo_root

REQUIRED_FIELDS = (
    "id",
    "source",
    "section",
    "pattern",
    "summary",
    "recommended_actions",
)
MAX_SUMMARY_WORDS = 60
_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokens."""
    return _TOKEN.findall(text.lower())


def guidelines_path() -> Path:
    """Default path of the guideline file."""
    return repo_root() / "kb" / "guidelines.yaml"


def load_guidelines(path: Path | None = None) -> list[dict[str, Any]]:
    """Load and validate guideline entries."""
    source = path if path is not None else guidelines_path()
    loaded = yaml.safe_load(source.read_text())
    if not isinstance(loaded, list):
        raise ValueError(f"{source} must contain a YAML list")
    validate_guidelines(loaded)
    return loaded


def validate_guidelines(entries: list[dict[str, Any]]) -> None:
    """Check the guideline schema, unique ids, and the summary word limit."""
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"entry {index} is not a mapping")
        missing = [field for field in REQUIRED_FIELDS if field not in entry]
        if missing:
            raise ValueError(f"entry {index} is missing {missing}")
        entry_id = entry["id"]
        if not isinstance(entry_id, str) or not entry_id:
            raise ValueError(f"entry {index} has an empty id")
        if entry_id in seen:
            raise ValueError(f"duplicate guideline id: {entry_id}")
        seen.add(entry_id)
        summary = entry["summary"]
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError(f"{entry_id} has an empty summary")
        n_words = len(summary.split())
        if n_words > MAX_SUMMARY_WORDS:
            raise ValueError(f"{entry_id} summary has {n_words} words; limit is {MAX_SUMMARY_WORDS}")
        actions = entry["recommended_actions"]
        if not isinstance(actions, list) or not actions or not all(isinstance(item, str) and item for item in actions):
            raise ValueError(f"{entry_id} needs a non-empty list of recommended actions")
        for field in ("source", "section", "pattern"):
            if not isinstance(entry[field], str) or not str(entry[field]).strip():
                raise ValueError(f"{entry_id} has an empty {field}")


def _document_text(entry: dict[str, Any]) -> str:
    actions = " ".join(entry["recommended_actions"])
    return " ".join([entry["id"], entry["pattern"], entry["summary"], actions])


class BM25Index:
    """Okapi BM25 over guideline entries."""

    def __init__(self, entries: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> None:
        self.entries = entries
        self.k1 = k1
        self.b = b
        self.docs = [tokenize(_document_text(entry)) for entry in entries]
        self.doc_len = [len(doc) for doc in self.docs]
        self.avgdl = (sum(self.doc_len) / len(self.docs)) if self.docs else 0.0
        self.df: Counter[str] = Counter()
        for doc in self.docs:
            self.df.update(set(doc))
        self.n_docs = len(self.docs)

    def score(self, query: str, doc_index: int) -> float:
        """BM25 score of one document for ``query``."""
        tokens = tokenize(query)
        if not tokens or self.n_docs == 0:
            return 0.0
        frequencies = Counter(self.docs[doc_index])
        length = self.doc_len[doc_index]
        score = 0.0
        for term in tokens:
            freq = frequencies.get(term, 0)
            if freq == 0:
                continue
            doc_freq = self.df[term]
            idf = math.log(1.0 + (self.n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            denom = freq + self.k1 * (1.0 - self.b + self.b * length / self.avgdl)
            score += idf * (freq * (self.k1 + 1.0) / denom)
        return score

    def search(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        """Return the top ``k`` entries for ``query``."""
        if k < 1:
            raise ValueError("k must be at least 1")
        ranked = sorted(
            range(self.n_docs),
            key=lambda index: self.score(query, index),
            reverse=True,
        )
        return [self.entries[index] for index in ranked[:k]]


def search(query: str, k: int = 5, path: Path | None = None) -> list[dict[str, Any]]:
    """Return up to ``k`` guideline entries ranked by BM25."""
    entries = load_guidelines(path)
    return BM25Index(entries).search(query, k=k)


def recall_at_k(
    queries: list[dict[str, Any]],
    k: int = 5,
    path: Path | None = None,
) -> float:
    """Fraction of queries whose expected ids all appear in the top ``k`` hits.

    A query counts as a hit only when every id in ``expected_ids`` is present.
    """
    if not queries:
        raise ValueError("no retrieval queries")
    index = BM25Index(load_guidelines(path))
    hits = 0
    for item in queries:
        found = {entry["id"] for entry in index.search(str(item["query"]), k=k)}
        expected = set(item["expected_ids"])
        if expected and expected <= found:
            hits += 1
    return hits / len(queries)
