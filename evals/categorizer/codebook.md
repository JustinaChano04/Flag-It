# Categorizer codebook

**Version:** v1.3. Every label records the version it was made or last checked under.

This page defines what a correct category label is. Labels in `evals/categorizer/` are made against it, and the categorizer is scored against those labels. The design behind it is in `docs/decisions.md` (2026-11-29).

**The question a label answers:** *what was purchased?* Not "was it allowed?" Compliance is judged by the rule checks and the agent, never by the category. A ChatGPT subscription is `software_subscriptions` whether or not the policy allows it.

**Categories don't change in this round.** There are 16, from the rules YAML. A purchase that fits none of them well gets the closest category by a ruling below, and the misfit box is ticked.

## 1. Evidence order

When signals disagree, the higher one wins:

1. Item text that names the product (`25 nmole DNA Oligo`, `Anker USB-C cable`)
2. What the merchant is (from its name, or a web lookup; say so in the note when a lookup decided it)
3. The MCC description
4. Amount, date, and the cardholder's last 10 purchases

An order with several items is labeled by the item with the largest share of the amount. If the shares can't be told, label by the first item and add a note.

## 2. Confidence

| Value | Use it when |
|---|---|
| `sure` | The item text or the merchant settles the category on its own. |
| `best_guess` | The category is likely from the merchant or MCC plus the amount or history, but another one is reasonable. |
| `cant_tell` | Two or more categories are about equally likely. Still enter the most likely category, but it is not scored. |

Don't use `cant_tell` to avoid a hard ruling. If the evidence points one way, it's `best_guess`.

## 3. Other fields

- **Misfit:** tick it when the category is a forced fit (no category describes the purchase). The misfit log is reviewed after labeling.
- **Used history:** tick it when the row alone did not settle the label and the cardholder's last 10 purchases did (evidence tier 4). The score report shows these rows as their own slice, because a categorizer without history can't be expected to get them.
- **Note:** anything odd, and always when a web lookup decided the label.

## 4. Categories

The rule lists come from `applies_to` in the rules YAML: a wrong category drops the rules its true category would add. Rules that apply to every category are not listed. The MCC lists are from `src/flag_it/understand/mcc_to_category.csv`; "low" means the lookup is often wrong there.

Every exclude names the category it goes to instead.

### `airfare_baggage`: Airfare & baggage

- **Rules it adds (beyond the rules for all categories):** OSU-TRV-01 (Travel request approved before purchase); OSU-TRV-02 (Trip number in Works); OSU-TRV-03 (Airfare through the contracted agency); OSU-TRV-04 (Economy class, no luxury options); OSU-TRV-15 (Personal activities combined with business travel); OSU-TRV-16 (No travel for paid individuals).
- **Most common MCCs the lookup sends here:** AMERICAN AIRLINES (6,776 rows, high); AIRLINES  AIR CARRIERS (2,713 rows, high); SOUTHWEST AIRLINES (1,146 rows, high); DELTA (901 rows, high).
- **Definition:** Air travel for university business: what the airline or travel agency charges for the flight itself.
- **Includes:** airline tickets; checked-bag fees; seat and change fees billed by the airline; the ticket part of a travel agency charge.
- **Excludes:** a travel agency's separate booking fee → `services_shipping_fees` (ruling 6); food bought in flight or at the airport → `meals_refreshments`; airport parking → `parking_tolls`; a ride to the airport → `ground_transportation`.

### `lodging`: Lodging

