"""The labels file: append-only CSV of keys and label fields. No row content, so no names.

The newest label for a (row_key, label_pass) counts. A label records the codebook version it was made under.
"""

import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from flag_it.contracts.rules import RuleSet
from flag_it.evals.categorizer.labelstudio import parse_export

LABELS_PATH = Path("evals/categorizer/labels/labels.csv")
CODEBOOK_PATH = Path("evals/categorizer/codebook.md")


class Label(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    row_key: str
    set_name: str
    label_pass: Literal["first", "relabel"]
    category: str
    confidence: Literal["sure", "best_guess", "cant_tell"]
    misfit: bool
    used_history: bool = False  # the label needed the cardholder's history, not the row alone
    note: str
    labeler: str
    labeled_at: datetime
    seconds: float | None
    codebook_version: str


LABEL_COLUMNS = list(Label.model_fields)


def read_labels(path: Path = LABELS_PATH) -> list[Label]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [
            Label.model_validate({**row, "seconds": row["seconds"] or None})
            for row in csv.DictReader(f)
        ]


def append_labels(path: Path, labels: list[Label]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LABEL_COLUMNS)
        if new:
            writer.writeheader()
        for label in labels:
            row = label.model_dump(mode="json")
            row["seconds"] = "" if row["seconds"] is None else row["seconds"]
            writer.writerow(row)


def current(labels: list[Label]) -> dict[tuple[str, str], Label]:
    out: dict[tuple[str, str], Label] = {}
    for label in sorted(labels, key=lambda l: l.labeled_at):
        out[(label.row_key, label.label_pass)] = label
    return out


def codebook_version(path: Path = CODEBOOK_PATH) -> str:
    match = re.search(r"\*\*Version:\*\*\s*(v\d+\.\d+)", path.read_text())
    if not match:
        raise ValueError(f"{path} has no '**Version:** vX.Y' line")
    return match.group(1)


def ingest(
    tasks: list[dict], rules: RuleSet, labeler: str, version: str, known_keys: set[str]
) -> list[Label]:
    parsed = parse_export(tasks)
    problems = [
        f"{p.row_key}: unknown category {p.category!r}"
        for p in parsed
        if not rules.has_category(p.category)
    ] + [f"{p.row_key}: not in any sample file" for p in parsed if p.row_key not in known_keys]
    if problems:
        raise ValueError("; ".join(problems))
    return [
        Label(**{**p.__dict__, "labeler": labeler, "codebook_version": version}) for p in parsed
    ]


def main(argv: list[str] | None = None) -> None:
    import argparse
    import json

    import pandas as pd

    from flag_it.contracts.rules import load_rules

    parser = argparse.ArgumentParser(prog="python -m flag_it.evals.categorizer.labels")
    parser.add_argument("export", type=Path, help="a Label Studio JSON export")
    parser.add_argument("--labeler", required=True, help="initials, not an email")
    args = parser.parse_args(argv)
    known = set()
    for sample in Path("evals/categorizer/samples").glob("*.csv"):
        known |= set(pd.read_csv(sample)["row_key"])
    labels = ingest(
        json.loads(args.export.read_text()), load_rules(), args.labeler, codebook_version(), known
    )
    append_labels(LABELS_PATH, labels)
    print(f"appended {len(labels)} labels to {LABELS_PATH}")


if __name__ == "__main__":
    main()
