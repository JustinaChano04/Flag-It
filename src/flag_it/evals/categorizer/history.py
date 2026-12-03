"""The cardholder's purchases before a row: what the labeler sees next to it."""

import pandas as pd


def history_for(df: pd.DataFrame, keys: list[str], n: int) -> dict[str, list[dict]]:
    targets = df[df["row_key"].isin(keys)]
    by_holder = {
        holder: rows.sort_values("transaction_date", ascending=False)
        for holder, rows in df[df["cardholder"].isin(set(targets["cardholder"]))].groupby(
            "cardholder"
        )
    }
    out: dict[str, list[dict]] = {}
    for row in targets.itertuples():
        earlier = by_holder[row.cardholder]
        earlier = earlier[earlier["transaction_date"] < row.transaction_date].head(n)
        out[row.row_key] = [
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