- **Rules it adds (beyond the rules for all categories):** OSU-TRV-01 (Travel request approved before purchase); OSU-TRV-02 (Trip number in Works); OSU-TRV-05 (Lodging prepayment must be refundable); OSU-TRV-06 (Room rate limited to GSA rate); OSU-TRV-07 (No taxes on Oklahoma lodging); OSU-TRV-08 (No personal charges on lodging); OSU-TRV-09 (Combined registration and lodging); OSU-TRV-10 (Late cancellation and no-show fees); OSU-TRV-11 (Rented or leased lodging over five nights); OSU-TRV-15 (Personal activities combined with business travel); OSU-TRV-16 (No travel for paid individuals).
- **Most common MCCs the lookup sends here:** LODGING  HOTELS  MOTELS  RESORTS (1,087 rows, high); HOLIDAY INNS (1,017 rows, high); HAMPTON INNS HOTELS (594 rows, high); MARRIOTT (385 rows, high).
- **Definition:** A place to stay overnight for university travel.
- **Includes:** hotel and motel rooms; short-term rentals (Airbnb, VRBO); room taxes and resort fees on the hotel bill; other charges on the hotel bill such as laundry or pet fees, because OSU-TRV-08 checks them here.
- **Excludes:** meals at the hotel restaurant billed separately → `meals_refreshments`; hotel parking billed separately → `parking_tolls`; a conference registration paid to the hotel → `registrations_memberships` (if room and registration are one charge, label by the larger part and add a note).

### `ground_transportation`: Ground transportation

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-12 (Insurance); OSU-RST-07 (Gasoline and fuel); OSU-RST-17 (Tips); OSU-TRV-01 (Travel request approved before purchase); OSU-TRV-02 (Trip number in Works); OSU-TRV-12 (Rideshare and transportation services); OSU-TRV-13 (Car rental restrictions); OSU-TRV-15 (Personal activities combined with business travel); OSU-TRV-16 (No travel for paid individuals).
- **Most common MCCs the lookup sends here:** TAXICABS/LIMOUSINES (836 rows, high); SERVICE STATIONS (655 rows, medium); TRANSPORTATION SERVICES NOT ELSEWHERE CL (276 rows, high); NATIONAL CAR RENTAL (252 rows, high).
- **Definition:** Getting around on the ground: rides, rental cars, and fuel.
- **Includes:** Uber, Lyft, taxi and shuttle rides, with their tips; car rentals and rental-car damage coverage; fuel, because OSU-RST-07 checks it here; train and bus tickets.
- **Excludes:** parking and tolls → `parking_tolls`; vehicle repairs and maintenance → `services_shipping_fees`; snacks and merchandise bought at a gas station → by what was bought; prepaid or gift cards → `other_unclear` (ruling 14).

### `parking_tolls`: Parking & tolls

- **Rules it adds (beyond the rules for all categories):** OSU-TRV-17 (Parking).
- **Most common MCCs the lookup sends here:** TOLLS  ROAD AND BRIDGE FEES (384 rows, high); AUTOMOBILE PARKING LOTS AND GARAGES (230 rows, high).
- **Definition:** Paying to park or to use a toll road.
- **Includes:** parking garages, lots and meters; airport parking; toll road and bridge fees; parking fines and citations (ruling 20).
- **Excludes:** rental-car fees that include tolls → `ground_transportation`.

### `meals_refreshments`: Meals & refreshments

- **Rules it adds (beyond the rules for all categories):** OSU-RST-05 (Food and drink must follow the food guidelines); OSU-RST-17 (Tips); OSU-TRV-14 (Food, drink and mileage in travel status).
- **Most common MCCs the lookup sends here:** GROCERY STORES  SUPERMARKETS (7,664 rows, low); EATING PLACES  RESTAURANTS (2,860 rows, medium); FAST FOOD RESTAURANTS (2,206 rows, medium); MISC FOOD STORES-SPECIALITY CONVENIENCE (318 rows, medium).
- **Definition:** Food and drink people eat or drink: meals, catering, snacks and refreshments for meetings, events and teams.
- **Includes:** restaurant and fast-food charges (the merchant alone is enough for `sure`); catering and box lunches, with their tips; donuts, pastries and baked goods; groceries, snacks, water and sports drinks for meetings, events or teams; sweeteners, creamer and coffee supplies; grocery or supercenter charges with no item text (`best_guess`).
- **Excludes:** food used as material in a class or study, or fed to research or teaching animals → `instructional_research_food`; dietary supplements (capsules, powders) → `instructional_research_food`; kitchen appliances → `equipment_tools`; restaurant charges on a hotel room bill → `lodging`; liquor-store purchases → `restricted_items`.

