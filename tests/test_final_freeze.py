"""The final version must stay as frozen. A new version needs a new freeze file."""

from evals import freeze_final
from tests.label_files import needs


def test_every_frozen_file_in_the_public_copy_is_unchanged() -> None:
    model = "evals/results/category_model_v6.joblib"
    assert [p for p in freeze_final.problems() if p != f"{model}: missing"] == []


@needs("category_model_v6.joblib")
def test_the_final_version_is_unchanged() -> None:
    assert freeze_final.problems() == []
