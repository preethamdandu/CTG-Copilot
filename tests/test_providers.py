"""Provider conversion and mocked clients. No live API calls."""

import asyncio
from types import SimpleNamespace
from typing import Any

from agent.providers import (
    ProviderError,
    groq_complete,
    is_transient_provider_error,
    nvidia_complete,
    retry_after_seconds,
    to_openai_messages,
    to_openai_tools,
)
from agent.run import assess_record
import pytest

from ctg import DISCLAIMER


def test_retry_after_reads_hours_minutes_and_seconds() -> None:
    exc = Exception("Rate limit reached. Please try again in 12h3m2s.")
    assert retry_after_seconds(exc) == 12 * 3600 + 3 * 60 + 2


def test_retry_after_ignores_daily_reset_on_minute_token_limit() -> None:
    exc = Exception(
        "Rate limit reached on tokens per minute (TPM): Limit 8000, Used 7535, "
        "Requested 2254. Please try again in 13.417499999s."
    )
    exc.response = SimpleNamespace(  # type: ignore[attr-defined]
        headers={
            "retry-after": "14",
            "x-ratelimit-reset-requests": "7h26m24s",
            "x-ratelimit-reset-tokens": "56.512s",
        }
    )
    assert retry_after_seconds(exc) == 56.512


def test_retry_after_prefers_daily_reset_over_short_hint() -> None:
    exc = Exception(
        "Rate limit reached on requests per day (RPD): Limit 100, Used 100. "
        "Please try again in 14m24s."
    )
    exc.response = SimpleNamespace(  # type: ignore[attr-defined]
        headers={
            "retry-after": "864",
            "x-ratelimit-reset-requests": "24h0m0s",
        }
    )
    assert retry_after_seconds(exc) == 24 * 3600


def test_mcp_tools_become_openai_functions() -> None:
    tools = to_openai_tools(
        [
            {
                "name": "compute_features",
                "description": "Return features",
                "input_schema": {
                    "type": "object",
                    "properties": {"record_id": {"type": "string"}},
                    "required": ["record_id"],
                },
            }
        ]
    )
    assert tools[0]["type"] == "function"
    assert tools[0]["function"]["name"] == "compute_features"
    assert tools[0]["function"]["parameters"]["required"] == ["record_id"]


def test_tool_history_becomes_openai_tool_messages() -> None:
    messages = to_openai_messages(
        "system prompt",
        [
            {"role": "user", "content": "Assess 1001"},
            {
                "role": "assistant",
                "content": [
                    {"type": "reasoning", "text": "Need features first."},
                    {
                        "type": "tool_use",
                        "id": "call_1",
                        "name": "compute_features",
                        "input": {"record_id": "1001"},
                    },
                ],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "call_1",
                        "content": '{"ok": true}',
                    }
                ],
            },
        ],
    )
    assert messages[0] == {"role": "system", "content": "system prompt"}
    assert messages[2]["tool_calls"][0]["function"]["name"] == "compute_features"
    assert messages[2]["reasoning"] == "Need features first."
    assert messages[2]["reasoning_content"] == "Need features first."
    assert messages[3]["role"] == "tool"
    assert messages[3]["tool_call_id"] == "call_1"


class _FakeTools:
    async def list_anthropic_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "search_guidelines",
                "description": "search",
                "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}},
            }
        ]

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "entries": [{"id": "FIGO-2015-DEC-LATE"}]}


class _FakeGroq:
    def __init__(self) -> None:
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.calls += 1
        if self.calls == 1:
            assert kwargs["tools"][0]["type"] == "function"
            message = SimpleNamespace(
                content=None,
                reasoning="Search the guideline summaries.",
                tool_calls=[
                    SimpleNamespace(
                        id="call_1",
                        function=SimpleNamespace(
                            name="search_guidelines",
                            arguments='{"query": "late decelerations"}',
                        ),
                    )
                ],
            )
        else:
            message = SimpleNamespace(
                content=(
                    "{"
                    '"record_id": "1001",'
                    '"figo_category": "suspicious",'
                    '"pattern_interpretation": "Late decelerations were retrieved.",'
                    '"likely_pathophysiology": "Late decelerations can reflect reduced gas exchange.",'
                    '"risk_level": "medium",'
                    '"recommended_actions": [{"action": "Review reversible causes.",'
                    '"urgency": "urgent", "guideline_ids": ["FIGO-2015-DEC-LATE"]}],'
                    '"citations": ["FIGO-2015-DEC-LATE"],'
                    '"uncertainty_notes": "Mocked Groq output.",'
                    f'"disclaimer": "{DISCLAIMER}"'
                    "}"
                ),
                reasoning=None,
                tool_calls=None,
            )
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )


