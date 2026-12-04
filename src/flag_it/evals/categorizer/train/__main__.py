"""Fit a categorizer on the training labels and score it: python -m flag_it.evals.categorizer.train.

run {baseline,lgbm} pilot dev2           fit on train, score on dev, save the model
run lgbm test --test                     test only with --test (decisions.md 2026-12-03)
curve lgbm pilot dev2                    refit on the first 1k / 2.5k / 5k labels, dev accuracy
"""

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd

from flag_it.contracts.rules import load_rules
from flag_it.evals.categorizer.config import EvalConfig, load_config
from flag_it.evals.categorizer.data import prepare, read_raw
from flag_it.evals.categorizer.labels import read_labels
from flag_it.evals.categorizer.llm.store import read_llm_labels
from flag_it.evals.categorizer.score import render_markdown, scored_frame, weighted_accuracy
from flag_it.evals.categorizer.train.baseline import MerchantMajority
from flag_it.evals.categorizer.train.features import Features
from flag_it.evals.categorizer.train.labels import training_frame
from flag_it.evals.categorizer.train.model import LgbmCategorizer
from flag_it.understand.categorize import load_lookup

SAMPLES = Path("evals/categorizer/samples")
REPORTS = Path("evals/categorizer/reports")
MODELS = Path("exports/models")


def build(kind: str, config: EvalConfig):
    if kind == "baseline":
        return MerchantMajority()
    if kind == "lgbm":
        return LgbmCategorizer(
            config.train.lgbm, Features(min_merchant_count=config.train.min_merchant_count)
        )
    raise ValueError(kind)


def _git_commit() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip()


def save(model, train: pd.DataFrame, config: EvalConfig, lookup_version: str) -> Path:
    MODELS.mkdir(parents=True, exist_ok=True)
    path = MODELS / f"{model.version}.joblib"
    joblib.dump(model, path)
    meta = {
        "version": model.version,
        "labels": config.train.model_dump(include={"model", "prompt_version", "codebook_version"}),
        "rows": len(train),
        "lookup_version": lookup_version,
        "features": model.features.names if hasattr(model, "features") else ["merchant_norm"],
        "git_commit": _git_commit(),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    path.with_suffix(".json").write_text(json.dumps(meta, indent=2))
    return path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m flag_it.evals.categorizer.train")
    parser.add_argument("command", choices=["run", "curve"])
    parser.add_argument("model", choices=["baseline", "lgbm"])
    parser.add_argument("sets", nargs="+")
    parser.add_argument("--test", action="store_true", help="allow scoring the test set")
    parser.add_argument("--exclude-judgment", action="store_true")
    args = parser.parse_args(argv)
    if "test" in args.sets and not args.test:
        parser.error("scoring test needs --test: model choices are made on dev")

    config, rules = load_config(), load_rules()
    lookup = load_lookup(rules)
    rows = prepare(read_raw(config.data_path), lookup, config)
    train = training_frame(rows, read_llm_labels(), config.train, config.llm.train_seed)
    samples = pd.concat(pd.read_csv(SAMPLES / f"{s}.csv") for s in args.sets)
    targets = rows[rows["row_key"].isin(samples["row_key"])]
    labels = read_labels()

    def score(model):
        return scored_frame(
            labels, samples, rows, model.predict(targets), exclude_judgment=args.exclude_judgment
        )

    if args.command == "curve":
        for n in config.train.curve_sizes:
            acc, margin, k = weighted_accuracy(score(build(args.model, config).fit(train.head(n))))
            print(
                f"{args.model} on first {min(n, len(train))} labels: {100*acc:.1f}% ± {100*margin:.1f} (n={k})"
            )
        return

    model = build(args.model, config).fit(train)
    path = save(model, train, config, lookup.version)
    suffix = "-no-j" if args.exclude_judgment else ""
    out = REPORTS / f"{'+'.join(args.sets)}-{model.version}{suffix}.md"
    out.write_text(
        render_markdown(
            model.version,
            args.sets,
            score(model),
            labels,
            rules,
            config.coverage_thresholds,
            args.exclude_judgment,
        )
    )
    print(f"trained on {len(train)} rows, saved {path}, wrote {out}")


if __name__ == "__main__":
    main()
