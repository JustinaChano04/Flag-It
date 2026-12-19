# Tech stack and model choices

This page lists what each component is built with and where it runs. It has one row for each component in `architecture.md`. The technology diagrams in `technology-architecture.md` are drawn from these tables.

How to use this page:

- Fill in the `TBD` cells as choices are made.
- Record the reason for each choice in `decisions.md`, not here.

**Status values:** `set` = decided, `lean` = leaning toward it, `TBD` = not decided.

## Components

| Component | Kind | Model or library | Runs on | Speed and volume needed | Status |
|---|---|---|---|---|---|
| Receipt reader | Off-the-shelf model | To be picked in a bake-off (see [below](#receipt-reader-bake-off)). Candidates run through Ollama with thinking turned off and JSON output forced to a schema: NuExtract3 (4B), Qwen3-VL 8B, Qwen3.5 9B, and Qwen3.8 27B if there is enough GPU memory. Qwen2.5-VL 7B is the baseline. donut-receipts-extract is included as a comparison that isn't a vision-language model. Until the bake-off runs, the model is the setting `FLAG_IT_READER_MODEL` (default `qwen3-vl:8b-q4_K_M`). The harness is `python -m flag_it.understand.receipts.bakeoff`. | GPU machine, as a queue worker | About 1k receipts a day. A few seconds per receipt is fine. | TBD |
| Receipt matching | Code | Python: total, date, and merchant compared within the tolerances in `src/flag_it/understand/receipts/matching.yaml` | Inside the pipeline, called by the `read_receipt` handler | Microseconds | set |
| Categorizer | Trained model | LightGBM, using scikit-learn text features such as TF-IDF on the merchant name. CatBoost is tested alongside it (see [below](#categorizer-comparison)). Until labels exist, the MCC lookup in `src/flag_it/understand/mcc_to_category.csv` is the categorizer. | Inside the pipeline container, for both training and scoring | Well under 1 ms per row. Speed is not a concern at this volume. | lean (lookup only for now) |
| Anomaly detector | Statistical baseline first; a trained model only if needed | **Baseline:** a robust z-score for each cardholder, `0.6745 * (amount - median) / MAD`, computed over that cardholder's past spending up to the transaction time. It can also be split by category. Settings are in `src/flag_it/understand/anomaly.yaml`: the minimum history length (below it, return "insufficient history", not 0) and a MAD floor (so constant spending doesn't cause a divide by zero). **Second option:** Isolation Forest on the shared features, only if the baseline misses the anomalies we inject. It needs no labels. | Inside the pipeline container | Well under 1 ms per row | set |
| Rule checks | Code | Python in `src/flag_it/decide/checks/`, reading rules, limits, and word lists from `osu_rules.yaml` and deadlines from `billing_cycles.yaml` | Inside the pipeline process | Microseconds per transaction | set |
| Risk screener | Trained model | Until review outcomes exist to train on, a stand-in in `src/flag_it/decide/screener.py` sends everything to the agent. The trained model is TBD. | Inside the pipeline process. Training: TBD | Microseconds per transaction for the stand-in | TBD |
| Investigation agent | LLM judge | A hosted API for v1, called through the `LlmClient` interface in `src/flag_it/decide/agent/llm.py`, with two adapters: the Anthropic API, and any OpenAI-compatible server, for an open-weight model served by vLLM on a DGX Spark (`FLAG_IT_JUDGE_BASE_URL`; tested with gpt-oss-20b, not yet trusted for routing). The model is the setting `FLAG_IT_JUDGE_MODEL` (default `claude-sonnet-5-5`). `FLAG_IT_JUDGE_MODEL=stand-in` uses a stand-in that calls no model, for running the pipeline end to end for free. | Queue worker on the laptop | A few seconds per transaction is fine. Calls are bounded by `agent.max_tool_calls`. | set |
| Agent tools | Code | `cardholder_history`, `merchant_history` and `policy_lookup` in `src/flag_it/decide/agent/tools.py`. Lookups for trips and per diem rates come with their data. | Inside the worker | Milliseconds | set |
| Guardrails | Code | `src/flag_it/decide/agent/guardrails.py` audits the agent's answer: every citation must resolve (a field or receipt path in the snapshot, a real rule or check, a ledgered tool call or history query), and a verdict that is unsure, below `agent.min_confidence`, or has an unresolved citation sends the run to a person. The route is decided by this code, never by the model. | Inside the worker | Microseconds | set |

## System layers

These are the parts of the system that are not components in the logical view.

| Layer | Question it answers | Choice | Status |
|---|---|---|---|
| Input: UI | How does someone upload one transaction and receipt, and work the human review queue? | React + Vite with TypeScript, in `web/`. API types are generated from the contract's JSON Schemas. Tests: Vitest and Testing Library. Node 24 LTS. The review screens exist; uploading from the UI does not yet. | set |
| Input: batch API | How do batches of transactions come in? | FastAPI, with one endpoint for single transactions and one for batches | set |
| Normalization | Where do raw fields become the combined expense record? | Python: a Pydantic schema plus pure, versioned functions in the pipeline container | set |
| Queue and workers | Which steps run in the background, and how many queues are there? | Redis + Arq. Every stage is a job: `understand`, `decide`, `investigate`, `read_receipt`. A stage returns the next jobs and the worker queues them after it commits, so a job never starts before its rows are visible. Job IDs are deterministic. Sweeps for lost work and due reruns are Arq cron jobs in the same worker, started with `python -m arq flag_it.workers.settings.WorkerSettings`. Retries, the stuck-run limit and the sweep grace period are the `pipeline:` block in the rules YAML. One worker runs every job today; the `WORKER_STAGES` setting that picks which jobs a worker runs (to move the receipt reader to the GPU machine) is not built yet. | set |
| Storage | Where do transactions, receipts, flags, and feedback live? | Postgres 17. Decision records are never edited, only added to, and hold the features, outputs, and versions. Review outcomes have their own table. Migrations are hand-written SQL run by Alembic; code reads and writes through psycopg 3, with no ORM. Every table is append-only, enforced by triggers. The table diagram, `schema.dbml`, is generated from the database. | set |
| Feature layer | Where does each cardholder's spending history come from, for anomaly and split-purchase checks? | History totals are SQL queries in Postgres that take an "as of" time. Per-row changes are Python (pandas). Training and the pipeline share one `compute_features` function. There is no feature store. | set |
| Model serving | Where do models run, and which need a GPU? | Small models are scored directly inside the pipeline. The receipt reader runs on the GPU machine as a queue worker. Receipt files are in MinIO so both machines can read them. | lean |
| Training | Where are trained models built? | scikit-learn + LightGBM in plain scripts. Each model file is versioned and listed in a metadata table. No experiment-tracking platform. | set |
| Labeling | Where are evaluation labels made? | Label Studio, run locally. Sampling, import and scoring are scripts in `src/flag_it/evals/`; labels are committed as keys plus label fields in `evals/`. | set |
| Evals and CI gate | What stops a change from being merged? | GitHub Actions. A merge is blocked by failing unit tests or rule fixtures, model benchmark thresholds, the LLM judge eval set, or lint, type, and rules YAML checks. Until the benchmark and judge sets exist, those two only report. | set |
| Monitoring and drift | How do we notice that incoming data has changed? | Evidently, run on a schedule over the logged features and predictions. It covers data and prediction drift, and performance drift once review outcomes exist. Pandera checks inputs to the feature layer. LLM judge tracing with Langfuse or Phoenix may be added later. Build this once logging has data. | lean |
| Hosting | Where does each part run? | A laptop for the pipeline, database, queue, and UI. A separate GPU machine for the receipt reader. | set |
| Containers | How is Docker set up? | Docker Compose, one file per machine. The laptop file runs the pipeline, Postgres, Redis, MinIO, the API, and the UI. The GPU file runs the receipt-reader worker. A slim worker image covers the CPU and LLM steps, and the GPU image builds on it. | set |

## Receipt reader bake-off

Every candidate model is tested on the same set of labeled receipts. Record the exact model tag and quantization with every result.

What to measure:

- **Field accuracy:** exact match on total, date, and merchant. Report line-item recall separately.
- **Honest blanks:** how often unreadable fields are left empty. An empty value is better than a confident wrong one.
- **Arithmetic:** line items add up to the subtotal, and subtotal + tax + tip equals the total.
- **Agreement with the card:** the total and date match the card transaction.
- **Receipt condition:** results split by digital PDF, scan, phone photo, faded thermal paper, and tilted images.
- **Business impact:** how many receipts go through without a person, how many need manual review, and how many are wrongly auto-approved.
- **Regression check:** a fixed set of receipts rerun after every model or prompt change.

## Categorizer comparison

Every candidate is scored on the same human-labeled test set (April to June 2025; design in `decisions.md`, 2026-11-29). Candidates: the MCC lookup, "this merchant's most common category in training", an LLM, and LightGBM. CatBoost is tried later, on the same split.

What to measure:

- **Accuracy**, re-weighted to the real mix, on rows the labeler was sure of or made a best guess on.
- **Slices:** seen and new merchants, and the targeted extras (rare and high-amount rows).
- **Costly errors:** mistakes where the true category routes a rule the predicted one doesn't.
- **Coverage and accuracy by confidence threshold**, and how many `cant_tell` rows fall below the threshold.
- **p95 latency** for scoring one row.

Switch to CatBoost only if it is clearly more accurate. The likeliest reason it would be is its built-in handling of merchant names, which have many distinct values.

## Guardrails for models

The core guardrail is in `architecture.md`: every decision either cites the rule it is based on or goes to human review. The full worksheet for guardrails and security is `security-and-guardrails.md`. When a choice there is settled, move it into the tables on this page.
