"""After a codebook ruling changes: which earlier labels could it affect?"""

import pandas as pd

from flag_it.evals.categorizer.labels import Label, current
from flag_it.understand.categorize import mcc_key


def affected(
    labels: list[Label],
    rows: pd.DataFrame,
    version: str,
    merchant_norms: set[str],
    mcc_descriptions: set[str],
) -> list[str]:
    merchants = {m.upper() for m in merchant_norms}
    mccs = {mcc_key(m) for m in mcc_descriptions}
    old = {
        k
        for (k, p), label in current(labels).items()
        if p == "first" and label.codebook_version != version
    }
    match = rows[
        rows["row_key"].isin(old)
        & (
            rows["merchant_norm"].isin(merchants)
            | rows["MCC_DESCRIPTION"].map(lambda m: mcc_key(str(m)) in mccs)
        )
    ]
    return sorted(match["row_key"])


def main(argv: list[str] | None = None) -> None:
    import argparse
    import json
    from pathlib import Path

    from flag_it.contracts.rules import load_rules
    from flag_it.evals.categorizer.config import load_config
    from flag_it.evals.categorizer.data import prepare, read_raw
    from flag_it.evals.categorizer.history import history_for
    from flag_it.evals.categorizer.labels import codebook_version, read_labels
    from flag_it.evals.categorizer.labelstudio import to_tasks
    from flag_it.understand.categorize import load_lookup

    parser = argparse.ArgumentParser(prog="python -m flag_it.evals.categorizer.rereview")
    parser.add_argument(
        "--merchant", action="append", default=[], help="a merchant_norm, repeatable"
    )
    parser.add_argument("--mcc", action="append", default=[], help="an MCC description, repeatable")
    args = parser.parse_args(argv)
    config, rules = load_config(), load_rules()
    rows = prepare(read_raw(config.data_path), load_lookup(rules), config)
    labels = read_labels()
    keys = affected(labels, rows, codebook_version(), set(args.merchant), set(args.mcc))
    print("\n".join(keys) or "no labels affected")
    if keys:
        sets = {k: l.set_name for (k, p), l in current(labels).items() if p == "first"}
        sample = pd.DataFrame({"row_key": keys, "set_name": [sets[k] for k in keys]})
        out = Path("exports/labelstudio/rereview.tasks.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                to_tasks(sample, rows, history_for(rows, keys, config.history_size), "first"),
                indent=1,
            )
        )
        print(f"wrote {out} ({len(keys)} tasks)")


if __name__ == "__main__":
    main()
