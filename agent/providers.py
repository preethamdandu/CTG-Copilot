"""Model providers for the assessment agent.

NVIDIA is the default OpenAI-compatible provider. Anthropic stays available.
Groq remains as an unused adapter. Keys are read from the environment and
are never logged.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from agent.schema import assessment_json_schema

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"


_REQUEST_LOG: ContextVar[list[dict[str, Any]] | None] = ContextVar("request_log", default=None)


@contextmanager
def recording_requests() -> Iterator[list[dict[str, Any]]]:
    """Collect one entry per NVIDIA request, including failed ones. Logging only."""
    log: list[dict[str, Any]] = []
    token = _REQUEST_LOG.set(log)
    try:
        yield log
    finally:
        _REQUEST_LOG.reset(token)


def _log_request(
    started: float, *, response: Any | None = None, error: BaseException | None = None
) -> None:
    """A request that got no response has no finish reason and no token count."""
    log = _REQUEST_LOG.get()
    if log is None:
        return
    choices = getattr(response, "choices", None) or [None]
    log.append(
        {
            "finish_reason": getattr(choices[0], "finish_reason", None),
            "tokens_out": getattr(getattr(response, "usage", None), "completion_tokens", None),
            "seconds": round(time.monotonic() - started, 3),
            "error_type": type(error).__name__ if error is not None else None,
        }
    )


class ProviderError(RuntimeError):
    """The provider could not complete a request."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def require_provider_key(provider: str) -> None:
    """Fail if the selected provider's key is missing. Does not print the key."""
    env_name = {
        "anthropic": "ANTHROPIC_API_KEY",
        "groq": "GROQ_API_KEY",
        "nvidia": "NVIDIA_API_KEY",
    }.get(provider)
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
                reasoning_text = "\n".join(reasoning_parts)
                assistant["reasoning"] = reasoning_text
                assistant["reasoning_content"] = reasoning_text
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
        raise ProviderError("unsupported message shape for the OpenAI-compatible provider")
    return converted


def _reasoning_tokens(usage: Any) -> int | None:
    """Return provider reasoning-token count when the usage object includes it."""
    if usage is None:
        return None
    details = getattr(usage, "completion_tokens_details", None)
    value = getattr(details, "reasoning_tokens", None) if details is not None else None
    if value is None:
        value = getattr(usage, "reasoning_tokens", None)
    if value is None:
        return None
    return int(value)


def turn_from_openai_message(message: Any, tokens_in: int, tokens_out: int) -> dict[str, Any]:
    """Reduce one OpenAI-style assistant message to the agent's turn fields."""
    content: list[dict[str, Any]] = []
    reasoning = getattr(message, "reasoning", None) or getattr(message, "reasoning_content", None)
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


def _seconds_from_duration(text: str) -> float | None:
    """Parse a Groq duration such as ``24h0m0s`` or ``14m24s``."""
    match = re.fullmatch(
        r"(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+(?:\.\d+)?)\s*s)?",
        text.strip().rstrip(".,;"),
        flags=re.IGNORECASE,
    )
    if match is None or not any(match.groups()):
        return None
    days = float(match.group(1) or 0)
    hours = float(match.group(2) or 0)
    minutes = float(match.group(3) or 0)
    seconds = float(match.group(4) or 0)
    total = days * 86400.0 + hours * 3600.0 + minutes * 60.0 + seconds
    return total if total > 0 else None


def _is_daily_limit(text: str) -> bool:
    low = text.lower()
    return "per day" in low or "(rpd)" in low or "(tpd)" in low or "rpd" in low or "tpd" in low


