"""The per-request log. It records what happened and changes nothing. No model is called."""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from typing import Any

import pytest

from agent import providers
from agent.providers import ProviderError, nvidia_complete, recording_requests
from evals import run_dev
from evals.score_dev_run import token_cap_cutoffs


def _reply(text: str | None, finish: str, tokens: int) -> Any:
    message = SimpleNamespace(content=text, reasoning_content=None, tool_calls=None)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason=finish)],
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=tokens),
    )


class _Client:
    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = list(outcomes)
        self.sent: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.sent.append(kwargs)
        outcome = self.outcomes.pop(0)
        if outcome == "slow":
            time.sleep(0.3)
            return _reply("late", "stop", 1)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _call(client: _Client, request_timeout: float = 5) -> Any:
    agent = {"model": "m", "max_tokens": 16, "request_timeout_seconds": request_timeout}
    complete = nvidia_complete(agent, 30, client=client, system="s")
    return complete([{"role": "user", "content": "hi"}], [], False)


@pytest.fixture(autouse=True)
def _no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "transient_backoff_seconds", lambda attempt: 0.0)


def test_every_request_is_logged_and_requests_do_not_change() -> None:
    outcomes = [ConnectionError("Connection error."), "slow", _reply(None, "length", 16), _reply("ok", "stop", 7)]
    logged, plain = _Client(outcomes), _Client(outcomes)

    async def with_log() -> tuple[Any, list[dict[str, Any]]]:
        with recording_requests() as log:
            # A child task must write to the same log, as in a real assessment.
            return await asyncio.create_task(_call(logged, 0.1)), log

    turn, log = asyncio.run(with_log())
    without = asyncio.run(_call(plain, 0.1))
    assert logged.sent == plain.sent
    assert (turn.content, turn.tokens_out) == (without.content, without.tokens_out)
    assert [entry["finish_reason"] for entry in log] == [None, None, "length", "stop"]
    assert [entry["tokens_out"] for entry in log] == [None, None, 16, 7]
    assert [entry["error_type"] for entry in log] == ["ConnectionError", "TimeoutError", None, None]
    assert all(entry["seconds"] >= 0 for entry in log)


def test_a_cancelled_request_is_logged() -> None:
    async def run() -> list[dict[str, Any]]:
        with recording_requests() as log:
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(_call(_Client(["slow"])), 0.05)
            return log

    assert [entry["error_type"] for entry in asyncio.run(run())] == ["CancelledError"]


def test_failed_rows_keep_their_request_log(monkeypatch: pytest.MonkeyPatch) -> None:
    async def assess(record_id: str, consensus: str, prompt: str) -> dict[str, Any]:
        await _call(_Client([_reply("cut", "length", 16)]))
        raise ProviderError("down")

    monkeypatch.setattr(run_dev, "_assess", assess)
    row = asyncio.run(run_dev._one_row("1004", "normal", "v5"))
    assert row["status"] == "failed"
    assert [(r["finish_reason"], r["tokens_out"]) for r in row["requests"]] == [("length", 16)]
    json.dumps(row)


def test_token_cap_cutoffs_are_counted() -> None:
    def row(record_id: str, status: str, *reasons: str | None) -> dict[str, Any]:
        return {"record_id": record_id, "status": status, "requests": [{"finish_reason": r} for r in reasons]}

    rows = [row("a", "completed", "stop", "length", "stop"), row("b", "failed", "length", "length"), row("c", "completed", None, "stop")]
    assert token_cap_cutoffs(rows) == {
        "n_requests": 3, "records_completed_anyway": ["a"], "records_failed": ["b"],
    }
    assert token_cap_cutoffs([{"record_id": "a", "status": "completed"}]) is None
