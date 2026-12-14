# Cross-validation: lgbm

This report decides whether a feature is worth keeping: each variant is the same model with different feature blocks, trained and tested on the same folds, and compared with the first variant, `lgbm-v0` (the reference). The `explain` report shows where a model fails and what it relies on; this one measures whether a change helps.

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
| + `merchant_text` | +1.3 [+0.1, +2.4] | +1.0 [-2.3, +4.8] |
| + `item_text` | +2.0 [+0.1, +4.4] | +1.9 [-0.1, +3.8] |
| + `merchant_text` + `item_text` | +3.3 [+1.4, +5.4] | +3.7 [+0.3, +8.0] |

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
| lgbm-v0 | 81.7% | reference | 0.654 | reference |
| lgbm-v0+merchant_text | 82.9% | +1.3 [+0.1, +2.4] | 0.641 | -0.013 [-0.050, +0.015] |
| lgbm-v0+item_text | 83.7% | +2.0 [+0.1, +4.4] | 0.608 | -0.046 [-0.112, +0.011] |
| lgbm-v0+merchant_text+item_text | 85.0% | +3.3 [+1.4, +5.4] | 0.591 | -0.063 [-0.107, -0.017] |

**This run:**

- + `merchant_text`: accuracy +1.3 points [+0.1, +2.4], a gain beyond chance; log-loss not clearly different (-0.013).
- + `item_text`: accuracy +2.0 points [+0.1, +4.4], a gain beyond chance; log-loss not clearly different (-0.046).
- + `merchant_text` + `item_text`: accuracy +3.3 points [+1.4, +5.4], a gain beyond chance; more confident in the right answer (log-loss beyond chance) (-0.063).

### Merchants seen by the fold's model (1901 rows)

Most production rows: the model trained on rows from the same merchant.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 84.5% | reference | 0.515 | reference |
| lgbm-v0+merchant_text | 86.1% | +1.7 [+0.5, +2.9] | 0.510 | -0.005 [-0.046, +0.020] |
| lgbm-v0+item_text | 86.9% | +2.5 [+0.2, +5.3] | 0.461 | -0.054 [-0.137, +0.019] |
| lgbm-v0+merchant_text+item_text | 88.0% | +3.6 [+1.3, +6.0] | 0.455 | -0.060 [-0.112, -0.008] |

**This run:**

- + `merchant_text`: accuracy +1.7 points [+0.5, +2.9], a gain beyond chance; log-loss not clearly different (-0.005).
- + `item_text`: accuracy +2.5 points [+0.2, +5.3], a gain beyond chance; log-loss not clearly different (-0.054).
- + `merchant_text` + `item_text`: accuracy +3.6 points [+1.3, +6.0], a gain beyond chance; more confident in the right answer (log-loss beyond chance) (-0.060).

### Merchants new to the fold's model (655 rows)

The model has only the merchant's name, MCC, amount and item text to go on.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 72.6% | reference | 1.101 | reference |
| lgbm-v0+merchant_text | 72.6% | -0.0 [-2.8, +2.8] | 1.063 | -0.038 [-0.121, +0.044] |
| lgbm-v0+item_text | 73.2% | +0.6 [-1.3, +2.4] | 1.081 | -0.020 [-0.070, +0.028] |
| lgbm-v0+merchant_text+item_text | 75.3% | +2.6 [+0.2, +5.2] | 1.026 | -0.075 [-0.158, +0.009] |

**This run:**

- + `merchant_text`: accuracy -0.0 points [-2.8, +2.8], not clearly different; log-loss not clearly different (-0.038).
- + `item_text`: accuracy +0.6 points [-1.3, +2.4], not clearly different; log-loss not clearly different (-0.020).
- + `merchant_text` + `item_text`: accuracy +2.6 points [+0.2, +5.2], a gain beyond chance; log-loss not clearly different (-0.075).

### Merchants with fewer than 20 labeled rows (1302 rows)

