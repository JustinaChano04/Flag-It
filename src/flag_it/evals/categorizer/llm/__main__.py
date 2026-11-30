"""The LLM labeler's commands. Nothing calls the API without --yes; without it, each command prints what it
would send and a rough cost, then stops.

    python -m flag_it.evals.categorizer.llm worksheet [--model M] [--batch] [--yes]
    python -m flag_it.evals.categorizer.llm train --n 5000 [--model M] [--yes] [--resume-batch ID]
    python -m flag_it.evals.categorizer.llm predict pilot dev2 [--model M] [--test] [--yes]
    python -m flag_it.evals.categorizer.llm trust pilot dev2 [--model M] [--margin 0.05]
"""

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from flag_it.contracts.rules import RuleSet, load_rules
from flag_it.evals.categorizer.config import EvalConfig, load_config
from flag_it.evals.categorizer.data import prepare, read_raw
from flag_it.evals.categorizer.history import history_for
from flag_it.evals.categorizer.labels import CODEBOOK_PATH, codebook_version, read_labels
from flag_it.evals.categorizer.llm.cost import estimate
from flag_it.evals.categorizer.llm.prompt import (
    PROMPT_VERSION,
    LlmAnswer,
    answer_schema,
    render_row,
    system_blocks,
)
from flag_it.evals.categorizer.llm.runner import BatchRunner, Outcome, SyncRunner, build_params
from flag_it.evals.categorizer.llm.store import (
    LlmLabel,
    append_llm_labels,
    append_reasons,
    done_keys,
    latest,
    read_llm_labels,
)
from flag_it.evals.categorizer.llm.trust import LlmPredictor, render_trust, trust_bar
from flag_it.evals.categorizer.llm.worksheet import (
    compare,
    history_at,
    match_rows,
    parse_marked,
    render_report,
    ws_id,
)
from flag_it.evals.categorizer.score import scored_frame
from flag_it.understand.categorize import load_lookup


@dataclass(frozen=True)
class Paths:
    root: Path = Path(".")

    @property
    def llm_labels(self) -> Path:
        return self.root / "evals/categorizer/llm_labels/llm_labels.csv"

    @property
    def human_labels(self) -> Path:
        return self.root / "evals/categorizer/labels/labels.csv"

    @property
    def samples(self) -> Path:
        return self.root / "evals/categorizer/samples"

    @property
    def reports(self) -> Path:
        return self.root / "evals/categorizer/reports"

    @property
    def exports(self) -> Path:
        return self.root / "exports/llm"

    @property
    def worksheet(self) -> Path:
        return self.root / "exports/codebook-worksheet-marked.md"


@dataclass
class Context:
    config: EvalConfig
    rules: RuleSet
    rows: pd.DataFrame
    codebook: str
    book_version: str
    paths: Paths


def _requests(ctx: Context, model: str, texts: dict[str, str]) -> dict[str, dict]:
    system = system_blocks(ctx.codebook)
    schema = answer_schema(ctx.rules)
    return {i: build_params(model, ctx.config.llm, system, schema, t) for i, t in texts.items()}


def _gate(ctx: Context, model: str, texts: dict[str, str], batch: bool, yes: bool) -> bool:
    """Prints the estimate; True only when the run should go ahead."""
    if not texts:
        print(
            "nothing to label: every row is already labeled under this model, prompt and codebook"
        )
        return False
    avg = sum(map(len, texts.values())) / len(texts)
    e = estimate(len(texts), len(ctx.codebook), avg, model, ctx.config.llm, batch=batch)
    how = "one Message Batch (half price)" if batch else "one request at a time"
    print(f"{e['requests']} requests to {model}, {how}: about ${e['usd']:.2f} (rough estimate)")
    if not yes:
        print("dry run: nothing sent. Add --yes to run it.")
    return yes


def _batch_map(ctx: Context, batch_id: str) -> Path:
    return ctx.paths.exports / "batches" / f"{batch_id}.json"


def _run(ctx: Context, client, params: dict[str, dict], batch: bool, key_of: dict, tag: str):
    """Runs the requests. A batch's custom id -> key map is saved when the batch is created, so
    --resume-batch can collect a batch whose run stopped while waiting."""
    if not batch:
        return SyncRunner(client, ctx.rules).run(params)

    def record(batch_id: str) -> None:
        path = _batch_map(ctx, batch_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"command": tag, "keys": key_of}))
        print(f"batch {batch_id} created; if this stops, rerun with --resume-batch {batch_id}")

    return BatchRunner(client, ctx.rules, on_created=record).run(params)


def _resume(ctx: Context, client, batch_id: str) -> tuple[dict[str, Outcome], dict]:
    saved = json.loads(_batch_map(ctx, batch_id).read_text())
    return BatchRunner(client, ctx.rules).run({}, resume_id=batch_id), saved["keys"]


