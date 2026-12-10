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
| lgbm-v0+merchant_words | 81.9% | +0.3 [-0.4, +1.0] | 0.643 | -0.010 [-0.028, +0.003] |
| lgbm-v0+merchant_text+merchant_words | 83.0% | +1.3 [+0.3, +2.4] | 0.640 | -0.014 [-0.048, +0.013] |

Merchant seen by the fold's model (1901 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 84.5% | reference | 0.515 | reference |
| lgbm-v0+merchant_text | 86.1% | +1.7 [+0.5, +2.9] | 0.510 | -0.005 [-0.046, +0.020] |
| lgbm-v0+merchant_words | 84.7% | +0.3 [-0.5, +1.0] | 0.504 | -0.011 [-0.030, +0.001] |
| lgbm-v0+merchant_text+merchant_words | 86.1% | +1.6 [+0.6, +2.9] | 0.506 | -0.008 [-0.044, +0.015] |

Merchant new to the fold's model (655 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 72.6% | reference | 1.101 | reference |
| lgbm-v0+merchant_text | 72.6% | -0.0 [-2.8, +2.8] | 1.063 | -0.038 [-0.121, +0.044] |
| lgbm-v0+merchant_words | 72.9% | +0.3 [-1.4, +2.0] | 1.092 | -0.009 [-0.052, +0.031] |
| lgbm-v0+merchant_text+merchant_words | 72.8% | +0.2 [-2.4, +2.7] | 1.068 | -0.033 [-0.116, +0.050] |

Merchants with fewer than 20 labeled rows (1302 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 81.2% | reference | 0.718 | reference |
| lgbm-v0+merchant_text | 83.4% | +2.2 [+0.5, +4.0] | 0.674 | -0.044 [-0.100, +0.009] |
| lgbm-v0+merchant_words | 82.0% | +0.8 [-0.2, +1.9] | 0.698 | -0.020 [-0.047, +0.006] |
| lgbm-v0+merchant_text+merchant_words | 83.5% | +2.3 [+0.6, +4.2] | 0.679 | -0.039 [-0.095, +0.014] |

| Variant | Text rows | Generic rows |
|---|---|---|
| lgbm-v0 | 79.0% | 86.0% |
| lgbm-v0+merchant_text | 80.2% | 87.4% |
| lgbm-v0+merchant_words | 79.3% | 86.1% |
| lgbm-v0+merchant_text+merchant_words | 80.2% | 87.4% |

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
| lgbm-v0+merchant_words | 70.7% | 0.7 | +0.2 [-0.3, +0.8] | 1.314 | +0.077 [-0.009, +0.210] |
| lgbm-v0+merchant_text+merchant_words | 71.8% | 0.8 | +1.3 [-1.9, +5.0] | 1.181 | -0.056 [-0.250, +0.123] |

Merchants with fewer than 20 labeled rows (2314 rows):

| Variant | Accuracy | Δ accuracy | Log-loss | Δ log-loss |
|---|---|---|---|---|
| lgbm-v0 | 75.0% | reference | 0.981 | reference |
| lgbm-v0+merchant_text | 74.4% | -0.6 [-2.2, +0.7] | 0.980 | -0.001 [-0.054, +0.054] |
| lgbm-v0+merchant_words | 75.9% | +1.0 [+0.2, +1.9] | 0.969 | -0.012 [-0.038, +0.013] |
| lgbm-v0+merchant_text+merchant_words | 74.8% | -0.2 [-1.8, +1.1] | 0.984 | +0.003 [-0.047, +0.056] |

| Variant | Text rows | Generic rows |
|---|---|---|
| lgbm-v0 | 64.1% | 81.3% |
| lgbm-v0+merchant_text | 66.4% | 80.2% |
| lgbm-v0+merchant_words | 64.3% | 81.5% |
| lgbm-v0+merchant_text+merchant_words | 66.7% | 80.5% |
