"""Where a LightGBM categorizer loses accuracy and what it leans on, on the temporal folds.

Three views of the same out-of-fold predictions (each fold trains on earlier quarters only):
- Errors: accuracy and share of all errors by slice, per-category recall and precision, and the
  most common confusions. This says where accuracy is lost.
- SHAP: each feature's contribution to the predicted category's score (LightGBM's own TreeSHAP,
  `pred_contrib=True`), summed by feature group. On wrong rows, the contribution to the predicted
  category minus the contribution to the labeled one says which features pushed the model wrong.
- Interactions: gain of every split, credited to each feature split on above it in the same tree
  (the xgbfir measure). A pair with high gain is one the trees already combine.

SHAP shows use, not value: a feature the model leans on may add nothing the others don't, and
correlated features (`merchant` and the merchant-name n-grams) split credit between them. Whether
a feature helps is measured by `cv` ablation. Scores are against the Haiku labels.
"""

from collections import defaultdict

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from flag_it.evals.categorizer.train import cv

GROUPS = {"mcc": "mcc", "merchant": "merchant", "amount": "amount"}
PREFIXES = {
    "item_": "item words",
    "mchr_": "merchant n-grams",
    "mword_": "merchant words",
    "ichr_": "item n-grams",
    "prof_": "merchant profile",
    "iemb_": "item embedding",
    "chist_": "cardholder mcc history",
}
MERCHANT_SIZES = [(1, "1 labeled row"), (5, "2-4"), (20, "5-19"), (np.inf, "20 or more")]
AMOUNT_BANDS = [(25, "under $25"), (100, "$25-100"), (500, "$100-500"), (np.inf, "$500 or more")]


def group_of(feature: str) -> str:
    if feature in GROUPS:
        return GROUPS[feature]
    for prefix, group in PREFIXES.items():
        if feature.startswith(prefix):
            return group
    raise ValueError(feature)


def _band(value: float, bands: list[tuple[float, str]]) -> str:
    return next(name for upper, name in bands if value < upper)


def interaction_gain(trees: pd.DataFrame) -> dict[tuple[str, str], float]:
    """Each split's gain credited to every other feature split on above it in its tree. Keys are
    sorted feature pairs. `trees` is `Booster.trees_to_dataframe()`."""
    splits = trees[trees["split_feature"].notna()]
    out: dict[tuple[str, str], float] = defaultdict(float)
    for _, tree in splits.groupby("tree_index"):
        parent = dict(zip(tree["node_index"], tree["parent_index"]))
        feature = dict(zip(tree["node_index"], tree["split_feature"]))
        for node, f, gain in zip(tree["node_index"], tree["split_feature"], tree["split_gain"]):
            above, up = set(), parent[node]
            while isinstance(up, str):  # the root's parent is missing
                above.add(feature[up])
                up = parent.get(up)
            for a in above - {f}:
                out[tuple(sorted((a, f)))] += float(gain)
    return dict(out)


def _explain_fold(build, train: pd.DataFrame, fit_idx, held_idx, fold: int):
    fit, held = train.iloc[fit_idx], train.iloc[held_idx]
    model = build().fit(fit)
    oof = cv.predict_held(model, fit, held, 0, fold).assign(amount=held["AMOUNT"].to_numpy())
    x = model.features.transform(held)
    names = list(x.columns)
    classes = list(model.model.classes_)
    contrib = model.model.predict(x, pred_contrib=True).reshape(len(x), len(classes), -1)
    contrib = contrib[:, :, : len(names)]  # the last column is the bias
    rows = np.arange(len(x))
    pred_k = np.array([classes.index(p) for p in oof["pred"]])
    used = pd.DataFrame(contrib[rows, pred_k], columns=names, index=oof.index)
    # on wrong rows: how much each feature favored the predicted category over the labeled one
    wrong = (oof["pred"] != oof["true"]) & oof["true"].isin(classes)
    true_k = np.array([classes.index(t) if t in classes else -1 for t in oof["true"]])
    w = wrong.to_numpy()
    misled = pd.DataFrame(
        contrib[rows[w], pred_k[w]] - contrib[rows[w], true_k[w]],
        columns=names,
        index=oof.index[w],
    )
    pairs = interaction_gain(model.model.booster_.trees_to_dataframe())
    return oof, used, misled, pairs


