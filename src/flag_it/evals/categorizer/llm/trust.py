"""The LLM as a categorizer, and the trust bar that decides whether its labels may train a model.

The bar (decisions.md, 2026-11-29): the LLM agrees with the human labels to within `margin` of the
labeler's agreement with themself, and does not claim `sure` on most rows the human could not tell.
"""

from collections import Counter
from dataclasses import dataclass

import pandas as pd

from flag_it.evals.categorizer.labels import Label
from flag_it.evals.categorizer.llm.store import LlmLabel
from flag_it.evals.categorizer.score import self_agreement, weighted_accuracy


@dataclass(frozen=True)
class LlmPredictor:
    version: str
    labels: dict[str, LlmLabel]  # row_key -> label, from store.latest
    scores: dict[str, float]  # confidence word -> number, from config.yaml

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        missing = [k for k in rows["row_key"] if k not in self.labels]
        if missing:
            raise KeyError(f"{len(missing)} rows have no LLM label, such as {missing[:3]}")
        return pd.DataFrame(
            {
                "category": [self.labels[k].category for k in rows["row_key"]],
                "confidence": [self.scores[self.labels[k].confidence] for k in rows["row_key"]],
            },
            index=pd.Index(rows["row_key"], name="row_key"),
        )


def trust_bar(
    frame: pd.DataFrame, labels: list[Label], llm: dict[str, LlmLabel], margin: float
) -> dict:
    scorable = frame[~frame["is_extra"] & (frame["confidence_label"] != "cant_tell")]
    agreement = float(scorable["correct"].mean()) if len(scorable) else float("nan")
    weighted, plus_minus, _ = weighted_accuracy(frame)
    self_agree, pairs = self_agreement(labels)
    bar = self_agree - margin
    cant = frame[~frame["is_extra"] & (frame["confidence_label"] == "cant_tell")]
    not_sure = (
        float((cant["row_key"].map(lambda k: llm[k].confidence) != "sure").mean())
        if len(cant)
        else float("nan")
    )
    wrong = scorable[~scorable["correct"]]
    per_category = {
        c: (int(part["correct"].sum()), len(part)) for c, part in scorable.groupby("true")
    }
    passes = bool(agreement >= bar) and pairs > 0 and (not len(cant) or not_sure >= 0.5)
    return {
        "n": len(scorable),
        "agreement": agreement,
        "weighted": weighted,
        "plus_minus": plus_minus,
        "self_agreement": self_agree,
        "pairs": pairs,
        "margin": margin,
        "bar": bar,
        "cant_tell_rows": len(cant),
        "cant_tell_not_sure": not_sure,
        "confusion": [
            (t, p, n) for (t, p), n in Counter(zip(wrong["true"], wrong["pred"])).most_common()
        ],
        "per_category": per_category,
        "passes": passes,
    }


def _pct(x: float) -> str:
    return "n/a" if x != x else f"{100 * x:.1f}%"


def render_trust(version: str, set_names: list[str], t: dict) -> str:
    verdict = "**Passes**" if t["passes"] else "**Does not pass**"
    lines = [
        f"# Trust bar: {version} on {', '.join(set_names)}",
        "",
        f"{verdict}. The LLM's labels may train a model only if it passes.",
        "",
        f"- Agreement with your labels (rows you didn't mark `cant_tell`): **{_pct(t['agreement'])}**"
        f" (n = {t['n']})",
        f"- Re-weighted to the real mix: {_pct(t['weighted'])} ± {_pct(t['plus_minus'])}",
        f"- Your self-agreement: {_pct(t['self_agreement'])} (n = {t['pairs']}); bar = self-agreement"
        f" − {_pct(t['margin'])} = **{_pct(t['bar'])}**",
        f"- Rows you marked `cant_tell`: {t['cant_tell_rows']}; the LLM did not claim `sure` on"
        f" {_pct(t['cant_tell_not_sure'])} (needs at least 50%)",
    ]
    if t["pairs"] == 0:
        lines.append("- No self-agreement pairs yet: run the `--relabel` pass first.")
    lines += ["", "## By true category", "", "| Category | Agree | Rows |", "|---|---|---|"]
    lines += [f"| {c} | {a} | {n} |" for c, (a, n) in sorted(t["per_category"].items())]
    lines += ["", "## Disagreements", "", "| You | LLM | Rows |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {n} |" for a, b, n in t["confusion"]] or ["| none | | |"]
    return "\n".join(lines) + "\n"
