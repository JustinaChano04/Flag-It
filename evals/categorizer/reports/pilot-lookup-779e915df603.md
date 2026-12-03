# Categorizer report: lookup-779e915df603 on pilot

## Accuracy

- Overall, re-weighted to the real mix: **72.8% ± 8.9%** (n = 97)
- Labeler self-agreement (ceiling): 70.0% (n = 30)

## Slices

| Slice | Accuracy | n |
|---|---|---|
| new | 59.8% | 24 |
| seen | 73.9% | 73 |
| generic | 79.5% | 47 |
| text | 67.1% | 50 |
| label from the row alone | 74.7% | 90 |
| label needed history | 46.5% | 7 |

## Costly errors

Mistakes where the true category runs rules the predicted one doesn't.

| True | Predicted | Rows | Rules skipped |
|---|---|---|---|
| equipment_tools | office_general_supplies | 8 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-07, OSU-RST-08 |
| services_shipping_fees | airfare_baggage | 4 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-02, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| other_unclear | registrations_memberships | 2 | OSU-PRH-05, OSU-PRH-11, OSU-RST-15, OSU-TRV-18 |
| services_shipping_fees | registrations_memberships | 2 | OSU-PRH-03, OSU-PRH-11, OSU-PRH-12, OSU-PRH-16, OSU-PRH-19, OSU-PRH-20, OSU-RST-11, OSU-RST-12, OSU-RST-16, OSU-RST-17, OSU-TRV-18 |
| airfare_baggage | services_shipping_fees | 2 | OSU-TRV-01, OSU-TRV-02, OSU-TRV-03, OSU-TRV-04, OSU-TRV-15, OSU-TRV-16 |
| office_general_supplies | services_shipping_fees | 2 | OSU-PRH-05, OSU-RST-01, OSU-RST-13, OSU-RST-15 |
| ground_transportation | services_shipping_fees | 1 | OSU-RST-07, OSU-TRV-01, OSU-TRV-02, OSU-TRV-12, OSU-TRV-13, OSU-TRV-15, OSU-TRV-16 |
| other_unclear | office_general_supplies | 1 | OSU-PRH-07, OSU-PRH-11, OSU-RST-14, OSU-TRV-18 |
| lodging | other_unclear | 1 | OSU-TRV-01, OSU-TRV-02, OSU-TRV-05, OSU-TRV-06, OSU-TRV-07, OSU-TRV-08, OSU-TRV-09, OSU-TRV-10, OSU-TRV-11, OSU-TRV-15, OSU-TRV-16 |
| utilities_facilities | services_shipping_fees | 1 | OSU-RST-13, OSU-RST-18 |
| lab_research_medical_supplies | utilities_facilities | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| meals_refreshments | office_general_supplies | 1 | OSU-RST-05, OSU-RST-17, OSU-TRV-14 |
| lab_research_medical_supplies | office_general_supplies | 1 | OSU-EQP-01, OSU-PRH-23, OSU-RST-08 |
| equipment_tools | utilities_facilities | 1 | OSU-EQP-01, OSU-PRH-16, OSU-PRH-22, OSU-PRH-23, OSU-RST-01, OSU-RST-07, OSU-RST-08 |
| office_general_supplies | equipment_tools | 1 | OSU-PRH-05, OSU-RST-15 |

## Coverage by confidence

| Accept at ≥ | Coverage | Accuracy of accepted | `cant_tell` rows below |
|---|---|---|---|
| 0.0 | 100.0% | 72.8% | 0.0% |
| 0.1 | 99.6% | 73.1% | 0.0% |
| 0.2 | 99.6% | 73.1% | 0.0% |
| 0.3 | 99.6% | 73.1% | 0.0% |
| 0.4 | 99.6% | 73.1% | 0.0% |
| 0.5 | 99.6% | 73.1% | 0.0% |
| 0.6 | 64.1% | 82.5% | 66.7% |
| 0.7 | 64.1% | 82.5% | 66.7% |
| 0.8 | 22.5% | 78.4% | 100.0% |
| 0.9 | 22.5% | 78.4% | 100.0% |

## Labels

- 100 labeled rows: best_guess 30, cant_tell 3, sure 67
- `cant_tell` share: 3.0%
