"""Draws the rows to label: grouped by seen/new merchant x lookup confidence x item text, plus extras.

Rows are chosen only by properties of the data, never by a model's output.
"""

import numpy as np
import pandas as pd

from flag_it.evals.categorizer.config import EvalConfig, Extras, SetPlan
from flag_it.understand.categorize import mcc_key

SAMPLE_COLUMNS = [
    "row_key",
    "set_name",
    "split",
    "group",
    "seen",
    "informative",
    "lookup_conf_label",
    "is_extra",
]


def allocate(populations: dict[str, int], n: int) -> dict[str, int]:
    total = sum(populations.values())
    if n >= total:
        return dict(sorted(populations.items()))
    exact = {g: n * p / total for g, p in sorted(populations.items())}
    alloc = {g: int(v) for g, v in exact.items()}
    short = n - sum(alloc.values())
    for g in sorted(exact, key=lambda g: (alloc[g] - exact[g], g))[:short]:
        alloc[g] += 1
    return alloc


def is_extra(df: pd.DataFrame, extras: Extras) -> pd.Series:
    prefixes = tuple(mcc_key(p) for p in extras.mcc_prefixes)
    by_mcc = df["MCC_DESCRIPTION"].map(lambda m: mcc_key(str(m)).startswith(prefixes))
    return (
        df["lookup_category"].isin(extras.lookup_categories)
        | (df["AMOUNT"] >= extras.min_amount)
        | by_mcc
    )


def draw_sample(
    df: pd.DataFrame, set_name: str, plan: SetPlan, config: EvalConfig, exclude: set[str]
) -> pd.DataFrame:
    rng = np.random.RandomState(plan.seed)
    pool = df[(df["split"] == plan.split) & ~df["row_key"].isin(exclude)]
    n_new = round(plan.n * config.new_merchant_share)
    picked = []
    for seen, n_part in ((False, n_new), (True, plan.n - n_new)):
        part = pool[pool["seen"] == seen]
        for group, k in allocate(part.groupby("group").size().to_dict(), n_part).items():
            if k:
                picked.append(part[part["group"] == group].sample(n=k, random_state=rng))
    main = (
        pd.concat(picked).assign(is_extra=False) if picked else pool.head(0).assign(is_extra=False)
    )
    frames = [main]
    if plan.extras:
        candidates = pool[is_extra(pool, config.extras) & ~pool["row_key"].isin(main["row_key"])]
        take = min(plan.extras, len(candidates))
        frames.append(candidates.sample(n=take, random_state=rng).assign(is_extra=True))
    out = pd.concat(frames).assign(set_name=set_name)
    return out[SAMPLE_COLUMNS].reset_index(drop=True)


def draw_relabel(keys: list[str], n: int, seed: int) -> list[str]:
    ordered = sorted(keys)
    idx = np.random.RandomState(seed).choice(len(ordered), size=min(n, len(ordered)), replace=False)
    return sorted(ordered[i] for i in idx)


def main(argv: list[str] | None = None) -> None:
    import argparse
    import json
    from pathlib import Path

    from flag_it.contracts.rules import load_rules
    from flag_it.evals.categorizer.config import load_config
    from flag_it.evals.categorizer.data import prepare, read_raw
    from flag_it.evals.categorizer.history import history_for
    from flag_it.evals.categorizer.labelstudio import LAYOUT_PATH, label_config, to_tasks
    from flag_it.understand.categorize import load_lookup

    parser = argparse.ArgumentParser(prog="python -m flag_it.evals.categorizer.sample")
    parser.add_argument("set_name", nargs="?", help="a set in config.yaml, such as pilot")
    parser.add_argument("--relabel", action="store_true", help="tasks for the blind re-label pass")
    parser.add_argument("--layout", action="store_true", help="rewrite labelstudio.xml")
    args = parser.parse_args(argv)

    config, rules = load_config(), load_rules()
    if args.layout:
        LAYOUT_PATH.write_text(label_config(rules))
        print(f"wrote {LAYOUT_PATH}")
        return
    samples_dir, out_dir = Path("evals/categorizer/samples"), Path("exports/labelstudio")
    out_dir.mkdir(parents=True, exist_ok=True)
    df = prepare(read_raw(config.data_path), load_lookup(rules), config)

    if args.relabel:
        source = pd.read_csv(samples_dir / f"{config.relabel.of}.csv")
        keys = draw_relabel(
            source.loc[~source["is_extra"], "row_key"].tolist(),
            config.relabel.n,
            config.relabel.seed,
        )
        sample, name, label_pass = source[source["row_key"].isin(keys)], "relabel", "relabel"
    else:
        if args.set_name not in config.sets:
            parser.error(f"unknown set {args.set_name!r}; sets: {sorted(config.sets)}")
        path = samples_dir / f"{args.set_name}.csv"
        if path.exists():
            parser.error(f"{path} exists; samples are never redrawn")
        taken = set()
        for other in samples_dir.glob("*.csv"):
            taken |= set(pd.read_csv(other)["row_key"])
        sample = draw_sample(df, args.set_name, config.sets[args.set_name], config, taken)
        sample.to_csv(path, index=False)
        name, label_pass = args.set_name, "first"
        print(f"wrote {path} ({len(sample)} rows)")

    tasks = to_tasks(
        sample, df, history_for(df, sample["row_key"].tolist(), config.history_size), label_pass
    )
    tasks_path = out_dir / f"{name}.tasks.json"
    tasks_path.write_text(json.dumps(tasks, indent=1))
    print(f"wrote {tasks_path} ({len(tasks)} tasks): import it into Label Studio")


if __name__ == "__main__":
    main()
