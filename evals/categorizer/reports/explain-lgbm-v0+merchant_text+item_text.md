# Explain: lgbm-v0+merchant_text+item_text

This report shows where `lgbm-v0+merchant_text+item_text` picks the wrong category and which inputs it relies on. It does not say whether an input improves accuracy: the `cv` report measures that, by training with and without it.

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
| Accuracy | 85.0% | Share of rows where the predicted category matches the label. |
| Log-loss | 0.591 | How sure the model was of the labeled category: the average of −ln(probability it gave that category). 90% gives 0.105, 50% gives 0.693, 10% gives 2.303. 0.591 means about 55.4% on a typical row. Lower is better; it also falls when a right answer becomes more confident, which accuracy ignores. |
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

**This run:** errors concentrate most at "item text says what" (55.9% of rows, 69.7% of errors) and "merchant new" (25.6% of rows, 39.2% of errors).

### By category

**Recall:** of the rows labeled a category, the share the model predicted as that category. Low recall means the model misses it. **Precision:** of the rows the model predicted as a category, the share labeled that category. Low precision means the model uses the category for rows that belong elsewhere.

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

**This run:** the categories that lose the most rows are equipment_tools (about 97), office_general_supplies (about 79), lab_research_medical_supplies (about 52).

### Most common confusions

Rows labeled one category and predicted as another. A pair that appears in both directions is a boundary the model cannot place; it is often unclear in the labels too, so check the label slice above.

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

**This run:** office_general_supplies and equipment_tools are confused in both directions: 30.4% of errors together.

## What the model leans on (SHAP)

Why: to see which inputs drive the predictions, and whether the model relies on different inputs where it fails.

For each row, SHAP splits the model's score for the category it predicted into one push per feature: positive toward that category, negative away from it. The pushes add up to the score. A group's share is its part of the total size of the pushes, averaged over the rows in the column.

Two cautions:

- SHAP shows what the model uses, not whether it helps. A feature can get a large share and still add nothing the others don't.
- Features that carry the same information split the credit. The merchant's short name and the merchant name chunks overlap, so a low share for one does not mean the merchant is unimportant.

| Group | What it is | Code names |
|---|---|---|
| Amount | The charge amount in dollars. | `amount` |
| Item text, 2-4 character chunks | Chunks of the item text, with format words (PCE, EA, GENERAL PURCHASE) removed. Each word gets a space added at both ends (shown as ␣), then is cut into every chunk of 2, 3 and 4 characters: AIR gives ␣A, AI, IR, R␣, ␣AI, AIR, IR␣, ␣AIR and AIR␣. A chunk with ␣ marks the start or end of a word. A product title cut mid-word still matches: MACHI shares chunks with MACHINE. | `ichr_…` |
| Item text, whole words | Whole words of the item text. | `item_…` |
| Merchant category code | The code the card network assigns to the merchant's line of business (`MCC_DESCRIPTION`). | `mcc` |
| Merchant, short name | The merchant, as at most two words of its name (`merchant_norm`). Merchants with few training rows share one value. | `merchant` |
| Merchant name, 2-4 character chunks | Chunks of the full merchant name. Each word gets a space added at both ends (shown as ␣), then is cut into every chunk of 2, 3 and 4 characters: AIR gives ␣A, AI, IR, R␣, ␣AI, AIR, IR␣, ␣AIR and AIR␣. A chunk with ␣ marks the start or end of a word. A product title cut mid-word still matches: MACHI shares chunks with MACHINE. | `mchr_…` |

Columns: **All** rows; **Seen** and **New**, whether the fold's training rows had the merchant; **Right** and **Wrong**, whether the prediction matched the label; **Text** and **Generic**, whether the item text names something beyond the merchant. A group whose share rises in Wrong is one the model relies on more when it errs.

| Group | All | Seen | New | Right | Wrong | Text | Generic |
|---|---|---|---|---|---|---|---|
| Amount | 3.8% | 3.9% | 3.6% | 3.9% | 3.6% | 3.7% | 4.0% |
| Item text, 2-4 character chunks | 22.0% | 25.2% | 11.2% | 21.1% | 26.9% | 34.0% | 5.8% |
| Item text, whole words | 8.4% | 7.9% | 10.2% | 9.2% | 4.1% | 13.2% | 2.0% |
| Merchant category code | 41.3% | 40.2% | 44.7% | 42.4% | 35.0% | 29.9% | 56.6% |
| Merchant, short name | 0.1% | 0.1% | 0.0% | 0.0% | 0.1% | 0.1% | 0.0% |
| Merchant name, 2-4 character chunks | 24.4% | 22.7% | 30.1% | 23.4% | 30.2% | 19.1% | 31.6% |

