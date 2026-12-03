# Categorizer report: claude-opus-5-5-p2-v1.2 on pilot, dev2

## Accuracy

- Overall, re-weighted to the real mix: **88.2% ± 4.8%** (n = 193)
- Labeler self-agreement (ceiling): 70.0% (n = 30)

## Slices

| Slice | Accuracy | n |
|---|---|---|
| new | 89.1% | 48 |
| seen | 88.1% | 145 |
| generic | 86.4% | 93 |
| text | 89.7% | 100 |
| label from the row alone | 90.2% | 183 |
| label needed history | 55.3% | 10 |

## Costly errors

Mistakes where the true category runs rules the predicted one doesn't.

| True | Predicted | Rows | Rules skipped |
|---|---|---|---|
| equipment_tools | office_general_supplies | 3 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-07, OSU-RST-08 |
| equipment_tools | utilities_facilities | 3 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08 |
| equipment_tools | software_subscriptions | 2 | OSU-EQP-01, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| services_shipping_fees | registrations_memberships | 2 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| services_shipping_fees | equipment_tools | 2 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| other_unclear | office_general_supplies | 1 | OSU-PRH-07, OSU-PRH-11, OSU-RST-14, OSU-TRV-18 |
| services_shipping_fees | software_subscriptions | 1 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| office_general_supplies | services_shipping_fees | 1 | OSU-PRH-05, OSU-RST-01, OSU-RST-13, OSU-RST-15 |
| lab_research_medical_supplies | office_general_supplies | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| equipment_tools | instructional_research_food | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| equipment_tools | restricted_items | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| equipment_tools | lab_research_medical_supplies | 1 | OSU-PRH-16, OSU-PRH-22, OSU-RST-01, OSU-RST-07, OSU-RST-13 |
| registrations_memberships | services_shipping_fees | 1 | OSU-PRH-07, OSU-PRH-15, OSU-RST-09, OSU-RST-14, OSU-TRV-09 |
| other_unclear | services_shipping_fees | 1 | OSU-PRH-05, OSU-PRH-07, OSU-RST-14, OSU-RST-15 |
| services_shipping_fees | lab_research_medical_supplies | 1 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |

## Coverage by confidence

| Accept at ≥ | Coverage | Accuracy of accepted | `cant_tell` rows below |
|---|---|---|---|
| 0.0 | 100.0% | 88.2% | 0.0% |
| 0.1 | 100.0% | 88.2% | 0.0% |
| 0.2 | 100.0% | 88.2% | 0.0% |
| 0.3 | 100.0% | 88.2% | 0.0% |
| 0.4 | 96.3% | 89.4% | 100.0% |
| 0.5 | 96.3% | 89.4% | 100.0% |
| 0.6 | 96.3% | 89.4% | 100.0% |
| 0.7 | 47.5% | 98.2% | 100.0% |
| 0.8 | 47.5% | 98.2% | 100.0% |
| 0.9 | 47.5% | 98.2% | 100.0% |

## Labels

- 200 labeled rows: best_guess 59, cant_tell 7, sure 134
- `cant_tell` share: 3.5%