def retry_after_seconds(exc: Exception, attempt: int = 0) -> float:
    """Seconds to wait after a rate-limit error.

    Minute limits use the short retry hint. Daily limits also use the matching
    reset header, which can be longer than Groq's ``try again`` text.
    """
    text = str(exc)
    daily = _is_daily_limit(text)
    low = text.lower()
    candidates: list[float] = []
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) or {}
    items = headers.items() if hasattr(headers, "items") else ()
    for name, value in items:
        header = str(name).lower()
        raw = str(value)
        if header == "retry-after":
            try:
                candidates.append(max(float(raw), 1.0))
            except ValueError:
                parsed = _seconds_from_duration(raw)
                if parsed is not None:
                    candidates.append(parsed)
        elif daily and header == "x-ratelimit-reset-requests" and ("request" in low or "rpd" in low):
            parsed = _seconds_from_duration(raw)
            if parsed is not None:
                candidates.append(parsed)
        elif daily and header == "x-ratelimit-reset-tokens" and ("token" in low or "tpd" in low):
            parsed = _seconds_from_duration(raw)
            if parsed is not None:
                candidates.append(parsed)
        elif not daily and header == "x-ratelimit-reset-tokens" and "token" in low:
            parsed = _seconds_from_duration(raw)
            if parsed is not None and parsed <= 120:
                candidates.append(parsed)
        elif not daily and header == "x-ratelimit-reset-requests" and "request" in low:
            parsed = _seconds_from_duration(raw)
            if parsed is not None and parsed <= 120:
                candidates.append(parsed)
    match = re.search(r"try again in\s+([0-9dhms.\s]+)", text, flags=re.IGNORECASE)
    if match:
        parsed = _seconds_from_duration(match.group(1))
        if parsed is not None:
            candidates.append(parsed)
    if candidates:
        return max(candidates)
    if daily:
        return 900.0
    return min(60.0 * (attempt + 1), 300.0)


_TRANSIENT_STATUS = {408, 409, 500, 502, 503, 504}
_PERMANENT_STATUS = {400, 401, 403, 404, 422}


def is_transient_provider_error(exc: Exception) -> bool:
    """True for connection drops, timeouts, and temporary HTTP failures."""
    status = getattr(exc, "status_code", None)
    if status in _PERMANENT_STATUS:
        return False
    if status in _TRANSIENT_STATUS:
        return True
    name = type(exc).__name__
    if name in {"APIConnectionError", "APITimeoutError", "InternalServerError", "TimeoutError"}:
        return True
    text = str(exc).lower()
    return (
        "connection error" in text
        or "timed out" in text
        or "timeout" in text
        or "temporarily unavailable" in text
    )


def transient_backoff_seconds(attempt: int) -> float:
    """Exponential backoff for transient provider failures. ``attempt`` starts at 0."""
    return float(min(2 ** (attempt + 1), 16))


def _openai_error_message(provider: str, exc: Exception) -> str:
    """Return a short provider error. Never include request headers or keys."""
    label = {"groq": "Groq", "nvidia": "NVIDIA"}.get(provider, provider)
    text = str(exc)
    if provider == "groq" and ("requests per day" in text.lower() or "rpd" in text.lower()):
        return "Groq daily request limit reached"
    if getattr(exc, "status_code", None) == 429:
        return f"{label} rate limit reached"
    return f"{label} request failed"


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
            max_retries=0,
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

        deadline = time.monotonic() + timeout_s
        response = None
        while response is None:
            try:
                response = await asyncio.to_thread(client.chat.completions.create, **kwargs)
            except Exception as exc:  # noqa: BLE001 - provider errors are normalized below
                status = getattr(exc, "status_code", None)
                wait = retry_after_seconds(exc) if status == 429 else None
                minute_limit = status == 429 and not _is_daily_limit(str(exc))
                if (
                    minute_limit
                    and wait is not None
                    and time.monotonic() + wait + 1.0 < deadline
                ):
                    await asyncio.sleep(wait + 1.0)
                    continue
                raise ProviderError(_openai_error_message("groq", exc), retry_after=wait) from exc
        choice = response.choices[0]
        usage = response.usage
        tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
        tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
        payload = turn_from_openai_message(choice.message, tokens_in, tokens_out)
        payload["reasoning_tokens"] = _reasoning_tokens(usage)
        return ModelTurn(**payload)

    return complete


