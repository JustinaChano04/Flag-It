"""Sends labeling requests to the Anthropic API, one at a time or as a Message Batch, and parses replies.

No refusal fallbacks: a fallback model would label under a different model than the stored key says,
and the Batches API rejects `fallbacks`. A refused row is recorded as an error and stays unlabeled.
"""

import json
import logging
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import anthropic
from pydantic import ValidationError

from flag_it.contracts.rules import RuleSet
from flag_it.evals.categorizer.config import LlmSettings
from flag_it.evals.categorizer.llm.prompt import LlmAnswer

log = logging.getLogger(__name__)

CUSTOM_ID = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


@dataclass(frozen=True)
class Outcome:
    answer: LlmAnswer | None
    error: str | None
    usage: dict[str, int] = field(default_factory=dict)


def build_params(
    model: str, llm: LlmSettings, system: list[dict], schema: dict, user_text: str
) -> dict[str, Any]:
    return {
        "model": model,
        "max_tokens": llm.max_tokens,
        "system": system,
        "output_config": {
            "effort": llm.effort,
            "format": {"type": "json_schema", "schema": schema},
        },
        "messages": [{"role": "user", "content": user_text}],
    }


def _usage(message) -> dict[str, int]:
    u = message.usage
    return {
        "input_tokens": u.input_tokens or 0,
        "output_tokens": u.output_tokens or 0,
        "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
        "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
    }


def parse_message(message, rules: RuleSet) -> Outcome:
    usage = _usage(message)
    if message.stop_reason in ("refusal", "max_tokens"):
        return Outcome(None, f"stopped: {message.stop_reason}", usage)
    text = "".join(b.text for b in message.content if b.type == "text")
    try:
        answer = LlmAnswer.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError) as error:
        return Outcome(None, f"invalid answer: {error}", usage)
    if not rules.has_category(answer.category):
        return Outcome(None, f"unknown category {answer.category!r}", usage)
    return Outcome(answer, None, usage)


class SyncRunner:
    """One request per row, a few at a time. For small sets; full price."""

    def __init__(self, client, rules: RuleSet, workers: int = 4) -> None:
        self._client, self._rules, self._workers = client, rules, workers

    def _one(self, params: dict) -> Outcome:
        try:
            return parse_message(self._client.messages.create(**params), self._rules)
        except (anthropic.RateLimitError, anthropic.APIConnectionError) as error:
            return Outcome(None, f"{type(error).__name__}: {error}")  # after the SDK's retries
        except anthropic.APIStatusError as error:
            if error.status_code >= 500:
                return Outcome(None, f"{type(error).__name__}: {error}")
            raise  # a bad key, model or request: stop the whole run

    def run(self, params_by_id: dict[str, dict]) -> dict[str, Outcome]:
        ids = list(params_by_id)
        with ThreadPoolExecutor(max_workers=self._workers) as pool:
            outcomes = list(pool.map(lambda i: self._one(params_by_id[i]), ids))
        return dict(zip(ids, outcomes))


class BatchRunner:
    """One Message Batch: half price, usually done within an hour, at most 24 hours.

    `on_created` receives the batch id as soon as it exists, so a run that dies while waiting can resume
    with `resume_id` instead of paying again."""

    def __init__(
        self,
        client,
        rules: RuleSet,
        poll_seconds: float = 60,
        on_created: Callable[[str], None] | None = None,
    ) -> None:
        self._client, self._rules = client, rules
        self._poll, self._on_created = poll_seconds, on_created

    def run(
        self, params_by_id: dict[str, dict], resume_id: str | None = None
    ) -> dict[str, Outcome]:
        bad = [i for i in params_by_id if not CUSTOM_ID.match(i)]
        if bad:
            raise ValueError(f"custom ids must match {CUSTOM_ID.pattern}: {bad[:3]}")
        batches = self._client.messages.batches
        if resume_id is None:
            batch = batches.create(
                requests=[{"custom_id": i, "params": p} for i, p in params_by_id.items()]
            )
            batch_id = batch.id
            if self._on_created:
                self._on_created(batch_id)
        else:
            batch_id = resume_id
        while (status := batches.retrieve(batch_id)).processing_status != "ended":
            log.info("batch %s: %s", batch_id, status.processing_status)
            time.sleep(self._poll)
        out: dict[str, Outcome] = {}
        for item in batches.results(batch_id):
            result = item.result
            if result.type == "succeeded":
                out[item.custom_id] = parse_message(result.message, self._rules)
            elif result.type == "errored":
                out[item.custom_id] = Outcome(None, f"errored: {result.error.type}")
            else:
                out[item.custom_id] = Outcome(None, result.type)
        return out
