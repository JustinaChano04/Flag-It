# Categorizer report: claude-haiku-5-5-p2-v1.2 on pilot, dev2

## Accuracy

- Overall, re-weighted to the real mix: **84.2% ± 5.4%** (n = 193)
- Labeler self-agreement (ceiling): 70.0% (n = 30)

## Slices

| Slice | Accuracy | n |
|---|---|---|
| new | 85.7% | 48 |
| seen | 84.0% | 145 |
| generic | 78.9% | 93 |
| text | 88.7% | 100 |
| label from the row alone | 86.7% | 183 |
| label needed history | 41.7% | 10 |

## Costly errors

Mistakes where the true category runs rules the predicted one doesn't.

| True | Predicted | Rows | Rules skipped |
|---|---|---|---|
| equipment_tools | office_general_supplies | 5 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-07, OSU-RST-08 |
| services_shipping_fees | equipment_tools | 4 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| equipment_tools | utilities_facilities | 3 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08 |
| services_shipping_fees | registrations_memberships | 2 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| equipment_tools | lab_research_medical_supplies | 2 | OSU-PRH-16, OSU-PRH-22, OSU-RST-01, OSU-RST-07, OSU-RST-13 |
| services_shipping_fees | lab_research_medical_supplies | 2 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| equipment_tools | software_subscriptions | 2 | OSU-EQP-01, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| other_unclear | office_general_supplies | 1 | OSU-PRH-07, OSU-PRH-11, OSU-RST-14, OSU-TRV-18 |
| utilities_facilities | services_shipping_fees | 1 | OSU-RST-13, OSU-RST-18 |
| office_general_supplies | services_shipping_fees | 1 | OSU-PRH-05, OSU-RST-01, OSU-RST-13, OSU-RST-15 |
| registrations_memberships | other_unclear | 1 | OSU-PRH-15, OSU-RST-02, OSU-RST-09, OSU-TRV-09 |
| lab_research_medical_supplies | office_general_supplies | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| equipment_tools | instructional_research_food | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| office_general_supplies | other_unclear | 1 | OSU-RST-01, OSU-RST-13 |
| equipment_tools | restricted_items | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| registrations_memberships | services_shipping_fees | 1 | OSU-PRH-07, OSU-PRH-15, OSU-RST-09, OSU-RST-14, OSU-TRV-09 |
| other_unclear | services_shipping_fees | 1 | OSU-PRH-05, OSU-PRH-07, OSU-RST-14, OSU-RST-15 |

## Coverage by confidence

| Accept at ≥ | Coverage | Accuracy of accepted | `cant_tell` rows below |
|---|---|---|---|
| 0.0 | 100.0% | 84.2% | 0.0% |
| 0.1 | 100.0% | 84.2% | 0.0% |
| 0.2 | 100.0% | 84.2% | 0.0% |
| 0.3 | 100.0% | 84.2% | 0.0% |
| 0.4 | 93.9% | 88.0% | 100.0% |
| 0.5 | 93.9% | 88.0% | 100.0% |
| 0.6 | 93.9% | 88.0% | 100.0% |
| 0.7 | 40.7% | 98.1% | 100.0% |
| 0.8 | 40.7% | 98.1% | 100.0% |
| 0.9 | 40.7% | 98.1% | 100.0% |

## Labels

- 200 labeled rows: best_guess 59, cant_tell 7, sure 134
- `cant_tell` share: 3.5%
