# Cross-validation: lgbm

This report decides whether a feature is worth keeping: each variant is the same model with different feature blocks, trained and tested on the same folds, and compared with the first variant, `lgbm-v0+merchant_text+item_text` (the reference). The `explain` report shows where a model fails and what it relies on; this one measures whether a change helps.

## How to read it

Rows are scored against the categories Claude Haiku assigned, not human labels, so the numbers measure agreement with Haiku: use them to rank variants. A "best guess" label counts less than a "sure" one.

| Column | What it means |
|---|---|
| Accuracy | Share of rows where the predicted category matches the label. |
| Δ accuracy | The variant's accuracy minus the reference's, in percentage points, on the same rows. |
| [low, high] | The range the true difference plausibly lies in (95% interval). If it excludes 0, the difference is unlikely to be chance; if it includes 0, the data cannot tell the variant from the reference. It comes from resampling whole merchants, because rows at one merchant succeed or fail together: one merchant that improves can move many rows at once. |
| Log-loss | How sure the model was of the labeled category: the average of −ln(probability it gave that category); 0.693 is 50%, 0.105 is 90%. Lower is better. It also improves when a right answer becomes more confident, which accuracy ignores. |
| Δ log-loss | The variant's log-loss minus the reference's; negative is better. |

Each fold scheme has the same tables: all rows first, then slices of the rows, so a gain can be traced to where it happens.

## Summary

| Variant | temporal Δ accuracy | grouped Δ accuracy |
|---|---|---|
| + `merchant_profile` | -0.3 [-0.8, +0.1] | +1.1 [+0.0, +2.4] |

## Temporal folds: predicting the next quarter

Why: this is how the model runs in production, trained on the past and predicting the next quarter. It is the main number. Each fold trains on every quarter before one quarter and predicts that quarter, so no model sees a row dated after the rows it predicts.

3 folds:

| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |
|---|---|---|---|---|---|
| 1 | 2023Q3 to 2024Q1 | 1995 | 2024Q2 | 952 | 72% |
| 2 | 2023Q3 to 2024Q2 | 2947 | 2024Q3 | 856 | 75% |
| 3 | 2023Q3 to 2024Q3 | 3803 | 2024Q4 | 748 | 77% |

### All rows

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0+merchant_text+item_text | 85.0% | reference | 0.591 | reference |
| lgbm-v0+merchant_text+item_text+merchant_profile | 84.7% | -0.3 [-0.8, +0.1] | 0.589 | -0.001 [-0.011, +0.010] |

**This run:**

- + `merchant_profile`: accuracy -0.3 points [-0.8, +0.1], not clearly different; log-loss not clearly different (-0.001).

### Merchants seen by the fold's model (1901 rows)

Most production rows: the model trained on rows from the same merchant.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0+merchant_text+item_text | 88.0% | reference | 0.455 | reference |
| lgbm-v0+merchant_text+item_text+merchant_profile | 87.9% | -0.1 [-0.5, +0.1] | 0.446 | -0.009 [-0.015, -0.001] |

**This run:**

- + `merchant_profile`: accuracy -0.1 points [-0.5, +0.1], not clearly different; more confident in the right answer (log-loss beyond chance) (-0.009).

### Merchants new to the fold's model (655 rows)

The model has only the merchant's name, MCC, amount and item text to go on.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0+merchant_text+item_text | 75.3% | reference | 1.026 | reference |
| lgbm-v0+merchant_text+item_text+merchant_profile | 74.4% | -0.9 [-2.5, +0.8] | 1.049 | +0.022 [-0.011, +0.055] |

**This run:**

- + `merchant_profile`: accuracy -0.9 points [-2.5, +0.8], not clearly different; log-loss not clearly different (+0.022).

### Merchants with fewer than 20 labeled rows (1302 rows)

Small merchants, where little is known about the merchant. In the grouped folds this is the realistic new-merchant number: a held-out AMAZON is never new in production.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0+merchant_text+item_text | 85.1% | reference | 0.632 | reference |
| lgbm-v0+merchant_text+item_text+merchant_profile | 84.6% | -0.5 [-1.3, +0.3] | 0.641 | +0.009 [-0.008, +0.026] |

**This run:**

- + `merchant_profile`: accuracy -0.5 points [-1.3, +0.3], not clearly different; log-loss not clearly different (+0.009).

### Item text that names something, against generic text

Accuracy only. Generic item text is blank, a format phrase such as GENERAL PURCHASE, or the merchant's own name; a feature that reads the item text can only help the first column.

| Variant | Text rows (1430) | Generic rows (1126) |
|---|---|---|
| lgbm-v0+merchant_text+item_text | 83.1% | 88.1% |
| lgbm-v0+merchant_text+item_text+merchant_profile | 82.6% | 88.2% |

## Grouped folds: merchants the model never saw

Why: to test merchants the model has no rows for. Each fold holds out whole merchants. The folds mix dates, so a feature that reads a merchant's history sees rows from around the predicted ones and looks better here than it is; judge such features on the temporal folds. The folds are reshuffled for each repeat; **± sd over repeats** is how much the accuracy moves between reshuffles.

5 folds × 3 repeats (folds reshuffled); first repeat shown:

| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |
|---|---|---|---|---|---|
| 1 | the other folds' merchants | 3532 | fold 1's merchants | 1019 | 0% |
| 2 | the other folds' merchants | 3599 | fold 2's merchants | 952 | 0% |
| 3 | the other folds' merchants | 3763 | fold 3's merchants | 788 | 0% |
| 4 | the other folds' merchants | 3503 | fold 4's merchants | 1048 | 0% |
| 5 | the other folds' merchants | 3807 | fold 5's merchants | 744 | 0% |

### All rows

| Variant | Accuracy | ± sd over repeats | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|---|
| lgbm-v0+merchant_text+item_text | 74.2% | 0.2 | reference | 1.144 | reference |
| lgbm-v0+merchant_text+item_text+merchant_profile | 75.4% | 0.6 | +1.1 [+0.0, +2.4] | 1.045 | -0.099 [-0.194, -0.010] |

**This run:**

- + `merchant_profile`: accuracy +1.1 points [+0.0, +2.4], a gain beyond chance; more confident in the right answer (log-loss beyond chance) (-0.099).

### Merchants with fewer than 20 labeled rows (2314 rows)

Small merchants, where little is known about the merchant. In the grouped folds this is the realistic new-merchant number: a held-out AMAZON is never new in production.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0+merchant_text+item_text | 77.6% | reference | 0.898 | reference |
| lgbm-v0+merchant_text+item_text+merchant_profile | 77.8% | +0.3 [-0.4, +0.9] | 0.879 | -0.019 [-0.043, +0.004] |

**This run:**

- + `merchant_profile`: accuracy +0.3 points [-0.4, +0.9], not clearly different; log-loss not clearly different (-0.019).

### Item text that names something, against generic text

Accuracy only. Generic item text is blank, a format phrase such as GENERAL PURCHASE, or the merchant's own name; a feature that reads the item text can only help the first column.

| Variant | Text rows (2588) | Generic rows (1963) |
|---|---|---|
| lgbm-v0+merchant_text+item_text | 70.3% | 81.0% |
| lgbm-v0+merchant_text+item_text+merchant_profile | 72.0% | 81.0% |
