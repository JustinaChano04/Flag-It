"""Fit a categorizer on the training labels and score it: python -m flag_it.evals.categorizer.train.

run {baseline,lgbm} pilot dev2           fit on train, score on dev, save the model
run lgbm test --test                     test only with --test (decisions.md 2026-12-03)
curve lgbm pilot dev2                    refit on the first 1k / 2.5k / 5k labels, dev accuracy
cv lgbm v0 merchant_text                 cross-validate feature variants on the training labels
pair lgbm pilot dev2 --blocks merchant_text   paired dev check of a variant against v0
explain lgbm v0                          errors, SHAP and interactions on the temporal folds

--blocks turns on optional feature blocks (comma-separated, see features.BLOCKS). For `cv` and
`explain` the positional arguments are variants instead of sets: `v0`, or blocks joined by `+`.
"""

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
from scipy.stats import binomtest

from flag_it.contracts.rules import load_rules
from flag_it.evals.categorizer.config import EvalConfig, load_config
from flag_it.evals.categorizer.data import prepare, read_raw
from flag_it.evals.categorizer.labels import read_labels
from flag_it.evals.categorizer.llm.store import read_llm_labels
from flag_it.evals.categorizer.score import render_markdown, scored_frame, weighted_accuracy
from flag_it.evals.categorizer.train import cv, explain
from flag_it.evals.categorizer.train.baseline import MerchantMajority
from flag_it.evals.categorizer.train.features import (
    BLOCKS,
    Features,
    cardholder_history,
    embed_texts,
    item_text,
    merchant_history,
)
from flag_it.evals.categorizer.train.labels import training_frame
from flag_it.evals.categorizer.train.model import LgbmCategorizer
from flag_it.understand.categorize import load_lookup

SAMPLES = Path("evals/categorizer/samples")
REPORTS = Path("evals/categorizer/reports")
MODELS = Path("exports/models")
CV_PREDICTIONS = Path("exports/cv")
EXPLAIN_ROWS = Path("exports/explain")


def parse_blocks(text: str) -> list[str]:
    """`v0` or "" -> no blocks; otherwise names joined by `+` or `,`."""
    names = [b for b in text.replace(",", "+").split("+") if b and b != "v0"]
    unknown = set(names) - set(BLOCKS)
    if unknown:
        raise ValueError(f"unknown feature blocks {sorted(unknown)}; known: {list(BLOCKS)}")
    return names


def build(
    kind: str,
    config: EvalConfig,
    blocks: list[str] = (),
    history=None,
    embeddings=None,
    cardholder=None,
):
    """`history` (features.merchant_history) is needed only by the merchant_profile block,
    `embeddings` (features.embed_texts) only by item_embed, `cardholder`
    (features.cardholder_history) only by cardholder_mcc."""
    if kind == "baseline":
        return MerchantMajority()
    if kind == "lgbm":
        features = Features(
            min_merchant_count=config.train.min_merchant_count,
            merchant_char_terms=config.train.merchant_char_terms,
            merchant_word_terms=config.train.merchant_word_terms,
            item_char_terms=config.train.item_char_terms,
            item_stop=(*config.generic_items, *config.unit_words),
            history=history if "merchant_profile" in blocks else None,
            embeddings=embeddings if "item_embed" in blocks else None,
            embed_folds=config.train.embed_folds,
            embed_c=config.train.embed_c,
            seed=config.train.lgbm.seed,
            cardholder=cardholder if "cardholder_mcc" in blocks else None,
            **{b: True for b in blocks},
        )
        return LgbmCategorizer(config.train.lgbm, features)
    raise ValueError(kind)


def run_cv(
    kind: str,
    variants: list[str],
    train: pd.DataFrame,
    config: EvalConfig,
    history=None,
    embeddings=None,
    cardholder=None,
) -> Path:
    s = config.train.cv
    # temporal folds are fixed, so one repeat; grouped folds reshuffle per repeat
    plans = {"temporal": (s.temporal_folds, 1), "grouped": (s.folds, s.repeats)}
    oofs: dict[str, dict[str, pd.DataFrame]] = {}
    designs: dict[str, list[str]] = {}
    CV_PREDICTIONS.mkdir(parents=True, exist_ok=True)
    for scheme in cv.SCHEMES:
        folds, repeats = plans[scheme]
        what = f"{folds} folds"
        if repeats > 1:
            what += f" × {repeats} repeats (folds reshuffled); first repeat shown"
        designs[scheme] = [what + ":", ""]
        designs[scheme] += cv.describe_folds(train, scheme, folds, s.seed)
        oofs[scheme] = {}
        for variant in variants:
            blocks = parse_blocks(variant)
            oof = cv.oof_predictions(
                lambda: build(kind, config, blocks, history, embeddings, cardholder),
                train,
                scheme,
                folds,
                repeats,
                s.seed,
                n_jobs=s.n_jobs,
            )
            name = build(kind, config, blocks).version
            oof.to_csv(CV_PREDICTIONS / f"{scheme}-{name}.csv", index=False)
            oofs[scheme][name] = oof
            print(f"{scheme} {name}: {cv.summarize(oof)}")
    out = REPORTS / f"cv-{'-vs-'.join(oofs[cv.SCHEMES[0]])}.md"
    out.write_text(cv.render_markdown(kind, oofs, designs, s.small_merchant_rows))
    return out