**This run:** Merchant category code carries the most (41.3%). The largest shift on wrong rows: Merchant category code, 42.4% → 35.0%. The largest shift at new merchants: Item text, 2-4 character chunks, 25.2% → 11.2%.

### Top features

Average push is the average size of the feature's push, in the model's score units (log-odds). Share is its part of all features' total. Two chunks cut from the same word (AIR and ␣AIR) carry nearly the same information and split the credit, so add them up to judge the word.

| Feature | How it's cut | Average push | Share | Code name |
|---|---|---|---|---|
| Merchant category code | one value per code | 4.173 | 41.3% | `mcc` |
| Item text: a word starting with "AIR" | 4-character chunk `␣AIR` | 0.600 | 5.9% | `ichr__AIR` |
| Amount | dollars | 0.388 | 3.8% | `amount` |
| Item text: the word "ROOM" | whole word | 0.373 | 3.7% | `item_room` |
| Item text: the word "CHARGES" | whole word | 0.258 | 2.6% | `item_charges` |
| Item text: "AIR" anywhere in a word | 3-character chunk `AIR` | 0.247 | 2.4% | `ichr_AIR` |
| Merchant name: "AM" anywhere in a word | 2-character chunk `AM` | 0.086 | 0.9% | `mchr_AM` |
| Merchant name: "ER" anywhere in a word | 2-character chunk `ER` | 0.086 | 0.8% | `mchr_ER` |
| Merchant name: a word ending in "S" | 2-character chunk `S␣` | 0.076 | 0.8% | `mchr_S_` |
| Item text: the word "PCE" | whole word | 0.075 | 0.7% | `item_pce` |
| Merchant name: a word starting with "AM" | 3-character chunk `␣AM` | 0.067 | 0.7% | `mchr__AM` |
| Item text: the word "EA" | whole word | 0.065 | 0.6% | `item_ea` |
| Merchant name: a word starting with "A" | 2-character chunk `␣A` | 0.062 | 0.6% | `mchr__A` |
| Merchant name: a word ending in "E" | 2-character chunk `E␣` | 0.043 | 0.4% | `mchr_E_` |
| Item text: a word ending in "E" | 2-character chunk `E␣` | 0.042 | 0.4% | `ichr_E_` |
| Item text: "AR" anywhere in a word | 2-character chunk `AR` | 0.041 | 0.4% | `ichr_AR` |
| Merchant name: a word ending in "N" | 2-character chunk `N␣` | 0.040 | 0.4% | `mchr_N_` |
| Merchant name: a word starting with "C" | 2-character chunk `␣C` | 0.038 | 0.4% | `mchr__C` |
| Item text: the word "GENERAL" | whole word | 0.037 | 0.4% | `item_general` |
| Merchant name: a word starting with "S" | 2-character chunk `␣S` | 0.032 | 0.3% | `mchr__S` |

## What pushed wrong rows wrong

Why: to find the inputs that send the model to the wrong category, which are candidates to clean up or replace.

On the 428 wrong rows, each feature's push toward the predicted (wrong) category minus its push toward the labeled one. Positive means the feature favored the wrong answer. A group used on every row, like the merchant category code, ranks high partly because it is large; compare with its share in the table above. Some of these rows have a wrong label rather than a wrong prediction.

| Group | Mean push toward the wrong category |
|---|---|
| Merchant category code | +1.215 |
| Merchant name, 2-4 character chunks | +0.716 |
| Item text, 2-4 character chunks | +0.370 |
| Item text, whole words | +0.178 |
| Amount | +0.174 |
| Merchant, short name | +0.005 |