### `instructional_research_food`: Instructional / research food

- **Rules it adds (beyond the rules for all categories):** OSU-RST-05 (Food and drink must follow the food guidelines).
- **Most common MCCs the lookup sends here:** none; the lookup never outputs this category.
- **Definition:** Food used as material in a class, an experiment or a study, or fed to research or teaching animals, rather than eaten at a meal or event.
- **Includes:** bulk meat or produce from a producer for a lab or class (Creekstone Farms meat); ingredients for food-science or cooking instruction; dietary supplements bought for a study; feed for research or teaching animals. Use it only when the row points to teaching or research use: the merchant, item text naming a lab, class or study, or a quantity that doesn't fit an event.
- **Excludes:** catering, restaurant food, donuts and baked goods → `meals_refreshments`, even from a merchant that also supplies labs; groceries and drinks with no sign of teaching or research use → `meals_refreshments` (`best_guess`); animal-care supplies that aren't food → `lab_research_medical_supplies`.

### `office_general_supplies`: Office & general supplies

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-05 (Decorations); OSU-RST-01 (Apple products through the University Store); OSU-RST-13 (Space heaters); OSU-RST-15 (Student awards).
- **Most common MCCs the lookup sends here:** BOOK STORES (14,232 rows, low); MISCELLANEOUS AND RETAIL STORES (4,127 rows, low); VARIETY STORES (1,917 rows, low); DISCOUNT STORES (1,806 rows, low).
- **Definition:** Everyday supplies and small items for general work that no more specific category covers.
- **Includes:** paper, pens, books (ruling 19), self-inking stamps, toner, folders and labels; shipping boxes and packing materials; storage bins, bags, cabinets and small furniture, wherever bought; light bulbs; straps, tape and craft materials; logo items you don't wear (mugs, pens); online retail orders with no item text (Amazon `Order Summary`, Walmart.com `GENERAL PURCHASE`), as `cant_tell`.
- **Excludes:** computers, electronics and their accessories (chargers, adapters, Wi-Fi dongles) → `equipment_tools`; tools, parts and hardware (fasteners, bearings, truss plates, servo testers) → `equipment_tools`; lab consumables (coverslips, weigh boats, autoclave tape, sterile containers) and compressed gases → `lab_research_medical_supplies`; hard hats and other safety gear → `clothing_ppe`; food, drink and sweeteners → `meals_refreshments`; custom print jobs (posters, stickers, business cards) → `services_shipping_fees`; trophies, awards and decorations → `other_unclear`.

### `lab_research_medical_supplies`: Lab, research & medical supplies

- **Rules it adds (beyond the rules for all categories):** OSU-EQP-01 (Equipment of $5,000 or more must be reported); OSU-PRH-23 (Weapons and ammunition); OSU-RST-08 (Personal protective equipment).
- **Most common MCCs the lookup sends here:** LAB/MEDICAL/DENTAL/OPHTHALMIC HOSPITAL E (2,267 rows, high); CHEMICALS AND ALLIED PRODUCTS NOT ESLEWH (479 rows, high); DRUGS DRUG PROPRIETARIES AND DRUGGIST S (181 rows, high); MEDICAL AND DENTAL LABORATORIES (172 rows, high).
- **Definition:** Supplies, reagents, organisms and instruments for labs, research, and medical or veterinary care.
- **Includes:** labware and consumables (vials, microplates, coverslips, weigh boats, autoclave tape, sterile containers); reagents, chemicals, antibodies, media, buffers and test kits (diagnostic tests, lactate strips, RIA kits); custom oligos and gene products; cultures and organisms (ATCC); compressed and specialty gases, including cylinder rental; lab instruments and small devices (microscopes, forceps, electrodes); medical and veterinary supplies (anesthesia masks); a lab vendor or lab MCC with generic item text (`best_guess`, ruling 4), including equipment-like items (ruling 24).
- **Excludes:** sequencing, testing and instrument repair or service → `services_shipping_fees`; general tools and shop equipment (3D printers, valves, fittings) → `equipment_tools`; things people wear (lab coats, safety glasses) → `clothing_ppe`; animal feed and food used in a study → `instructional_research_food`.

