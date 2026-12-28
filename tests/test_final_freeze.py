"""The final version must stay as frozen. A new version needs a new freeze file."""

from evals import freeze_final


def test_the_final_version_is_unchanged() -> None:
    assert freeze_final.problems() == []