| Feature | How it's cut | Mean push | Code name |
|---|---|---|---|
| Merchant category code | one value per code | +1.215 | `mcc` |
| Amount | dollars | +0.174 | `amount` |
| Item text: the word "EA" | whole word | +0.067 | `item_ea` |
| Merchant name: a word starting with "AM" | 3-character chunk `␣AM` | +0.057 | `mchr__AM` |
| Item text: the word "PCE" | whole word | +0.051 | `item_pce` |
| Merchant name: "AM" anywhere in a word | 2-character chunk `AM` | +0.046 | `mchr_AM` |
| Merchant name: "ER" anywhere in a word | 2-character chunk `ER` | +0.045 | `mchr_ER` |
| Item text: the word "CHARGES" | whole word | +0.038 | `item_charges` |
| Item text: a word ending in "E" | 2-character chunk `E␣` | +0.037 | `ichr_E_` |
| Merchant name: a word ending in "S" | 2-character chunk `S␣` | +0.032 | `mchr_S_` |
| Item text: a word starting with "D" | 2-character chunk `␣D` | +0.024 | `ichr__D` |
| Merchant name: "BE" anywhere in a word | 2-character chunk `BE` | +0.023 | `mchr_BE` |
| Merchant name: a word ending in "N" | 2-character chunk `N␣` | +0.023 | `mchr_N_` |
| Item text: a word starting with "S" | 2-character chunk `␣S` | +0.021 | `ichr__S` |
| Merchant name: a word ending in "P" | 2-character chunk `P␣` | +0.021 | `mchr_P_` |

**This run:** Merchant category code pushed wrong rows hardest (+1.215); the top single features are Merchant category code; Amount; Item text: the word "EA".

## Interactions the trees already use

Why: to decide whether to build a feature that combines two inputs, such as amount × item text. If the trees already combine them, the new feature adds little.

A tree asks questions in sequence, so a question asked only inside the branch of an earlier one combines the two features: the item text matters only after the merchant looks like AMAZON, for example. Each split's gain (how much it reduced the model's error) is credited to the pair made of its feature and each feature asked above it in the same tree, summed over the folds' models. A pair within one group, such as item text chunks × item text chunks, combines pieces of the same text.

| Group pair | Share of pair gain |
|---|---|
| Item text, 2-4 character chunks × Merchant name, 2-4 character chunks | 27.0% |
| Item text, 2-4 character chunks × Item text, 2-4 character chunks | 22.3% |
| Merchant name, 2-4 character chunks × Merchant name, 2-4 character chunks | 20.3% |
| Merchant category code × Merchant name, 2-4 character chunks | 9.7% |
| Item text, 2-4 character chunks × Merchant category code | 7.7% |
| Amount × Item text, 2-4 character chunks | 3.3% |
| Amount × Merchant name, 2-4 character chunks | 3.1% |
| Item text, 2-4 character chunks × Item text, whole words | 2.3% |
| Item text, whole words × Merchant name, 2-4 character chunks | 2.3% |
| Item text, whole words × Merchant category code | 0.8% |

**This run:** Item text, 2-4 character chunks × Merchant name, 2-4 character chunks is the pair the trees combine most (27.0%).

### What amount is combined with

Amount has its own table because a feature combining amount with the item text was proposed. Amount takes part in 7.4% of all pair gain.

| Feature | How it's cut | Share of amount's pair gain | Code name |
|---|---|---|---|
| Merchant category code | one value per code | 10.3% | `mcc` |
| Item text: a word starting with "AIR" | 4-character chunk `␣AIR` | 7.7% | `ichr__AIR` |
| Item text: "AIR" anywhere in a word | 3-character chunk `AIR` | 3.8% | `ichr_AIR` |
| Merchant name: a word starting with "A" | 2-character chunk `␣A` | 1.2% | `mchr__A` |
| Merchant name: "AM" anywhere in a word | 2-character chunk `AM` | 1.1% | `mchr_AM` |
| Merchant name: "ER" anywhere in a word | 2-character chunk `ER` | 1.1% | `mchr_ER` |
| Merchant name: a word ending in "S" | 2-character chunk `S␣` | 1.1% | `mchr_S_` |
| Item text: a word ending in "E" | 2-character chunk `E␣` | 1.0% | `ichr_E_` |
| Merchant name: a word starting with "S" | 2-character chunk `␣S` | 1.0% | `mchr__S` |
| Merchant name: "PA" anywhere in a word | 2-character chunk `PA` | 0.9% | `mchr_PA` |
| Merchant name: a word ending in "N" | 2-character chunk `N␣` | 0.9% | `mchr_N_` |
| Item text: the word "ROOM" | whole word | 0.9% | `item_room` |
| Item text: the word "EA" | whole word | 0.8% | `item_ea` |
| Merchant name: a word starting with "C" | 2-character chunk `␣C` | 0.7% | `mchr__C` |
| Item text: a word starting with "C" | 2-character chunk `␣C` | 0.7% | `ichr__C` |
