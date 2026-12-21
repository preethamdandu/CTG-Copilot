"""Groq provider conversion and a mocked client. No live API calls."""

import asyncio
from types import SimpleNamespace
from typing import Any

from agent.providers import groq_complete, to_openai_messages, to_openai_tools
from agent.run import assess_record
from ctg import DISCLAIMER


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
