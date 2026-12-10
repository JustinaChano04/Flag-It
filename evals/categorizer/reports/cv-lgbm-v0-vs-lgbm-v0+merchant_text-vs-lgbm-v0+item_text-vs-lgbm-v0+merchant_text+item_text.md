# Cross-validation: lgbm

Scored on the Haiku training labels, weighted by label confidence: agreement with Haiku, not human accuracy, so use it to rank variants. Δ is against the first variant, paired on the same rows, with a 95% interval from resampling merchants; lower log-loss is better.

## temporal

3 folds:

| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |
|---|---|---|---|---|---|
| 1 | 2023Q3 to 2024Q1 | 1995 | 2024Q2 | 952 | 72% |
| 2 | 2023Q3 to 2024Q2 | 2947 | 2024Q3 | 856 | 75% |
| 3 | 2023Q3 to 2024Q3 | 3803 | 2024Q4 | 748 | 77% |

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 81.7% | reference | 0.654 | reference |
| lgbm-v0+merchant_text | 82.9% | +1.3 [+0.1, +2.4] | 0.641 | -0.013 [-0.050, +0.015] |
| lgbm-v0+item_text | 83.7% | +2.0 [+0.1, +4.4] | 0.608 | -0.046 [-0.112, +0.011] |
| lgbm-v0+merchant_text+item_text | 85.0% | +3.3 [+1.4, +5.4] | 0.591 | -0.063 [-0.107, -0.017] |

Merchant seen by the fold's model (1901 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 84.5% | reference | 0.515 | reference |
| lgbm-v0+merchant_text | 86.1% | +1.7 [+0.5, +2.9] | 0.510 | -0.005 [-0.046, +0.020] |
| lgbm-v0+item_text | 86.9% | +2.5 [+0.2, +5.3] | 0.461 | -0.054 [-0.137, +0.019] |
| lgbm-v0+merchant_text+item_text | 88.0% | +3.6 [+1.3, +6.0] | 0.455 | -0.060 [-0.112, -0.008] |

Merchant new to the fold's model (655 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 72.6% | reference | 1.101 | reference |
| lgbm-v0+merchant_text | 72.6% | -0.0 [-2.8, +2.8] | 1.063 | -0.038 [-0.121, +0.044] |
| lgbm-v0+item_text | 73.2% | +0.6 [-1.3, +2.4] | 1.081 | -0.020 [-0.070, +0.028] |
| lgbm-v0+merchant_text+item_text | 75.3% | +2.6 [+0.2, +5.2] | 1.026 | -0.075 [-0.158, +0.009] |

Merchants with fewer than 20 labeled rows (1302 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 81.2% | reference | 0.718 | reference |
| lgbm-v0+merchant_text | 83.4% | +2.2 [+0.5, +4.0] | 0.674 | -0.044 [-0.100, +0.009] |
| lgbm-v0+item_text | 82.3% | +1.1 [-0.1, +2.3] | 0.707 | -0.011 [-0.046, +0.023] |
| lgbm-v0+merchant_text+item_text | 85.1% | +3.8 [+2.1, +5.6] | 0.632 | -0.086 [-0.141, -0.031] |

| Variant | Text rows | Generic rows |
|---|---|---|
| lgbm-v0 | 79.0% | 86.0% |
| lgbm-v0+merchant_text | 80.2% | 87.4% |
| lgbm-v0+item_text | 82.3% | 85.8% |
| lgbm-v0+merchant_text+item_text | 83.1% | 88.1% |

## grouped

5 folds × 3 repeats (folds reshuffled); first repeat shown:

| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |
|---|---|---|---|---|---|
| 1 | the other folds' merchants | 3532 | fold 1's merchants | 1019 | 0% |
| 2 | the other folds' merchants | 3599 | fold 2's merchants | 952 | 0% |
| 3 | the other folds' merchants | 3763 | fold 3's merchants | 788 | 0% |
| 4 | the other folds' merchants | 3503 | fold 4's merchants | 1048 | 0% |
| 5 | the other folds' merchants | 3807 | fold 5's merchants | 744 | 0% |

| Variant | Accuracy | ± sd over repeats | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|---|
| lgbm-v0 | 70.5% | 0.6 | reference | 1.237 | reference |
| lgbm-v0+merchant_text | 71.6% | 1.0 | +1.0 [-2.3, +4.8] | 1.169 | -0.068 [-0.257, +0.099] |
| lgbm-v0+item_text | 72.4% | 0.4 | +1.9 [-0.1, +3.8] | 1.123 | -0.114 [-0.255, +0.003] |
| lgbm-v0+merchant_text+item_text | 74.2% | 0.2 | +3.7 [+0.3, +8.0] | 1.144 | -0.093 [-0.338, +0.183] |

Merchants with fewer than 20 labeled rows (2314 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 75.0% | reference | 0.981 | reference |
| lgbm-v0+merchant_text | 74.4% | -0.6 [-2.2, +0.7] | 0.980 | -0.001 [-0.054, +0.054] |
| lgbm-v0+item_text | 76.1% | +1.1 [-0.9, +3.4] | 0.958 | -0.023 [-0.090, +0.041] |
| lgbm-v0+merchant_text+item_text | 77.6% | +2.6 [+0.7, +4.7] | 0.898 | -0.083 [-0.149, -0.019] |

| Variant | Text rows | Generic rows |
|---|---|---|
| lgbm-v0 | 64.1% | 81.3% |
| lgbm-v0+merchant_text | 66.4% | 80.2% |
| lgbm-v0+item_text | 67.7% | 80.4% |
| lgbm-v0+merchant_text+item_text | 70.3% | 81.0% |
