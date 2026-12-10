# Explain: lgbm-v0

Temporal folds: each fold trains on earlier quarters and predicts the next one. Scored against the Haiku labels, weighted by label confidence. SHAP shows what the model uses, not whether a feature helps (that is `cv`); correlated features split credit.

3 folds:

| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |
|---|---|---|---|---|---|
| 1 | 2023Q3 to 2024Q1 | 1995 | 2024Q2 | 952 | 72% |
| 2 | 2023Q3 to 2024Q2 | 2947 | 2024Q3 | 856 | 75% |
| 3 | 2023Q3 to 2024Q3 | 3803 | 2024Q4 | 748 | 77% |

Accuracy 81.7%, log-loss 0.654, 2556 rows.

## Where accuracy is lost

Share of errors is the slice's part of all weighted errors.

| Slice | Value | Rows | Accuracy | Share of errors |
|---|---|---|---|---|
| amount | under $25 | 464 | 85.8% | 13.9% |
| amount | $25-100 | 724 | 79.2% | 31.9% |
| amount | $100-500 | 902 | 81.4% | 35.8% |
| amount | $500 or more | 466 | 81.9% | 18.3% |
| label | best guess | 1346 | 72.5% | 60.0% |
| label | sure | 1210 | 87.8% | 40.0% |
| merchant size | 2-4 | 859 | 75.6% | 42.1% |
| merchant size | 5-19 | 443 | 91.4% | 8.2% |
| merchant size | 20 or more | 1254 | 82.1% | 49.7% |
| seen | merchant new | 655 | 72.6% | 35.5% |
| seen | merchant seen by the fold | 1901 | 84.5% | 64.5% |
| text | generic item text | 1126 | 86.0% | 29.1% |
| text | item text says what | 1430 | 79.0% | 70.9% |

| Category | Rows | Recall | Precision |
|---|---|---|---|
| equipment_tools | 532 | 78.1% | 68.6% |
| meals_refreshments | 377 | 95.9% | 98.7% |
| services_shipping_fees | 333 | 88.8% | 85.9% |
| airfare_baggage | 250 | 99.1% | 100.0% |
| office_general_supplies | 218 | 46.9% | 48.8% |
| lodging | 174 | 97.0% | 99.3% |
| lab_research_medical_supplies | 163 | 64.4% | 66.6% |
| software_subscriptions | 144 | 86.8% | 91.8% |
| utilities_facilities | 109 | 69.5% | 81.0% |
| registrations_memberships | 80 | 68.8% | 72.2% |
| ground_transportation | 61 | 87.7% | 89.8% |
| other_unclear | 49 | 37.4% | 35.6% |
| clothing_ppe | 31 | 24.3% | 54.9% |
| parking_tolls | 21 | 100.0% | 96.9% |
| instructional_research_food | 12 | 33.3% | 66.7% |
| restricted_items | 2 | 0.0% | n/a |

Most common confusions:

| Labeled | Predicted | Rows | Share of errors |
|---|---|---|---|
| office_general_supplies | equipment_tools | 82 | 17.0% |
| equipment_tools | office_general_supplies | 56 | 12.2% |
| lab_research_medical_supplies | equipment_tools | 36 | 7.6% |
| equipment_tools | lab_research_medical_supplies | 23 | 4.2% |
| utilities_facilities | equipment_tools | 16 | 3.0% |
| lab_research_medical_supplies | office_general_supplies | 13 | 2.9% |
| office_general_supplies | services_shipping_fees | 13 | 2.2% |
| equipment_tools | utilities_facilities | 11 | 2.2% |
| clothing_ppe | equipment_tools | 10 | 2.2% |
| office_general_supplies | lab_research_medical_supplies | 11 | 1.8% |
| other_unclear | equipment_tools | 10 | 1.7% |
| meals_refreshments | equipment_tools | 9 | 1.7% |
| services_shipping_fees | equipment_tools | 9 | 1.6% |
| services_shipping_fees | registrations_memberships | 8 | 1.3% |
| software_subscriptions | services_shipping_fees | 7 | 1.2% |

## What the model leans on (SHAP)

Share of the mean absolute SHAP value for the predicted category, by feature group. Seen/new: whether the fold's training rows had the merchant. Text/generic: whether the item text names something beyond the merchant.