Small merchants, where little is known about the merchant. In the grouped folds this is the realistic new-merchant number: a held-out AMAZON is never new in production.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 81.2% | reference | 0.718 | reference |
| lgbm-v0+merchant_text | 83.4% | +2.2 [+0.5, +4.0] | 0.674 | -0.044 [-0.100, +0.009] |
| lgbm-v0+item_text | 82.3% | +1.1 [-0.1, +2.3] | 0.707 | -0.011 [-0.046, +0.023] |
| lgbm-v0+merchant_text+item_text | 85.1% | +3.8 [+2.1, +5.6] | 0.632 | -0.086 [-0.141, -0.031] |

**This run:**

- + `merchant_text`: accuracy +2.2 points [+0.5, +4.0], a gain beyond chance; log-loss not clearly different (-0.044).
- + `item_text`: accuracy +1.1 points [-0.1, +2.3], not clearly different; log-loss not clearly different (-0.011).
- + `merchant_text` + `item_text`: accuracy +3.8 points [+2.1, +5.6], a gain beyond chance; more confident in the right answer (log-loss beyond chance) (-0.086).

### Item text that names something, against generic text

Accuracy only. Generic item text is blank, a format phrase such as GENERAL PURCHASE, or the merchant's own name; a feature that reads the item text can only help the first column.

| Variant | Text rows (1430) | Generic rows (1126) |
|---|---|---|
| lgbm-v0 | 79.0% | 86.0% |
| lgbm-v0+merchant_text | 80.2% | 87.4% |
| lgbm-v0+item_text | 82.3% | 85.8% |
| lgbm-v0+merchant_text+item_text | 83.1% | 88.1% |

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
| lgbm-v0 | 70.5% | 0.6 | reference | 1.237 | reference |
| lgbm-v0+merchant_text | 71.6% | 1.0 | +1.0 [-2.3, +4.8] | 1.169 | -0.068 [-0.257, +0.099] |
| lgbm-v0+item_text | 72.4% | 0.4 | +1.9 [-0.1, +3.8] | 1.123 | -0.114 [-0.255, +0.003] |
| lgbm-v0+merchant_text+item_text | 74.2% | 0.2 | +3.7 [+0.3, +8.0] | 1.144 | -0.093 [-0.338, +0.183] |

**This run:**

- + `merchant_text`: accuracy +1.0 points [-2.3, +4.8], not clearly different; log-loss not clearly different (-0.068).
- + `item_text`: accuracy +1.9 points [-0.1, +3.8], not clearly different; log-loss not clearly different (-0.114).
- + `merchant_text` + `item_text`: accuracy +3.7 points [+0.3, +8.0], a gain beyond chance; log-loss not clearly different (-0.093).

### Merchants with fewer than 20 labeled rows (2314 rows)

Small merchants, where little is known about the merchant. In the grouped folds this is the realistic new-merchant number: a held-out AMAZON is never new in production.

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 75.0% | reference | 0.981 | reference |
| lgbm-v0+merchant_text | 74.4% | -0.6 [-2.2, +0.7] | 0.980 | -0.001 [-0.054, +0.054] |
| lgbm-v0+item_text | 76.1% | +1.1 [-0.9, +3.4] | 0.958 | -0.023 [-0.090, +0.041] |
| lgbm-v0+merchant_text+item_text | 77.6% | +2.6 [+0.7, +4.7] | 0.898 | -0.083 [-0.149, -0.019] |

**This run:**

- + `merchant_text`: accuracy -0.6 points [-2.2, +0.7], not clearly different; log-loss not clearly different (-0.001).
- + `item_text`: accuracy +1.1 points [-0.9, +3.4], not clearly different; log-loss not clearly different (-0.023).
- + `merchant_text` + `item_text`: accuracy +2.6 points [+0.7, +4.7], a gain beyond chance; more confident in the right answer (log-loss beyond chance) (-0.083).

### Item text that names something, against generic text

Accuracy only. Generic item text is blank, a format phrase such as GENERAL PURCHASE, or the merchant's own name; a feature that reads the item text can only help the first column.

| Variant | Text rows (2588) | Generic rows (1963) |
|---|---|---|
| lgbm-v0 | 64.1% | 81.3% |
| lgbm-v0+merchant_text | 66.4% | 80.2% |
| lgbm-v0+item_text | 67.7% | 80.4% |
| lgbm-v0+merchant_text+item_text | 70.3% | 81.0% |
