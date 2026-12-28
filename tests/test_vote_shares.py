"""The vote-share attempt: same rule, no votes from held-out records."""

import numpy as np
import pytest

from evals import train_category_model as train
from evals import train_vote_shares as votes


def _data(seed: int = 1):
    rng = np.random.default_rng(seed)
    y = np.asarray(["normal", "suspicious", "pathological"] * 40)
    x = rng.normal(size=(120, 4)) + (y == "pathological")[:, None]
    own = np.asarray([[c == label for c in train.CATEGORIES] for label in y], dtype=float)
    return x, y, own


@pytest.mark.parametrize("name", ["logistic_regression C=0.1", "decision_tree depth=2"])
def test_unanimous_votes_give_the_v6_model(name: str) -> None:
    x, y, own = _data()
    x[3, 1] = np.nan
    new = votes.fit(train.candidates()[name], x, own)
    old = train.candidates()[name].fit(x, y)
    assert np.allclose(new.predict_proba(x), old.predict_proba(x), atol=1e-3)


def test_a_split_vote_moves_the_probability() -> None:
    x, _y, own = _data()
    split = own.copy()
    split[own[:, 1] == 1] = [0.0, 0.6, 0.4]
    name = "logistic_regression C=1.0"
    before, after = (votes.fit(train.candidates()[name], x, s).predict_proba(x) for s in (own, split))
    k = list(votes.fit(train.candidates()[name], x, own).classes_).index("pathological")
    assert after[own[:, 1] == 1, k].mean() > before[own[:, 1] == 1, k].mean()


def test_held_out_votes_do_not_reach_training(monkeypatch: pytest.MonkeyPatch) -> None:
    keep = {k: v for k, v in train.candidates().items() if not k.startswith("random")}
    monkeypatch.setattr(votes, "candidates", lambda: keep)
    x, y, own = _data()
    tr, te = np.arange(90), np.arange(90, 120)
    changed_y, changed = y.copy(), own.copy()
    changed_y[te], changed[te] = "normal", [1.0, 0.0, 0.0]
    first = votes.vote_fold((x, y, own, tr, te))
    second = votes.vote_fold((x, changed_y, changed, tr, te))
    assert first[0] == second[0] and np.array_equal(first[2], second[2])


def test_replacement_needs_both_conditions() -> None:
    old = {"balanced_accuracy": 0.50, "false_alarm_rate": 0.2}
    assert votes.replaces_v6({"balanced_accuracy": 0.53, "false_alarm_rate": 0.15}, old)
    assert not votes.replaces_v6({"balanced_accuracy": 0.515, "false_alarm_rate": 0.10}, old)
    assert not votes.replaces_v6({"balanced_accuracy": 0.60, "false_alarm_rate": 0.151}, old)
