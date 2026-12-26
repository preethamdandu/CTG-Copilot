"""Prompt files are versioned. v1 and v2 stay unchanged; later prompts add inputs."""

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


def test_prompt_v3_is_v2_plus_the_new_field_description() -> None:
    v2 = (repo_root() / "agent" / "prompts" / "v2.md").read_text()
    v3 = (repo_root() / "agent" / "prompts" / "v3.md").read_text()
    assert DISCLAIMER in v3
    assert v3.startswith("# CTG Copilot prompt v3\n")
    for field in (
        "baseline_bpm_60min",
        "variability_bpm_60min",
        "n_variable_60min",
        "repetitive_late_or_prolonged",
        "late_or_prolonged_span_minutes",
        "longest_decel_minutes",
    ):
        assert field in v3
        assert field not in v2
    assert "reference label are not available" in v3
    marker = (
        "FIGO duration checks need the 60-minute summaries. A mild 10-minute window "
        "does not cancel a long stretch of reduced variability, repeated late or "
        "prolonged decelerations, or bradycardia on the longer summary.\n"
    )
    expected_prefix = v2.replace("# CTG Copilot prompt v2\n", "# CTG Copilot prompt v3\n", 1)
    before, after = expected_prefix.split(marker, 1)
    assert v3.startswith(before + marker)
    assert v3.endswith(after)
    extra = v3[len(before + marker) : len(v3) - len(after)]
    assert extra.strip()
    assert "longest_decel_minutes" in extra
    assert "late_or_prolonged_span_minutes" in extra
    assert "which rule" not in extra.lower()


def test_prompt_v3_is_unchanged_and_v4_matches_inputs4() -> None:
    v3 = (repo_root() / "agent" / "prompts" / "v3.md").read_text()
    v4 = (repo_root() / "agent" / "prompts" / "v4.md").read_text()
    assert v3.startswith("# CTG Copilot prompt v3\n")
    assert "project's FIGO reference label" in v3
    assert "last usable 10-minute window" not in v3
    assert v4.startswith("# CTG Copilot prompt v4\n")
    assert "case id" in v4
    assert "reference label" not in v4
    assert "n_contractions_60min" in v4
    assert "deceleration_share" in v4
    assert "score_source" in v4
    assert "prolonged only after 3 minutes" in v4
    assert DISCLAIMER in v4
