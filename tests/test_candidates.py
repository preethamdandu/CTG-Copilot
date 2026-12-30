"""Candidate rules run in copies of the live modules."""

from scripts import candidates
from scripts.expert_versions import RISES
from scripts.invented_traces import invent
from viewer import hour, next_reading


def _marks(data: dict, *kinds: str) -> list:
    return [m for m in data["marks"] if m["kind"] in kinds]


def test_no_new_rule_is_the_present_reading_and_all_of_version_3_is_version_3() -> None:
    t = invent("noisy", 2, 5)
    here = (t.fhr, t.uc, t.fs, t.fhr.size)
    assert candidates.read_hour(*here, {}, {}, {}) == hour.read_hour(*here)
    new, three = candidates.read_hour(*here, next_reading.LINE, next_reading.FALLS, next_reading.RISES), next_reading.read_hour(*here)
    assert all(new[name] == three[name] for name in ("marks", "trace", "columns", "hour", "alerts"))


def test_new_rules_for_accelerations_leave_the_baseline_and_the_falls() -> None:
    changed = 0
    for number in range(6):
        t = invent("noisy", number, 5)
        here = (t.fhr, t.uc, t.fs, t.fhr.size)
        old, new = hour.read_hour(*here), candidates.read_hour(*here, {}, {}, RISES[0])
        assert new["trace"]["baseline"] == old["trace"]["baseline"] and _marks(new, "fall", "contraction") == _marks(old, "fall", "contraction")
        changed += _marks(new, "acceleration") != _marks(old, "acceleration")
    assert changed
