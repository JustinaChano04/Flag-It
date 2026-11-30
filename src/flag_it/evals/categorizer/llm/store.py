"""LLM labels: an append-only CSV of keys and label fields, one file for every model.

A label is identified by (row_key, model, prompt_version, codebook_version): a run skips rows already
labeled under the same identity, and a new prompt or codebook version labels them again. The LLM's reason
can quote row text, so it goes to a separate JSONL file under exports/, which is not committed.
"""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

LLM_LABELS_PATH = Path("evals/categorizer/llm_labels/llm_labels.csv")
REASONS_PATH = Path("exports/llm/reasons.jsonl")


class LlmLabel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    row_key: str
    purpose: Literal["worksheet", "train", "eval"]
    model: str
    prompt_version: str
    codebook_version: str
    category: str
    confidence: Literal["sure", "best_guess", "cant_tell"]
    misfit: bool
    labeled_at: datetime
    input_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    output_tokens: int


LLM_LABEL_COLUMNS = list(LlmLabel.model_fields)


def read_llm_labels(path: Path = LLM_LABELS_PATH) -> list[LlmLabel]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [LlmLabel.model_validate(row) for row in csv.DictReader(f)]


def append_llm_labels(path: Path, labels: list[LlmLabel]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LLM_LABEL_COLUMNS)
        if new:
            writer.writeheader()
        writer.writerows(label.model_dump(mode="json") for label in labels)


def done_keys(
    labels: list[LlmLabel], model: str, prompt_version: str, codebook_version: str
) -> set[str]:
    return {
        l.row_key
        for l in labels
        if (l.model, l.prompt_version, l.codebook_version)
        == (model, prompt_version, codebook_version)
    }


def latest(
    labels: list[LlmLabel], model: str, prompt_version: str, codebook_version: str
) -> dict[str, LlmLabel]:
    """The newest label per row under one identity."""
    out: dict[str, LlmLabel] = {}
    for l in sorted(labels, key=lambda l: l.labeled_at):
        if (l.model, l.prompt_version, l.codebook_version) == (
            model,
            prompt_version,
            codebook_version,
        ):
            out[l.row_key] = l
    return out


def append_reasons(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def read_reasons(path: Path = REASONS_PATH) -> dict[tuple, str]:
    """(row_key, model, prompt_version, codebook_version) -> the newest reason."""
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        out[(r["row_key"], r["model"], r["prompt_version"], r["codebook_version"])] = r["reason"]
    return out