### `equipment_tools`: Equipment & tools

- **Rules it adds (beyond the rules for all categories):** OSU-EQP-01 (Equipment of $5,000 or more must be reported); OSU-PRH-16 (Multi-year commitments); OSU-PRH-22 (Trade-ins); OSU-PRH-23 (Weapons and ammunition); OSU-RST-01 (Apple products through the University Store); OSU-RST-07 (Gasoline and fuel); OSU-RST-08 (Personal protective equipment); OSU-RST-13 (Space heaters).
- **Most common MCCs the lookup sends here:** HOME SUPPLY WAREHOUSE STORES (3,271 rows, low); INDUSTRIAL SUPPLIES NOT ESLEWHERE CLASSI (2,320 rows, medium); PLUMBING & HEATING EQUIPMENT AND SUPPLIE (1,680 rows, medium); AUTOMOTIVE PARTS  ACCESSORIES STORES (1,652 rows, medium).
- **Definition:** Durable equipment, tools and devices, and the hardware and parts used to build, fix or run things.
- **Includes:** hand and power tools; machines and appliances (3D printers, commercial blenders, fans); computers, peripherals, electronics and their accessories (chargers, adapters, Wi-Fi dongles, battery backups); hardware, fasteners, fittings, valves, tubing and plumbing parts; mechanical and electrical parts (bearings, truss plates, servo testers); vehicle and equipment parts, including small generic charges at auto, turf and farm equipment dealers (`best_guess`, ruling 22); batteries for devices.
- **Excludes:** lab instruments, consumables and equipment from lab vendors → `lab_research_medical_supplies` (ruling 24); paint, flooring, lumber and construction materials → `utilities_facilities`; storage bins and general supplies → `office_general_supplies`; things people wear → `clothing_ppe`; repair or maintenance labor → `services_shipping_fees`; software and device service plans → `software_subscriptions`.

### `clothing_ppe`: Clothing & PPE

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-08 (Employee clothing); OSU-RST-03 (Clothing for students); OSU-RST-08 (Personal protective equipment).
- **Most common MCCs the lookup sends here:** MEN S AND WOMEN S CLOTHING STORES (236 rows, medium); MEN S WOMENS AND CHILDREN S UNIFORMS AND (119 rows, medium); MISCELLENEOUS APPAREL AND ACCESSORY STOR (111 rows, medium); SPORTS APPAREL  RIDING APPAREL STORES (108 rows, medium).
- **Definition:** Things people wear, including protective gear.
- **Includes:** clothing and uniforms; custom-printed or embroidered shirts; embroidery, alterations and repairs, which OSU-PRH-08 names; PPE such as lab coats, safety glasses, work gloves, boots and ice cleats (OSU-RST-08).
- **Excludes:** disposable gloves bought in bulk for experiments → `lab_research_medical_supplies` (check this against OSU-RST-08, which lists gloves as PPE); bags, backpacks and logo items you don't wear (mugs, pens) → `office_general_supplies`.

### `software_subscriptions`: Software & subscriptions

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-16 (Multi-year commitments); OSU-RST-18 (Data plans).
- **Most common MCCs the lookup sends here:** COMPUTER SOFTWARE STORES (2,083 rows, medium); CONTINUITY/SUBSCRIPTION MERCHANTS (794 rows, medium); LARGE DIGITAL GOODS MERCHANT (590 rows, medium); COMPUTER AND DATA PROCESSING SERVICES (546 rows, medium).
- **Definition:** Software, online services, and recurring subscriptions to content.
- **Includes:** software licenses and online tools (ChatGPT, Otter, Airtable, GraphPad); cloud storage and backup; app purchases; newspaper, magazine and journal subscriptions, because OSU-PRH-16 covers subscriptions; data plans for university devices (OSU-RST-18).
- **Excludes:** computers and other hardware → `equipment_tools`; a fee to attend an event bought through a ticketing site (Eventbrite) → `registrations_memberships`; advertising placed in a newspaper → `services_shipping_fees`; phone and internet service → `utilities_facilities`.

