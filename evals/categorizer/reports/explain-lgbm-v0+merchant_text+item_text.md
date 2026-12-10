# Explain: lgbm-v0+merchant_text+item_text

Temporal folds: each fold trains on earlier quarters and predicts the next one. Scored against the Haiku labels, weighted by label confidence. SHAP shows what the model uses, not whether a feature helps (that is `cv`); correlated features split credit.

3 folds:

| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |
|---|---|---|---|---|---|
| 1 | 2023Q3 to 2024Q1 | 1995 | 2024Q2 | 952 | 72% |
| 2 | 2023Q3 to 2024Q2 | 2947 | 2024Q3 | 856 | 75% |
| 3 | 2023Q3 to 2024Q3 | 3803 | 2024Q4 | 748 | 77% |

Accuracy 85.0%, log-loss 0.591, 2556 rows.

## Where accuracy is lost

Share of errors is the slice's part of all weighted errors.

| Slice | Value | Rows | Accuracy | Share of errors |
|---|---|---|---|---|
| amount | under $25 | 464 | 89.7% | 12.4% |
| amount | $25-100 | 724 | 81.7% | 34.4% |
| amount | $100-500 | 902 | 86.5% | 31.9% |
| amount | $500 or more | 466 | 82.7% | 21.4% |
| label | best guess | 1346 | 76.5% | 62.7% |
| label | sure | 1210 | 90.7% | 37.3% |
| merchant size | 2-4 | 859 | 79.8% | 42.6% |
| merchant size | 5-19 | 443 | 94.5% | 6.3% |
| merchant size | 20 or more | 1254 | 85.0% | 51.1% |
| seen | merchant new | 655 | 75.3% | 39.2% |
| seen | merchant seen by the fold | 1901 | 88.0% | 60.8% |
| text | generic item text | 1126 | 88.1% | 30.3% |
| text | item text says what | 1430 | 83.1% | 69.7% |

| Category | Rows | Recall | Precision |
|---|---|---|---|
| equipment_tools | 532 | 81.8% | 70.7% |
| meals_refreshments | 377 | 95.9% | 99.1% |
| services_shipping_fees | 333 | 93.9% | 88.2% |
| airfare_baggage | 250 | 99.1% | 100.0% |
| office_general_supplies | 218 | 63.6% | 59.7% |
| lodging | 174 | 93.2% | 98.5% |
| lab_research_medical_supplies | 163 | 68.0% | 85.1% |
| software_subscriptions | 144 | 90.7% | 93.6% |
| utilities_facilities | 109 | 68.2% | 84.0% |
| registrations_memberships | 80 | 83.1% | 74.7% |
| ground_transportation | 61 | 92.0% | 93.0% |
| other_unclear | 49 | 40.4% | 61.6% |
| clothing_ppe | 31 | 36.5% | 79.2% |
| parking_tolls | 21 | 94.7% | 93.7% |
| instructional_research_food | 12 | 16.7% | 19.4% |
| restricted_items | 2 | 0.0% | n/a |

Most common confusions:

| Labeled | Predicted | Rows | Share of errors |
|---|---|---|---|
| office_general_supplies | equipment_tools | 68 | 15.7% |
| equipment_tools | office_general_supplies | 58 | 14.7% |
| lab_research_medical_supplies | equipment_tools | 34 | 8.6% |
| utilities_facilities | equipment_tools | 24 | 5.4% |
| lab_research_medical_supplies | office_general_supplies | 13 | 3.4% |
| meals_refreshments | equipment_tools | 11 | 2.6% |
| other_unclear | equipment_tools | 12 | 2.4% |
| equipment_tools | lab_research_medical_supplies | 9 | 2.2% |
| equipment_tools | utilities_facilities | 8 | 2.1% |
| clothing_ppe | office_general_supplies | 7 | 2.0% |
| services_shipping_fees | equipment_tools | 9 | 1.8% |
| lodging | equipment_tools | 5 | 1.7% |
| office_general_supplies | services_shipping_fees | 8 | 1.6% |
| registrations_memberships | services_shipping_fees | 7 | 1.5% |
| other_unclear | office_general_supplies | 7 | 1.5% |

## What the model leans on (SHAP)

Share of the mean absolute SHAP value for the predicted category, by feature group. Seen/new: whether the fold's training rows had the merchant. Text/generic: whether the item text names something beyond the merchant.

| Group | All | Seen | New | Right | Wrong | Text | Generic |
|---|---|---|---|---|---|---|---|
| amount | 3.8% | 3.9% | 3.6% | 3.9% | 3.6% | 3.7% | 4.0% |
| item n-grams | 22.0% | 25.2% | 11.2% | 21.1% | 26.9% | 34.0% | 5.8% |
| item words | 8.4% | 7.9% | 10.2% | 9.2% | 4.1% | 13.2% | 2.0% |
| mcc | 41.3% | 40.2% | 44.7% | 42.4% | 35.0% | 29.9% | 56.6% |
| merchant | 0.1% | 0.1% | 0.0% | 0.0% | 0.1% | 0.1% | 0.0% |
| merchant n-grams | 24.4% | 22.7% | 30.1% | 23.4% | 30.2% | 19.1% | 31.6% |

