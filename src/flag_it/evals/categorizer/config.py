"""Settings for the categorizer evaluation, read from config.yaml next to this file."""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

CONFIG_PATH = Path(__file__).with_name("config.yaml")


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SetPlan(_Frozen):
    split: Literal["dev", "test"]
    n: int
    extras: int
    seed: int


class Extras(_Frozen):
    lookup_categories: list[str]
    min_amount: float
    mcc_prefixes: list[str]


class Relabel(_Frozen):
    of: str
    n: int
    seed: int


class ModelPrices(_Frozen):
    input: float
    output: float
    cache_read: float
    cache_write: float


class LlmSettings(_Frozen):
    default_model: str
    models: dict[str, ModelPrices]
    effort: Literal["low", "medium", "high", "xhigh", "max"]
    max_tokens: int
    est_output_tokens: int
    train_seed: int
    confidence_scores: dict[Literal["sure", "best_guess", "cant_tell"], float]


class LgbmParams(_Frozen):
    n_estimators: int
    learning_rate: float
    num_leaves: int
    min_child_samples: int
    seed: int


class TrainSettings(_Frozen):
    model: str  # whose labels to train on
    prompt_version: str
    codebook_version: str
    weights: dict[Literal["sure", "best_guess"], float]  # cant_tell rows are dropped
    min_merchant_count: int  # rarer merchant_norm values share one bucket
    curve_sizes: list[int]
    lgbm: LgbmParams


class EvalConfig(_Frozen):
    data_path: Path
    first_date: date
    splits: dict[Literal["train", "dev", "test"], tuple[date, date]]
    history_size: int
    generic_items: list[str]
    unit_words: list[str]
    new_merchant_share: float
    extras: Extras
    sets: dict[str, SetPlan]
    relabel: Relabel
    coverage_thresholds: list[float]
    llm: LlmSettings
    train: TrainSettings


def load_config(path: Path = CONFIG_PATH) -> EvalConfig:
    return EvalConfig.model_validate(yaml.safe_load(path.read_text()))
