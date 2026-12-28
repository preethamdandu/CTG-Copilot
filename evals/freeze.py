"""Freeze every file the final test of v4 depends on, and check it later.

    python -m evals.freeze        # write the manifest once

The manifest lists the SHA-256 of all project code, prompts, guideline text, settings, split
lists and model files, plus the package versions. Its own SHA-256 is written in
evals/PROTOCOL.md. Research and education only — not medical advice.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from ctg.config import repo_root

ROOT = repo_root()
MANIFEST = ROOT / "evals" / "locked_freeze.json"
FOLDERS = ("agent", "ctg", "evals", "kb", "mcp_server")
SUFFIXES = (".py", ".md", ".yaml")
EXTRA = (
    "config.yaml",
    "evals/splits/dev_record_ids.txt",
    "evals/splits/test_record_ids.txt",
    "evals/splits/test_half_a_record_ids.txt",
    "evals/splits/test_half_b_record_ids.txt",
    "evals/results/risk_model_inputs5_dev.json",
    "evals/results/risk_model_inputs5_dev.joblib",
    "evals/results/secondary_model_set_a.json",
    "evals/results/secondary_model_set_a.joblib",
)
# Written after the freeze by design.
NOT_FROZEN = ("evals/PROTOCOL.md",)
PACKAGES = ("numpy", "scipy", "scikit-learn", "pandas", "wfdb", "mcp", "openai", "pydantic", "PyYAML", "joblib")


class FreezeError(RuntimeError):
    """A frozen file, setting or package does not match."""


def frozen_files() -> list[str]:
    """Files on disk, so an untracked new module is caught too."""
    found = {
        path.relative_to(ROOT).as_posix()
        for folder in FOLDERS
        for path in (ROOT / folder).rglob("*")
        if path.suffix in SUFFIXES and "results" not in path.relative_to(ROOT).parts
    }
    return sorted((found | set(EXTRA)) - set(NOT_FROZEN))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def environment() -> dict[str, str]:
    return {"python": sys.version.split()[0], **{name: version(name) for name in PACKAGES}}


def compare(frozen: dict[str, str], present: list[str], root: Path) -> list[str]:
    problems = [f"{name}: not in the freeze" for name in sorted(set(present) - set(frozen))]
    for name, digest in frozen.items():
        path = root / name
        if not path.is_file():
            problems.append(f"{name}: missing")
        elif _sha(path) != digest:
            problems.append(f"{name}: changed")
    return problems


def verify_freeze() -> str:
    """Return the manifest hash, or stop if anything differs from the freeze."""
    if not MANIFEST.is_file():
        raise FreezeError("nothing is frozen yet")
    digest = _sha(MANIFEST)
    if digest not in (ROOT / "evals" / "PROTOCOL.md").read_text():
        raise FreezeError("the manifest hash is not the one in the protocol")
    saved = json.loads(MANIFEST.read_text())
    problems = compare(saved["files"], frozen_files(), ROOT)
    if saved["environment"] != environment():
        problems.append("package versions differ")
    if problems:
        raise FreezeError("; ".join(problems))
    return digest


def main() -> None:
    from evals.run_locked import check_settings
    from agent.run import agent_settings

    check_settings(agent_settings())
    files = frozen_files()
    changed = subprocess.run(
        ["git", "status", "--porcelain", "--", *files], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    if changed:
        raise FreezeError("commit these first:\n" + changed)
    body = {"files": {name: _sha(ROOT / name) for name in files}, "environment": environment()}
    with MANIFEST.open("x") as handle:
        handle.write(json.dumps(body, indent=2) + "\n")
    print(f"{len(files)} files, manifest SHA-256 {_sha(MANIFEST)}")


if __name__ == "__main__":
    main()
