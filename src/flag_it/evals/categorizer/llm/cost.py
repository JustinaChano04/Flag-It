"""A rough cost estimate before any spend: about four characters per token, prices from config.yaml.

The first request writes the codebook to the cache; every later one reads it. Output is a fixed guess per
row (thinking included), so treat the result as an order of magnitude, not a quote.
"""

from flag_it.evals.categorizer.config import LlmSettings

CHARS_PER_TOKEN = 4


def estimate(
    n_requests: int,
    system_chars: int,
    user_chars_per_request: float,
    model: str,
    llm: LlmSettings,
    *,
    batch: bool,
) -> dict:
    if model not in llm.models:
        raise ValueError(f"no prices for {model!r}; models: {sorted(llm.models)}")
    p = llm.models[model]
    system_tokens = system_chars / CHARS_PER_TOKEN
    user_tokens = user_chars_per_request / CHARS_PER_TOKEN
    per_m = 1_000_000
    usd = (
        system_tokens * p.cache_write / per_m
        + system_tokens * max(n_requests - 1, 0) * p.cache_read / per_m
        + user_tokens * n_requests * p.input / per_m
        + llm.est_output_tokens * n_requests * p.output / per_m
    )
    if batch:
        usd /= 2
    return {"requests": n_requests, "model": model, "batch": batch, "usd": usd}
