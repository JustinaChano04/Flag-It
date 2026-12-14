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
    reg_lambda: float  # L2 on leaf values; 0 lets multiclass fits diverge
    seed: int


class CvSettings(_Frozen):
    temporal_folds: int  # validation quarters, each fit on every earlier quarter
    folds: int  # grouped scheme
    repeats: int  # each repeat reshuffles the folds
    seed: int
    small_merchant_rows: int  # report slice: merchants with fewer labeled rows than this
    n_jobs: int  # folds fit in parallel processes


class TrainSettings(_Frozen):
    model: str  # whose labels to train on
    prompt_version: str
    codebook_version: str
    weights: dict[Literal["sure", "best_guess"], float]  # cant_tell rows are dropped
    min_merchant_count: int  # rarer merchant_norm values share one bucket
    merchant_char_terms: int  # merchant_text block size
    merchant_word_terms: int  # merchant_words block size
    item_char_terms: int  # item_text block size
    embed_model: str  # item_embed block: sentence model for the item text
    embed_folds: int  # item_embed block: inner folds for the out-of-fold probabilities
    embed_c: float  # item_embed block: inverse L2 strength of its logistic regression
    curve_sizes: list[int]
    lgbm: LgbmParams
    cv: CvSettings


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