def nvidia_complete(
    agent: dict[str, Any],
    timeout_s: float,
    *,
    client: Any | None = None,
    system: str,
) -> Any:
    """Build an NVIDIA NIM chat-completions caller. ``client`` is injectable for tests."""
    if client is None:
        require_provider_key("nvidia")
        from openai import OpenAI

        request_timeout_s = float(agent.get("request_timeout_seconds") or min(120.0, timeout_s))
        client = OpenAI(
            api_key=os.environ["NVIDIA_API_KEY"],
            base_url=str(agent.get("base_url") or NVIDIA_BASE_URL),
            timeout=request_timeout_s,
            max_retries=0,
        )
    model = str(agent["model"])
    max_tokens = int(agent["max_tokens"])
    enable_thinking = bool(agent.get("enable_thinking", True))
    reasoning_effort = str(agent.get("reasoning_effort", "low"))
    request_timeout_s = float(agent.get("request_timeout_seconds") or min(120.0, timeout_s))

    async def complete(
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        force_json: bool,
    ) -> Any:
        from agent.run import ModelTurn

        kwargs: dict[str, Any] = {
            "model": model,
            "messages": to_openai_messages(system, messages),
            "max_tokens": max_tokens,
            "reasoning_effort": reasoning_effort,
            "stream": False,
        }
        if agent.get("temperature") is not None:
            kwargs["temperature"] = float(agent["temperature"])
        kwargs["extra_body"] = {
            "chat_template_kwargs": {
                "enable_thinking": enable_thinking,
                "force_nonempty_content": True,
            }
        }
        if tools and not force_json:
            kwargs["tools"] = to_openai_tools(tools)
            kwargs["tool_choice"] = "auto"
        if force_json or not tools:
            kwargs["response_format"] = {"type": "json_object"}
            kwargs["tool_choice"] = "none"

        deadline = time.monotonic() + timeout_s
        response = None
        transient_attempt = 0
        retry_wait_ms = 0
        while response is None:
            remaining = deadline - time.monotonic()
            if remaining <= 1.0:
                raise ProviderError("NVIDIA request timed out")
            request_started = time.monotonic()
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(client.chat.completions.create, **kwargs),
                    timeout=min(request_timeout_s, remaining),
                )
            except asyncio.CancelledError as exc:
                _log_request(request_started, error=exc)
                raise
            except Exception as exc:  # noqa: BLE001 - provider errors are normalized below
                _log_request(request_started, error=exc)
                status = getattr(exc, "status_code", None)
                wait = retry_after_seconds(exc) if status == 429 else None
                if (
                    status == 429
                    and wait is not None
                    and time.monotonic() + wait + 1.0 < deadline
                ):
                    print(
                        f"NVIDIA rate limit, retry in {wait:.0f}s",
                        flush=True,
                    )
                    slept = wait + 1.0
                    await asyncio.sleep(slept)
                    retry_wait_ms += int(slept * 1000)
                    continue
                if is_transient_provider_error(exc) and transient_attempt < 3:
                    wait = transient_backoff_seconds(transient_attempt)
                    if time.monotonic() + wait + 1.0 < deadline:
                        transient_attempt += 1
                        print(
                            f"NVIDIA transient error, retry {transient_attempt}/3 "
                            f"in {wait:.0f}s: {type(exc).__name__}",
                            flush=True,
                        )
                        await asyncio.sleep(wait)
                        retry_wait_ms += int(wait * 1000)
                        continue
                raise ProviderError(_openai_error_message("nvidia", exc), retry_after=wait) from exc
            _log_request(request_started, response=response)
            choice = response.choices[0]
            usage = response.usage
            tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
            tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
            payload = turn_from_openai_message(choice.message, tokens_in, tokens_out)
            payload["reasoning_tokens"] = _reasoning_tokens(usage)
            has_answer = any(block.get("type") in {"text", "tool_use"} for block in payload["content"])
            if not has_answer:
                if transient_attempt < 3 and time.monotonic() + 2.0 < deadline:
                    transient_attempt += 1
                    print(
                        f"NVIDIA empty response, retry {transient_attempt}/3",
                        flush=True,
                    )
                    response = None
                    waited = transient_backoff_seconds(transient_attempt - 1)
                    await asyncio.sleep(waited)
                    retry_wait_ms += int(waited * 1000)
                    continue
                raise ProviderError("NVIDIA returned an empty response")
            return ModelTurn(**payload, retry_wait_ms=retry_wait_ms)
        raise ProviderError("NVIDIA request failed")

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
    if provider == "nvidia":
        return nvidia_complete(agent, timeout_s, system=system)
    if provider == "anthropic":
        return anthropic_complete(agent, timeout_s, system=system)
    raise ProviderError(f"unknown provider: {provider}")