### `registrations_memberships`: Registrations & memberships

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-07 (Donations); OSU-PRH-15 (Individual, multi-year and retail club memberships); OSU-RST-02 (Certifications and licenses); OSU-RST-09 (Registration fees); OSU-RST-14 (Sponsorships); OSU-TRV-09 (Combined registration and lodging).
- **Most common MCCs the lookup sends here:** MEMBERSHIP ORGANIZATIONS NOT ELSEWHERE C (1,531 rows, medium); CHARITABLE AND SOCIAL SERVICE ORGANIZATI (1,476 rows, low); SCHOOLS AND EDUCATIONAL SERVICES NOT ELS (751 rows, medium); COLLEGES  UNIVERSITIES  PROFESSIONAL SCH (723 rows, medium).
- **Definition:** Paying to attend, take part in, or belong to something.
- **Includes:** registrations for conferences, workshops, seminars and training; tickets to events attended for work, and booth rentals (OSU-RST-09); professional and institutional memberships (OSU-PRH-15); license, certification and exam fees (OSU-RST-02); sponsorships where OSU receives something in return (OSU-RST-14).
- **Excludes:** a payment to a charity with nothing received in return → `other_unclear`; admissions and entertainment (zoo, bowling, spectator tickets) → `other_unclear`; the hotel part of a combined registration and room charge → see the Lodging card; course textbooks → `office_general_supplies` (ruling 19).

### `services_shipping_fees`: Services, shipping & fees

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-03 (Background checks (international)); OSU-PRH-11 (Household moving expenses); OSU-PRH-12 (Insurance); OSU-PRH-16 (Multi-year commitments); OSU-PRH-19 (Postage stamps); OSU-PRH-20 (Professional services (Title 18)); OSU-RST-02 (Certifications and licenses); OSU-RST-11 (Service providers (non-Title 18)); OSU-RST-12 (Outbound shipping); OSU-RST-16 (Vehicle tag renewals); OSU-RST-17 (Tips); OSU-TRV-18 (Passports).
- **Most common MCCs the lookup sends here:** TRAVEL AGENCIES (2,822 rows, low); BUSINESS SERVICES NOT ELSEWHERE CLASSIFI (1,838 rows, medium); GOVERNMENT SERVICES NOT ELSEWHERE CLASSI (1,424 rows, medium); MISCELLANEOUS PUBLISHING & PRINTING (1,418 rows, medium).
- **Definition:** Paying someone to do something, plus shipping and fees charged on their own.
- **Includes:** print jobs (business cards, envelopes, posters, stickers, signs and banners; rulings 9 and 23); shipping and courier charges (FedEx); advertising (Facebook Ads); vehicle repair, maintenance and detailing; personal and professional services (massage, barber, transcription, video production), which OSU-PRH-20 and OSU-RST-11 check here; installment payments for a service (OSU-PRH-16); sequencing, testing and instrument repair; government and processing fees; travel agency booking fees.
- **Excludes:** goods bought from a service company → by what they are (embroidered caps → `clothing_ppe`, reagent kits → `lab_research_medical_supplies`); the ticket in a travel agency charge → `airfare_baggage`, or `lodging` for a hotel; streaming and online subscriptions → `software_subscriptions`; building repairs, contractors and landscaping → `utilities_facilities`; registrations → `registrations_memberships`.

### `utilities_facilities`: Utilities & facilities

- **Rules it adds (beyond the rules for all categories):** OSU-RST-13 (Space heaters); OSU-RST-18 (Data plans).
- **Most common MCCs the lookup sends here:** UTILITIES-ELEC/GAS/HEAT OIL/SANITARY/WTR (890 rows, medium); CABLE  SATELLITE & OTHER PAY TV/RADIO SE (468 rows, medium); CONSTRUCTION MATERIALS (384 rows, medium); GLASS  PAINT  WALLPAPER STORES (378 rows, medium).
- **Definition:** Running and maintaining buildings and grounds: utility bills, repairs, and building materials.
- **Includes:** electric, gas, water and trash bills; phone, internet and cable service; contractors and building repairs; paint, flooring and construction materials; landscaping and garden supplies; space heaters, because OSU-RST-13 checks them here.
- **Excludes:** compressed gases (nitrogen, CO2) from gas suppliers billed under a utility MCC → `lab_research_medical_supplies`; tools → `equipment_tools`; generic charges at turf and farm equipment dealers → `equipment_tools` (ruling 22).

