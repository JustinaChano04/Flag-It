# Categorizer report: lookup-779e915df603 on dev2

## Accuracy

- Overall, re-weighted to the real mix: **69.9% ± 8.4%** (n = 96)
- Labeler self-agreement (ceiling): n/a (n = 0)

## Slices

| Slice | Accuracy | n |
|---|---|---|
| new | 72.3% | 24 |
| seen | 69.7% | 72 |
| generic | 82.0% | 46 |
| text | 59.5% | 50 |
| label from the row alone | 71.8% | 93 |
| label needed history | 29.1% | 3 |

## Costly errors

Mistakes where the true category runs rules the predicted one doesn't.

| True | Predicted | Rows | Rules skipped |
|---|---|---|---|
| equipment_tools | office_general_supplies | 13 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-07, OSU-RST-08 |
| lab_research_medical_supplies | office_general_supplies | 2 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| services_shipping_fees | airfare_baggage | 2 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| services_shipping_fees | other_unclear | 1 | OSU-PRH-03, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17 |
| equipment_tools | services_shipping_fees | 1 | OSU-EQP-01, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| lab_research_medical_supplies | utilities_facilities | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| other_unclear | registrations_memberships | 1 | OSU-PRH-05, OSU-PRH-11, OSU-RST-15, OSU-TRV-18 |
| equipment_tools | utilities_facilities | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08 |
| equipment_tools | software_subscriptions | 1 | OSU-EQP-01, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08, OSU-RST-13 |
| registrations_memberships | services_shipping_fees | 1 | OSU-PRH-07, OSU-PRH-15, OSU-RST-09, OSU-RST-14, OSU-TRV-09 |
| other_unclear | services_shipping_fees | 1 | OSU-PRH-05, OSU-PRH-07, OSU-RST-14, OSU-RST-15 |
| lab_research_medical_supplies | services_shipping_fees | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |

## Coverage by confidence

| Accept at ≥ | Coverage | Accuracy of accepted | `cant_tell` rows below |
|---|---|---|---|
| 0.0 | 100.0% | 69.9% | 0.0% |
| 0.1 | 99.6% | 70.2% | 0.0% |
| 0.2 | 99.6% | 70.2% | 0.0% |
| 0.3 | 99.6% | 70.2% | 0.0% |
| 0.4 | 99.6% | 70.2% | 0.0% |
| 0.5 | 99.6% | 70.2% | 0.0% |
| 0.6 | 64.1% | 81.2% | 100.0% |
| 0.7 | 64.1% | 81.2% | 100.0% |
| 0.8 | 22.5% | 89.2% | 100.0% |
| 0.9 | 22.5% | 89.2% | 100.0% |

## Labels

- 100 labeled rows: best_guess 29, cant_tell 4, sure 67
- `cant_tell` share: 4.0%
