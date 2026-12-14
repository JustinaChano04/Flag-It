# Explain: lgbm-v0

This report shows where `lgbm-v0` picks the wrong category and which inputs it relies on. It does not say whether an input improves accuracy: the `cv` report measures that, by training with and without it.

How to use it:

- **Choosing what to build next:** find the groups and confusions with the largest share of errors, then check in the SHAP tables what the model relies on there.
- **Deciding whether to build a feature that combines two inputs:** check [Interactions the trees already use](#interactions-the-trees-already-use).
- **Deciding whether a feature helps:** run `cv`. Nothing in this report measures that.

## How it was measured

Each fold trains a model on earlier quarters and predicts the next quarter, as the model will run in production: it never sees a row dated after the ones it predicts.

3 folds:

| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |
|---|---|---|---|---|---|
| 1 | 2023Q3 to 2024Q1 | 1995 | 2024Q2 | 952 | 72% |
| 2 | 2023Q3 to 2024Q2 | 2947 | 2024Q3 | 856 | 75% |
| 3 | 2023Q3 to 2024Q3 | 3803 | 2024Q4 | 748 | 77% |

Predictions are compared with the categories Claude Haiku assigned, not with human labels, so every number here is agreement with Haiku. A label Haiku marked "sure" counts 1; a "best guess" counts 0.6 (`train.weights` in the eval config), so a mistake on an uncertain label costs less.

| Metric | Value | What it means |
|---|---|---|
| Accuracy | 81.7% | Share of rows where the predicted category matches the label. |
| Log-loss | 0.654 | How sure the model was of the labeled category: the average of −ln(probability it gave that category). 90% gives 0.105, 50% gives 0.693, 10% gives 2.303. 0.654 means about 52.0% on a typical row. Lower is better; it also falls when a right answer becomes more confident, which accuracy ignores. |
| Rows | 2556 | Rows predicted, over all folds. |

## Where accuracy is lost

Why: to find which kinds of charges cause the errors, so the next feature targets them.

Rows are grouped five ways (the Slice column). **Accuracy** is how often the model is right within the group. **Share of errors** is the group's part of all errors; within one slice the shares add up to 100%. A group with low accuracy but a small share is a weak spot that costs little; a large share is where fixing it gains the most.

| Slice | Groups rows by |
|---|---|
| amount | the charge amount |
| label | whether Haiku marked its label "sure" or "best guess" |
| merchant size | how many labeled rows the merchant has, across all folds |
| seen | whether the fold's training rows included the merchant |
| text | whether the item text names something beyond the merchant. Generic text is blank, a format phrase such as GENERAL PURCHASE, or the merchant's own name |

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

**This run:** errors concentrate most at "item text says what" (55.9% of rows, 70.9% of errors) and "merchant new" (25.6% of rows, 35.5% of errors).

### By category

**Recall:** of the rows labeled a category, the share the model predicted as that category. Low recall means the model misses it. **Precision:** of the rows the model predicted as a category, the share labeled that category. Low precision means the model uses the category for rows that belong elsewhere.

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

**This run:** the categories that lose the most rows are equipment_tools (about 117), office_general_supplies (about 116), lab_research_medical_supplies (about 58).

### Most common confusions

Rows labeled one category and predicted as another. A pair that appears in both directions is a boundary the model cannot place; it is often unclear in the labels too, so check the label slice above.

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

**This run:** office_general_supplies and equipment_tools are confused in both directions: 29.2% of errors together.

## What the model leans on (SHAP)

Why: to see which inputs drive the predictions, and whether the model relies on different inputs where it fails.

For each row, SHAP splits the model's score for the category it predicted into one push per feature: positive toward that category, negative away from it. The pushes add up to the score. A group's share is its part of the total size of the pushes, averaged over the rows in the column.

Two cautions:

- SHAP shows what the model uses, not whether it helps. A feature can get a large share and still add nothing the others don't.
- Features that carry the same information split the credit. The merchant's short name and the merchant name chunks overlap, so a low share for one does not mean the merchant is unimportant.

| Group | What it is | Code names |
|---|---|---|
| Amount | The charge amount in dollars. | `amount` |
| Item text, whole words | Whole words of the item text. | `item_…` |
| Merchant category code | The code the card network assigns to the merchant's line of business (`MCC_DESCRIPTION`). | `mcc` |
| Merchant, short name | The merchant, as at most two words of its name (`merchant_norm`). Merchants with few training rows share one value. | `merchant` |

Columns: **All** rows; **Seen** and **New**, whether the fold's training rows had the merchant; **Right** and **Wrong**, whether the prediction matched the label; **Text** and **Generic**, whether the item text names something beyond the merchant. A group whose share rises in Wrong is one the model relies on more when it errs.

| Group | All | Seen | New | Right | Wrong | Text | Generic |
|---|---|---|---|---|---|---|---|
| Amount | 9.1% | 8.6% | 10.8% | 7.9% | 16.6% | 8.8% | 9.5% |
| Item text, whole words | 27.3% | 28.6% | 23.2% | 28.4% | 20.7% | 40.9% | 9.5% |
| Merchant category code | 57.4% | 55.3% | 64.3% | 57.1% | 58.9% | 43.6% | 75.4% |
| Merchant, short name | 6.2% | 7.6% | 1.7% | 6.6% | 3.7% | 6.7% | 5.6% |

**This run:** Merchant category code carries the most (57.4%). The largest shift on wrong rows: Amount, 7.9% → 16.6%. The largest shift at new merchants: Merchant category code, 55.3% → 64.3%.

### Top features

Average push is the average size of the feature's push, in the model's score units (log-odds). Share is its part of all features' total. Two chunks cut from the same word (AIR and ␣AIR) carry nearly the same information and split the credit, so add them up to judge the word.

| Feature | How it's cut | Average push | Share | Code name |
|---|---|---|---|---|
| Merchant category code | one value per code | 4.706 | 57.4% | `mcc` |
| Amount | dollars | 0.746 | 9.1% | `amount` |
| Merchant, short name | one value per merchant | 0.510 | 6.2% | `merchant` |
| Item text: the word "ROOM" | whole word | 0.375 | 4.6% | `item_room` |
| Item text: the word "TRAVEL" | whole word | 0.363 | 4.4% | `item_travel` |
| Item text: the word "AIR" | whole word | 0.355 | 4.3% | `item_air` |
| Item text: the word "CHARGES" | whole word | 0.303 | 3.7% | `item_charges` |
| Item text: the word "PCE" | whole word | 0.260 | 3.2% | `item_pce` |
| Item text: the word "EA" | whole word | 0.137 | 1.7% | `item_ea` |
| Item text: the word "GENERAL" | whole word | 0.132 | 1.6% | `item_general` |
| Item text: the word "NMB" | whole word | 0.060 | 0.7% | `item_nmb` |
| Item text: the word "ITEM" | whole word | 0.034 | 0.4% | `item_item` |
| Item text: the word "PURCHASE" | whole word | 0.024 | 0.3% | `item_purchase` |
| Item text: the word "EACH" | whole word | 0.019 | 0.2% | `item_each` |
| Item text: the word "IN" | whole word | 0.018 | 0.2% | `item_in` |
| Item text: the word "DNA" | whole word | 0.014 | 0.2% | `item_dna` |
| Item text: the word "THE" | whole word | 0.014 | 0.2% | `item_the` |
| Item text: the word "FOR" | whole word | 0.013 | 0.2% | `item_for` |
| Item text: the word "WATER" | whole word | 0.012 | 0.1% | `item_water` |
| Item text: the word "CARD" | whole word | 0.011 | 0.1% | `item_card` |

## What pushed wrong rows wrong

Why: to find the inputs that send the model to the wrong category, which are candidates to clean up or replace.

On the 517 wrong rows, each feature's push toward the predicted (wrong) category minus its push toward the labeled one. Positive means the feature favored the wrong answer. A group used on every row, like the merchant category code, ranks high partly because it is large; compare with its share in the table above. Some of these rows have a wrong label rather than a wrong prediction.

| Group | Mean push toward the wrong category |
|---|---|
| Merchant category code | +0.985 |
| Amount | +0.846 |
| Item text, whole words | +0.507 |
| Merchant, short name | +0.040 |

| Feature | How it's cut | Mean push | Code name |
|---|---|---|---|
| Merchant category code | one value per code | +0.985 | `mcc` |
| Amount | dollars | +0.846 | `amount` |
| Item text: the word "PCE" | whole word | +0.207 | `item_pce` |
| Item text: the word "EA" | whole word | +0.142 | `item_ea` |
| Item text: the word "GENERAL" | whole word | +0.052 | `item_general` |
| Item text: the word "NMB" | whole word | +0.048 | `item_nmb` |
| Merchant, short name | one value per merchant | +0.040 | `merchant` |
| Item text: the word "CHARGES" | whole word | +0.026 | `item_charges` |
| Item text: the word "FOR" | whole word | +0.018 | `item_for` |
| Item text: the word "IN" | whole word | +0.016 | `item_in` |
| Item text: the word "PACK" | whole word | +0.013 | `item_pack` |
| Item text: the word "PRO" | whole word | +0.006 | `item_pro` |
| Item text: the word "TRAVEL" | whole word | +0.005 | `item_travel` |
| Item text: the word "AND" | whole word | +0.005 | `item_and` |
| Item text: the word "INCH" | whole word | +0.004 | `item_inch` |

**This run:** Merchant category code pushed wrong rows hardest (+0.985); the top single features are Merchant category code; Amount; Item text: the word "PCE".

## Interactions the trees already use

Why: to decide whether to build a feature that combines two inputs, such as amount × item text. If the trees already combine them, the new feature adds little.

A tree asks questions in sequence, so a question asked only inside the branch of an earlier one combines the two features: the item text matters only after the merchant looks like AMAZON, for example. Each split's gain (how much it reduced the model's error) is credited to the pair made of its feature and each feature asked above it in the same tree, summed over the folds' models. A pair within one group, such as item text chunks × item text chunks, combines pieces of the same text.

