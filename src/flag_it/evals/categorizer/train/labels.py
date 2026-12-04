"""Training labels: the LLM's purpose=train labels joined to their rows, weighted by confidence."""

import pandas as pd

from flag_it.evals.categorizer.config import TrainSettings
from flag_it.evals.categorizer.data import train_order
from flag_it.evals.categorizer.llm.store import LlmLabel


class LabelLeak(ValueError):
    """A training label sits on a dev or test row."""


def training_frame(
    rows: pd.DataFrame, llm_labels: list[LlmLabel], settings: TrainSettings, seed: int
) -> pd.DataFrame:
    """Train-split rows with their newest training label under the configured model, prompt and
    codebook, in the order the labeler drew them (the first N rows are the first N labeled).

    `cant_tell` rows are dropped; the rest get `weight` from the settings. The same key also holds
    `eval` labels on dev rows; those are ignored. A `train` label on a dev or test row raises.
    """
    key = (settings.model, settings.prompt_version, settings.codebook_version)
    newest: dict[str, LlmLabel] = {}
    for label in sorted(llm_labels, key=lambda l: l.labeled_at):
        if (
            label.purpose == "train"
            and (
                label.model,
                label.prompt_version,
                label.codebook_version,
            )
            == key
        ):
            newest[label.row_key] = label
    split_of = dict(zip(rows["row_key"], rows["split"]))
    leaked = sorted(k for k in newest if split_of.get(k) != "train")
    if leaked:
        raise LabelLeak(
            f"{len(leaked)} training labels are not on train-split rows, e.g. {leaked[:3]}"
        )
    order = [k for k in train_order(rows, seed) if k in newest]
    kept = [k for k in order if newest[k].confidence != "cant_tell"]
    frame = rows.set_index("row_key").loc[kept].reset_index()
    frame["category"] = [newest[k].category for k in kept]
    frame["confidence"] = [newest[k].confidence for k in kept]
    frame["weight"] = [settings.weights[c] for c in frame["confidence"]]
    return frame
