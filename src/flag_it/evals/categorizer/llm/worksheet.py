"""Job 1: the LLM labels the codebook worksheet's training rows, and its answers are compared with the
user's marks. A disagreement is a codebook line two careful readers read differently, an LLM mistake, or
a mark the codebook has since overruled. The report has row text, so it goes to exports/.
"""

import re

import pandas as pd

from flag_it.contracts.rules import RuleSet
from flag_it.evals.categorizer.llm.prompt import LlmAnswer

_CARD = re.compile(r"^## `([a-z_]+)`")
_ROW = re.compile(r"^\|\s*(\d+)\s*\|")
_RULING = re.compile(r"ruling\s+(\d+)", re.IGNORECASE)


def _norm(text) -> str:
    return " ".join(str(text).replace("|", " / ").split())


def _amount(text: str) -> float:
    return round(float(text.replace("$", "").replace(",", "")), 2)


def _mark(raw: str, card: str, rules: RuleSet) -> tuple[str, str | None]:
    mark = raw.strip()
    if not mark:
        return "blank", None
    if mark == "?":
        return "unsure", None
    if "," in mark:
        return "multiple", None
    if mark.lower() == "here":
        return "ok", card
    target = mark.removeprefix("→").removeprefix("->").strip()
    return ("ok", target) if rules.has_category(target) else ("invalid", None)