| Group pair | Share of pair gain |
|---|---|
| Amount × Item text, whole words | 41.6% |
| Item text, whole words × Item text, whole words | 20.9% |
| Item text, whole words × Merchant category code | 16.3% |
| Amount × Merchant category code | 15.5% |
| Amount × Merchant, short name | 2.9% |
| Item text, whole words × Merchant, short name | 2.2% |
| Merchant category code × Merchant, short name | 0.6% |

**This run:** Amount × Item text, whole words is the pair the trees combine most (41.6%).

### What amount is combined with

Amount has its own table because a feature combining amount with the item text was proposed. Amount takes part in 60.0% of all pair gain.

| Feature | How it's cut | Share of amount's pair gain | Code name |
|---|---|---|---|
| Merchant category code | one value per code | 25.9% | `mcc` |
| Item text: the word "PCE" | whole word | 11.2% | `item_pce` |
| Item text: the word "EA" | whole word | 8.3% | `item_ea` |
| Merchant, short name | one value per merchant | 4.8% | `merchant` |
| Item text: the word "GENERAL" | whole word | 4.3% | `item_general` |
| Item text: the word "NMB" | whole word | 4.2% | `item_nmb` |
| Item text: the word "ITEM" | whole word | 3.8% | `item_item` |
| Item text: the word "TRAVEL" | whole word | 2.8% | `item_travel` |
| Item text: the word "FOR" | whole word | 2.1% | `item_for` |
| Item text: the word "THE" | whole word | 2.1% | `item_the` |
| Item text: the word "IN" | whole word | 2.1% | `item_in` |
| Item text: the word "AIR" | whole word | 1.9% | `item_air` |
| Item text: the word "EACH" | whole word | 1.5% | `item_each` |
| Item text: the word "PACK" | whole word | 1.5% | `item_pack` |
| Item text: the word "DIGITAL" | whole word | 1.3% | `item_digital` |
