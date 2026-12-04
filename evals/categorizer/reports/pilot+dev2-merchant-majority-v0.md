# Categorizer report: merchant-majority-v0 on pilot, dev2

## Accuracy

- Overall, re-weighted to the real mix: **80.2% ± 5.1%** (n = 190)
- Labeler self-agreement (ceiling): 63.3% (n = 30)

## Slices

| Slice | Accuracy | n |
|---|---|---|
| new | 69.6% | 47 |
| seen | 81.0% | 143 |
| generic | 84.4% | 90 |
| text | 76.5% | 100 |
| label from the row alone | 81.3% | 183 |
| label needed history | 54.6% | 7 |

## Per category

Every labeled row except `cant_tell`, extras included, unweighted.

| Category | Support | Recall | Precision |
|---|---|---|---|
| airfare_baggage | 20 | 100.0% | 100.0% |
| equipment_tools | 54 | 64.8% | 92.1% |
| ground_transportation | 5 | 80.0% | 100.0% |
| instructional_research_food | 1 | 0.0% | n/a |
| lab_research_medical_supplies | 13 | 69.2% | 100.0% |
| lodging | 12 | 91.7% | 100.0% |
| meals_refreshments | 27 | 100.0% | 96.4% |
| office_general_supplies | 13 | 84.6% | 34.4% |
| other_unclear | 3 | 0.0% | 0.0% |
| registrations_memberships | 12 | 91.7% | 78.6% |
| restricted_items | 1 | 0.0% | n/a |
| services_shipping_fees | 20 | 80.0% | 72.7% |
| software_subscriptions | 2 | 50.0% | 100.0% |
| utilities_facilities | 7 | 71.4% | 62.5% |

## Costly errors

Mistakes where the true category runs rules the predicted one doesn't.

| True | Predicted | Rows | Rules skipped |
|---|---|---|---|
| equipment_tools | office_general_supplies | 17 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-07, OSU-RST-08 |
| other_unclear | registrations_memberships | 3 | OSU-PRH-05, OSU-PRH-11, OSU-RST-15, OSU-TRV-18 |
| lab_research_medical_supplies | utilities_facilities | 2 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| services_shipping_fees | equipment_tools | 2 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| ground_transportation | services_shipping_fees | 1 | OSU-RST-07, OSU-TRV-01, OSU-TRV-02, OSU-TRV-12, OSU-TRV-13, OSU-TRV-15, OSU-TRV-16 |
| lodging | other_unclear | 1 | OSU-TRV-01, OSU-TRV-02, OSU-TRV-05, OSU-TRV-06, OSU-TRV-07, OSU-TRV-08, OSU-TRV-09, OSU-TRV-10, OSU-TRV-11, OSU-TRV-15, OSU-TRV-16 |
| utilities_facilities | services_shipping_fees | 1 | OSU-RST-13, OSU-RST-18 |
| office_general_supplies | meals_refreshments | 1 | OSU-PRH-05, OSU-RST-01, OSU-RST-13, OSU-RST-15 |
| office_general_supplies | services_shipping_fees | 1 | OSU-PRH-05, OSU-RST-01, OSU-RST-13, OSU-RST-15 |
| equipment_tools | utilities_facilities | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08 |
| lab_research_medical_supplies | office_general_supplies | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| services_shipping_fees | other_unclear | 1 | OSU-PRH-03, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17 |
| equipment_tools | services_shipping_fees | 1 | OSU-EQP-01, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| services_shipping_fees | office_general_supplies | 1 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| registrations_memberships | other_unclear | 1 | OSU-PRH-15, OSU-RST-02, OSU-RST-09, OSU-TRV-09 |
| instructional_research_food | office_general_supplies | 1 | OSU-RST-05 |
| utilities_facilities | equipment_tools | 1 | OSU-RST-18 |
| restricted_items | office_general_supplies | 1 | OSU-PRH-23 |
| software_subscriptions | services_shipping_fees | 1 | OSU-RST-18 |
| lab_research_medical_supplies | services_shipping_fees | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |

## Coverage by confidence

| Accept at ≥ | Coverage | Accuracy of accepted | `cant_tell` rows below |
|---|---|---|---|
| 0.0 | 100.0% | 80.2% | 0.0% |
| 0.1 | 99.6% | 80.5% | 0.0% |
| 0.2 | 99.6% | 80.5% | 0.0% |
| 0.3 | 99.6% | 80.5% | 0.0% |
| 0.4 | 99.6% | 80.5% | 0.0% |
| 0.5 | 85.2% | 89.0% | 40.0% |
| 0.6 | 81.0% | 91.6% | 70.0% |
| 0.7 | 78.5% | 92.1% | 70.0% |
| 0.8 | 61.2% | 94.4% | 80.0% |
| 0.9 | 60.6% | 94.4% | 80.0% |

## Labels

- 200 labeled rows: best_guess 59, cant_tell 10, sure 131
- `cant_tell` share: 5.0%