def explain_folds(build, train: pd.DataFrame, folds: int, n_jobs: int = 1):
    """Out-of-fold predictions on the temporal folds, with per-row SHAP for the predicted category
    (`used`), the wrong rows' push toward the wrong category (`misled`), and interaction gain
    summed over the folds' models. Rows are aligned by index across the three frames."""
    train = train.reset_index(drop=True)
    train = train.assign(merchant_rows=train.groupby("merchant_norm")["row_key"].transform("size"))
    jobs = [
        delayed(_explain_fold)(build, train, fit_idx, held_idx, fold)
        for fold, (fit_idx, held_idx) in enumerate(cv.fold_indices(train, "temporal", folds, 0))
    ]
    parts = Parallel(n_jobs=n_jobs)(jobs)
    oof = pd.concat([p[0] for p in parts], ignore_index=True)
    # feature vocabularies differ by fold: a word missing from a fold contributes 0 there
    used = pd.concat([p[1] for p in parts], ignore_index=True).fillna(0.0)
    offsets = np.cumsum([0] + [len(p[0]) for p in parts[:-1]])
    misled = pd.concat([p[2].set_axis(p[2].index + off) for p, off in zip(parts, offsets)]).fillna(
        0.0
    )
    pairs: dict[tuple[str, str], float] = defaultdict(float)
    for p in parts:
        for k, v in p[3].items():
            pairs[k] += v
    return oof, used, misled, dict(pairs)


def by_group(contrib: pd.DataFrame, absolute: bool = True) -> pd.DataFrame:
    """Per row, the contributions summed within each feature group (absolute values first, unless
    `absolute` is False)."""
    values = contrib.abs() if absolute else contrib
    return values.T.groupby(group_of).sum().T


def slice_table(oof: pd.DataFrame) -> pd.DataFrame:
    """Weighted accuracy and share of all (weighted) errors, per slice."""
    wrong = (oof["pred"] != oof["true"]) * oof["weight"]
    total_wrong = wrong.sum()
    slices = {
        "seen": oof["merchant_seen"].map(
            {True: "merchant seen by the fold", False: "merchant new"}
        ),
        "text": oof["informative"].map({True: "item text says what", False: "generic item text"}),
        "merchant size": oof["merchant_rows"].map(lambda n: _band(n, MERCHANT_SIZES)),
        "amount": oof["amount"].map(lambda a: _band(a, AMOUNT_BANDS)),
        "label": oof["weight"].map(lambda w: "sure" if w >= 1 else "best guess"),
    }
    out = []
    for kind, values in slices.items():
        for value, part in oof.groupby(values, sort=False):
            w = part["weight"]
            out.append(
                {
                    "slice": kind,
                    "value": value,
                    "rows": len(part),
                    "accuracy": float((w * (part["pred"] == part["true"])).sum() / w.sum()),
                    "share_of_errors": float(wrong[part.index].sum() / total_wrong),
                }
            )
    order = {name: i for i, (_, name) in enumerate(MERCHANT_SIZES + AMOUNT_BANDS)}
    frame = pd.DataFrame(out)
    frame["_o"] = frame["value"].map(order).fillna(-1)
    return frame.sort_values(["slice", "_o", "value"], kind="stable").drop(columns="_o")


def category_table(oof: pd.DataFrame) -> pd.DataFrame:
    w = oof["weight"]
    out = []
    for c in sorted(set(oof["true"]) | set(oof["pred"])):
        t, p = oof["true"] == c, oof["pred"] == c
        hit = (w * (t & p)).sum()
        out.append(
            {
                "category": c,
                "rows": int(t.sum()),
                "recall": hit / w[t].sum() if t.any() else np.nan,
                "precision": hit / w[p].sum() if p.any() else np.nan,
            }
        )
    return pd.DataFrame(out).sort_values("rows", ascending=False)


def confusions(oof: pd.DataFrame, top: int = 15) -> pd.DataFrame:
    wrong = oof[oof["pred"] != oof["true"]]
    counts = wrong.groupby(["true", "pred"])["weight"].agg(["size", "sum"]).reset_index()
    counts["share_of_errors"] = counts["sum"] / wrong["weight"].sum()
    return counts.sort_values("sum", ascending=False).head(top)


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{100 * x:.1f}%"


def _share_columns(oof: pd.DataFrame, groups: pd.DataFrame) -> dict[str, pd.Series]:
    correct = oof["pred"] == oof["true"]
    picks = {
        "All": slice(None),
        "Seen": oof["merchant_seen"],
        "New": ~oof["merchant_seen"],
        "Right": correct,
        "Wrong": ~correct,
        "Text": oof["informative"],
        "Generic": ~oof["informative"],
    }
    out = {}
    for name, pick in picks.items():
        mean = groups[pick].mean()
        out[name] = mean / mean.sum()
    return out