### `restricted_items`: Restricted items

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-23 (Weapons and ammunition).
- **Most common MCCs the lookup sends here:** GIFT  CARD  NOVELTY  AND SOUVENIR SHOPS (34 rows, high); PACKAGE STORES  BEER  LIQUOR (31 rows, high); JEWELRY STORES-WATCHES  CLOCKES  AND SIL (10 rows, high); PAWN SHOPS (2 rows, high).
- **Definition:** Goods the policy prohibits outright: weapons, ammunition, fireworks, explosives and dangerous chemicals (OSU-PRH-23), and alcohol.
- **Includes:** firearms, archery equipment, slingshots, martial-arts devices, ammunition and fireworks; purchases at a liquor store (the MCC alone is enough for `best_guess`).
- **Excludes:** everything else from gift, novelty, souvenir, jewelry and pawn shops → by what it is: trophies, awards, buckles and nameplates → `other_unclear`; jewelry, mugs, souvenirs and models → `other_unclear`; decorations and costumes → `other_unclear`; fans and other devices → `equipment_tools`. Lab chemicals → `lab_research_medical_supplies`. Alcohol on a restaurant or hotel bill → that bill's category (the receipt check catches it).

### `other_unclear`: Other / unclear

- **Rules it adds (beyond the rules for all categories):** OSU-PRH-05 (Decorations); OSU-PRH-07 (Donations); OSU-PRH-11 (Household moving expenses); OSU-RST-14 (Sponsorships); OSU-RST-15 (Student awards); OSU-TRV-18 (Passports).
- **Most common MCCs the lookup sends here:** ARTIST SUPPLY STORES  CRAFT SHOPS (67 rows, unmapped); LANDSCAPE AND HORTICULTURAL SERVICES (61 rows, unmapped); RECORD SHOPS (59 rows, unmapped); STENOGRAPHIC SERVICES (56 rows, unmapped).
- **Definition:** Purchases you can identify that fit none of the other 15 categories. Not for rows you can't read: those get their most likely category with `cant_tell`.
- **Includes:** trophies, plaques, awards, buckles and nameplates (OSU-RST-15); gifts, jewelry, souvenirs and mementos; decorations, display flowers and plants, rented yard signs (ruling 23), parade and party supplies, and costumes and stage makeup (OSU-PRH-05); admissions and entertainment (zoo, aquarium, bowling, spectator tickets); donations (OSU-PRH-07); passports and visas (OSU-TRV-18).
- **Excludes:** hotels with their own MCC (Swissotel, Bellagio, MainStay) → `lodging`; airlines with their own MCC → `airfare_baggage`; streaming and online subscriptions (YouTube TV) → `software_subscriptions`; paid services (barber, video production, transcription) → `services_shipping_fees`; landscaping and grounds work → `utilities_facilities`; equipment and parts → `equipment_tools`; registrations for events you take part in → `registrations_memberships`.

## 5. Boundary rulings

Each ruling settles a case the definitions leave open. Add one whenever you hesitate on a row. A new or changed ruling bumps the version and is listed in the changelog. The re-review script then lists earlier labels it could affect.