def parse_marked(text: str, rules: RuleSet) -> pd.DataFrame:
    rows, card = [], None
    for line in text.splitlines():
        if m := _CARD.match(line):
            card = m.group(1)
        elif card and _ROW.match(line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            status, category = _mark(cells[5] if len(cells) > 5 else "", card, rules)
            rows.append(
                {
                    "card": card,
                    "n": int(cells[0]),
                    "merchant": cells[1],
                    "mcc": cells[2],
                    "item": cells[3],
                    "amount": _amount(cells[4]),
                    "mark": cells[5] if len(cells) > 5 else "",
                    "mark_status": status,
                    "mark_category": category,
                }
            )
    return pd.DataFrame(rows)


def ws_id(card: str, n: int) -> str:
    """A worksheet row's id: its card and number. Some worksheet rows have no ROWID, so no row key."""
    return f"{card}:{n}"


def match_rows(marks: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """Finds each worksheet row in the training split. Identical rows (same merchant, MCC, item and amount)
    differ only in date and cardholder: the keyed row with the smallest key is used, else the first one,
    and the count is recorded. `row_index` is the row's index in `rows`."""
    train = rows[rows["split"] == "train"]
    index: dict[tuple, list] = {}
    for idx, key, m, c, i, a in zip(
        train.index,
        train["row_key"],
        train["MERCHANT"],
        train["MCC_DESCRIPTION"],
        train["ITEM_DESCR"],
        train["AMOUNT"],
    ):
        index.setdefault((_norm(m), _norm(c), _norm(i), round(float(a), 2)), []).append((idx, key))
    picked, keys, counts = [], [], []
    for m in marks.itertuples():
        found = index.get((_norm(m.merchant), _norm(m.mcc), _norm(m.item), m.amount), [])
        keyed = sorted((k, idx) for idx, k in found if isinstance(k, str))
        if keyed:
            keys.append(keyed[0][0])
            picked.append(keyed[0][1])
        else:
            keys.append(None)
            picked.append(found[0][0] if found else None)
        counts.append(len(found))
    return marks.assign(row_index=picked, row_key=keys, duplicates=counts)


def history_at(rows: pd.DataFrame, indices: list, n: int) -> dict:
    """The cardholder's n purchases before each row, by row index (rows without a key included)."""
    wanted = rows.loc[indices]
    by_holder = {
        holder: part.sort_values("transaction_date", ascending=False)
        for holder, part in rows[rows["cardholder"].isin(set(wanted["cardholder"]))].groupby(
            "cardholder"
        )
    }
    out = {}
    for idx, row in wanted.iterrows():
        earlier = by_holder[row["cardholder"]]
        earlier = earlier[earlier["transaction_date"] < row["transaction_date"]].head(n)
        out[idx] = [
            {
                "date": e.transaction_date.isoformat(),
                "merchant": str(e.MERCHANT),
                "mcc": str(e.MCC_DESCRIPTION),
                "item": str(e.ITEM_DESCR),
                "amount": float(e.AMOUNT),
            }
            for e in earlier.itertuples()
        ]
    return out


def compare(marks: pd.DataFrame, answers: dict[str, LlmAnswer]) -> pd.DataFrame:
    """`answers` is keyed by ws_id."""
    ids = [ws_id(c, n) for c, n in zip(marks["card"], marks["n"])]

    def get(i, field):
        a = answers.get(i)
        return getattr(a, field) if a else None

    out = marks.copy()
    out["llm_category"] = [get(i, "category") for i in ids]
    out["llm_confidence"] = [get(i, "confidence") for i in ids]
    out["reason"] = [get(i, "reason") or "" for i in ids]
    out["ruling"] = [
        f"ruling {m.group(1)}" if (m := _RULING.search(r)) else "" for r in out["reason"]
    ]
    out["agree"] = (out["mark_status"] == "ok") & (out["mark_category"] == out["llm_category"])
    return out


def _cell(text) -> str:
    return _norm(text).replace("|", "/")


def render_report(
    frame: pd.DataFrame,
    *,
    model: str,
    prompt_version: str,
    codebook_version: str,
    errors: dict[str, str],
) -> str:
    answered = frame[frame["llm_category"].notna()]
    marked = answered[answered["mark_status"] == "ok"]
    n_agree = int(marked["agree"].sum())
    pct = f"{100 * n_agree / len(marked):.0f}%" if len(marked) else "n/a"
    lines = [
        f"# Worksheet check: {model}, prompt {prompt_version}, codebook {codebook_version}",
        "",
        f"- Rows: {len(frame)}; answered by the LLM: {len(answered)}; not answered: "
        f"{len(frame) - len(answered)} (not found in the training split, or an API error)",
        f"- **Agreement** with your single-category marks: **{n_agree} of {len(marked)} ({pct})**",
        "- Your marks were made under codebook v0.1. Where the LLM's reason cites a ruling, the ruling"
        " may settle the disagreement: check it before calling the LLM wrong.",
        "",
        "## By card",
        "",
        "| Card | Marked rows | Agree | LLM's most common other answer |",
        "|---|---|---|---|",
    ]
    for card, part in marked.groupby("card", sort=False):
        other = part.loc[~part["agree"], "llm_category"].value_counts()
        top = f"{other.index[0]} ({other.iloc[0]})" if len(other) else ""
        lines.append(f"| {card} | {len(part)} | {int(part['agree'].sum())} | {top} |")
    lines += ["", "## Disagreements", ""]
    wrong = marked[~marked["agree"]]
    if len(wrong):
        lines += [
            "| Card | # | Merchant | Item | Amount | Your mark | LLM | Reason | Ruling cited |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {r.card} | {r.n} | {_cell(r.merchant)} | {_cell(r.item)} | ${r.amount:,.2f} | "
            f"{r.mark_category} | {r.llm_category} ({r.llm_confidence}) | {_cell(r.reason)} | {r.ruling} |"
            for r in wrong.itertuples()
        ]
    else:
        lines.append("None.")
    rest = answered[answered["mark_status"] != "ok"]
    lines += [
        "",
        "## Rows you marked `?`, left blank, or marked with an invalid or double category",
        "",
    ]
    if len(rest):
        lines += [
            "| Card | # | Merchant | Item | Your mark | LLM | Reason |",
            "|---|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {r.card} | {r.n} | {_cell(r.merchant)} | {_cell(r.item)} | {_cell(r.mark) or '(blank)'} | "
            f"{r.llm_category} ({r.llm_confidence}) | {_cell(r.reason)} |"
            for r in rest.itertuples()
        ]
    else:
        lines.append("None.")
    conf = answered["llm_confidence"].value_counts().to_dict()
    lines += [
        "",
        "## LLM confidence",
        "",
        ", ".join(f"{k} {v}" for k, v in sorted(conf.items())) or "n/a",
    ]
    if errors:
        lines += ["", "## Errors", ""] + [f"- {k}: {v}" for k, v in sorted(errors.items())]
    return "\n".join(lines) + "\n"
