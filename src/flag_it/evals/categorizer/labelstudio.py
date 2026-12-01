"""Label Studio files: the labeling layout, import tasks, and reading an export.

Tasks carry the raw row and the cardholder's history only: never the lookup's category or a model's output.
Merchant and item text come from third parties, so history HTML is escaped.
"""

import html
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from flag_it.contracts.rules import RuleSet

LAYOUT_PATH = Path("evals/categorizer/labelstudio.xml")
TASK_DATA_KEYS = {"row_key", "set_name", "label_pass", "row_text", "history_html"}


def label_config(rules: RuleSet) -> str:
    choices = "\n".join(
        f'    <Choice value="{html.escape(cid)}: {html.escape(name)}"/>'
        for cid, name in rules.categories.items()
    )
    return f"""<View>
  <Text name="row" value="$row_text"/>
  <HyperText name="history" value="$history_html"/>
  <Choices name="category" toName="row" choice="single" required="true">
{choices}
  </Choices>
  <Choices name="confidence" toName="row" choice="single" required="true" showInline="true">
    <Choice value="sure"/>
    <Choice value="best_guess"/>
    <Choice value="cant_tell"/>
  </Choices>
  <Choices name="misfit" toName="row" choice="multiple">
    <Choice value="misfit"/>
  </Choices>
  <Choices name="used_history" toName="row" choice="multiple">
    <Choice value="used_history"/>
  </Choices>
  <TextArea name="note" toName="row" rows="2" maxSubmissions="1"/>
</View>
"""


def row_text(row) -> str:
    return (
        f"Merchant: {row.MERCHANT}\nMCC: {row.MCC_DESCRIPTION}\nItem: {row.ITEM_DESCR}\n"
        f"Amount: ${float(row.AMOUNT):,.2f}\nDate: {row.transaction_date.isoformat()}"
    )


def _history_html(history: list[dict]) -> str:
    if not history:
        return "<p>No earlier purchases.</p>"
    cells = "".join(
        "<tr>"
        + "".join(f"<td>{html.escape(str(h[k]))}</td>" for k in ("date", "merchant", "mcc", "item"))
        + f"<td>${h['amount']:,.2f}</td></tr>"
        for h in history
    )
    return (
        "<table><tr><th>Date</th><th>Merchant</th><th>MCC</th><th>Item</th><th>Amount</th></tr>"
        f"{cells}</table>"
    )


def to_tasks(
    sample: pd.DataFrame, df: pd.DataFrame, history: dict[str, list[dict]], label_pass: str
) -> list[dict]:
    rows = df.set_index("row_key", drop=False).loc[sample["row_key"]]
    return [
        {
            "data": {
                "row_key": row.row_key,
                "set_name": set_name,
                "label_pass": label_pass,
                "row_text": row_text(row),
                "history_html": _history_html(history.get(row.row_key, [])),
            }
        }
        for row, set_name in zip(rows.itertuples(), sample["set_name"])
    ]


@dataclass(frozen=True)
class ParsedAnnotation:
    row_key: str
    set_name: str
    label_pass: str
    category: str
    confidence: str
    misfit: bool
    used_history: bool
    note: str
    labeled_at: datetime
    seconds: float | None


def parse_export(tasks: list[dict]) -> list[ParsedAnnotation]:
    out = []
    for task in tasks:
        done = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if not done:
            continue
        newest = max(done, key=lambda a: a.get("updated_at") or a["created_at"])
        fields = {r["from_name"]: r["value"] for r in newest["result"]}
        data = task["data"]
        out.append(
            ParsedAnnotation(
                row_key=data["row_key"],
                set_name=data["set_name"],
                label_pass=data["label_pass"],
                category=fields["category"]["choices"][0].split(":", 1)[0].strip(),
                confidence=fields["confidence"]["choices"][0],
                misfit="misfit" in fields.get("misfit", {}).get("choices", []),
                used_history="used_history" in fields.get("used_history", {}).get("choices", []),
                note=" ".join(fields.get("note", {}).get("text", [])).strip(),
                labeled_at=datetime.fromisoformat(
                    (newest.get("updated_at") or newest["created_at"]).replace("Z", "+00:00")
                ),
                seconds=newest.get("lead_time"),
            )
        )
    return out