| Group | All | Seen | New | Right | Wrong | Text | Generic |
|---|---|---|---|---|---|---|---|
| amount | 9.1% | 8.6% | 10.8% | 7.9% | 16.6% | 8.8% | 9.5% |
| item words | 27.3% | 28.6% | 23.2% | 28.4% | 20.7% | 40.9% | 9.5% |
| mcc | 57.4% | 55.3% | 64.3% | 57.1% | 58.9% | 43.6% | 75.4% |
| merchant | 6.2% | 7.6% | 1.7% | 6.6% | 3.7% | 6.7% | 5.6% |

Top features (mean absolute SHAP, predicted category):

| Feature | Group | Mean abs SHAP | Share |
|---|---|---|---|
| `mcc` | mcc | 4.706 | 57.4% |
| `amount` | amount | 0.746 | 9.1% |
| `merchant` | merchant | 0.510 | 6.2% |
| `item_room` | item words | 0.375 | 4.6% |
| `item_travel` | item words | 0.363 | 4.4% |
| `item_air` | item words | 0.355 | 4.3% |
| `item_charges` | item words | 0.303 | 3.7% |
| `item_pce` | item words | 0.260 | 3.2% |
| `item_ea` | item words | 0.137 | 1.7% |
| `item_general` | item words | 0.132 | 1.6% |
| `item_nmb` | item words | 0.060 | 0.7% |
| `item_item` | item words | 0.034 | 0.4% |
| `item_purchase` | item words | 0.024 | 0.3% |
| `item_each` | item words | 0.019 | 0.2% |
| `item_in` | item words | 0.018 | 0.2% |
| `item_dna` | item words | 0.014 | 0.2% |
| `item_the` | item words | 0.014 | 0.2% |
| `item_for` | item words | 0.013 | 0.2% |
| `item_water` | item words | 0.012 | 0.1% |
| `item_card` | item words | 0.011 | 0.1% |

## What pushed wrong rows wrong

On the 517 wrong rows: SHAP for the predicted category minus SHAP for the labeled one. Positive means the feature favored the wrong answer.

| Group | Mean push toward the wrong category |
|---|---|
| mcc | +0.985 |
| amount | +0.846 |
| item words | +0.507 |
| merchant | +0.040 |

| Feature | Group | Mean push |
|---|---|---|
| `mcc` | mcc | +0.985 |
| `amount` | amount | +0.846 |
| `item_pce` | item words | +0.207 |
| `item_ea` | item words | +0.142 |
| `item_general` | item words | +0.052 |
| `item_nmb` | item words | +0.048 |
| `merchant` | merchant | +0.040 |
| `item_charges` | item words | +0.026 |
| `item_for` | item words | +0.018 |
| `item_in` | item words | +0.016 |
| `item_pack` | item words | +0.013 |
| `item_pro` | item words | +0.006 |
| `item_travel` | item words | +0.005 |
| `item_and` | item words | +0.005 |
| `item_inch` | item words | +0.004 |

## Interactions the trees already use

Split gain credited to each pair of features where one is split on above the other in the same tree, summed over the folds' models. A large share means the trees already combine the pair, so an explicit cross feature has little to add.

| Group pair | Share of pair gain |
|---|---|
| amount × item words | 41.6% |
| item words × item words | 20.9% |
| item words × mcc | 16.3% |
| amount × mcc | 15.5% |
| amount × merchant | 2.9% |
| item words × merchant | 2.2% |
| mcc × merchant | 0.6% |

Features combined with `amount` (60.0% of all pair gain):

| Feature | Group | Share of amount's pair gain |
|---|---|---|
| `mcc` | mcc | 25.9% |
| `item_pce` | item words | 11.2% |
| `item_ea` | item words | 8.3% |
| `merchant` | merchant | 4.8% |
| `item_general` | item words | 4.3% |
| `item_nmb` | item words | 4.2% |
| `item_item` | item words | 3.8% |
| `item_travel` | item words | 2.8% |
| `item_for` | item words | 2.1% |
| `item_the` | item words | 2.1% |
| `item_in` | item words | 2.1% |
| `item_air` | item words | 1.9% |
| `item_each` | item words | 1.5% |
| `item_pack` | item words | 1.5% |
| `item_digital` | item words | 1.3% |