| # | Case | Ruling | Why |
|---|---|---|---|
| 1 | Restaurant or fast food with generic item text (`DOMINO S`, $168) | `meals_refreshments`, `sure` | The merchant settles it. |
| 2 | Grocery store, supercenter or wholesale club with no item text (`SAMS CLUB`, `WM SUPERCENTER`) | `meals_refreshments`, `best_guess` | Most such charges are for meetings; meals runs more rules, so it is the safer default. |
| 3 | Online retail order with no item text (`AMAZON MARK` `Order Summary item`, `WALMART.COM` `GENERAL PURCHASE`) | `office_general_supplies`, `cant_tell`; if the last 10 purchases clearly point to one category, that category with `best_guess` (`WALMART.COM` after a run of food orders → `meals_refreshments`) | Nothing on the row says what was bought. A mixed history or a generic retail MCC (`MISCELLANEOUS AND RETAIL STORES`) does not change the default; the store's name alone never makes it food. |
| 4 | Lab vendor or lab MCC with generic item text (`GENSCRIPT USA`, `EUROFINS GENOMICS`) | `lab_research_medical_supplies`, `best_guess` | Evidence order: the merchant comes next after item text. |
| 5 | Advertising (`FACEBK`, `Facebook Ads`) | `services_shipping_fees`, misfit ticked | No category describes it; it is a paid service. |
| 6 | Travel agency charges | About $50 or less, or `SERVICE FEE` → `services_shipping_fees`; ticket-sized, or names an airline or route → `airfare_baggage`; names a hotel → `lodging` | Booking fees are about $25; tickets are not. |
| 7 | Charitable and social service organizations | Event registration or something received → `registrations_memberships`; nothing received → `other_unclear` | OSU-PRH-07 (donations) runs on both. |
| 8 | Computer and electronics accessories (`Anker USB-C cable`, iPad charger, Wi-Fi adapter) | `equipment_tools` | Devices and their parts stay together, whatever the price. |
| 9 | Custom print jobs (business cards, envelopes, posters, stickers) | `services_shipping_fees` | Paid as a job, whoever prints it. |
| 10 | Compressed and specialty gases, including breathing air and cylinder rental | `lab_research_medical_supplies` | Keeps all gases in one place, even from a welding or hardware supplier. |
| 11 | Storage containers (bins, bags, cabinets) | `office_general_supplies` | Label by the item, not the store. |
| 12 | Sequencing, testing and instrument service from lab companies | `services_shipping_fees` | A service, not a supply. |
| 13 | Supplements and sports nutrition | Capsules and powders → `instructional_research_food`, `best_guess`; drinks, including sports drinks → `meals_refreshments` | Drinks are consumed at events and practices; supplements in bulk point to a study. |
| 14 | Gift cards | `other_unclear`, note who they were for | OSU-RST-06 runs on every category; OSU-PRH-07 runs here. |
| 15 | Plants and flowers | For display or an event → `other_unclear`; for grounds → `utilities_facilities` | Decorations rule (OSU-PRH-05) runs on `other_unclear`. |
| 16 | Admissions and entertainment (zoo, aquarium, bowling, spectator tickets) | `other_unclear` | Not a registration to take part in something. |
| 17 | Liquor store purchases | `restricted_items` | Alcohol is prohibited; see the misfit log. |
| 18 | Bottled water delivery (`EUREKA WATER COMPANY`) | `meals_refreshments` | Drinking water is a refreshment. |
| 19 | Books, including textbooks (`Amazon.com`, book stores) | `office_general_supplies` | No books category; label the same way whatever the use. |
| 20 | Parking fines and citations | `parking_tolls` | OSU-TRV-17 (parking) runs there. |
| 21 | Cleaning and janitorial chemicals (`PHARMACAL RESEARCH`, `Acid Power 30 gallon`) | `lab_research_medical_supplies`; general janitorial and paper supplies (`GRIMSLEYS`, `wholesale janitorial & p`) → `office_general_supplies`, `best_guess` | Chemicals settled from the worksheet row. Mops, trash bags and paper goods are everyday supplies, not equipment. |
| 22 | Vehicle, turf and farm equipment dealers (`FENTON MOTORS`, `PROFESSIONAL TURF`) with no item text or a small generic charge | `equipment_tools`, `best_guess`; item text naming repair or service labor → `services_shipping_fees`; seed, sod or fertilizer → `utilities_facilities` | The dealer mostly sells machines and parts. Identical rows must get the same label. |
| 23 | Sign shops | Signs and banners printed to order → `services_shipping_fees` (ruling 9); rented or decorative yard signs (`SIGN GYPSIES`) → `other_unclear` | A print job is a service; a yard-sign greeting is a decoration (OSU-PRH-05). |
| 24 | Equipment-like items from a scientific vendor or under a lab MCC (`LAB EQUIPMENT`, labware plastics) | `lab_research_medical_supplies` | Evidence order puts the merchant before the MCC. Both categories run OSU-EQP-01, so little rides on this boundary. A general plastics or hardware vendor → by the item. |
| 25 | `AGENT FEE` rows under an airline MCC (`AGENT FEE   8900900653057`, $5 to $10) | `services_shipping_fees`, `sure` | A booking fee, as in ruling 6; the airline MCC is the lookup's mistake. |
| 26 | Tax remittances to a state or foreign revenue department (`SCDOR DORWAY` `SCDOR TAX PAYMENT`, `TN DEPT OF REVENUE`, MCC `TAX PAYMENTS`) | `services_shipping_fees`, `best_guess` | A government payment, filed with its processing fees. Oklahoma sales tax charged on a receipt is OSU-PRH-17, a rule check on any category, not a category. |

