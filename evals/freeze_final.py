"""Freeze the final version (v7), or check that nothing in it has changed.

    python -m evals.freeze_final          # check
    python -m evals.freeze_final --write  # write the list once

Research and education only — not medical advice.
"""

from __future__ import annotations

import argparse
import json

from evals.freeze import ROOT, FreezeError, _sha, compare, environment

MANIFEST = ROOT / "evals" / "final_freeze.json"
FOLDERS = ("agent", "ctg", "kb", "mcp_server")
EXTRA = (
    "config.yaml",
    "evals/evidence_check.py",
    "evals/payload_guard.py",
    "evals/results/category_model_v6.joblib",
    "evals/splits/dev_record_ids.txt",
    "evals/splits/test_half_a_eligible_ids.txt",
    "evals/splits/test_half_b_record_ids.txt",
)


def final_files() -> list[str]:
    found = {
        path.relative_to(ROOT).as_posix()
        for folder in FOLDERS
        for path in (ROOT / folder).rglob("*")
        if path.suffix in (".py", ".md", ".yaml")
    }
    return sorted(found | set(EXTRA))


def problems() -> list[str]:
    saved = json.loads(MANIFEST.read_text())
    found = compare(saved["files"], final_files(), ROOT)
    if saved["environment"] != environment():
        found.append("package versions differ")
    if _sha(MANIFEST) not in (ROOT / "evals" / "PROTOCOL.md").read_text():
        found.append("the hash of the list is not the one in the protocol")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--write", action="store_true")
    if parser.parse_args().write:
        body = {"files": {name: _sha(ROOT / name) for name in final_files()}, "environment": environment()}
        with MANIFEST.open("x") as handle:
            handle.write(json.dumps(body, indent=2) + "\n")
        print(f"{len(body['files'])} files, SHA-256 of the list {_sha(MANIFEST)}")
        return
    found = problems()
    if found:
        raise FreezeError("; ".join(found))
    print("the final version is unchanged")


if __name__ == "__main__":
    main()
