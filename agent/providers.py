"""Model providers for the assessment agent.

Anthropic stays available. Groq is reached through the OpenAI-compatible
API. Keys are read from the environment and are never logged.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

from agent.schema import assessment_json_schema

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class ProviderError(RuntimeError):
    """The provider could not complete a request."""


def require_provider_key(provider: str) -> None:
    """Fail if the selected provider's key is missing. Does not print the key."""
    env_name = {"anthropic": "ANTHROPIC_API_KEY", "groq": "GROQ_API_KEY"}.get(provider)
    if env_name is None:
        raise ProviderError(f"unknown provider: {provider}")
    if not os.environ.get(env_name):
        raise ProviderError(f"{env_name} is missing; put it in .env")


def to_openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert MCP or Anthropic tool schemas to OpenAI function-calling format."""
    converted = []
    for tool in tools:
        schema = tool.get("input_schema") or tool.get("parameters") or {"type": "object", "properties": {}}
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description") or tool["name"],
                    "parameters": schema,
                },
            }
        )
    return converted


def to_openai_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert the agent's Anthropic-style history to OpenAI chat messages."""
    converted: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if role == "user" and isinstance(content, str):
            converted.append({"role": "user", "content": content})
            continue
        if role == "assistant" and isinstance(content, list):
            text_parts: list[str] = []
            reasoning_parts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            for block in content:
                kind = block.get("type")
                if kind == "text" and isinstance(block.get("text"), str):
                    text_parts.append(block["text"])
                elif kind == "reasoning" and isinstance(block.get("text"), str):
                    reasoning_parts.append(block["text"])
                elif kind == "tool_use":
                    tool_calls.append(
                        {
                            "id": block.get("id"),
                            "type": "function",
                            "function": {
                                "name": block.get("name"),
                                "arguments": json.dumps(block.get("input") or {}),
                            },
                        }
                    )
            assistant: dict[str, Any] = {"role": "assistant", "content": "\n".join(text_parts) or None}
            if reasoning_parts:
                assistant["reasoning"] = "\n".join(reasoning_parts)
            if tool_calls:
                assistant["tool_calls"] = tool_calls
            converted.append(assistant)
            continue
        if role == "user" and isinstance(content, list):
            for block in content:
                if block.get("type") == "tool_result":
                    converted.append(
                        {
                            "role": "tool",
                            "tool_call_id": block.get("tool_use_id"),
                            "content": block.get("content")
                            if isinstance(block.get("content"), str)
                            else json.dumps(block.get("content")),
                        }
                    )
            continue
        raise ProviderError("unsupported message shape for the Groq provider")
    return converted


def turn_from_openai_message(message: Any, tokens_in: int, tokens_out: int) -> dict[str, Any]:
    """Reduce one OpenAI-style assistant message to the agent's turn fields."""
    content: list[dict[str, Any]] = []
    reasoning = getattr(message, "reasoning", None)
    if isinstance(reasoning, str) and reasoning.strip():
        content.append({"type": "reasoning", "text": reasoning})
    text = getattr(message, "content", None)
    if isinstance(text, str) and text.strip():
        content.append({"type": "text", "text": text})
    tool_calls = getattr(message, "tool_calls", None) or []
    for call in tool_calls:
        raw_args = call.function.arguments or "{}"
        try:
            parsed = json.loads(raw_args)
        except json.JSONDecodeError:
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {}
        content.append(
            {
                "type": "tool_use",
                "id": call.id,
                "name": call.function.name,
                "input": parsed,
            }
        )
    stop_reason = "tool_use" if tool_calls else "end_turn"
    return {
        "content": content,
        "stop_reason": stop_reason,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }


def _retry_after_seconds(exc: Exception, attempt: int) -> float:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) or {}
    raw = headers.get("retry-after") if hasattr(headers, "get") else None
    if raw:
        try:
            return max(float(raw), 1.0)
        except ValueError:
            pass
    return min(2.0 ** attempt, 30.0)


def groq_complete(
    agent: dict[str, Any],
    timeout_s: float,
    *,
    client: Any | None = None,
    system: str,
) -> Any:
    """Build a Groq chat-completions caller. ``client`` is injectable for tests."""
    if client is None:
        require_provider_key("groq")
        from openai import OpenAI

        client = OpenAI(
            api_key=os.environ["GROQ_API_KEY"],
            base_url=str(agent.get("base_url") or GROQ_BASE_URL),
            timeout=timeout_s,
        )
    model = str(agent["model"])
    max_tokens = int(agent["max_tokens"])
    reasoning_effort = str(agent.get("reasoning_effort", "medium"))

    async def complete(
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        force_json: bool,
    ) -> Any:
        from agent.run import ModelTurn

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": to_openai_messages(system, messages),
            "max_completion_tokens": max_tokens,
            "reasoning_effort": reasoning_effort,
        }
        if tools and not force_json:
            kwargs["tools"] = to_openai_tools(tools)
            kwargs["tool_choice"] = "auto"
        if force_json or not tools:
            kwargs["response_format"] = {"type": "json_object"}
            kwargs["tool_choice"] = "none"

        last_error: Exception | None = None
        response = None
        for attempt in range(4):
            try:
                response = await asyncio.to_thread(client.chat.completions.create, **kwargs)
                break
            except Exception as exc:  # noqa: BLE001 - provider errors are normalized below
                last_error = exc
                status = getattr(exc, "status_code", None)
                if status != 429 or attempt == 3:
                    raise ProviderError("Groq request failed") from exc
                await asyncio.sleep(_retry_after_seconds(exc, attempt))
        if response is None:
            raise ProviderError("Groq request failed") from last_error
        choice = response.choices[0]
        usage = response.usage
        tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
        tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
        payload = turn_from_openai_message(choice.message, tokens_in, tokens_out)
        return ModelTurn(**payload)

    return complete


def anthropic_complete(agent: dict[str, Any], timeout_s: float, *, system: str) -> Any:
    """Build an Anthropic Messages API caller."""
    require_provider_key("anthropic")

    import anthropic

    from agent.run import ModelTurn

    client = anthropic.Anthropic(timeout=timeout_s)
    model = str(agent["model"])
    max_tokens = int(agent["max_tokens"])
    thinking = str(agent.get("thinking", "adaptive"))

    async def complete(
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        force_json: bool,
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
            "thinking": {"type": thinking},
        }
        if tools and not force_json:
            kwargs["tools"] = tools
        if force_json:
            kwargs["output_config"] = {
                "format": {"type": "json_schema", "schema": assessment_json_schema()}
            }
            kwargs["tool_choice"] = {"type": "none"}
            if tools:
                kwargs["tools"] = tools
        response = await asyncio.to_thread(client.messages.create, **kwargs)
        content = [block.model_dump(exclude_none=True) for block in response.content]
        usage = response.usage
        return ModelTurn(
            content=content,
            stop_reason=str(response.stop_reason),
            tokens_in=int(usage.input_tokens),
            tokens_out=int(usage.output_tokens),
        )

    return complete


def build_complete(agent: dict[str, Any], timeout_s: float, system: str) -> Any:
    """Return the caller for the provider named in config."""
    provider = str(agent["provider"])
    if provider == "groq":
        return groq_complete(agent, timeout_s, system=system)
    if provider == "anthropic":
        return anthropic_complete(agent, timeout_s, system=system)
    raise ProviderError(f"unknown provider: {provider}")