### Open questions to rule on during the pilot

| Case | Example | The question |
|---|---|---|
| Body-care products | `VIWO DBA BUTTER`, `CHOCO SCRUB BUNDLE` | Clothing, office, or `other_unclear`? Check whether "scrub" means a garment. |

## 6. Misfit log

Rows ticked as misfits, grouped by what they actually are. Reviewed once after labeling, to decide whether the categories need to change.

| What it is | Rows | Placed in | Notes |
|---|---|---|---|
| Advertising | worksheet | `services_shipping_fees` | Ruling 5. |
| Alcohol | worksheet | `restricted_items` | Only OSU-PRH-23 (weapons) routes here; the alcohol rule OSU-PRH-01 runs on every category, so the label adds nothing for alcohol. |
| Admissions and entertainment | worksheet | `other_unclear` | Ruling 16. |

### Lookup gaps seen while writing the cards

These are errors in the MCC lookup, not category misfits. Fix them in the lookup (plan 33).

- Hotel brand MCCs with no mapping (SWISSOTEL, BELLAGIO, MAINSTAY SUITES, GAYLORD OPRYLAND, TRAVELODGE) fall to `other_unclear`; they are `lodging`.
- Airline brand MCCs with no mapping (AEROLINEAS ARGENTINAS, LAN AIRLINES, ASIANA AIRLINES) fall to `other_unclear`; they are `airfare_baggage`.
- GIFT CARD NOVELTY AND SOUVENIR SHOPS and JEWELRY STORES go to `restricted_items`, but their rows are awards, souvenirs and jewelry (`other_unclear`).

## 7. Changelog

| Version | Date | Change | Labels re-reviewed |
|---|---|---|---|
| v0.1 | 2026-11-29 | Skeleton: evidence order, confidence, category cards with rule lists, open questions. | none yet |
| v0.2 | 2026-11-30 | All 16 cards drafted from the worksheet; rulings 1–17; misfit log and lookup gaps started. | none yet |
| v1.0 | 2026-11-30 | Cards reviewed; rulings 18–21 (bottled water, books, parking fines, cleaning chemicals). Pilot labeling starts. | none yet |
| v1.1 | 2026-11-30 | Restored the rulings table (rulings 1–21 were dropped from the v1.0 file by mistake). Rulings 22–24 (equipment dealers, sign shops, scientific vendors), from the LLM worksheet run. | none yet |
| v1.2 | 2026-12-01 | Ruling 3: history can set the category (`best_guess`), mixed history keeps the default. Ruling 21: general janitorial and paper supplies go to office. Ruling 25: `AGENT FEE`. | pilot, in a consistency pass |
| v1.3 | 2026-12-03 | Ruling 26: tax remittances to revenue departments go to `services_shipping_fees`. | the one dev2 tax row; `rereview` for the `TAX PAYMENTS` MCC |
