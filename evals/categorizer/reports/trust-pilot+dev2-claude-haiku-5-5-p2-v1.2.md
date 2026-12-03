# Trust bar: claude-haiku-5-5-p2-v1.2 on pilot, dev2

**Passes**. The LLM's labels may train a model only if it passes.

- Agreement with your labels (rows you didn't mark `cant_tell`): **84.5%** (n = 193)
- Re-weighted to the real mix: 84.2% ± 5.4%
- Your self-agreement: 70.0% (n = 30); bar = self-agreement − 5.0% = **65.0%**
- Rows you marked `cant_tell`: 7; the LLM did not claim `sure` on 100.0% (needs at least 50%)

## By true category

| Category | Agree | Rows |
|---|---|---|
| airfare_baggage | 20 | 20 |
| equipment_tools | 46 | 60 |
| ground_transportation | 5 | 5 |
| lab_research_medical_supplies | 11 | 12 |
| lodging | 12 | 12 |
| meals_refreshments | 27 | 27 |
| office_general_supplies | 11 | 13 |
| other_unclear | 3 | 5 |
| registrations_memberships | 8 | 10 |
| services_shipping_fees | 15 | 23 |
| software_subscriptions | 1 | 1 |
| utilities_facilities | 4 | 5 |

## Disagreements

| You | LLM | Rows |
|---|---|---|
| equipment_tools | office_general_supplies | 5 |
| services_shipping_fees | equipment_tools | 4 |
| equipment_tools | utilities_facilities | 3 |
| services_shipping_fees | registrations_memberships | 2 |
| equipment_tools | lab_research_medical_supplies | 2 |
| services_shipping_fees | lab_research_medical_supplies | 2 |
| equipment_tools | software_subscriptions | 2 |
| other_unclear | office_general_supplies | 1 |
| utilities_facilities | services_shipping_fees | 1 |
| office_general_supplies | services_shipping_fees | 1 |
| registrations_memberships | other_unclear | 1 |
| lab_research_medical_supplies | office_general_supplies | 1 |
| equipment_tools | instructional_research_food | 1 |
| office_general_supplies | other_unclear | 1 |
| equipment_tools | restricted_items | 1 |
| registrations_memberships | services_shipping_fees | 1 |
| other_unclear | services_shipping_fees | 1 |
