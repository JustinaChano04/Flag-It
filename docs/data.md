# Data

This page describes the data Flag-It uses: the real transactions we test on and the synthetic test data we still need to build. The records each stage produces are in [contracts.md](contracts.md).

Rules and checks are documented in `policies/README.md`, not here.

## Terms used on this page

| Term | Meaning |
|---|---|
| P-card | Purchasing card: a university-issued card for business expenses. |
| MCC | Merchant category code. The card network's label for the kind of business a merchant is (for example, a restaurant or an airline). |
| Check | One automated test of a rule. Each check has a type: `code` (deterministic), `model` (statistical or trained), or `llm` (judged by a language model). |
| Flag | A check result that needs reporting, such as a rule violation. |
| Cardholder | The person the card belongs to. The public data has no card ID, so we approximate it (see `cardholder` in [contracts.md](contracts.md#normalized-transaction)). |

## Real data

We test on public Oklahoma p-card transactions. They are real, but they are missing several things the checks need.

- **Notebook:** `data_exploration/ok_pcard_exploration.ipynb`
- **MCC lookup:** `src/flag_it/understand/mcc_to_category.csv` is the copy the categorizer reads. `data_exploration/mcc_to_category.csv` is the notebooks' working copy. Copy changes across by hand; the lookup version changes with the file.
- **Fields:** see [Raw transaction](contracts.md#raw-transaction).

What the data does not have:

- Receipts
- Business purposes (the cardholder's reason for the purchase)
- Card IDs
- 4-digit MCC codes (only the text label is included)

The item text that is included is cut off at about 50 characters, and is often generic (`GENERAL PURCHASE`).

**What this means:** `llm` checks and checks that need a receipt cannot be tested on this data. The [Synthetic data plan](#synthetic-data-plan) covers how we test them instead.

## Spend categories

Each transaction gets one spend category. The category decides which rules apply to it.

The rules YAML defines 16 categories. `data_exploration/mcc_to_category.csv` maps every MCC label found in the OSU rows to one of the first 15. The 16th, Instructional / research food, can't be told from an MCC, so only a person or a model reading the row can assign it.

- Equipment & tools
- Services, shipping & fees
- Airfare & baggage
- Office & general supplies
- Lodging
- Registrations & memberships
- Meals & refreshments
- Lab, research & medical supplies
- Software & subscriptions
- Utilities & facilities
- Ground transportation
- Clothing & PPE
- Restricted items
- Parking & tolls
- Other / unclear (MCCs that no rule covers yet)
- Instructional / research food

How category labels are made and scored is in `evals/categorizer/codebook.md` and `decisions.md` (2026-11-29).

## Data contracts

The records each pipeline stage produces, the handoffs between stages, and the APIs are in [contracts.md](contracts.md). Field definitions for the raw export are under [Raw transaction](contracts.md#raw-transaction).

## Synthetic data plan

The real data can't test every check, so we build three test sets.

| Set | What it tests | How it is built | How results are measured |
|---|---|---|---|
| Rule fixtures | Each `code` check fires on a violation, stays quiet otherwise, and handles edge cases at the thresholds. | Real rows with violations added. Thresholds come from `params` in the rules YAML. | Table-driven tests: each row lists the check it should trigger. |
| Anomaly set | Unusual spending that the deterministic checks miss. | Real rows with anomalies of known size added. | Precision at K: of the K highest-scored transactions, how many are real anomalies. |
| LLM / receipt set | Checks that read the business purpose or a receipt. | Not decided yet. Needs item descriptions and receipts. | Its own evaluation set, built after the `code_screen` and `decision` criteria are reviewed. |

**Rule for every fixture row:** record which check it targets and the expected outcome.

## Shared fixtures

`fixtures/` holds a small set of example records that every component's tests use: snapshots for each spend category and for edge cases (no receipt, receipt mismatch, too little history, one cent over a limit), decision runs for every route, flags, agent answers (valid and invalid), queue jobs, and review outcomes. `fixtures/catalog.md` lists each one and what it covers.

They are generated, not hand-written: `python -m flag_it.fixtures.build` rebuilds them from `src/flag_it/fixtures/build.py` and the rules YAML, and a test fails if the committed files are stale. Rebuild after changing the contracts or the rules YAML. Load them in tests with `flag_it.fixtures`, or write them all into an empty Postgres database with `flag_it.fixtures.seed.seed(conn)`.

These are not the test sets in the [Synthetic data plan](#synthetic-data-plan). Rule fixtures for each check's thresholds live with the rule checks.

## Categorizer evaluation

Human labels for the spend category live in `evals/categorizer/`: a sample of dev and test rows, labeled blind
in Label Studio against `evals/categorizer/codebook.md`. The labels file holds row keys (`SOURCE_FILE:ROWID`)
and label fields only. LLM labels, used for training and to score the LLM as a categorizer, are in
`evals/categorizer/llm_labels/` (keys, label fields, model, prompt and codebook version). The workflow is in
`evals/categorizer/README.md`.

## Versioning the data

`data/` is versioned with DVC, not committed. Two pointer files are in git: `data/osu.dvc` (the consolidated CSV the evals read) and `data/raw.dvc` (the monthly source files). Each commit therefore pins the exact data its samples and labels were drawn from. The copy lives in the laptop MinIO, bucket `flag-it-dvc`; its credentials are in `.dvc/config.local`, which is not committed.

- Get the data on a new machine: start MinIO, create `.dvc/config.local` with the access key and secret, then `dvc pull`.
- After the data changes: `dvc add data/osu data/raw`, `dvc push`, commit the `.dvc` files.
- Run `dvc status` before `dvc pull` or `dvc checkout`: they overwrite local edits to tracked files.

## Open questions

- Is there a better public data source than OSU? Record the answer here once settled.
- Which fields need to be added, if any, for checks that read `transaction` and `table:<name>`?
