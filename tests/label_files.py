"""Skip a test that needs a file left out of the public copy because it shows expert labels."""

import pytest

from ctg.config import repo_root

THREE_DEV = "2026-12-26_v4_inputs4_three_dev_nvidia-nemotron-3.5-super-vl-120b-a12b.json"


def needs(name: str) -> pytest.MarkDecorator:
    missing = not (repo_root() / "evals" / "results" / name).is_file()
    reason = f"{name} shows expert labels and is not in the public copy; see 'Expert labels' in README.md"
    return pytest.mark.skipif(missing, reason=reason)
