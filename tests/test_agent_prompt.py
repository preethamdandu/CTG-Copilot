"""Prompt v1 is a versioned file with the thesis structure."""

from ctg import DISCLAIMER
from ctg.config import repo_root


def test_prompt_v1_has_role_steps_examples_and_disclaimer() -> None:
    text = (repo_root() / "agent" / "prompts" / "v1.md").read_text()
    assert DISCLAIMER in text
    assert "FIGO 2015" in text
    for step in ("(i)", "(ii)", "(iii)", "(iv)", "(v)"):
        assert step in text
    assert text.count("### Example") >= 3
    assert "NICHD category numbers" in text
    assert "normal, suspicious, or pathological" in text
