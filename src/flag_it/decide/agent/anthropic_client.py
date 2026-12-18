"""The Anthropic adapter for LlmClient. The SDK retries transient errors itself; what is left and may pass is LlmUnavailable.
A permanent error (401, 403, 404, 400) propagates, so the job fails and is retried after the fix."""

import logging
import os
from collections.abc import Sequence
from typing import Any

import anthropic

from flag_it.decide.agent.llm import LlmClient, LlmUnavailable, Message, Reply, ToolSpec, ToolUse

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-5-5"  # overridden by the setting FLAG_IT_JUDGE_MODEL


def _blocks(message: Message) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = [
        {
            "type": "tool_result",
            "tool_use_id": r.tool_use_id,
            "content": r.content,
            "is_error": r.is_error,
        }
        for r in message.tool_results
    ]
    if message.text:
        blocks.append({"type": "text", "text": message.text})
    blocks += [
        {"type": "tool_use", "id": u.id, "name": u.name, "input": dict(u.arguments)}
        for u in message.tool_uses
    ]
    return blocks


def _is_transient(error: anthropic.APIError) -> bool:
    """Connection problems, timeouts, rate limits and server errors may pass; other client errors will not."""
    if isinstance(error, (anthropic.APIConnectionError, anthropic.RateLimitError)):
        return True
    return isinstance(error, anthropic.APIStatusError) and error.status_code >= 500


class AnthropicClient:
    def __init__(self, model: str, *, client: Any = None, max_tokens: int = 8192) -> None:
        self.model_tag = model
        self._client = (
            client if client is not None else anthropic.Anthropic()
        )  # reads ANTHROPIC_API_KEY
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
            "system": system,
            "messages": [{"role": m.role, "content": _blocks(m)} for m in messages],
        }
        if tools:
            request["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": dict(t.parameters)}
                for t in tools
            ]
        # force_tool is not sent: current Claude models (Sonnet 5.5, Opus 5.5, Fable 5.1+) reject a forced
        # tool_choice with a 400. tool_choice stays "auto"; the loop names the tool in the conversation and
        # retries once when the reply has no answer.
        try:
            response = self._client.messages.create(**request)
        except anthropic.APIError as error:
            if not _is_transient(error):
                raise  # a bad key, an unknown model or a bad request will not fix itself: fail the job loudly
            raise LlmUnavailable(f"{type(error).__name__}: {error}") from error
        if (
            response.stop_reason == "max_tokens"
        ):  # the answer may be cut off and then fail validation
            log.warning(
                "model %s stopped at max_tokens (%s): the reply may be truncated",
                self.model_tag,
                self._max_tokens,
            )
        text = "".join(block.text for block in response.content if block.type == "text")
        uses = tuple(
            ToolUse(id=block.id, name=block.name, arguments=dict(block.input))
            for block in response.content
            if block.type == "tool_use"
        )
        return Reply(text=text, tool_uses=uses)


def default_client() -> LlmClient:
    """The client the worker uses: the model from FLAG_IT_JUDGE_MODEL, else DEFAULT_MODEL.
    FLAG_IT_JUDGE_MODEL=stand-in uses the stand-in judge, which calls no model (stand_in.py)."""
    from flag_it.decide.agent.stand_in import MODEL_TAG, StandInClient

    model = os.environ.get("FLAG_IT_JUDGE_MODEL", DEFAULT_MODEL)
    if model == MODEL_TAG:
        return StandInClient()
    return AnthropicClient(model)
