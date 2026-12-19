"""Which LlmClient the worker uses, from settings.

- FLAG_IT_JUDGE_MODEL=stand-in: the stand-in judge, which calls no model (stand_in.py).
- FLAG_IT_JUDGE_BASE_URL set: an OpenAI-compatible server such as vLLM on our own GPU, serving the model
  FLAG_IT_JUDGE_MODEL. The key is FLAG_IT_JUDGE_API_KEY, or the contents of the file named by
  FLAG_IT_JUDGE_API_KEY_FILE, so the key need not sit in the environment.
- Otherwise: the Anthropic API with FLAG_IT_JUDGE_MODEL, default claude-sonnet-5-5.
"""

import os
from pathlib import Path

from flag_it.decide.agent.llm import LlmClient


def _api_key() -> str | None:
    if key := os.environ.get("FLAG_IT_JUDGE_API_KEY"):
        return key
    if path := os.environ.get("FLAG_IT_JUDGE_API_KEY_FILE"):
        return Path(path).expanduser().read_text().strip()
    return None


def default_client() -> LlmClient:
    from flag_it.decide.agent.anthropic_client import DEFAULT_MODEL, AnthropicClient
    from flag_it.decide.agent.stand_in import MODEL_TAG, StandInClient

    model = os.environ.get("FLAG_IT_JUDGE_MODEL", DEFAULT_MODEL)
    if model == MODEL_TAG:
        return StandInClient()
    if base_url := os.environ.get("FLAG_IT_JUDGE_BASE_URL"):
        if "FLAG_IT_JUDGE_MODEL" not in os.environ:
            raise ValueError(
                "FLAG_IT_JUDGE_BASE_URL is set: set FLAG_IT_JUDGE_MODEL to the served model"
            )
        from flag_it.decide.agent.openai_client import OpenAICompatibleClient

        return OpenAICompatibleClient(model, base_url=base_url, api_key=_api_key())
    return AnthropicClient(model)
