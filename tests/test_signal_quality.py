"""Cannot assess: decided in code, before any model call, from the whole 60-minute window."""

from __future__ import annotations

import asyncio

import numpy as np
import pytest

from agent.run import CannotAssess, assess_record_with_guard
from ctg.config import load_config
from ctg.signal_quality import signal_check

FS = 4.0
N = 60 * 60 * 4


def _check(valid_minutes: float, total: int = N) -> object:
    fhr = np.zeros(total)
    fhr[: int(valid_minutes * 240)] = 140.0
    return signal_check(fhr, FS, total)


def test_the_limit_is_the_existing_project_rule() -> None:
    assert load_config()["preprocess"]["min_valid_fraction"] == 0.5


def test_more_than_half_of_the_window_must_be_valid() -> None:
    assert _check(31).can_assess is True
    assert _check(30).can_assess is False
    assert _check(30).valid_minutes == 30.0
    assert _check(0).can_assess is False


def test_a_short_recording_counts_the_absent_minutes_as_missing() -> None:
    assert _check(25, total=25 * 240).can_assess is False
    assert _check(35, total=35 * 240).can_assess is True


def test_signal_outside_the_window_is_not_used() -> None:
    fhr = np.r_[np.full(N, 140.0), np.zeros(N), np.full(N, 140.0)]
    assert signal_check(fhr, FS, 2 * N).can_assess is False


def test_a_quiet_last_ten_minutes_alone_does_not_trigger_it() -> None:
    fhr = np.full(N, 140.0)
    fhr[-2400:] = 0.0
    assert signal_check(fhr, FS, N).can_assess is True


@pytest.mark.parametrize("prompt_version", ["v3", "v4"])
def test_no_tool_or_model_is_called(monkeypatch: pytest.MonkeyPatch, prompt_version: str) -> None:
    from ctg.signal_quality import SignalCheck

    monkeypatch.setattr("agent.run.signal_check_for_record", lambda _id: SignalCheck(False, 12.0, 0.2))

    async def complete(*_args):  # noqa: ANN002, ANN202
        raise AssertionError("the model was called")

    class Tools:
        def __getattr__(self, name: str) -> object:
            raise AssertionError(f"tool client used: {name}")

    with pytest.raises(CannotAssess) as caught:
        asyncio.run(
            assess_record_with_guard(
                "1004", complete=complete, tools_client=Tools(), prompt_version=prompt_version
            )
        )
    assert caught.value.check.valid_minutes == 12.0
