# Categorizer report: lgbm-v0 on pilot, dev2

## Accuracy

- Overall, re-weighted to the real mix: **82.3% ± 5.5%** (n = 190)
- Labeler self-agreement (ceiling): 63.3% (n = 30)

## Slices

| Slice | Accuracy | n |
|---|---|---|
| new | 71.8% | 47 |
| seen | 83.1% | 143 |
| generic | 80.6% | 90 |
| text | 83.7% | 100 |
| label from the row alone | 84.0% | 183 |
| label needed history | 44.4% | 7 |

## Per category

Every labeled row except `cant_tell`, extras included, unweighted.

| Category | Support | Recall | Precision |
|---|---|---|---|
| airfare_baggage | 20 | 90.0% | 100.0% |
| equipment_tools | 54 | 79.6% | 79.6% |
| ground_transportation | 5 | 40.0% | 66.7% |
| instructional_research_food | 1 | 0.0% | 0.0% |
| lab_research_medical_supplies | 13 | 61.5% | 72.7% |
| lodging | 12 | 100.0% | 100.0% |
| meals_refreshments | 27 | 100.0% | 96.4% |
| office_general_supplies | 13 | 61.5% | 57.1% |
| other_unclear | 3 | 66.7% | 66.7% |
| registrations_memberships | 12 | 83.3% | 90.9% |
| restricted_items | 1 | 0.0% | n/a |
| services_shipping_fees | 20 | 85.0% | 65.4% |
| software_subscriptions | 2 | 50.0% | 100.0% |
| utilities_facilities | 7 | 71.4% | 62.5% |

## Costly errors

Mistakes where the true category runs rules the predicted one doesn't.

| True | Predicted | Rows | Rules skipped |
|---|---|---|---|
| equipment_tools | office_general_supplies | 4 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-07, OSU-RST-08 |
| office_general_supplies | equipment_tools | 3 | OSU-PRH-05, OSU-RST-15 |
| services_shipping_fees | equipment_tools | 3 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| airfare_baggage | services_shipping_fees | 2 | OSU-TRV-01, OSU-TRV-02, OSU-TRV-03, OSU-TRV-04, OSU-TRV-15, OSU-TRV-16 |
| equipment_tools | utilities_facilities | 2 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08 |
| equipment_tools | lab_research_medical_supplies | 2 | OSU-PRH-16, OSU-PRH-22, OSU-RST-01, OSU-RST-07, OSU-RST-13 |
| other_unclear | registrations_memberships | 1 | OSU-PRH-05, OSU-PRH-11, OSU-RST-15, OSU-TRV-18 |
| ground_transportation | services_shipping_fees | 1 | OSU-RST-07, OSU-TRV-01, OSU-TRV-02, OSU-TRV-12, OSU-TRV-13, OSU-TRV-15, OSU-TRV-16 |
| utilities_facilities | services_shipping_fees | 1 | OSU-RST-13, OSU-RST-18 |
| registrations_memberships | services_shipping_fees | 1 | OSU-PRH-07, OSU-PRH-15, OSU-RST-09, OSU-RST-14, OSU-TRV-09 |
| office_general_supplies | meals_refreshments | 1 | OSU-PRH-05, OSU-RST-01, OSU-RST-13, OSU-RST-15 |
| office_general_supplies | services_shipping_fees | 1 | OSU-PRH-05, OSU-RST-01, OSU-RST-13, OSU-RST-15 |
| ground_transportation | office_general_supplies | 1 | OSU-PRH-12, OSU-RST-07, OSU-RST-17, OSU-TRV-01, OSU-TRV-02, OSU-TRV-12, OSU-TRV-13, OSU-TRV-15, OSU-TRV-16 |
| ground_transportation | instructional_research_food | 1 | OSU-PRH-12, OSU-RST-07, OSU-RST-17, OSU-TRV-01, OSU-TRV-02, OSU-TRV-12, OSU-TRV-13, OSU-TRV-15, OSU-TRV-16 |
| equipment_tools | services_shipping_fees | 1 | OSU-EQP-01, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| lab_research_medical_supplies | utilities_facilities | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| equipment_tools | other_unclear | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| instructional_research_food | equipment_tools | 1 | OSU-RST-05 |
| utilities_facilities | equipment_tools | 1 | OSU-RST-18 |
| restricted_items | office_general_supplies | 1 | OSU-PRH-23 |
| equipment_tools | ground_transportation | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-08, OSU-RST-13 |
| software_subscriptions | services_shipping_fees | 1 | OSU-RST-18 |
| registrations_memberships | lab_research_medical_supplies | 1 | OSU-PRH-07, OSU-PRH-15, OSU-RST-02, OSU-RST-09, OSU-RST-14, OSU-TRV-09 |
| lab_research_medical_supplies | services_shipping_fees | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |

## Coverage by confidence

| Accept at ≥ | Coverage | Accuracy of accepted | `cant_tell` rows below |
|---|---|---|---|
| 0.0 | 100.0% | 82.3% | 0.0% |
| 0.1 | 100.0% | 82.3% | 0.0% |
| 0.2 | 100.0% | 82.3% | 0.0% |
| 0.3 | 100.0% | 82.3% | 0.0% |
| 0.4 | 99.5% | 82.7% | 20.0% |
| 0.5 | 96.7% | 84.1% | 30.0% |
| 0.6 | 90.2% | 85.9% | 60.0% |
| 0.7 | 84.7% | 88.4% | 60.0% |
| 0.8 | 76.4% | 90.1% | 70.0% |
| 0.9 | 75.4% | 90.3% | 90.0% |

## Labels

- 200 labeled rows: best_guess 59, cant_tell 10, sure 131
- `cant_tell` share: 5.0%
