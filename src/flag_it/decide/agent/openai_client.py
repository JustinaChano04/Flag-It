"""The OpenAI-compatible adapter for LlmClient: any server that speaks the OpenAI chat completions API,
such as vLLM or SGLang serving an open-weight model on our own GPU. Nothing is sent to OpenAI; the base URL
names the server.

What differs from the Anthropic adapter:
- A tool result is its own message with role "tool". The format has no error flag, so an error result is
  sent with the prefix "error: ".
- Tool arguments arrive as a JSON string. A string that does not parse becomes {} with a warning; the loop's
  validation then rejects the answer and the model gets its one retry.
- Every tool is sent with strict: true. On vLLM this is what makes the arguments match the tool's schema
  (constrained decoding); without it, gpt-oss-20b answered with field names of its own ("verdict" for
  "result", "citation" for "evidence"). tool_choice stays "auto", so the model still chooses between a
  lookup and its answer.
- force_tool is sent as a named tool_choice: the reply must be a call to that tool.

The SDK retries transient errors itself; what is left and may pass is LlmUnavailable. A permanent error
(401, 403, 404, 400) propagates, so the job fails and is retried after the fix."""

import json
import logging
from collections.abc import Sequence
from typing import Any

import openai

from flag_it.decide.agent.llm import LlmUnavailable, Message, Reply, ToolSpec, ToolUse

log = logging.getLogger(__name__)


def _messages(system: str, messages: Sequence[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
    for m in messages:
        if m.role == "assistant":
            entry: dict[str, Any] = {"role": "assistant", "content": m.text or None}
            if m.tool_uses:
                entry["tool_calls"] = [
                    {
                        "id": u.id,
                        "type": "function",
                        "function": {"name": u.name, "arguments": json.dumps(dict(u.arguments))},
                    }
                    for u in m.tool_uses
                ]
            out.append(entry)
            continue
        out += [
            {
                "role": "tool",
                "tool_call_id": r.tool_use_id,
                "content": f"error: {r.content}" if r.is_error else r.content,
            }
            for r in m.tool_results
        ]
        if m.text:
            out.append({"role": "user", "content": m.text})
    return out


def _arguments(raw: str | None, name: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw or "{}")
    except json.JSONDecodeError:
        log.warning("tool call %s had arguments that are not JSON: %.200r", name, raw)
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _is_transient(error: openai.APIError) -> bool:
    """Connection problems, timeouts, rate limits and server errors may pass; other client errors will not."""
    if isinstance(error, (openai.APIConnectionError, openai.RateLimitError)):
        return True  # APITimeoutError is an APIConnectionError
    return isinstance(error, openai.APIStatusError) and error.status_code >= 500


class OpenAICompatibleClient:
    def __init__(
        self,
        model: str,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        client: Any = None,
        max_tokens: int = 8192,
    ) -> None:
        self.model_tag = model
        self._client = (
            client
            if client is not None
            else openai.OpenAI(base_url=base_url, api_key=api_key or "none")
        )
        self._max_tokens = max_tokens

    def complete(
        self,
        *,
        system: str,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        force_tool: str | None = None,
    ) -> Reply:
        request: dict[str, Any] = {
            "model": self.model_tag,
            "max_tokens": self._max_tokens,
            "messages": _messages(system, messages),
        }
        if tools:
            request["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": dict(t.parameters),
                        "strict": True,
                    },
                }
                for t in tools
            ]
            request["tool_choice"] = (
                {"type": "function", "function": {"name": force_tool}} if force_tool else "auto"
            )
        try:
            response = self._client.chat.completions.create(**request)
        except openai.APIError as error:
            if not _is_transient(error):
                raise  # a bad key, an unknown model or a bad request will not fix itself
            raise LlmUnavailable(f"{type(error).__name__}: {error}") from error
        choice = response.choices[0]
        if choice.finish_reason == "length":  # the answer may be cut off and then fail validation
            log.warning(
                "model %s stopped at max_tokens (%s): the reply may be truncated",
                self.model_tag,
                self._max_tokens,
            )
        uses = tuple(
            ToolUse(
                id=call.id,
                name=call.function.name,
                arguments=_arguments(call.function.arguments, call.function.name),
            )
            for call in (choice.message.tool_calls or ())
        )
        return Reply(text=choice.message.content or "", tool_uses=uses)
