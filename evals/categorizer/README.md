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
| `reports/` | Score reports and trust-bar reports. |
| `llm_labels/llm_labels.csv` | LLM labels, append-only: keys, label fields, model, prompt and codebook version, tokens. |

Row content (merchant, item, history) is rebuilt from the OSU file in `data/`, which is not committed.
Label Studio task and export files go to `exports/`, which is not committed either.

## Workflow

1. **Draw a set:** `python -m flag_it.evals.categorizer.sample pilot` writes `samples/pilot.csv` and
   `exports/labelstudio/pilot.tasks.json`.
2. **Label:** start Label Studio (`docker run --rm -p 8080:8080 -v "$PWD/exports/labelstudio-data:/label-studio/data" heartexlabs/label-studio:1.23.2`),
   make a project with `labelstudio.xml` as its interface, import the tasks, label, export as JSON.
3. **Ingest:** `python -m flag_it.evals.categorizer.labels exports/<export>.json --labeler <initials>`.
4. **Score:** `python -m flag_it.evals.categorizer.score pilot` writes a report to `reports/`. The report includes per-category recall and precision. When the scored labels include ones changed on Claude's judgment during review (`j:` in the note), it gives accuracy with and without them; `--exclude-judgment` leaves them out of every table and writes `...-no-j.md`.

Order of sets: `pilot` (100 dev rows), then a week later `--relabel` (30 pilot rows, blind) for self-agreement,
then `dev2` (100 more dev rows), then `test` (400 rows plus 40 targeted extras). Look at test results rarely.

> **To confirm on first use:** the export shape for this layout was checked against Label Studio 1.23.2
> through its API (an annotation posted by script, then exported). How the layout renders was not checked:
> that the row text keeps its line breaks and the history table shows as a table. If it doesn't, add
> `inline="true"` to the `HyperText` tag in `labelstudio.py` and regenerate the layout.

## The LLM labeler

Code in `src/flag_it/evals/categorizer/llm/`; design in `docs/decisions.md` (2026-11-30). Every command
prints the request count and a rough cost and sends nothing unless you add `--yes`. Models: `--model`
`claude-opus-5-5` (default), `claude-sonnet-5-5` or `claude-haiku-5-5`. Needs `ANTHROPIC_API_KEY`.

1. **Test the codebook:** `python -m flag_it.evals.categorizer.llm worksheet` labels the codebook worksheet
   rows (`exports/codebook-worksheet-marked.md`) and writes `exports/llm/worksheet-<model>.md`: agreement
   with your marks, by card, and each disagreement with the LLM's reason. Answers are cached, so a rerun
   only re-renders the report. `--batch` halves the price but can take up to an hour.
2. **Label dev to compare models:** `python -m flag_it.evals.categorizer.llm predict pilot dev2 --model <m>`
   (a Message Batch). Then `... llm trust pilot dev2 --model <m>` writes the trust-bar report to `reports/`,
   and `python -m flag_it.evals.categorizer.score pilot dev2 --llm-model <m>` the usual score report.
   `predict` refuses test sets without `--test`.
3. **Label training rows** (only with a model that passed): `python -m flag_it.evals.categorizer.llm train
   --n 5000`, then `--n 10000` and `--n 20000`: each run labels only rows not yet labeled under this model,
   prompt and codebook version. If a run stops while waiting for its batch, rerun with
   `--resume-batch <id>` (printed when the batch is created) to collect it without paying again.

The LLM's reasons can quote row text, so they go to `exports/llm/reasons.jsonl`, which is not committed.
Changing the instructions or the row rendering means bumping `PROMPT_VERSION` in `llm/prompt.py`.

## Trained categorizer (plan 33)

Install `.[train]`. Models train on the Haiku labels of train rows; `--blocks` turns on optional
feature blocks (`features.BLOCKS`, e.g. `merchant_text`), and the model's version names them
(`lgbm-v0+merchant_text`). The `item_embed` block also needs `.[embed]` (sentence-transformers); the
first run downloads its model if there is no local copy.

1. **Rank feature variants on cross-validation:** `python -m flag_it.evals.categorizer.train cv lgbm v0 merchant_text`
   runs each variant through two fold schemes. `temporal` is the main number: each of 3 folds trains
   on every quarter before one quarter and validates on that quarter, so no model sees later rows.
   `grouped` splits folds by merchant, so every held-out row is at a new merchant. It writes
   `reports/cv-<variants>.md`: accuracy and log-loss against the Haiku labels, and each variant's
   difference from the first with a 95% interval from resampling merchants. The report explains each
   metric, opens with a summary of every variant's difference, and says after each table whether
   each difference is beyond chance. Per-row predictions go to
   `exports/cv/`. Settings are `train.cv` in `config.yaml`.
2. **Check a winner on dev:** `python -m flag_it.evals.categorizer.train pair lgbm pilot dev2 --blocks merchant_text`
   prints an exact McNemar test against v0 on the human dev labels, overall and for seen and new
   merchants. 190 rows only resolve large differences; cross-validation does the ranking.
3. **See where it fails and what it uses:** `python -m flag_it.evals.categorizer.train explain lgbm v0`
   (or one variant, e.g. `merchant_text`) runs the temporal folds and writes `reports/explain-<version>.md`:
   accuracy and share of errors by slice, per-category recall and precision, common confusions,
   SHAP by feature group (overall, seen/new, right/wrong, text/generic), the features that pushed
   wrong rows wrong, and which feature pairs the trees already combine. Each section says why it is
   measured and how to read its metrics, and ends with a "This run" line computed from the numbers.
   Per-row output goes to `exports/explain/`. SHAP shows what the model uses; `cv` measures whether a feature helps.
4. **Fit, save and report:** `python -m flag_it.evals.categorizer.train run lgbm pilot dev2 [--blocks ...]`
   writes `reports/pilot+dev2-<version>.md` and the model to `exports/models/`. `curve` refits on the
   first 1k, 2.5k and 5k labels. Test needs `--test`.

## When a codebook ruling changes

Bump the version in `codebook.md`, add a changelog line, then list the labels it could affect:
`python -m flag_it.evals.categorizer.rereview --merchant "EUREKA WATER" --mcc "MISCELLANEOUS AND RETAIL STORES"`.
Import `exports/labelstudio/rereview.tasks.json`, re-label, export and ingest. The newer label replaces the old one.