GROUP_LABELS = {
    "mcc": "Merchant category code",
    "merchant": "Merchant, short name",
    "amount": "Amount",
    "item words": "Item text, whole words",
    "item n-grams": "Item text, 2-4 character chunks",
    "merchant n-grams": "Merchant name, 2-4 character chunks",
    "merchant words": "Merchant name, whole words",
    "merchant profile": "Merchant history",
    "item embedding": "Item text, sentence embedding",
    "cardholder mcc history": "Cardholder's earlier charges, by MCC category",
}
CHUNKS = (
    "Each word gets a space added at both ends (shown as ␣), then is cut into every chunk of 2, 3 "
    "and 4 characters: AIR gives ␣A, AI, IR, R␣, ␣AI, AIR, IR␣, ␣AIR and AIR␣. A chunk with ␣ "
    "marks the start or end of a word. A product title cut mid-word still matches: MACHI shares "
    "chunks with MACHINE."
)
GROUP_NOTES = {
    "mcc": "The code the card network assigns to the merchant's line of business "
    "(`MCC_DESCRIPTION`).",
    "merchant": "The merchant, as at most two words of its name (`merchant_norm`). Merchants with "
    "few training rows share one value.",
    "amount": "The charge amount in dollars.",
    "item words": "Whole words of the item text.",
    "item n-grams": "Chunks of the item text, with format words (PCE, EA, GENERAL PURCHASE) "
    "removed. " + CHUNKS,
    "merchant n-grams": "Chunks of the full merchant name. " + CHUNKS,
    "merchant words": "Whole words of the full merchant name.",
    "merchant profile": "Summaries of the merchant's earlier charges, labeled or not.",
    "item embedding": "A pretrained sentence model turns the item text into a vector that places "
    "similar products together (toner near ink cartridge). A logistic regression turns the vector "
    "into one probability per category: how much the text looks like each. A training row's "
    "probabilities come from a copy that never saw the row. Blank or generic text is missing.",
    "cardholder mcc history": "What the cardholder usually buys: the share of their last 10 "
    "charges before this one in each MCC lookup category, and how many earlier charges there were. "
    "The LLM labeler saw the same 10 charges.",
}
CODE_NAMES = {**{k: k for k in GROUPS}, **{g: p + "…" for p, g in PREFIXES.items()}}
CUTS = {"mcc": "one value per code", "merchant": "one value per merchant", "amount": "dollars"}
PROFILE_LABELS = {
    "prof_rows": "number of earlier charges",
    "prof_word_entropy": "variety of the first item word",
    "prof_distinct": "share of distinct item texts",
    "prof_blank": "share with blank item text",
    "prof_amount_sd": "spread of amounts",
}


def _label(group: str) -> str:
    return GROUP_LABELS.get(group, group)


def describe(feature: str) -> tuple[str, str]:
    """A feature in words (what it matches) and how its text is cut, for the report."""
    group = group_of(feature)
    if feature in GROUPS:
        return _label(group), CUTS[feature]
    if group == "item embedding":
        return f"Item text embedding: looks like {feature[len('iemb_'):]}", "category probability"
    if feature == "chist_n":
        return "Cardholder: number of earlier charges (up to 10)", "count"
    if group == "cardholder mcc history":
        category = feature[len("chist_") :]
        return f"Cardholder's last 10 charges: share in {category}", "share by MCC category"
    if group == "merchant profile":
        return f"Merchant history: {PROFILE_LABELS.get(feature, feature)}", "summary"
    source = "Item text" if group.startswith("item") else "Merchant name"
    rest = feature.split("_", 1)[1]
    if group.endswith("words"):
        return f'{source}: the word "{rest.upper()}"', "whole word"
    chunk = rest.replace("_", " ")  # column names write the padding space as "_"
    letters = chunk.strip()
    where = {
        (True, True): f'the whole word "{letters}"',
        (True, False): f'a word starting with "{letters}"',
        (False, True): f'a word ending in "{letters}"',
        (False, False): f'"{letters}" anywhere in a word',
    }[(chunk.startswith(" "), chunk.endswith(" "))]
    return f"{source}: {where}", f"{len(chunk)}-character chunk `{chunk.replace(' ', '␣')}`"


