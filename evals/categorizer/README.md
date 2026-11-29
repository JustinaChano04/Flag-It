# Categorizer evaluation

Human labels for the spend categorizer, and the scripts that sample, ingest and score them.
The design is in `docs/decisions.md` (2026-11-29). What counts as a correct label is in `codebook.md`.

## What's here

| Path | What it is |
|---|---|
| `codebook.md` | Category definitions and boundary rulings. Every label records its version. |
| `labelstudio.xml` | The labeling layout. Generated: `python -m flag_it.evals.categorizer.sample --layout`. |
| `samples/<set>.csv` | The rows drawn for each set: keys, sampling group, seen/new. Never redrawn. |
| `labels/labels.csv` | Every label, append-only. Keys and label fields only: no row content. |
| `reports/` | Score reports. |

Row content (merchant, item, history) is rebuilt from the OSU file in `data/`, which is not committed.
Label Studio task and export files go to `exports/`, which is not committed either.

## Workflow

1. **Draw a set:** `python -m flag_it.evals.categorizer.sample pilot` writes `samples/pilot.csv` and
   `exports/labelstudio/pilot.tasks.json`.
2. **Label:** start Label Studio (`docker run --rm -p 8080:8080 -v "$PWD/exports/labelstudio-data:/label-studio/data" heartexlabs/label-studio:1.23.2`),
   make a project with `labelstudio.xml` as its interface, import the tasks, label, export as JSON.
3. **Ingest:** `python -m flag_it.evals.categorizer.labels exports/<export>.json --labeler <initials>`.
4. **Score:** `python -m flag_it.evals.categorizer.score pilot` writes a report to `reports/`.

Order of sets: `pilot` (100 dev rows), then a week later `--relabel` (30 pilot rows, blind) for self-agreement,
then `dev2` (100 more dev rows), then `test` (400 rows plus 40 targeted extras). Look at test results rarely.

> **To confirm on first use:** the export shape for this layout was checked against Label Studio 1.23.2
> through its API (an annotation posted by script, then exported). How the layout renders was not checked:
> that the row text keeps its line breaks and the history table shows as a table. If it doesn't, add
> `inline="true"` to the `HyperText` tag in `labelstudio.py` and regenerate the layout.

## When a codebook ruling changes

Bump the version in `codebook.md`, add a changelog line, then list the labels it could affect:
`python -m flag_it.evals.categorizer.rereview --merchant "EUREKA WATER" --mcc "MISCELLANEOUS AND RETAIL STORES"`.
Import `exports/labelstudio/rereview.tasks.json`, re-label, export and ingest. The newer label replaces the old one.