def run_explain(
    variant: str,
    train: pd.DataFrame,
    config: EvalConfig,
    history=None,
    embeddings=None,
    cardholder=None,
) -> Path:
    s = config.train.cv
    blocks = parse_blocks(variant)
    version = build("lgbm", config, blocks).version
    oof, used, misled, pairs = explain.explain_folds(
        lambda: build("lgbm", config, blocks, history, embeddings, cardholder),
        train,
        s.temporal_folds,
        n_jobs=s.n_jobs,
    )
    # per-row output can name merchants, so it stays in exports/
    EXPLAIN_ROWS.mkdir(parents=True, exist_ok=True)
    shares = explain.by_group(used)
    shares = shares.div(shares.sum(axis=1), axis=0).add_prefix("shap_share_")
    pd.concat([oof, shares], axis=1).to_csv(EXPLAIN_ROWS / f"{version}-rows.csv", index=False)
    designs = [f"{s.temporal_folds} folds:", ""] + cv.describe_folds(
        train, "temporal", s.temporal_folds, s.seed
    )
    out = REPORTS / f"explain-{version}.md"
    out.write_text(explain.render_markdown(version, oof, used, misled, pairs, designs))
    return out


def paired_dev(a: pd.DataFrame, b: pd.DataFrame) -> str:
    """Exact McNemar on the scorable dev rows: only rows where exactly one model is right count."""
    both = a.merge(b, on="row_key", suffixes=("_a", "_b"))
    both = both[both["weight_a"] > 0]
    lines = []
    for name, part in [
        ("all", both),
        ("seen", both[both["seen_a"]]),
        ("new", both[~both["seen_a"]]),
    ]:
        only_a = int((part["correct_a"] & ~part["correct_b"]).sum())
        only_b = int((~part["correct_a"] & part["correct_b"]).sum())
        n = only_a + only_b
        p = binomtest(only_b, n, 0.5).pvalue if n else 1.0
        lines.append(
            f"{name:>4}: {len(part)} rows, only reference right {only_a}, "
            f"only variant right {only_b}, McNemar p = {p:.3f}"
        )
    return "\n".join(lines)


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
    parser.add_argument("command", choices=["run", "curve", "cv", "pair", "explain"])
    parser.add_argument("model", choices=["baseline", "lgbm"])
    parser.add_argument("sets", nargs="+")
    parser.add_argument("--test", action="store_true", help="allow scoring the test set")
    parser.add_argument("--exclude-judgment", action="store_true")
    parser.add_argument("--blocks", default="", help="feature blocks, e.g. merchant_text")
    args = parser.parse_args(argv)
    if "test" in args.sets and not args.test:
        parser.error("scoring test needs --test: model choices are made on dev")
    try:
        blocks = parse_blocks(args.blocks)
        if args.command == "explain" and (args.model != "lgbm" or len(args.sets) != 1):
            raise ValueError("explain takes the lgbm model and one variant")
        if args.command in ("cv", "explain"):
            for v in args.sets:
                parse_blocks(v)
    except ValueError as e:
        parser.error(str(e))

    config, rules = load_config(), load_rules()
    lookup = load_lookup(rules)
    rows = prepare(read_raw(config.data_path), lookup, config)
    train = training_frame(rows, read_llm_labels(), config.train, config.llm.train_seed)
    history = None
    if "merchant_profile" in args.blocks or any("merchant_profile" in v for v in args.sets):
        history = merchant_history(rows, (*config.generic_items, *config.unit_words))
    embeddings = None
    if "item_embed" in args.blocks or any("item_embed" in v for v in args.sets):
        # training rows and every dev or test row, so any scored set finds its texts
        stop = (*config.generic_items, *config.unit_words)
        texts = pd.concat([train["ITEM_DESCR"], rows.loc[rows["split"] != "train", "ITEM_DESCR"]])
        embeddings = embed_texts(
            [item_text(i, stop) for i in texts.fillna("")], config.train.embed_model
        )
    cardholder = None
    if "cardholder_mcc" in args.blocks or any("cardholder_mcc" in v for v in args.sets):
        # the same window of earlier charges the LLM labeler saw
        cardholder = cardholder_history(rows, config.history_size)
    extras = (history, embeddings, cardholder)
    if args.command == "cv":
        print(f"wrote {run_cv(args.model, args.sets, train, config, *extras)}")
        return
    if args.command == "explain":
        print(f"wrote {run_explain(args.sets[0], train, config, *extras)}")
        return
    samples = pd.concat(pd.read_csv(SAMPLES / f"{s}.csv") for s in args.sets)
    targets = rows[rows["row_key"].isin(samples["row_key"])]
    labels = read_labels()

    def score(model):
        return scored_frame(
            labels, samples, rows, model.predict(targets), exclude_judgment=args.exclude_judgment
        )

    if args.command == "pair":
        ref, variant = build(args.model, config).fit(train), build(
            args.model, config, blocks, history, embeddings, cardholder
        )
        variant.fit(train)
        print(f"{ref.version} (reference) vs {variant.version} on {'+'.join(args.sets)}")
        print(paired_dev(score(ref), score(variant)))
        return

    if args.command == "curve":
        for n in config.train.curve_sizes:
            model = build(args.model, config, blocks, history, embeddings, cardholder).fit(
                train.head(n)
            )
            acc, margin, k = weighted_accuracy(score(model))
            print(
                f"{args.model} on first {min(n, len(train))} labels: {100*acc:.1f}% ± {100*margin:.1f} (n={k})"
            )
        return

    model = build(args.model, config, blocks, history, embeddings, cardholder).fit(train)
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