def _client(client):
    if client is not None:
        return client
    import anthropic

    return anthropic.Anthropic()  # ANTHROPIC_API_KEY, or an `ant auth login` profile


def _store(ctx: Context, model: str, purpose: str, outcomes: dict[str, Outcome], key_of: dict):
    now = datetime.now(timezone.utc)
    good = {i: o for i, o in outcomes.items() if o.answer is not None}
    labels = [
        LlmLabel(
            row_key=key_of[i],
            purpose=purpose,
            model=model,
            prompt_version=PROMPT_VERSION,
            codebook_version=ctx.book_version,
            category=o.answer.category,
            confidence=o.answer.confidence,
            misfit=o.answer.misfit,
            labeled_at=now,
            **o.usage,
        )
        for i, o in good.items()
    ]
    append_llm_labels(ctx.paths.llm_labels, labels)
    append_reasons(
        ctx.paths.exports / "reasons.jsonl",
        [
            {
                "row_key": key_of[i],
                "model": model,
                "prompt_version": PROMPT_VERSION,
                "codebook_version": ctx.book_version,
                "reason": o.answer.reason,
            }
            for i, o in good.items()
        ],
    )
    failed = {key_of[i]: o.error for i, o in outcomes.items() if o.answer is None}
    print(f"stored {len(labels)} labels in {ctx.paths.llm_labels}; {len(failed)} failed")
    for k, err in list(failed.items())[:10]:
        print(f"  {k}: {err}")


def _texts_for_keys(ctx: Context, keys: list[str]) -> dict[str, str]:
    """Positional ids (batch custom ids allow no ':' or '/') -> rendered row text."""
    picked = ctx.rows[ctx.rows["row_key"].isin(set(keys))]
    by_key = {
        r.row_key: r for r in picked.itertuples()
    }  # keyed rows are unique (prepare checks dev/test)
    history = history_for(ctx.rows, keys, ctx.config.history_size)
    return {f"r{n:06d}": render_row(by_key[k], history.get(k, [])) for n, k in enumerate(keys)}


def cmd_worksheet(ctx: Context, args, client) -> None:
    marks = match_rows(parse_marked(args.path.read_text(), ctx.rules), ctx.rows)
    found = marks[marks["row_index"].notna()]
    cache_path = (
        ctx.paths.exports / f"worksheet-{args.model}-{PROMPT_VERSION}-{ctx.book_version}.jsonl"
    )
    cached: dict[str, dict] = {}
    if cache_path.exists():
        for line in cache_path.read_text().splitlines():
            r = json.loads(line)
            cached[r["ws_id"]] = r
    history = history_at(ctx.rows, [int(i) for i in found["row_index"]], ctx.config.history_size)
    texts, ids = {}, {}
    for m in found.itertuples():
        wid = ws_id(m.card, m.n)
        if wid in cached:
            continue
        pid = f"w{len(texts):04d}"
        ids[pid] = wid
        texts[pid] = render_row(ctx.rows.loc[int(m.row_index)], history[int(m.row_index)])
    errors: dict[str, str] = {}
    if _gate(ctx, args.model, texts, args.batch, args.yes):
        outcomes = _run(
            ctx, _client(client), _requests(ctx, args.model, texts), args.batch, ids, "worksheet"
        )
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("a") as f:
            for pid, o in outcomes.items():
                if o.answer is None:
                    errors[ids[pid]] = o.error or "no answer"
                    continue
                cached[ids[pid]] = {"ws_id": ids[pid], **o.answer.model_dump(), "usage": o.usage}
                f.write(json.dumps(cached[ids[pid]]) + "\n")
    elif texts:
        return
    answers = {
        w: LlmAnswer.model_validate(
            {k: r[k] for k in ("category", "confidence", "misfit", "reason")}
        )
        for w, r in cached.items()
    }
    report = render_report(
        compare(marks, answers),
        model=args.model,
        prompt_version=PROMPT_VERSION,
        codebook_version=ctx.book_version,
        errors=errors,
    )
    out = ctx.paths.exports / f"worksheet-{args.model}.md"
    out.write_text(report)
    print(f"wrote {out}")


def train_order(rows: pd.DataFrame, seed: int) -> list[str]:
    """Every keyed training row in one fixed random order: the first 5,000 sit inside the first 10,000."""
    keys = sorted(rows.loc[(rows["split"] == "train") & rows["row_key"].notna(), "row_key"])
    return [keys[i] for i in np.random.RandomState(seed).permutation(len(keys))]