def _feature_row(feature: str, *values: str) -> str:
    what, cut = describe(feature)
    return f"| {what} | {cut} | " + " | ".join(values) + f" | `{feature}` |"


SLICE_NOTES = {
    "amount": "the charge amount",
    "label": 'whether Haiku marked its label "sure" or "best guess"',
    "merchant size": "how many labeled rows the merchant has, across all folds",
    "seen": "whether the fold's training rows included the merchant",
    "text": "whether the item text names something beyond the merchant. Generic text is blank, a "
    "format phrase such as GENERAL PURCHASE, or the merchant's own name",
}


def _this_run(text: str) -> list[str]:
    return ["", f"**This run:** {text}"]


def _weights_note(oof: pd.DataFrame) -> str:
    weights = sorted(oof["weight"].unique())
    if len(weights) < 2:
        return "Every label counts the same."
    return (
        f'A label Haiku marked "sure" counts {weights[-1]:g}; a "best guess" counts '
        f"{weights[0]:g} (`train.weights` in the eval config), so a mistake on an uncertain label "
        "costs less."
    )


def _slice_takeaway(table: pd.DataFrame) -> str:
    # a group's errors against its rows: a big group has many errors just by being big
    rows = table["rows"] / table.groupby("slice")["rows"].transform("sum")
    excess = (table["share_of_errors"] - rows).sort_values(ascending=False)
    top = [
        f'"{table.loc[i, "value"]}" ({_pct(rows[i])} of rows, '
        f'{_pct(table.loc[i, "share_of_errors"])} of errors)'
        for i in excess.index[:2]
    ]
    return "errors concentrate most at " + " and ".join(top) + "."


def _category_takeaway(table: pd.DataFrame) -> str:
    missed = (table["rows"] * (1 - table["recall"])).sort_values(ascending=False)
    top = [f"{table.loc[i, 'category']} (about {missed[i]:.0f})" for i in missed.index[:3]]
    return "the categories that lose the most rows are " + ", ".join(top) + "."


def _confusion_takeaway(table: pd.DataFrame) -> str:
    top = table.iloc[0]
    reverse = table[(table["true"] == top["pred"]) & (table["pred"] == top["true"])]
    both = top["share_of_errors"] + reverse["share_of_errors"].sum()
    if reverse.empty:
        return (
            f"the top confusion, {top['true']} predicted as {top['pred']}, is "
            f"{_pct(top['share_of_errors'])} of errors."
        )
    return (
        f"{top['true']} and {top['pred']} are confused in both directions: "
        f"{_pct(both)} of errors together."
    )


def _shap_takeaway(shares: dict[str, pd.Series]) -> str:
    top = shares["All"].idxmax()
    out = f"{_label(top)} carries the most ({_pct(shares['All'][top])})."
    for a, b, where in (("Right", "Wrong", "on wrong rows"), ("Seen", "New", "at new merchants")):
        shift = shares[b] - shares[a]
        if shift.isna().all():  # one side has no rows
            continue
        g = shift.abs().idxmax()
        out += (
            f" The largest shift {where}: {_label(g)}, {_pct(shares[a][g])} → {_pct(shares[b][g])}."
        )
    return out


