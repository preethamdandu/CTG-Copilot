"""Split the locked record ids into half A and half B. Run once; it never overwrites.

Uses record ids only: no label, header, signal or result file is read. The rule is in
evals/PROTOCOL.md, "the locked test is split into two halves". The split is not redone.
"""

from __future__ import annotations

import random

from ctg.config import repo_root

SEED = 0
# Seen by an early agent in the smoke test on 20 December 2026, so it goes in half A.
SMOKE_TEST_ID = "1001"


def split(ids: list[str]) -> tuple[list[str], list[str]]:
    """Half A is the smoke-test record plus a random draw. The halves are equal for an even count."""
    if SMOKE_TEST_ID not in ids or len(set(ids)) != len(ids):
        raise ValueError("expected unique ids that include the smoke-test record")
    others = sorted(set(ids) - {SMOKE_TEST_ID})
    drawn = random.Random(SEED).sample(others, (len(ids) + 1) // 2 - 1)
    half_a = sorted([SMOKE_TEST_ID, *drawn])
    return half_a, sorted(set(ids) - set(half_a))


def main() -> None:
    folder = repo_root() / "evals" / "splits"
    outs = [folder / f"test_half_{name}_record_ids.txt" for name in "ab"]
    if any(out.exists() for out in outs):
        raise FileExistsError("the locked split already exists and is not redone")
    halves = split((folder / "test_record_ids.txt").read_text().split())
    for name, out, ids in zip("AB", outs, halves, strict=True):
        with out.open("x") as handle:
            handle.write("\n".join(ids) + "\n")
        print(f"half {name}: {len(ids)} records")


if __name__ == "__main__":
    main()