def cmd_train(ctx: Context, args, client) -> None:
    order = train_order(ctx.rows, ctx.config.llm.train_seed)[: args.n]
    done = done_keys(
        read_llm_labels(ctx.paths.llm_labels), args.model, PROMPT_VERSION, ctx.book_version
    )
    todo = [k for k in order if k not in done]
    texts = _texts_for_keys(ctx, todo)
    key_of = {f"r{n:06d}": k for n, k in enumerate(todo)}
    if args.resume_batch:
        outcomes, key_of = _resume(ctx, _client(client), args.resume_batch)
    elif _gate(ctx, args.model, texts, True, args.yes):
        outcomes = _run(
            ctx, _client(client), _requests(ctx, args.model, texts), True, key_of, "train"
        )
    else:
        return
    _store(ctx, args.model, "train", outcomes, key_of)


def _sample_keys(ctx: Context, sets: list[str]) -> pd.DataFrame:
    return pd.concat(pd.read_csv(ctx.paths.samples / f"{s}.csv") for s in sets)


def cmd_predict(ctx: Context, args, client) -> None:
    samples = _sample_keys(ctx, args.sets)
    if (samples["split"] == "test").any() and not args.test:
        raise SystemExit(
            "these sets include test rows: pass --test to label them (look at test rarely)"
        )
    done = done_keys(
        read_llm_labels(ctx.paths.llm_labels), args.model, PROMPT_VERSION, ctx.book_version
    )
    todo = [k for k in samples["row_key"] if k not in done]
    texts = _texts_for_keys(ctx, todo)
    key_of = {f"r{n:06d}": k for n, k in enumerate(todo)}
    if args.resume_batch:
        outcomes, key_of = _resume(ctx, _client(client), args.resume_batch)
    elif _gate(ctx, args.model, texts, not args.sync, args.yes):
        params = _requests(ctx, args.model, texts)
        outcomes = _run(ctx, _client(client), params, not args.sync, key_of, "predict")
    else:
        return
    _store(ctx, args.model, "eval", outcomes, key_of)


def cmd_trust(ctx: Context, args, client) -> None:
    samples = _sample_keys(ctx, args.sets)
    labels = read_labels(ctx.paths.human_labels)
    llm = latest(
        read_llm_labels(ctx.paths.llm_labels), args.model, PROMPT_VERSION, ctx.book_version
    )
    version = f"{args.model}-{PROMPT_VERSION}-{ctx.book_version}"
    labeled = {l.row_key for l in labels}
    scored_rows = ctx.rows[ctx.rows["row_key"].isin(set(samples["row_key"]) & labeled)]
    predictor = LlmPredictor(version, llm, ctx.config.llm.confidence_scores)
    frame = scored_frame(labels, samples, ctx.rows, predictor.predict(scored_rows))
    t = trust_bar(frame, labels, llm, args.margin)
    out = ctx.paths.reports / f"trust-{'+'.join(args.sets)}-{version}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_trust(version, args.sets, t))
    print(f"wrote {out}: {'passes' if t['passes'] else 'does not pass'}")


def build_parser(default_model: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m flag_it.evals.categorizer.llm")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--model", default=default_model)
        p.add_argument("--yes", action="store_true", help="send the requests (this spends money)")

    w = sub.add_parser("worksheet", help="job 1: test the codebook on the worksheet rows")
    common(w)
    w.add_argument("--path", type=Path, default=None, help="the marked worksheet")
    w.add_argument("--batch", action="store_true", help="half price, up to an hour")
    t = sub.add_parser("train", help="job 3: label training rows")
    common(t)
    t.add_argument("--n", type=int, required=True)
    t.add_argument("--resume-batch")
    p = sub.add_parser("predict", help="label sample sets so the LLM can be scored")
    common(p)
    p.add_argument("sets", nargs="+")
    p.add_argument("--test", action="store_true", help="allow test rows")
    p.add_argument("--sync", action="store_true", help="full price, no batch wait")
    p.add_argument("--resume-batch")
    r = sub.add_parser("trust", help="the trust bar report on labeled sets")
    r.add_argument("--model", default=default_model)
    r.add_argument("--margin", type=float, default=0.05)
    r.add_argument("sets", nargs="+")
    return parser


def main(argv: list[str] | None = None, *, client=None, rows=None, paths: Paths = Paths()) -> None:
    config, rules = load_config(), load_rules()
    args = build_parser(config.llm.default_model).parse_args(argv)
    if getattr(args, "model", None) not in config.llm.models:
        raise SystemExit(f"unknown model {args.model!r}; configured: {sorted(config.llm.models)}")
    if rows is None:
        rows = prepare(read_raw(config.data_path), load_lookup(rules), config)
    codebook_path = paths.root / CODEBOOK_PATH
    ctx = Context(
        config,
        rules,
        rows,
        codebook_path.read_text(),
        codebook_version(codebook_path),
        paths,
    )
    if args.command == "worksheet" and args.path is None:
        args.path = paths.worksheet
    {"worksheet": cmd_worksheet, "train": cmd_train, "predict": cmd_predict, "trust": cmd_trust}[
        args.command
    ](ctx, args, client)


if __name__ == "__main__":
    main()