@pytest.mark.locked_records
def test_mocked_groq_client_drives_the_agent_loop() -> None:
    client = _FakeGroq()
    complete = groq_complete(
        {
            "model": "openai/gpt-oss-120b",
            "max_tokens": 256,
            "reasoning_effort": "medium",
        },
        30,
        client=client,
        system="system prompt",
    )
    assessment = asyncio.run(
        assess_record("1001", complete=complete, tools_client=_FakeTools())
    )
    assert client.calls == 2
    assert assessment.citations == ["FIGO-2015-DEC-LATE"]
    assert assessment.meta.tokens_in == 20
    assert assessment.meta.tokens_out == 10


class _FakeNvidia:
    def __init__(self) -> None:
        self.calls = 0
        self.last_kwargs: dict[str, Any] = {}
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> Any:
        self.calls += 1
        self.last_kwargs = kwargs
        if self.calls == 1:
            assert kwargs["tools"][0]["type"] == "function"
            assert kwargs["max_tokens"] == 256
            assert kwargs["extra_body"]["chat_template_kwargs"]["enable_thinking"] is True
            message = SimpleNamespace(
                content="Checking the guideline summaries.",
                reasoning_content="Search the guideline summaries.",
                tool_calls=[
                    SimpleNamespace(
                        id="call_1",
                        function=SimpleNamespace(
                            name="search_guidelines",
                            arguments='{"query": "late decelerations"}',
                        ),
                    )
                ],
            )
        else:
            message = SimpleNamespace(
                content=(
                    "{"
                    '"record_id": "1001",'
                    '"figo_category": "suspicious",'
                    '"pattern_interpretation": "Late decelerations were retrieved.",'
                    '"likely_pathophysiology": "Late decelerations can reflect reduced gas exchange.",'
                    '"risk_level": "medium",'
                    '"recommended_actions": [{"action": "Review reversible causes.",'
                    '"urgency": "urgent", "guideline_ids": ["FIGO-2015-DEC-LATE"]}],'
                    '"citations": ["FIGO-2015-DEC-LATE"],'
                    '"uncertainty_notes": "Mocked NVIDIA output.",'
                    f'"disclaimer": "{DISCLAIMER}"'
                    "}"
                ),
                reasoning_content=None,
                tool_calls=None,
            )
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
        )


@pytest.mark.locked_records
def test_mocked_nvidia_client_drives_the_agent_loop() -> None:
    client = _FakeNvidia()
    complete = nvidia_complete(
        {
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "max_tokens": 256,
            "enable_thinking": True,
            "reasoning_effort": "low",
            "temperature": 0,
        },
        30,
        client=client,
        system="system prompt",
    )
    assessment = asyncio.run(
        assess_record("1001", complete=complete, tools_client=_FakeTools())
    )
    assert client.calls == 2
    assert client.last_kwargs["reasoning_effort"] == "low"
    assert client.last_kwargs["temperature"] == 0
    assert assessment.citations == ["FIGO-2015-DEC-LATE"]
    assert assessment.meta.tokens_in == 20
    assert assessment.meta.tokens_out == 10


@pytest.mark.locked_records
def test_nvidia_retries_a_connection_error_then_succeeds() -> None:
    class _FlakyNvidia(_FakeNvidia):
        def _create(self, **kwargs: Any) -> Any:
            if not getattr(self, "_failed_once", False):
                self._failed_once = True
                raise ConnectionError("Connection error.")
            return super()._create(**kwargs)

    client = _FlakyNvidia()
    complete = nvidia_complete(
        {
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "max_tokens": 256,
            "enable_thinking": True,
            "reasoning_effort": "low",
            "request_timeout_seconds": 5,
        },
        30,
        client=client,
        system="system prompt",
    )
    assessment = asyncio.run(
        assess_record("1001", complete=complete, tools_client=_FakeTools())
    )
    assert client.calls == 2
    assert assessment.citations == ["FIGO-2015-DEC-LATE"]


def test_nvidia_does_not_retry_auth_failures() -> None:
    class _AuthError(Exception):
        status_code = 401

    class _Denied:
        def __init__(self) -> None:
            self.calls = 0
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        def _create(self, **kwargs: Any) -> Any:
            self.calls += 1
            raise _AuthError("invalid api key")

    client = _Denied()
    complete = nvidia_complete(
        {
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "max_tokens": 256,
            "request_timeout_seconds": 5,
        },
        30,
        client=client,
        system="system prompt",
    )

    async def run() -> None:
        await complete([{"role": "user", "content": "Assess 1001"}], [], False)

    try:
        asyncio.run(run())
    except ProviderError as exc:
        assert "NVIDIA request failed" in str(exc)
    else:
        raise AssertionError("expected ProviderError")
    assert client.calls == 1
    assert is_transient_provider_error(_AuthError("invalid api key")) is False