def render_markdown(
    version: str,
    oof: pd.DataFrame,
    used: pd.DataFrame,
    misled: pd.DataFrame,
    pairs: dict[tuple[str, str], float],
    designs: list[str],
) -> str:
    s = cv.summarize(oof)
    typical = np.exp(-s["log_loss"])
    lines = [
        f"# Explain: {version}",
        "",
        f"This report shows where `{version}` picks the wrong category and which inputs it relies "
        "on. It does not say whether an input improves accuracy: the `cv` report measures that, by "
        "training with and without it.",
        "",
        "How to use it:",
        "",
        "- **Choosing what to build next:** find the groups and confusions with the largest share of "
        "errors, then check in the SHAP tables what the model relies on there.",
        "- **Deciding whether to build a feature that combines two inputs:** check "
        "[Interactions the trees already use](#interactions-the-trees-already-use).",
        "- **Deciding whether a feature helps:** run `cv`. Nothing in this report measures that.",
        "",
        "## How it was measured",
        "",
        "Each fold trains a model on earlier quarters and predicts the next quarter, as the model "
        "will run in production: it never sees a row dated after the ones it predicts.",
        "",
        *designs,
        "",
        "Predictions are compared with the categories Claude Haiku assigned, not with human labels, "
        "so every number here is agreement with Haiku. " + _weights_note(oof),
        "",
        "| Metric | Value | What it means |",
        "|---|---|---|",
        f"| Accuracy | {_pct(s['accuracy'])} | Share of rows where the predicted category matches "
        "the label. |",
        f"| Log-loss | {s['log_loss']:.3f} | How sure the model was of the labeled category: the "
        "average of −ln(probability it gave that category). 90% gives 0.105, 50% gives 0.693, "
        f"10% gives 2.303. {s['log_loss']:.3f} means about {_pct(typical)} on a typical row. Lower "
        "is better; it also falls when a right answer becomes more confident, which accuracy "
        "ignores. |",
        f"| Rows | {s['rows']} | Rows predicted, over all folds. |",
        "",
        "## Where accuracy is lost",
        "",
        "Why: to find which kinds of charges cause the errors, so the next feature targets them.",
        "",
        "Rows are grouped five ways (the Slice column). **Accuracy** is how often the model is right "
        "within the group. **Share of errors** is the group's part of all errors; within one slice "
        "the shares add up to 100%. A group with low accuracy but a small share is a weak spot that "
        "costs little; a large share is where fixing it gains the most.",
        "",
        "| Slice | Groups rows by |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in SLICE_NOTES.items()],
        "",
        "| Slice | Value | Rows | Accuracy | Share of errors |",
        "|---|---|---|---|---|",
    ]
    slices = slice_table(oof)
    for r in slices.itertuples():
        lines.append(
            f"| {r.slice} | {r.value} | {r.rows} | {_pct(r.accuracy)} | {_pct(r.share_of_errors)} |"
        )
    lines += _this_run(_slice_takeaway(slices))
    categories = category_table(oof)
    lines += [
        "",
        "### By category",
        "",
        "**Recall:** of the rows labeled a category, the share the model predicted as that "
        "category. Low recall means the model misses it. **Precision:** of the rows the model "
        "predicted as a category, the share labeled that category. Low precision means the model "
        "uses the category for rows that belong elsewhere.",
        "",
        "| Category | Rows | Recall | Precision |",
        "|---|---|---|---|",
    ]
    for r in categories.itertuples():
        lines.append(f"| {r.category} | {r.rows} | {_pct(r.recall)} | {_pct(r.precision)} |")
    lines += _this_run(_category_takeaway(categories))
    top_confusions = confusions(oof)
    lines += [
        "",
        "### Most common confusions",
        "",
        "Rows labeled one category and predicted as another. A pair that appears in both "
        "directions is a boundary the model cannot place; it is often unclear in the labels too, "
        "so check the label slice above.",
        "",
        "| Labeled | Predicted | Rows | Share of errors |",
        "|---|---|---|---|",
    ]
    for r in top_confusions.itertuples():
        lines.append(f"| {r.true} | {r.pred} | {r.size} | {_pct(r.share_of_errors)} |")
    if len(top_confusions):
        lines += _this_run(_confusion_takeaway(top_confusions))

    groups = by_group(used)
    shares = _share_columns(oof, groups)
    cols = list(shares)
    lines += [
        "",
        "## What the model leans on (SHAP)",
        "",
        "Why: to see which inputs drive the predictions, and whether the model relies on different "
        "inputs where it fails.",
        "",
        "For each row, SHAP splits the model's score for the category it predicted into one push "
        "per feature: positive toward that category, negative away from it. The pushes add up to "
        "the score. A group's share is its part of the total size of the pushes, averaged over the "
        "rows in the column.",
        "",
        "Two cautions:",
        "",
        "- SHAP shows what the model uses, not whether it helps. A feature can get a large share "
        "and still add nothing the others don't.",
        "- Features that carry the same information split the credit. The merchant's short name and "
        "the merchant name chunks overlap, so a low share for one does not mean the merchant is "
        "unimportant.",
        "",
        "| Group | What it is | Code names |",
        "|---|---|---|",
        *[
            f"| {_label(g)} | {GROUP_NOTES.get(g, '')} | `{CODE_NAMES.get(g, g)}` |"
            for g in groups.columns
        ],
        "",
        "Columns: **All** rows; **Seen** and **New**, whether the fold's training rows had the "
        "merchant; **Right** and **Wrong**, whether the prediction matched the label; **Text** and "
        "**Generic**, whether the item text names something beyond the merchant. A group whose "
        "share rises in Wrong is one the model relies on more when it errs.",
        "",
        "| Group | " + " | ".join(cols) + " |",
        "|---|" + "---|" * len(cols),
    ]
    for g in groups.columns:
        lines.append(f"| {_label(g)} | " + " | ".join(_pct(shares[c][g]) for c in cols) + " |")
    lines += _this_run(_shap_takeaway(shares))
    mean_abs = used.abs().mean().sort_values(ascending=False)
    lines += [
        "",
        "### Top features",
        "",
        "Average push is the average size of the feature's push, in the model's score units "
        "(log-odds). Share is its part of all features' total. Two chunks cut from the same word "
        "(AIR and ␣AIR) carry nearly the same information and split the credit, so add them up to "
        "judge the word.",
        "",
        "| Feature | How it's cut | Average push | Share | Code name |",
        "|---|---|---|---|---|",
    ]
    for f, v in mean_abs.head(20).items():
        lines.append(_feature_row(f, f"{v:.3f}", _pct(v / mean_abs.sum())))

    push = by_group(misled, absolute=False).mean().sort_values(ascending=False)
    feature_push = misled.mean().sort_values(ascending=False)
    lines += [
        "",
        "## What pushed wrong rows wrong",
        "",
        "Why: to find the inputs that send the model to the wrong category, which are candidates to "
        "clean up or replace.",
        "",
        f"On the {len(misled)} wrong rows, each feature's push toward the predicted (wrong) category "
        "minus its push toward the labeled one. Positive means the feature favored the wrong "
        "answer. A group used on every row, like the merchant category code, ranks high partly because it is large; "
        "compare with its share in the table above. Some of these rows have a wrong label rather "
        "than a wrong prediction.",
        "",
        "| Group | Mean push toward the wrong category |",
        "|---|---|",
    ]
    for g, v in push.items():
        lines.append(f"| {_label(g)} | {v:+.3f} |")
    lines += [
        "",
        "| Feature | How it's cut | Mean push | Code name |",
        "|---|---|---|---|",
    ]
    for f, v in feature_push.head(15).items():
        lines.append(_feature_row(f, f"{v:+.3f}"))
    if len(misled):
        top_features = "; ".join(describe(f)[0] for f in feature_push.index[:3])
        lines += _this_run(
            f"{_label(push.index[0])} pushed wrong rows hardest ({push.iloc[0]:+.3f}); the top single "
            f"features are {top_features}."
        )

    group_pairs: dict[tuple[str, str], float] = defaultdict(float)
    for (a, b), gain in pairs.items():
        group_pairs[tuple(sorted((group_of(a), group_of(b))))] += gain
    total = sum(group_pairs.values()) or 1.0
    ranked = sorted(group_pairs.items(), key=lambda kv: -kv[1])
    lines += [
        "",
        "## Interactions the trees already use",
        "",
        "Why: to decide whether to build a feature that combines two inputs, such as amount × item "
        "text. If the trees already combine them, the new feature adds little.",
        "",
        "A tree asks questions in sequence, so a question asked only inside the branch of an "
        "earlier one combines the two features: the item text matters only after the merchant "
        "looks like AMAZON, for example. Each split's gain (how much it reduced the model's error) "
        "is credited to the pair made of its feature and each feature asked above it in the same "
        "tree, summed over the folds' models. A pair within one group, such as item text chunks × "
        "item text chunks, combines pieces of the same text.",
        "",
        "| Group pair | Share of pair gain |",
        "|---|---|",
    ]
    for (a, b), gain in ranked[:10]:
        lines.append(f"| {_label(a)} × {_label(b)} | {_pct(gain / total)} |")
    if ranked:
        (a, b), gain = ranked[0]
        lines += _this_run(
            f"{_label(a)} × {_label(b)} is the pair the trees combine most ({_pct(gain / total)})."
        )
    with_amount = sorted(
        ((b if a == "amount" else a, g) for (a, b), g in pairs.items() if "amount" in (a, b)),
        key=lambda kv: -kv[1],
    )
    amount_total = sum(g for _, g in with_amount) or 1.0
    lines += [
        "",
        "### What amount is combined with",
        "",
        "Amount has its own table because a feature combining amount with the item text was "
        f"proposed. Amount takes part in {_pct(amount_total / total)} of all pair gain.",
        "",
        "| Feature | How it's cut | Share of amount's pair gain | Code name |",
        "|---|---|---|---|",
    ]
    for f, g in with_amount[:15]:
        lines.append(_feature_row(f, _pct(g / amount_total)))
    return "\n".join(lines) + "\n"
