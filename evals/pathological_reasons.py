"""Hand-coded reasons v4 and v5 gave for the 20 pathological records.

Coding rules: evals/PROTOCOL.md, addendum "locked files opened by tests, window limits, and
side check C". The coding was done by reading the answers. The code checks that every
quote is in the saved answer, then counts. No model call.
"""

from __future__ import annotations

import json
from collections import Counter

from ctg.config import repo_root

def _coding() -> dict:
    """The hand coding, one entry per record. It names the pathological records, so it is
    not in the public copy. See "Expert labels" in README.md."""
    path = repo_root() / "evals" / "results" / "pathological_reasons_coding.json"
    if not path.is_file():
        raise FileNotFoundError(f"{path.name} is not in the public copy: it shows expert labels")
    return json.loads(path.read_text())


def explanation(case: dict, version: str) -> str:
    if version == "v4":
        return f"{case['pattern_interpretation']}\n{case['uncertainty_notes']}"
    return f"{case['model_answer']['strict_figo_explanation']}\n{case['model_answer']['category_explanation']}"


def main() -> None:
    coding = _coding()
    MAIN_REASON, LONG_LIMIT = coding["main_reason"], coding["long_limit"]
    IMPLIED, SHORT_LIMIT = coding["implied"], coding["short_limit"]
    results = repo_root() / "evals" / "results"
    out = results / "pathological_reasons_dev.json"
    if out.exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    records = [r["record_id"] for r in json.loads((results / "pathological_misses_dev.json").read_text())["pathological_records"]]
    reason = {i: name for name, ids in MAIN_REASON.items() for i in ids}
    if sorted(reason) != sorted(records) or sum(map(len, MAIN_REASON.values())) != 20:
        raise ValueError("every record needs exactly one main reason")
    report: dict = {"main_reason": reason, "main_reason_counts": dict(Counter(reason.values()))}
    for version in ("v4", "v5"):
        cases = json.loads((results / f"{version}_inputs5_dev_run1.json").read_text())["cases"]
        text = {c["record_id"]: explanation(c, version) for c in cases if c["record_id"] in reason}
        for quotes in (LONG_LIMIT[version], SHORT_LIMIT[version]):
            for record_id, quote in quotes.items():
                if quote not in text[record_id]:
                    raise ValueError(f"{version} {record_id}: quote not found: {quote}")
        unlisted = [i for i in records if "20-minute" in text[i] or "20 minutes" in text[i] or "20 with" in text[i] or "20 if" in text[i]]
        limit_words = [i for i in records if any(w in text[i] for w in ("30 minutes", "30-minute", "50 minutes", "50-minute", "under 50", "over 50", "over 30"))]
        report[version] = {
            "long_limit": len(LONG_LIMIT[version]),
            "long_limit_implied_only": list(IMPLIED[version]),
            "long_limit_quotes": LONG_LIMIT[version],
            "short_limit": len(SHORT_LIMIT[version]),
            "short_limit_quotes": SHORT_LIMIT[version],
        }
        print(version, len(LONG_LIMIT[version]), len(SHORT_LIMIT[version]))
        print("  20-minute words, not coded:", sorted(set(unlisted) - set(SHORT_LIMIT[version])))
        print("  30/50-minute words, not coded:", sorted(set(limit_words) - set(LONG_LIMIT[version])))
    with out.open("x") as handle:
        handle.write(json.dumps(report, indent=2) + "\n")
    print(report["main_reason_counts"])


if __name__ == "__main__":
    main()