Top features (mean absolute SHAP, predicted category):

| Feature | Group | Mean abs SHAP | Share |
|---|---|---|---|
| `mcc` | mcc | 4.173 | 41.3% |
| `ichr__AIR` | item n-grams | 0.600 | 5.9% |
| `amount` | amount | 0.388 | 3.8% |
| `item_room` | item words | 0.373 | 3.7% |
| `item_charges` | item words | 0.258 | 2.6% |
| `ichr_AIR` | item n-grams | 0.247 | 2.4% |
| `mchr_AM` | merchant n-grams | 0.086 | 0.9% |
| `mchr_ER` | merchant n-grams | 0.086 | 0.8% |
| `mchr_S_` | merchant n-grams | 0.076 | 0.8% |
| `item_pce` | item words | 0.075 | 0.7% |
| `mchr__AM` | merchant n-grams | 0.067 | 0.7% |
| `item_ea` | item words | 0.065 | 0.6% |
| `mchr__A` | merchant n-grams | 0.062 | 0.6% |
| `mchr_E_` | merchant n-grams | 0.043 | 0.4% |
| `ichr_E_` | item n-grams | 0.042 | 0.4% |
| `ichr_AR` | item n-grams | 0.041 | 0.4% |
| `mchr_N_` | merchant n-grams | 0.040 | 0.4% |
| `mchr__C` | merchant n-grams | 0.038 | 0.4% |
| `item_general` | item words | 0.037 | 0.4% |
| `mchr__S` | merchant n-grams | 0.032 | 0.3% |

## What pushed wrong rows wrong

On the 428 wrong rows: SHAP for the predicted category minus SHAP for the labeled one. Positive means the feature favored the wrong answer.

| Group | Mean push toward the wrong category |
|---|---|
| mcc | +1.215 |
| merchant n-grams | +0.716 |
| item n-grams | +0.370 |
| item words | +0.178 |
| amount | +0.174 |
| merchant | +0.005 |

| Feature | Group | Mean push |
|---|---|---|
| `mcc` | mcc | +1.215 |
| `amount` | amount | +0.174 |
| `item_ea` | item words | +0.067 |
| `mchr__AM` | merchant n-grams | +0.057 |
| `item_pce` | item words | +0.051 |
| `mchr_AM` | merchant n-grams | +0.046 |
| `mchr_ER` | merchant n-grams | +0.045 |
| `item_charges` | item words | +0.038 |
| `ichr_E_` | item n-grams | +0.037 |
| `mchr_S_` | merchant n-grams | +0.032 |
| `ichr__D` | item n-grams | +0.024 |
| `mchr_BE` | merchant n-grams | +0.023 |
| `mchr_N_` | merchant n-grams | +0.023 |
| `ichr__S` | item n-grams | +0.021 |
| `mchr_P_` | merchant n-grams | +0.021 |

## Interactions the trees already use

Split gain credited to each pair of features where one is split on above the other in the same tree, summed over the folds' models. A large share means the trees already combine the pair, so an explicit cross feature has little to add.

| Group pair | Share of pair gain |
|---|---|
| item n-grams × merchant n-grams | 27.0% |
| item n-grams × item n-grams | 22.3% |
| merchant n-grams × merchant n-grams | 20.3% |
| mcc × merchant n-grams | 9.7% |
| item n-grams × mcc | 7.7% |
| amount × item n-grams | 3.3% |
| amount × merchant n-grams | 3.1% |
| item n-grams × item words | 2.3% |
| item words × merchant n-grams | 2.3% |
| item words × mcc | 0.8% |

Features combined with `amount` (7.4% of all pair gain):

| Feature | Group | Share of amount's pair gain |
|---|---|---|
| `mcc` | mcc | 10.3% |
| `ichr__AIR` | item n-grams | 7.7% |
| `ichr_AIR` | item n-grams | 3.8% |
| `mchr__A` | merchant n-grams | 1.2% |
| `mchr_AM` | merchant n-grams | 1.1% |
| `mchr_ER` | merchant n-grams | 1.1% |
| `mchr_S_` | merchant n-grams | 1.1% |
| `ichr_E_` | item n-grams | 1.0% |
| `mchr__S` | merchant n-grams | 1.0% |
| `mchr_PA` | merchant n-grams | 0.9% |
| `mchr_N_` | merchant n-grams | 0.9% |
| `item_room` | item words | 0.9% |
| `item_ea` | item words | 0.8% |
| `mchr__C` | merchant n-grams | 0.7% |
| `ichr__C` | item n-grams | 0.7% |
