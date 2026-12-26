"""Prompt files are versioned. v1 stays unchanged; v2 describes the new inputs."""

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


def test_prompt_v2_uses_duration_summaries_and_hides_the_reference() -> None:
    text = (repo_root() / "agent" / "prompts" / "v2.md").read_text()
    assert DISCLAIMER in text
    assert "60-minute" in text
    assert "reference label are not available" in text
    assert "guidelines advise clinicians to consider" in text
    assert "reference category from `compute_features`" not in text
