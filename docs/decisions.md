# Decisions

This is a log of decisions that change the code or the tech stack. Each entry says what was decided, why, and what was rejected.

How to add an entry:

- Put the newest entry at the top.
- Keep each entry to a few lines.
- If a later decision changes an earlier one, say so in both entries.

## 2026-12-18: Normalizer version 3: card-processor prefixes without "*"

- **Decided:**
  - `NORMALIZER_VERSION` 3 strips a card processor's descriptor when the OSU export has dropped the `*` after it (`SQ *CAFE` arrives as `SQ  CAFE`): `SQ TST PP PAYPAL SP FSP WPY CKE SPO PAR EB` followed by `*` or spaces, `IN` and `PY` only before `*` or two spaces (`IN N OUT BURGER` is a name), `GOOGLE` only before `*` (`GOOGLE ADS` is Google), and a leading `WWW.`. It also collapses `JOURNYHSE` plus the traveler's surname to one agency, joins a lost possessive (`DOMINO S` → `DOMINOS`), and drops `COM`/`ORG`/`NET` words. `split_processor` is public, for features that read the name without the descriptor.
  - Written on the plan 33 branch as version 2 (its 2026-12-10 entry has the numbers: `merchant_norm` values 16,552 → 15,776, rows still starting with a processor token 14,955 → 48). Renumbered to 3 because version 2 is the 2026-12-02 `item_descr` change.
  - The 2026-11-16 known gap (results keyed without the normalizer version) does not bite this bump: the stored category reads only the MCC, and the anomaly score only the cardholder's amounts. The agent's merchant-history tool and receipt matching read `merchant_norm` live, so reload a development database that holds older rows.
- **Why:** v1's prefix rule, ported from the Oklahoma notebook, never fired on the OSU export, so 6.7% of rows had a `merchant_norm` of processor plus one word and unrelated merchants collided (`SQ THE`: 36 names, 18 MCCs). That corrupts merchant history for the agent and the categorizer's merchant features.
- **Rejected:** Keeping both changes under version 2: two normalizers would write rows under the same key.

## 2026-12-14: Categorizer parked at `lgbm-v0+merchant_text+item_text+item_embed+cardholder_mcc`

- **Decided:**
  - **Current version:** `lgbm-v0+merchant_text+item_text+item_embed+cardholder_mcc`, 87.8% agreement with Haiku on the temporal folds (v0: 81.7%).
  - **Dev check (human labels, pilot + dev2, 190 rows, population-weighted):** v0 83.4% ± 5.5, + n-grams 86.9%, + `item_embed` 85.1%, + `cardholder_mcc` 86.5% ± 5.1. Same rows: Haiku 84.2%, Sonnet 87.9%, Opus 88.2%. Exact McNemar per step: n-grams 6 rows only the reference right vs 11 only the variant (p = 0.33); `item_embed` 8 vs 5 (p = 0.58); `cardholder_mcc` 2 vs 5 (p = 0.45); v0 to the current version 6 vs 11 (p = 0.33). v0 was 82.3% before normalizer v3.
  - **Reading:** the model matches or beats its teacher on human labels, but 190 rows resolve none of the steps. `item_embed` points the wrong way on dev, and on AMAZON in particular (6 of its 13 changed rows: 2 fixed, 4 broken), against 65 vs 31 on the temporal folds. Too few rows to overturn the cv result; consistent with the embedding learning Haiku's AMAZON habits where the codebook defaults unclear orders to office supplies. Recheck once more AMAZON and office / equipment / lab rows are hand-labeled.
  - **Why park:** gains per feature block are shrinking (+3.3, +1.4, +1.4), the model already agrees with Haiku more than Haiku agrees with people, and dev cannot see a 2-point change. The next gains need labels: a codebook ruling on the office / equipment / lab boundary, more human dev labels, then possibly a Sonnet relabel of training rows.
  - **Left open in plan 33:** the one-time test score waits for the test set to be labeled; the learning curve has not been rerun with the kept blocks; `cardholder_items` (earlier item descriptions) and LightGBM tuning wait for the label work.
- **Rejected:** more feature blocks now. Their gains would be measured against Haiku, and the history blocks in particular may learn how Haiku used the cardholder's charges rather than the true category.


## 2026-12-11: `cardholder_mcc` block: what the cardholder usually buys

- **Decided:**
  - **The block:** for each charge, the share of the cardholder's last `history_size` (10) charges on earlier dates in each MCC lookup category (`chist_<category>`, 15 columns), and how many there were (`chist_n`). Labeled or not, all 197k keyed rows; no labels are read, and each row's values depend only on earlier charges, so they are computed once (`cardholder_history`) and are the same in every fold. 1.4% of rows have no earlier charge (missing shares). The window is the one the LLM labeler saw: Haiku labeled each training row with the cardholder's 10 previous charges in its prompt, and the model could not see them.
  - **Why the cardholder and not the merchant:** `merchant_profile` failed because a merchant new to the labels was usually new to the data. A cardholder almost never is: 90% of labeled rows have 10+ earlier charges by the same cardholder. The export has no department (`AGENCYNAME` is OSU on every row), so the cardholder is the only signal of who is buying.
  - **Measured against `merchant_text+item_text+item_embed`:** temporal +1.4 points [+0.4, +2.3], 86.4% → 87.8%; log-loss −0.035 [−0.062, −0.009]. Merchants new to the fold +3.2 [+0.8, +5.5]; seen +0.8 [−0.1, +1.9]; merchants with under 20 labeled rows +1.7 [+0.5, +2.9]. Unlike `item_embed`, the gain is spread out: AMAZON 63.6% → 67.9% (23 rows only the variant right, 8 only the reference, p = 0.011), other merchants 87.7% → 88.8% (53 vs 29, p = 0.011), rows labeled office, equipment or lab 77.8% → 80.5%. Grouped +0.9 [+0.4, +1.6]; the block reads no label and no row after the charge, so grouped folds do not overstate it.
  - **Caveat:** Haiku saw these same charges, so part of the gain may be the model learning how Haiku used the history. Whether the human labels agree needs a larger dev set.
- **Rejected:**
  - The cardholder's earlier labels (target encoding): only 250 cardholders have 5+ labels, and it would need out-of-fold values.
  - A raw list of the last 10 MCCs: a tree needs the same columns on every row, so the list is summarized as shares.
  - The cardholder's earlier item descriptions (embedding probabilities averaged over the last 10): likely stronger for AMAZON, where 45% of the cardholder's last 10 charges are also AMAZON and their MCC says nothing; left for a separate block because it reuses the label-trained logistic regression on past rows.

## 2026-12-11: `item_embed` block: sentence embedding of the item text, stacked through a logistic regression

- **Decided:**
  - **Model:** `sentence-transformers/all-MiniLM-L6-v2` (384 numbers per text, CPU, local copy; `train.embed_model`). It needs the new `embed` extra. Vectors are computed once before training from the cleaned item text (`item_text`, format words removed), since each reads only its own row.
  - **How it reaches LightGBM:** a logistic regression on the vector gives one probability per category (`iemb_<category>`), about 15 columns instead of 384 raw ones a tree splits one at a time. It learns from the labels, so each training row's probabilities come from a copy fit on the other 4 of 5 random inner folds of that fold's training rows (out-of-fold); other rows get the copy fit on every training row. Blank or generic text is missing (43% of training rows).
  - **`embed_c: 10`:** logistic regression alone, 5-fold, on the 2,605 training rows with text: C = 1 73.8%, 10 76.3%, 100 74.5% (AMAZON 70.5%, 70.2%, 64.5%). C was picked on all training labels, so the comparison below slightly favors the block.
  - **Measured against `merchant_text+item_text`:** temporal +1.4 points [−0.7, +3.8], 85.0% → 86.4%; log-loss −0.057 [−0.112, −0.010]. Rows with real item text +2.6 (83.1% → 85.7%), generic rows −0.5. Merchants seen by the fold +2.1 [−0.4, +4.8]; new −0.9 [−2.9, +1.0], log-loss −0.059 [−0.112, −0.009]. AMAZON (unweighted) 53.9% → 63.6%: 65 rows only the variant right, 31 only the reference (exact McNemar p = 0.0007). Office ↔ equipment confusions 126 → 91. Grouped +3.0 [+0.3, +6.4]; the block reads no history, so grouped folds do not overstate it. The merchant bootstrap is wide because the gain sits mostly in one merchant.
- **Why:** AMAZON was 38% of errors at 54%, and character n-grams match spelling, not meaning: they cannot tell that toner is an office supply.
- **Rejected:**
  - All 384 vector columns, or a PCA cut: no single column means anything, and about 4,500 rows are too few for trees to piece them together.
  - Fitting the logistic regression on the training rows and predicting the same rows: its probabilities would be near perfect there and weaker on new rows, so LightGBM would over-trust them.
  - Time-ordered inner folds (earlier quarters only): consistent with the outer folds, but leaves the first quarter without values; random inner folds cannot leak into the validation quarter, which the outer split already holds out.
  - A fastText model trained on the ~34k AMAZON titles: still a candidate if the pretrained model's grasp of truncated, upper-case titles proves the limit.
  - Multithreaded torch: with `lightgbm` imported first it segfaults on macOS (two OpenMP runtimes); `embed_texts` sets one thread.

## 2026-12-10: Normalizer v3 (processor prefixes without "*"); `train explain` for errors, SHAP and interactions; item n-grams kept, merchant profile not

- **Decided:**
  - **`NORMALIZER_VERSION` 3.** (Written on this branch as 2 and renumbered when it merged, because 2 is the 2026-12-02 `item_descr` change; see 2026-12-18. The merchant cleanup is the same code.) The OSU export has no `*` in any merchant name (`SQ *CAFE` arrives as `SQ  CAFE`), so v1's prefix rule, ported from the Oklahoma notebook, never fired: 6.7% of rows (7.1% of labeled rows) had a `merchant_norm` of processor plus one word, and unrelated merchants collided (`SQ THE`: 36 names, 18 MCCs). v2 strips `SQ TST PP PAYPAL SP FSP WPY CKE SPO PAR EB` followed by `*` or spaces, `IN` and `PY` only before `*` or two spaces (`IN N OUT BURGER` is a name), `GOOGLE` only before `*` (`GOOGLE ADS` is Google), and a leading `WWW.`. It also collapses `JOURNYHSE` + traveler surname (822 names) to one agency, joins a lost possessive (`DOMINO S` → `DOMINOS`), and drops `COM`/`ORG`/`NET` words. `merchant_norm` values: 16,552 → 15,776; rows still starting with a processor token: 14,955 → 48. `split_processor` returns the descriptor for a later `processor` feature. `merchant_text` uses the same split.
  - **Measured effect, temporal folds, v3 minus v1:** v0 −0.2 points [−0.6, +0.1]; `merchant_text` −0.1 [−0.6, +0.4], and −2.7 [−7.4, +0.3] on the 223 rows the fix touched. The fix is for correct grouping, not accuracy: most touched rows are at small merchants that stay in the rare bucket, and the descriptor itself carried signal (all 29 labeled `TST` rows are meals) that the n-grams lost. 2026-12-09's ranking holds under v3: `merchant_text` +1.3 [+0.1, +2.4]; both name blocks +1.3 [+0.3, +2.4].
  - **The 2026-11-16 known gap** (results keyed without the normalizer version) does not bite this bump: the stored category result reads only the MCC lookup, and the anomaly score only the cardholder's amounts. The agent's merchant-history query compares `merchant_norm` live, so a development database with v1 rows should be reloaded. The gap stays open for a change that does feed a stored result.
  - **`train explain lgbm <variant>`** writes `reports/explain-<version>.md` on the temporal folds: accuracy and share of errors by slice, per-category recall and precision, top confusions, LightGBM TreeSHAP (`pred_contrib`) by feature group and slice, each wrong row's SHAP for the predicted minus the labeled category, and split-gain interactions along tree paths (the xgbfir measure). Per-row output goes to `exports/explain/`.
  - **What v0's report shows:** AMAZON is 41% of errors at 46% accuracy. Office ↔ equipment ↔ lab supplies is 46% of errors, 70% of it at AMAZON. MCC carries 57% of SHAP; `merchant` 6% (only 124 merchants get their own level); item words 27%, led by format tokens (`pce` is AMAZON's line format, `ea`, `general`, `nmb`) rather than product words. Amount and those tokens push wrong rows wrong most. Amount × item words is already the largest interaction (42% of pair gain), so an explicit description × amount feature is not built. Labels Haiku marked best guess are 60% of errors.
  - **`item_text` is kept, with `merchant_text`:** character 2–4-grams of the item text (letters only, `generic_items` and `unit_words` removed; 1,000 terms), for the AMAZON titles cut mid-word that the word vocabulary misses. Temporal: `item_text` alone +2.0 points [+0.1, +4.4]; with `merchant_text` +3.3 [+1.4, +5.4] against v0 (81.7% → 85.0%), +2.1 [+0.6, +3.6] over `merchant_text` alone, +2.6 [+0.2, +5.2] on merchants new to the fold, +6.8 [+2.9, +8.8] on rows labeled office, equipment or lab supplies. AMAZON rows: 74 only the variant right, 44 only v0 right (exact McNemar p = 0.007). Grouped: +3.7 [+0.3, +8.0]. Dev: 11 rows only the variant right, 6 only v0 right (p = 0.33). Amount's SHAP share falls from 9% to 4%. AMAZON is still the largest source of errors, and office ↔ equipment is still the top confusion.
  - **`merchant_profile` is not kept:** per merchant, from every prepared row (labeled or not) dated on or before the fold's last training row: charge count, entropy of the first item word, share of distinct item texts, share blank, spread of log amount. On the 57 merchants with 10+ labels, first-word entropy tracks labeled category entropy (Spearman +0.45, p = 0.0004); merchants whose text is always blank (HOBBY LOBBY) are the misses. Against `merchant_text+item_text`, temporal: −0.3 points [−0.8, +0.1]; merchants new to the fold −0.9 [−2.5, +0.8]; log-loss on seen merchants −0.009 [−0.015, −0.001]. Grouped: +1.1 [+0.0, +2.4], but grouped folds mix dates, so their profiles read the whole period, including the predicted rows: 85% of grouped validation rows have 10+ history rows, against 29% of temporal rows at merchants new to the fold. A merchant new to the labels is usually new to the data, so the profile is missing where it was meant to help. The block stays in `features.BLOCKS` as a measured option. **Grouped folds overstate any feature that reads history**; judge those on temporal folds only.
- **Why:** Every merchant-level feature planned next (profile, entropy, graph embeddings) groups by `merchant_norm`, so it had to be right first. SHAP and error slices say where accuracy is lost before more features are built; `cv` still decides whether a feature helps.
- **Rejected:**
  - Keeping v1 because accuracy did not move: v1 merged unrelated merchants and split one agency 822 ways, which would corrupt any per-merchant feature.
  - The `shap` package: LightGBM's `pred_contrib` gives the same TreeSHAP values with no new dependency. SHAP interaction values (15 categories × about 1,100 features) were replaced by tree-path interaction gain.
  - Merging names that differ only by spaces (`BEST BUY` / `BESTBUY`, 51 pairs): needs a table of known names, not a rule; small.

## 2026-12-09: Categorizer features ranked on cross-validation; LightGBM gets L2; full merchant name kept as character n-grams

Numbers below are under normalizer v1; 2026-12-10 reruns them under v3.

- **Decided:**
  - **Cross-validation ranks feature variants** (`train cv`) on the Haiku training labels, in two schemes. `temporal` is the main number: 3 expanding folds, each training on every quarter before one of 2024-Q2, Q3, Q4 and validating on it (about 2,000, 2,950 and 3,800 training rows), run once because the folds are fixed. `grouped` splits 5 folds by merchant (× 3 reshuffles) as the new-merchant check. A variant's difference from the reference is paired, with a 95% interval from resampling merchants. Dev then gets one paired McNemar check (`train pair`). This changes the 2026-12-03 entry, which made every choice on dev and rejected tuning on Haiku labels: about 190 dev rows can't see gains of 1–3 points (a 3-point gap needs roughly 500–1,300 paired rows).
  - **`reg_lambda: 1.0`** for LightGBM. Without L2 on leaf values, 6 of 15 v0 cross-validation fits diverged (raw scores near ±50,000) and collapsed to one class. The saved v0 (dev 82.3%) trained all 300 rounds; its dev report predates this setting.
  - **Feature blocks** are switched on by name (`--blocks`), and the model version names them (`lgbm-v0+merchant_text`).
  - **`merchant_text` is kept:** character 2–4-grams of the full `MERCHANT` (processor prefix, digits and punctuation removed; 500 terms). Temporal: +1.1 points [−0.1, +2.2] overall, +2.0 [+0.3, +3.7] on merchants with under 20 labeled rows, +0.5 [−2.1, +3.0] on merchants new to the fold. Grouped, merchants under 20 rows: +0.1 [−1.2, +1.2]. Dev: 11 rows only v0 right, 10 only the variant right (p = 1.0), as expected at this size.
  - **`merchant_words` is not kept:** whole words of the full merchant name (300 terms). Temporal: −0.1 [−0.8, +0.6]; grouped, merchants under 20 rows: +0.3 [−0.4, +1.1]. With `merchant_text` it gives +1.5 [+0.2, +2.7] against v0, but only +0.4 [−0.2, +0.8] over `merchant_text` alone. The block stays in `features.BLOCKS` as a measured option.
  - **Cross-validation reports** show each scheme's folds, and slices for merchants the fold's model saw or didn't and for merchants with fewer than 20 labeled rows (`train.cv.small_merchant_rows`). Folds run in parallel (`train.cv.n_jobs`).
- **Why:** Both name blocks recover merchant identity for small merchants. Neither helps new merchants: most of the useful vocabulary is brand names (ADOBE, AIRGAS, CHIPOTLE), which say nothing about a merchant never seen in training, and descriptive words (BAKERY, PRINTING, PARTS) are each shared by too few merchants to learn from 4,551 rows. Helping new merchants needs information from outside the labels, such as unlabeled card history or pretrained text knowledge.
- **Rejected:**
  - Judging the block on dev alone: the dev difference is within noise either way.
  - Random stratified folds as the main number (used for the first runs that day): a model could learn a merchant from its later rows and predict its earlier ones. They put `merchant_text` at +1.5 [+0.9, +2.3]; temporal folds give +1.1.
  - Keeping both name blocks: +0.4 points [−0.2, +0.8] over `merchant_text` alone (temporal), within noise, for 300 more columns.
  - Reading the grouped number as-is: a held-out AMAZON fold is not a realistic new merchant. Grouped results should be read on merchants with fewer than 20 rows.

## 2026-12-03: The agent judges every llm check, and intent checks pass unless there is a sign

- **Decided:**
  - The agent judges every `llm` check that applies to the transaction's category, as `contracts.md` step 7 already says. A check's `screen` stays a hint shown to the agent, not a filter that drops the check.
  - Checks about intent (who a purchase was for, or why) report `unclear` only when the item text, merchant, receipt or purpose gives a sign of the problem and nothing explains it. "Not stated" alone is not a sign. Reworded: OSU-GEN-06a, OSU-PRH-10b, OSU-PRH-18a, OSU-PRH-20b, OSU-RST-10b, OSU-RST-11a, OSU-TRV-12b.
- **Why:** Intent can't be seen in a transaction, and the public data has no business purpose or receipt. Worded as "unclear when the recipient or purpose is not stated", these checks matched almost every transaction and would have sent most of them to review. The agent runs once per transaction whatever the number of checks, so dropping checks saves tokens but not calls, and a keyword list misses wording the agent understands (abbreviations, truncated text).
- **Rejected:**
  - Keyword screens that drop a check before the agent sees it: silent misses, and lists to maintain. Revisit if a labeled sample shows the agent losing accuracy with many checks per call, or cost at full volume is too high.
  - Requiring a business purpose or receipt for these checks, so they don't run on public data: once they pass by default they no longer flood review, and they still catch signs in the item text, such as `GIFT BASKET`.
- **Not changed yet:** OSU-PRH-08a, OSU-RST-03b (clothing kept by employees is common, so `unclear` on any clothing may be right), OSU-PRH-15c (memberships), OSU-PRH-23b (dangerous chemicals; stays cautious until Policy 1-1301 is ingested). A rule that intent checks never return `violation` without explicit evidence needs a field in the rules schema and a guardrail in the agent, so it is a separate change.


## 2026-12-03: Trained categorizer: Haiku training labels, dev for decisions, LightGBM on the original columns first

- **Decided:**
  - **Training labels:** 5,000 Haiku labels (`claude-haiku-5-5`, prompt p2, codebook v1.3) from one run. `cant_tell` rows (449) are dropped; `sure` has weight 1.0 and `best_guess` 0.6, leaving 4,551 rows.
  - **Merchant key:** intake's `merchant_norm`, unchanged, so training, the `seen` slice and production group merchants the same way. Plan 33 measures how often its two-word truncation merges merchants with different usual categories.
  - **Validation:** every model choice is made on the human dev labels (pilot+dev2, about 200 rows). Test part 1 is scored once per final candidate.
  - **Comparison ladder:** the MCC lookup, then the merchant's most common training category falling back to the lookup, then LightGBM. Each must beat the one before it on dev.
  - **LightGBM v0** uses the original columns only: MCC description, `merchant_norm` (rare values bucketed), amount, and TF-IDF words of the item text fit on train. The lookup's category and confidence, a merchant label prior and cardholder history are added later, one at a time, each kept only if dev improves.
  - **Rare categories:** all 16 kept without weighting; reports add per-category recall. `restricted_items` has 2 training labels and `instructional_research_food` 24.
  - **Circularity:** about 35 test labels were changed on Claude's judgment during review (`j:` in the note). Test reports give accuracy with and without them; the headline includes them.
  - **Split of work:** the user writes the baseline, the features and the model; Claude builds the label frame, artifacts, CLI and scoring changes.
  - This changes the 2026-11-29 entry: weak-label rules and the 10k/20k label steps wait for the 5k learning curve.
- **Why:** Dropping `cant_tell` follows the 2026-11-29 rule that rows the LLM is unsure about stay out of training. Dev labels are human and later in time than train, like production. Starting from the original columns gives a reference that each added feature must beat, so the lookup earns its place by a measured gain, not by argument.
- **Rejected:**
  - Sonnet or repeated Haiku runs for training labels: more cost for gains mostly on systematic errors a re-run repeats.
  - A held-out slice of Haiku labels for tuning: it measures agreement with Haiku, not with the human labels.
  - The lookup's columns in v0: they are a function of the MCC, and their value (about 13% of labeled dev and test rows have an MCC with fewer than 5 training labels) should be measured.
  - Class weights or merging rare categories: 2 examples can't be learned, and merging hides categories that run rules.
  - Excluding the `j:` rows outright: drops about 15% of test part 1.

## 2026-12-02: The judge sees the item description; the Anthropic adapter no longer forces a tool

- **Decided:**
  - `item_descr` is carried from the raw row into `NormalizedTransaction` (optional, only trimmed) and so into the snapshot and the agent's view, fenced like the other untrusted text. Contract 1.3.0, `NORMALIZER_VERSION` 2, migration 0005. Rows from normalizer version 1 have it empty; nothing re-normalizes them, so reload the data to fill it.
  - The system prompt says item text comes from the merchant's payment processor and that a placeholder (`GENERAL PURCHASE`, `MISC`, a test value) or a repeat of the merchant or category means no description.
  - The Anthropic adapter never sends a forced `tool_choice`: Claude Sonnet 5.5, Opus 5.5 and Fable 5.1+ reject it with a 400, which ended every run that reached `max_tool_calls` as a permanent error. At the cap, the loop now appends "answer now by calling `submit_verdicts`" to the tool results (kept in the history), and a reply without an answer still gets the loop's one retry. `force_tool` stays in `LlmClient` for providers that support it. Changes the 2026-11-19 entry.
  - The 2026-11-16 known gap (results keyed without the normalizer version) does not affect this bump: the categorizer and the anomaly detector don't read `item_descr`, and no code re-normalizes a transaction. It still has to be fixed before a bump that changes a field they read.
- **Why:** Without a receipt, the item text is the only description of what was bought, and several `llm` rubrics are written in terms of it; the judge was deciding from the merchant and amount alone. Keeping the text as received, and telling the model how to read it, costs one prompt line; a classifier for item text waits until the judge eval shows the model misreads placeholders.
- **Rejected:**
  - Cleaning or classifying the item text now (placeholder lists, splitting on `|`, merchant and category echo detection): no evidence yet that the judge needs it.
  - Dropping placeholder text before the snapshot: the record should keep what was received, and the judge can tell a placeholder apart.
  - `strict: true` on `submit_verdicts` to replace the forced call's schema guarantee: the loop already validates the answer and retries once, and strict mode limits which JSON Schema features the contract's schema may use.

## 2026-12-01: DVC for the OSU data, tracked as two pointers on the laptop MinIO

- **Decided:**
  - **Scope:** DVC tracks `data/` only: `data/osu.dvc` (the consolidated CSV the evals read) and `data/raw.dvc` (the monthly source files). Labels, codebook, samples and code stay in git.
  - **Remote:** the laptop MinIO, bucket `flag-it-dvc`. Credentials live in `.dvc/config.local` (gitignored).
  - **Pinning:** the git commit is the pin. The `.dvc` files are committed beside `labels.csv`, so no new label or report fields.
  - **Later:** pipelines, `dvc exp` and metrics are revisited at plan 33, when training and the learning curve give them a job. Model artifacts stay with the MinIO versioned artifacts and CI gate design; whether DVC also manages models is a plan 33 question.
- **Why:** the samples and labels depend on exact row IDs in a 221 MB file that only exists on one machine, and nothing recorded which version was used. It also teaches DVC on real data, on infrastructure already in the stack.
- **Rejected:**
  - Tracking `labels.csv` and the samples in DVC: they are small and meant to be diffed in git.
  - A cloud remote: an account and credentials for no gain at this size.
  - Pipelines now: scoring takes seconds and sampling has a manual labeling step in the middle.
  - A `data_version` column on labels, or a check that fails on mismatch: the commit already pins the data.


## 2026-11-30: LLM labeler: stored labels keyed by model, prompt and codebook version; three models compared on dev

- **Decided:**
  - **Code** is in `src/flag_it/evals/categorizer/llm/`, run as `python -m flag_it.evals.categorizer.llm`. Nothing calls the API without `--yes`; without it each command prints the request count and a rough cost.
  - **Requests:** the system prompt is short instructions plus the whole codebook, cached (1-hour TTL). The row is rendered exactly as Label Studio shows it, history as a Markdown table. Answers use structured outputs: category (enum of the 16 ids), confidence, misfit, one-sentence reason. Effort `low`. Training and dev runs use the Message Batches API (half price); the worksheet check runs one request at a time by default.
  - **Models:** `claude-opus-5-5` (default), `claude-sonnet-5-5` and `claude-haiku-5-5` are configured with prices in `config.yaml`. All three are scored on dev against the trust bar, and the cheapest one that passes labels the training rows.
  - **Storage:** `evals/categorizer/llm_labels/llm_labels.csv`, committed and append-only, keyed by row key + model + prompt version + codebook version, with token counts. A run skips rows already labeled under the same key; a new prompt or codebook version labels them again. The LLM's reason can quote row text, so it goes to `exports/llm/reasons.jsonl`, which is not committed.
  - **Worksheet check (job 1):** worksheet rows are keyed by card and number, because 22 of the 200 have no `ROWID`. Answers and the report stay in `exports/llm/`.
  - **Training rows:** every keyed training row in one fixed random order (`train_seed`), so the first 5,000 sit inside the first 10,000. Rows without a `ROWID` are not labeled.
  - **Trust bar:** agreement on the human labels that are not `cant_tell`, against self-agreement minus 0.05, plus the LLM not claiming `sure` on at least half of the human `cant_tell` rows.
  - **No refusal fallbacks:** a fallback model would label under a different model than the key records, and the Batches API rejects them. A refused row stays unlabeled and is reported.
  - **Confidence as a number** for scoring: sure 0.9, best_guess 0.6, cant_tell 0.3 (`config.yaml`).
  - The merchant-memory baseline moves from plan 32 to plan 33.
- **Why:** The label key makes every training label traceable to the prompt and codebook that produced it, so a codebook ruling shows exactly which labels went stale. Comparing models on dev turns the model choice into a measurement. The spend gate keeps an accidental run from costing money.
- **Rejected:**
  - Free-text answers parsed with regexes: structured outputs guarantee a valid category.
  - Storing the reason in the committed file: it can carry row text, which stays out of the repo.
  - One label file per model: one file with a model column is simpler to compare.

## 2026-11-29: Categorizer evaluation: a human-labeled test set, LLM labels for training, LightGBM first

- **Decided:**
  - **Success:** plain accuracy is the main number. Next to it, a costly-error report counts the mistakes that skip rules: the true category routes a rule (by `applies_to` in the rules YAML) that the predicted category doesn't. The report is computed from the YAML, so it follows rule changes.
  - **Categories:** the 16 in the rules YAML stay fixed for this round. A purchase that fits none of them well gets a codebook ruling and a misfit flag, and the misfit log is reviewed once after labeling. `instructional_research_food` is a valid label even though the MCC lookup never outputs it.
  - **Output:** the categorizer always gives one category and a confidence (`CategoryResult` already has both). How routing should use a low confidence is **open**: nothing reads the category's confidence today, so a wrong low-confidence category still decides which rules run. Settle it with the coverage-accuracy curve this work produces.
  - **Split by date:** train 2023-07-01 to 2024-12-31, dev 2025-01-01 to 2025-03-31, test 2025-04-01 to 2025-06-30, by transaction date. Rows dated before July 2023 are dropped. Features use only data dated before the row, and the merchant memory is built from the training period only. April to June 2024 is a later second test window.
  - **Seen merchant:** a test row is `seen` if intake's `merchant_norm` appears in training (91% of test rows), otherwise `new`. The flag is computed once and stored with the sample.
  - **Labels:** one category, a confidence (`sure`, `best_guess`, `cant_tell`), a misfit flag, a used-history flag (2026-12-01: the label needed the cardholder's last 10 purchases; scored as before, reported as its own slice so the lookup isn't judged on information it never had; rejected: marking those rows `cant_tell`, which would drop them from scoring and hide what history features are worth in plan 33), and a note. The pipeline adds the labeler, time, seconds spent and the codebook version. `cant_tell` rows are not scored for accuracy; the check there is that the model's confidence was low.
  - **Labeling is blind:** the labeler sees the raw row and the cardholder's last 10 purchases, and may look a merchant up online (noted when it decided the label). The labeler never sees the lookup's category or any model's guess.
  - **Codebook:** `evals/categorizer/codebook.md`, versioned. A ruling change bumps the version, and a script lists earlier labels it could affect (same `merchant_norm` or MCC) for re-review.
  - **Sizes:** a 100-row pilot from dev, with 30 re-labeled blind a week later to measure self-agreement. Then dev grows to 200 and test is 400.
  - **Sampling:** groups of seen/new merchant × lookup confidence × informative item text, with new merchants raised to about 25% of the sample, re-weighted to the real mix for the overall number. About 40 targeted extras (lookup says Restricted or Clothing, $5,000 or more, donation-like MCCs) are reported as their own slice. Rows are never chosen by a model's output.
  - **Tool and files:** labeling in Label Studio. The committed labels in `evals/categorizer/` hold only the row key (`SOURCE_FILE` + `ROWID`, unique where `ROWID` alone is not), the label fields and the sampling group (weights are computed at scoring from each group's size in the split, because adding a set such as `dev2` changes them). Rows are rebuilt from the local raw data. Code is in `src/flag_it/evals/categorizer/`.
  - **The LLM** tests the codebook during the pilot, labels training data, and competes as a categorizer. It never labels test rows. Its training labels are used only if it agrees with the human dev labels within about 5 points of the labeler's self-agreement and marks most `cant_tell` rows as unsure. Rows it is unsure about stay out of training.
  - **Training labels** come from weak-label rules (item text that names the product, high-confidence MCCs) and from the LLM, with a `source` column. The LLM sees the history and labels in steps of 5k, 10k and 20k rows, stopping when dev accuracy stops improving.
  - **Confidence** is judged with a coverage-accuracy curve.
  - **Models:** the first trained model is LightGBM. Baselines are the MCC lookup and "this merchant's most common category in training"; the LLM is a third contender.
  - This is the "own plan once labeled categories exist" named in the 2026-11-12 entry. It replaces macro-F1 as the main categorizer metric in `tech-stack.md`.
- **Why:** The category decides which rules run, so the eval must show the mistakes that skip rules, not only a total. The public export has no labels and its item text is often generic, so the truth must come from a person, and a model graded against LLM labels would be graded against itself. A date split matches production, where a row is scored with only earlier history. The rows nobody can categorize are a finding, not noise to force a label onto.
- **Rejected:**
  - Macro-F1 or a cost-weighted score as the main number: the costs would be guesses, and the costly-error report shows the same mistakes directly.
  - Changing categories while labeling: it invalidates labels already made.
  - A random split or a merchant split: a random one leaks repeat purchases into test, and a merchant one hides the merchant memory production has.
  - A stricter eval-only merchant key: its slices would describe a situation the deployed model never sees.
  - LLM labels on test rows: the eval would measure agreement with the LLM.
  - A spreadsheet or a custom page for labeling: no history panel or timing, or tooling to maintain.
  - Committing row copies: they put cardholder names in the repo and drift from the raw data.
  - Labeling each distinct (merchant, MCC, item) once without history: cheaper, but blind on the generic rows the lookup already gets wrong.
  - Changing routing for low-confidence categories in this work: a rule engine and contract change better made with the curve in hand.

## 2026-11-27: Format Python with black, line length 100

- **Decided:**
  - Black is the only formatter, configured in `pyproject.toml` (`line-length = 100`) and added to the `dev` extras.
  - CI runs `black --check src tests` and fails on unformatted code.
  - The existing code was reformatted once in a single change.
- **Why:** The code was hand-wrapped inconsistently, with lines up to 129 characters. A fixed formatter removes style choices from review and makes diffs show only real changes.
- **Rejected:**
  - Black's default of 88: reformats about 100 of 151 files for little gain.
  - 120: closest to the existing style, but long lines are harder to read side by side.
  - Ruff format: not used elsewhere in the project, and black is what was asked for.

## 2026-11-20: Orchestrator: chained jobs, handlers that return jobs, and sweeps in the worker

- **Decided:**
  - Every stage is a queue job: `understand`, `decide`, `investigate`, `read_receipt`. A stage returns the next jobs (`JobSpec`) instead of enqueuing them. The worker opens a connection, runs the handler, commits, and only then enqueues what it returned, so a job never starts before the rows it needs are visible. `understand` and `decide` are new jobs (`UnderstandJob`, `DecideJob`), so `CONTRACT_VERSION` is 1.2.0.
  - Every job has a deterministic job ID (`decide:<txn>:<trigger>:<replaced run>`), and every handler is a no-op on a repeat. Arq ignores a repeated enqueue until the result expires, so `keep_result` is 60 seconds and the handlers carry the real guarantee. `decide` also checks that there is work (no run yet, a receipt the current snapshot lacks, a pending flag past `due_at`) and saves its snapshot, run and flags in one savepoint, so a concurrent duplicate leaves nothing behind.
  - The sweeps (due reruns, transactions with no run, unread receipts, receipts newer than the current snapshot, stuck runs) are Arq cron jobs in the same worker, every minute. They ignore work younger than `pipeline.sweep_grace_minutes`. Timings and `max_tries` are the `pipeline:` block of the rules YAML.
  - A failed `investigate` is retried every 30 seconds up to `max_tries`; on the last try a hook ends the run in `human_review` with `agent_failed`. The stuck-run sweep ends a run with no route after `pipeline.stuck_after_minutes`, for a worker that crashed.
  - The review-conflict rule (contracts.md step 9) is applied in `decide` and, through an optional `reconcile` argument, in `handle_investigate`.
  - The run's `rules_version` is now a stamp: the rules version plus 8 characters hashing the deployment inputs, the checker registry and the billing calendar.
  - With `FLAG_IT_REDIS_URL` unset, intake uses a no-op queue and logs a warning at startup, so the existing intake tests and a laptop without Redis still work. Nothing runs after a transaction is accepted until Redis and a worker exist, and the sweeps pick the transactions up then.
  - Still open: an agent verdict on a code check that was `unclear` does not create a flag, because flags are one per run and check (`flag_one_per_check`). The unclear code flag stays as it is.
- **Why:** Returning jobs keeps handlers testable without Redis and avoids the race of enqueuing before the commit. One job per stage means a failure repeats only that stage. Sweeps in the worker need no second scheduler.
- **Rejected:**
  - One pipeline job per transaction: one failure repeats every stage, and it is harder to see which stage stopped.
  - OS cron for the sweeps: another process and another place to configure.
  - Handlers that enqueue directly: a job could start before the commit.
  - Retrying every kind of job on any exception: Arq retries only on `Retry`; the sweeps already catch the others.

## 2026-11-19: Investigation agent: its own client interface, settings in the rules YAML, and no tool-call table yet

- **Decided:**
  - `src/flag_it/decide/agent/` runs the `investigate` job. The model sits behind an `LlmClient` interface (messages and tools in, a reply out). One adapter, for the Anthropic API, ships; the model comes from `FLAG_IT_JUDGE_MODEL` (default `claude-sonnet-5-5`). Tests use a scripted fake.
  - The answer is forced into the contract's schema by making it a tool: the model ends by calling `submit_verdicts`, whose arguments must validate as `AgentOutput`. An invalid answer gets one retry, then `invalid_output`.
  - A new `agent:` section in the rules YAML holds `min_confidence` (0.5) and `max_tool_calls` (6). After the call cap the model is forced to answer, and what it can't settle is `unsure`, which goes to a person. (Changed 2026-12-02: the Anthropic adapter no longer forces the call, which current models reject; the loop tells the model to answer in the conversation.) The fixtures' low-confidence value is derived from `min_confidence` (plan 03's carried-over item).
  - The agent also judges a code check's `unclear` flag, with the receipt line cited. Its verdict counts toward the route but creates no flag, because flags are unique per run and check and that check already has one. The contract's "one verdict per llm check" now reads "per llm check, and per code check that was unclear".
  - The agent gets every applicable `llm` check; `screen.match` is ignored in v1 and shown as a hint.
  - The model sees a minimized view: no database IDs, a pseudonym in place of the cardholder ID (it contains the name), and merchant, purpose and receipt text fenced as untrusted, with a standing instruction and a test set of attack strings.
  - Tools are bound to the snapshot's cardholder and `as_of`; the model picks only a limit, a merchant text or a rule ID. Calls are logged in a per-job ledger, with no table.
  - A model that can't be reached ends the run in `human_review` with `agent_failed` (the SDK retries first). "Can't be reached" means a connection error, a timeout, a rate limit (429) or a server error (5xx). A permanent error (a bad key, an unknown model, a bad request) propagates like any other exception to plan 21's retry policy, because `fill_route` is one-way and a mistyped setting would otherwise send a whole batch to people for good.
  - Merchant text that a history tool returns is fenced like the transaction's own text, and each tool call runs in a savepoint so a failed query cannot abort the job's transaction.
- **Why:** A small interface keeps the provider swappable without a large layer between us and the API. Thresholds in the rules YAML follow the project rule. The ledger answers the guardrails' "does this citation exist?" without a migration to a finished wave-0 plan.
- **Rejected:**
  - LiteLLM (a large dependency, and forced-schema and tool behavior differ by provider) and the OpenAI-compatible API only (uneven tool and JSON-schema support on self-hosted servers).
  - The call cap as a Python constant, or no cap: a constant breaks "thresholds are params", and no cap leaves cost per transaction unbounded.
  - Always sending unclear code flags to a person: the agent could never clear a false alarm.
  - Filtering checks by `screen.match` in v1: it needs a parser for the expression language, and a wrong parse silently skips a check.
  - Sending the full snapshot: it sends identifying data to a third party.
  - A `tool_call` table now: it reopens plan 02. The cost is that a saved `tool_result` citation points to an ID that is gone after the job, so a reviewer can't yet open what the agent looked up.

## 2026-11-17: Review app: queue, review rules, a detail endpoint, and no login yet

- **Decided:**
  - `GET /reviews/queue` lists the runs waiting for a person: route `human_review`, not replaced by a later run, and not reviewed yet. Oldest first (ties by `decision_id`), at most `limit` (default 100, at most 500). A replaced run drops out because its rerun now decides. The response also carries a `summaries` list (merchant, amount and date of each run's transaction, read from the run's own snapshot), so the queue screen makes one request instead of one per row. It is a new optional field on `ReviewQueue`: retyping `items` into summaries would be a major version bump.
  - `POST /decisions/{decision_id}/review` accepts any run that has a route, not only `human_review` runs, since every review is a label. A run may be reviewed again, and the newest review counts. A run with no route yet (the agent is working) is `409`. Every `per_flag` flag must belong to the run and appear once, and every `missed_rule_ids` entry must be an active rule, or the answer is `422` listing each problem. Answering every flag is optional. The reviewer name is saved trimmed, with inner whitespace collapsed and case folded, and a blank name is `422`; the typed name is not kept, because a review has one `reviewer` field and this plan adds no migration.
  - New endpoint `GET /decisions/{decision_id}` returns the contract model `ReviewDetail`: the run, its snapshot, flags, agent verdicts, the text of every rule they cite, the run chain, and every review in the chain. `CONTRACT_VERSION` is 1.1.0.
  - `GET /receipts/{receipt_id}/file` streams the stored receipt with its checked content type and `X-Content-Type-Options: nosniff`, so a reviewer can see what the reader misread.
  - No login in v1. The reviewer types a name, which the browser remembers. The API and the UI bind to 127.0.0.1. **Login and roles are required before either is reachable from another machine.** The name is a label, not an identity. Two reviewers can open the same run: there is no claim or lock, the newest review counts, and the earlier one stays as a label. This is a known gap that closes with login and roles.
  - The UI is TypeScript, React 19 and Vite in `web/`. Its API types are generated from the contract's JSON Schemas (`npm run types`), committed, and checked (`npm run types:check`), like the fixtures. Tests use Vitest and Testing Library, with the shared fixtures as test data. Node 24 LTS.
  - `python -m flag_it.fixtures.seed` fills an empty database with the fixtures and puts a sample PDF in the receipt store for each fixture receipt.
- **Why:** A reviewer needs the rule text and the receipt next to each flag, and one endpoint keeps the screen to one request. Reviews of other routes and repeat reviews are labels the screener and the judge evaluation need, and append-only tables already answer a mistake with a later row. A login before the app leaves the laptop would be scope with no user.
- **Rejected:**
  - Every unreviewed `human_review` run in the queue, including replaced ones: a reviewer would judge runs that no longer decide anything.
  - One review per run: a reviewer's mistake could never be corrected.
  - Accepting any IDs in a review: wrong IDs become wrong labels for the screener.
  - Several small endpoints (snapshot, rules, reviews): three to five calls per screen, and a contract change all the same.
  - Copying the rules YAML into the UI build: the rule text could drift from the server's rules.
  - A presigned MinIO URL for the receipt: it doesn't work with the local folder store.
  - Hand-written TypeScript types: they drift from the contracts without notice.
  - One request per queue row for the merchant and amount: up to 101 requests for the default `limit` of 100, and the cost grows with the queue.
  - Retyping `ReviewQueue.items` from runs to summaries: it retypes a field, which is a major bump and breaks readers of 1.0.0.
  - A claim-on-open lock (needs a new table, which this plan rules out) or a `409` when a review landed since the reviewer opened the run: more to build than one laptop reviewer needs.
  - Typed reviewer names kept as typed, or a fixed list of reviewers: the first splits one person into several labels, the second is a step toward the roles work this plan defers.

## 2026-11-16: Rule checks: only certain evidence fails; deployed inputs; word lists in the rules YAML; a billing calendar

- **Decided:**
  - `run_rule_checks` runs every applicable `code` check on a snapshot and returns flags. A check that needs an input the deployment doesn't have (listed in `src/flag_it/decide/checks/inputs.yaml`, today `transaction` and `receipt`) is skipped with no flag. A deployed input missing for one transaction gives `not_evaluated`. For a `document_presence` check, the missing document is itself the finding: `pending` before its deadline, `fail` after.
  - **Only certain evidence fails a check.** Certain evidence is `fail` (a hard failure for any severity except guidance). Suggestive evidence is `unclear`: never a hard failure, but `needs_review` is set and the run can't be auto-approved. A blank receipt field is `not_evaluated`, because the reader may have missed it.
  - Line-item checks read three word lists from the rule's `params`: `<name>_terms` (certain), `<name>_review_terms` (ambiguous), and `<name>_except_terms` (phrases that cancel a match). Matching is on whole words, ignoring case and punctuation. Lodging lines are recognized by `line_type: room` before any word. Every list has tests for innocent lines that share its words ("Special Interest Group dues", "Meeting room rental"). The lists are drafted from the rule text and need the same human review as the rest of the YAML.
  - The receipt total may differ from the charge by `total_tolerance` (0.50, the same as receipt matching); a tip on the receipt may explain the rest; a charge higher than a receipt with no tip is `unclear` (a tip may have been added after printing). Percentages are compared exactly.
  - New check `OSU-GEN-04c` reports a receipt whose `match_status` is `mismatch` as `unclear`, as contracts.md's "a mismatch is a finding" requires. Other checks don't read a mismatched receipt's lines, since it may not be this charge's receipt. The receipt-total check (`OSU-GEN-04b`) still compares the two, but on a mismatched receipt it only ever needs review, so a receipt that may belong to another charge never causes a hard failure. Plan 13's matcher counts a tip read on the receipt, so ordinary tipped meals match.
  - 15 checks are implemented. 13 more can't be decided from today's inputs and report `not_evaluated` with the reason, listed in `registry.py`: 12 need receipt facts the extraction doesn't hold (merchant or rental location, delivery dates, service terms, prepayment), and `OSU-SPL-01a` needs the cardholder's other charges. A test keeps the two lists covering every deployable check.
  - A checker that raises gives `not_evaluated` ("checker error") and is logged; the other checks still run.
  - Billing cycles and sign-off cutoffs come from `policies/osu/billing_cycles.yaml`, because the Pcard accountant sets each cutoff (Pcard Guidelines p. 14-15). A transaction belongs to the cycle containing its post date. A deadline in a cycle the file doesn't list gives `not_evaluated`. The file ships empty until real cutoffs are added.
  - "Now" is the snapshot's `created_at`, and a flag's ID is `uuid5(decision_id, check_id)`, so running one snapshot for one run twice gives the same flags.
  - **Later, in order:** (1) the receipt reader tags each line's kind (`alcohol`, `penalty`, ...) from a fixed list, a contract change made with plan 13's bake-off; a reader tag that agrees with the words is certain, and one that disagrees needs review. (2) The agent judges `unclear` lines with the line cited (plan 16). (3) Once reviews exist (plan 17), a labeled set of receipt lines gates every check that can hard-fail on precision in CI, and words that reviewers keep overruling move from `_terms` to `_review_terms`.
- **Why:** A hard failure skips the screener and the agent, so a wrong one flags an innocent purchase with no second look. Words are ambiguous ("interest", "room"), so a word alone may only send a run to be looked at, and certain words are kept separate. Flagging every input the deployment never has would add 17 to 22 `not_evaluated` flags to each transaction, and reviewers would learn to ignore them. Word lists and tolerances are policy content like limits, so they belong next to their rule, and a new policy stays mostly YAML. A fixed sign-off offset would encode a date the guidelines don't set.
- **Rejected:**
  - Every word match as a hard failure (the first draft of this plan; plan review found "Special Interest Group dues" and "Meeting room rental" flagged outright).
  - Every word match only as a review: clear violations ("bartending", "late fee") would cost an agent call each.
  - A `not_evaluated` flag for every missing input, deployed or not.
  - Word lists in a config file next to the code: it splits one rule's meaning across two files.
  - A sign-off date computed as a fixed number of days after the cycle ends.
  - One generic checker per pattern: the YAML's `ask` is prose, not a machine-readable condition.
  - Adding location, delivery date, term, and prepayment fields to the receipt extraction now: a contract change, and a change to plan 13's reader before its bake-off.

## 2026-11-13: Risk screener: an interface and the stand-in; no model table yet

- **Decided:**
  - `src/flag_it/decide/screener.py` defines the `Screener` interface: a `model_version`, a `threshold`, and `probability(snapshot)`. `screen()` returns the contract's `ScreenerResult` and has no default screener, so callers always name the model they use. `route_after_screening()` gives `auto_approve` decided by the screener below the threshold, and sends the run to the agent at or above it, or whenever the rule checks need review.
  - The v1 screener is the stand-in: probability 1.0, threshold 0.5, model version `stand-in-1`. Every transaction that passes the rule checks goes to the agent.
  - A screener's threshold is part of the screener, because it belongs to the model version. There is still no `model_version` table: the plan that trains the screener adds it (2026-11-11) and loads the trained model's threshold from it.
  - A test keeps the fixtures' stand-in result equal to the real stand-in's.
  - This corrects the 2026-11-12 entry, which said the fixtures' screener thresholds should move to the rules YAML.
- **Why:** Callers depend only on the interface, so a trained model replaces the stand-in without changing them. A table that nothing reads would fix an append-only shape before the training plan knows what it needs.
- **Rejected:**
  - Adding the `model_version` table now, as the roadmap outline proposed: nothing would read it yet.
  - A threshold in the rules YAML or app config (already rejected 2026-11-05).

## 2026-11-12: Categorizer is the MCC lookup for now; anomaly baseline settings

- **Decided:**
  - Plan 12 builds only the lookup categorizer. The trained categorizer gets its own plan once labeled categories exist (designed 2026-11-29).
  - The lookup key ignores case, spacing, and punctuation, so "EATING PLACES, RESTAURANTS" and the export's "EATING PLACES  RESTAURANTS" match. It matched every OSU row of the January 2025 export.
  - Lookup confidence labels map to `high` 0.9, `medium` 0.7, `low` 0.5, `unmapped` 0.0. An MCC not in the file is `other_unclear` with 0.0. The lookup version is `lookup-` plus the first 12 characters of the file's SHA-256 hash.
  - The anomaly baseline uses the cardholder's purchases (amount > 0) dated before the transaction date, taking each transaction's newest normalized row. `min_history` is 10 and the MAD floor is $1.00, in `src/flag_it/understand/anomaly.yaml`, versioned `robust-z-1`. The score threshold is not a setting here: the screener and the agent read the score.
  - `understand()` returns a result already saved for the same version instead of computing it again. If a concurrent run saves the same result first, that one is kept and returned. An MCC the lookup doesn't know is logged, so it gets added.
  - Known gaps, from the 2026-11-16 plan review: results are keyed on `(txn_id, version)` without the normalizer version, so after a normalizer change `understand()` would return the old category and score; this must be fixed (fold the normalizer version into the result version, or a contract change) before the first `NORMALIZER_VERSION` bump. (2026-12-02: version 2 only adds `item_descr`, which neither result reads, and nothing re-normalizes; the gap is still open for a bump that changes a field they read.) `anomaly.yaml`'s version is bumped by hand, unlike the lookup's hash. A score reflects the history known when it was computed (`history_length` shows how much).
- **Why:** A model trained on the lookup's own labels would only learn the lookup's mistakes. A hash version can't drift from the file. Refunds would pull the median down and make normal purchases look unusual. Reusing saved results keeps the stage safe to retry with append-only tables.
- **Rejected:**
  - Training LightGBM on high-confidence lookup rows as weak labels.
  - Failing on an unknown MCC: one new MCC would stop the pipeline.
  - A hand-written lookup version string: it can drift from the file's content.
  - Including refunds in the anomaly history.

## 2026-11-12: Receipts: upload, reader behind a setting, and matching tolerances

- **Decided:**
  - Plan 13 owns the receipt upload endpoint, the storage interface (`ReceiptStore`: MinIO in production, a local folder in tests), and the MinIO Compose service.
  - The reader model is a setting (`FLAG_IT_READER_MODEL`, default `qwen3-vl:8b-q4_K_M`) until the bake-off picks one. Ollama is called with thinking off, temperature 0, and the output forced to an all-text schema. Text the code can't parse is saved empty. Unreadable output after one retry is a blank reading with `match_status: unmatched`.
  - PDFs are sent as PNG images of their first 3 pages.
  - Matching: `unmatched` when the total is unreadable, or both the date and the merchant are. Otherwise `mismatch` when a readable field is outside its tolerance: total within $0.50 of the charge (by absolute value, so refunds compare), or total plus a tip read on the receipt within $0.50, date within 3 days, merchant similarity at least 0.6 after cleaning (1.0 when one name contains the other).
  - A repeated `read_receipt` job for a receipt the same reader model already read returns the saved extraction without reading again, so plan 21 can still start the late-receipt rerun after a crash. Jobs are queued with the ID `read_receipt:<receipt_id>`, and a duplicate running at the same time keeps the first saved extraction.
  - A job seen before its upload commits raises `ReceiptNotReady`, a subclass of Arq's `Retry`, so Arq runs it again 5 seconds later. Arq 0.28 retries nothing else: any other exception fails the job for good.
  - Uploads accept PDF, JPEG, and PNG up to 10 MB, and the file's first bytes must match its declared type. A file that still can't be decoded, or an image over 25 million pixels, is saved as a blank `unmatched` reading with the reason logged; huge PDF pages are rendered smaller. Unreadable model output is logged before it is discarded.
  - `match_status` is saved with the reading and is not recomputed when `matching.yaml` changes; the row doesn't record which tolerances produced it. This is acceptable while the tolerances are untuned. Before they are tuned after the bake-off, a contract change adds the matcher's version to `receipt_extraction`, so old and new results can be told apart and re-matched.
  - Later, with the bake-off: the reader also tags each line's kind (`alcohol`, `penalty`, `postage`, ...) from a fixed list taken from the rules, so plan 14's line checks have stronger evidence than words (see the 2026-11-16 rule-checks decision). It is a contract change.
- **Why:** The bake-off needs labeled receipts that don't exist yet, and a setting lets it choose without a code change. An all-text schema keeps a misread amount from arriving as a float. Tolerances in a file make matching reproducible and easy to tune after the bake-off.
- **Rejected:**
  - Running the bake-off before building the worker: it would block the receipt track on collecting receipts.
  - Asking the model for numbers: floats are refused as money, and a guessed number looks as confident as a read one.
  - Committing the upload before queueing the job: tests would leave committed rows behind; the retry handles the race instead.
  - Raising a plain exception for "not ready" and leaving the retry to plan 21's wrapper: until that wrapper exists, receipts would silently never be read.
  - Trusting the declared content type: the bytes go to a PDF parser written in C.

## 2026-11-12: Intake normalizes in the request; receipt upload belongs to plan 13

- **Decided:**
  - Intake validates and normalizes each item inside the request, then saves the raw row, `txn`, and the normalized row in one savepoint. It still answers `202`. An invalid item stores nothing. FastAPI 0.163.1.
  - `normalize` is a pure function with `NORMALIZER_VERSION`. Merchant cleanup and the cardholder key are ported from the exploration notebook. A last name with no letters is invalid, not merged into a shared key. An amount with fractions of a cent is invalid, not rounded. Dates are `dd-MON-yy` (the export) or ISO (API clients).
  - A concurrent submit of the same `(source, external_id)` ends as `duplicate`: the losing insert's unique violation is caught and the item is looked up again.
  - An amount must be a plain decimal: exponents, NaN, Infinity, and currency signs are invalid. A missing field is reported as "required". Invalid items and lost races are logged.
  - Known gaps, from the 2026-11-16 plan review: a corrected resubmission with the same `(source, external_id)` is a `duplicate`, so correcting a source row isn't supported; it needs a correction marker in the intake API (a contract change), deferred until real corrections appear. File rows are deduplicated by file name and line number only, so the same export saved under two names loads twice (`data/raw/ok_pcard_2025-01.csv` and `data/raw/fy2025/pcard_public_202501.csv` are identical), and a charge sent through the API and loaded from a file becomes two transactions. Load each month once, from `data/raw/fy*/`. The loader loads every agency in the export; which agencies are reviewed is plan 21's decision.
  - The monthly export loader keeps every file row as a raw row and gives a `txn_id` only to rows that normalize. File rows are identified by `(file name, line number)`.
  - The API app is `src/flag_it/api.py`, which only mounts each stage's router. `get_conn` in `src/flag_it/deps.py` gives each request one connection that commits on success.
  - The receipt upload endpoint and receipt storage belong to plan 13, with the rest of the receipt work.
- **Why:** Normalizing in the request is the only way to report unreadable values as `invalid`, and it is too fast to need a queue. One savepoint per item keeps the batch rule (one bad item never rejects the others). Keeping unreadable file rows raw means a fixed normalizer can process them later without reloading files.
- **Rejected:**
  - Normalizing in the background: the client couldn't be told an amount is unreadable.
  - Rounding sub-cent amounts: silently changes money.
  - Giving a `txn_id` to file rows that can't be normalized: every later stage would have to handle a transaction with no normalized row.

## 2026-11-12: Shared fixtures are generated, committed, and checked

- **Decided:**
  - `fixtures/` is built by `src/flag_it/fixtures/build.py` from the contract models and the rules YAML. IDs are `uuid5` of each fixture's name, times are fixed, and amounts at a limit come from `params`. A test fails when the committed files differ from a fresh build, the same pattern as the schema check.
  - `flag_it.fixtures` loads them as validated, read-only models. `flag_it.fixtures.seed.seed(conn)` writes them all to an empty Postgres database through `flag_it.db.records`, so later plans can run against real rows before the pipeline exists. Plan 03 therefore depends on plan 02 as well as plan 01.
  - Decision runs carry the fixed constant `FIXTURE_RULES_VERSION`, not a hash of the rules YAML, so an unrelated rules edit never makes the staleness check fail.
  - Every fixture investigation sends the same two `llm` checks (`OSU-GEN-06a`, `OSU-PRH-09a`). Choosing the real set is plan 21's job.
  - The low-confidence agent score (`0.42`) is a constant in `build.py`, because its `param` doesn't exist yet. Plan 16 must move it to the rules YAML and rebuild the fixtures; nothing fails if it forgets. The screener thresholds (`0.5`, `0.2`) stay in `build.py`: a screener's threshold belongs to its model version, not the rules YAML (corrected 2026-11-13), and a test keeps the stand-in's equal to `flag_it.decide.screener`.
- **Why:** Hand-written JSON drifts from the contracts and the rules, and every change would be edited by hand in many places. Generated files stay in step, and the check makes drift visible in review.
- **Rejected:** Hand-written JSON validated by a test. Builder functions only, with no JSON: the review app and non-Python tools can't read them.

## 2026-11-11: Database: Alembic with hand-written SQL, append-only by trigger

- **Decided:**
  - Migrations are Alembic revisions of hand-written SQL. Code talks to Postgres through psycopg 3 (sync API), with no ORM. `src/flag_it/db/records.py` has a save and load function per table, and tests round-trip every contract model through Postgres. Versions at the time: psycopg 3.3.8, Alembic 1.20.1, SQLAlchemy 2.1.8, Postgres 17.
  - Every table has triggers that reject `UPDATE`, `DELETE`, and `TRUNCATE`. They guard against application code and mistakes, not a privileged operator; separate owner and app roles are a later step. The one exception is `decision_run`: its `route`, `decided_by`, and `escalation_reasons` may be filled in once, from empty, when the agent finishes.
  - A `txn` table holds transaction identity, because intake returns `txn_id` before normalization runs. Normalized rows are keyed on `(txn_id, normalizer_version)`. (Changed 2026-11-12: intake now normalizes in the request. The `txn` table still separates identity from normalized rows, and file rows that can't be normalized stay raw with no `txn_id`.)
  - Reruns form one chain per transaction: one `initial` run, and each run replaced at most once. The current decision is the run nothing replaces. One run per snapshot. History is ordered by walking the chain, not by `created_at`.
  - A correction is a new row, never an edit. Results take a new version, a re-uploaded receipt gets a new `receipt_id`, a late receipt or deadline adds a rerun, and a reviewer's mistake is answered by a later review outcome. Correcting a wrong source row (`raw_transaction`) is not settled here: intake dedup on `(source, external_id)` and `(source_file, source_line_no)` would treat a corrected resubmission as a duplicate. Plan 11 deferred it: a corrected resubmission is a duplicate until the intake API gets a correction marker (see 2026-11-12).
  - `docs/schema.dbml` is generated from the migrated database, and a test fails when it's stale.
  - Rows only the database uses (`ReceiptFile`, `StoredAgentVerdict`) are models in `src/flag_it/db/rows.py`, not contract records.
  - No `model_version` table yet. Nothing in this plan reads it, no table links to it, and an append-only table's shape is permanent. A decision run already stores the screener's version and threshold. The plan that trains the screener adds the table, with its link to `decision_run`.
  - `txn` is its own table, not a `txn_id` column on `raw_transaction`, because intake assigns the ID before the raw row's normalization exists and every later table points at one stable identity row.
  - Scores are `double precision`, not `real`, so they read back exactly. Receipt line items are a `jsonb` array on the extraction row.
  - Database tests run against real Postgres: skipped locally without `FLAG_IT_TEST_DATABASE_URL`, failing in CI without it.
- **Why:** Hand-written SQL keeps one definition of each record (the Pydantic model) plus the table. Triggers make "never edited" hold for every client, not just our code. The rerun keys stop two concurrent reruns from forking the history. A generated diagram can't drift, as the hand-written one had.
- **Rejected:**
  - SQLAlchemy Core tables with autogenerate: a second definition of every record.
  - Numbered SQL files with our own runner: we'd own the version table and have no downgrades.
  - A separate decision outcome table, so `decision_run` has no exception: more joins for every read of a run.
  - Finding the current run, or ordering history, by `created_at`: the caller sets it, so it can tie or run backwards.
  - Editing or deleting a wrong row in place: it defeats the audit trail. Corrections are new rows.
  - The `category` and MCC lookup tables from the old `schema.dbml`: categories come from the rules YAML, and the lookup belongs to the categorizer (plan 12).

## 2026-11-10: Details settled while building the contracts package

- **Decided:**
  - Flag `result` is exactly `fail`, `violation`, `unclear`, `pending`, or `not_evaluated`.
  - `rules_version` is `policy.version` plus the first 12 characters of the rules file's SHA-256 hash, so it changes whenever the file does.
  - Who may choose which route (`ROUTES_BY_DECIDER`) is part of the contract, not stage logic. Changing it is a contract change.
  - A code-check flag must score 1.0.
  - The API request and response bodies are defined in `src/flag_it/contracts/api.py` and listed in `contracts.md`.
  - Example records live in `src/flag_it/contracts/examples.py`, inside the package, so plan 03's fixtures can build on them.
  - The rules file path can be overridden with `FLAG_IT_RULES_PATH`, for containers that don't have the repo layout.
  - Pydantic is pinned to one exact version so the committed JSON Schemas are identical on every machine and in CI.
- **Why:** These turn rules from `contracts.md` into checks that fail at validation time instead of in production.
- **Rejected:** Leaving `result` open-ended ("and others"): stages would invent values. Keeping routing rules only in stage code: a stage could pick a route nobody agreed to.

## 2026-11-10: Contract changes from the plan 01 review

- **Decided:**
  - **Strict for input, tolerant for records.** API request bodies, the agent's output, and the rules YAML reject unknown fields. Saved and queued records ignore them, so a minor `CONTRACT_VERSION` bump doesn't break readers still on the older version.
  - **The version check compares against `main`.** CI fails if the schemas differ from `main` and `CONTRACT_VERSION` isn't higher. The export tool refuses to write when the manifest is missing, unless told it's the first export.
  - **Reruns are linked.** A decision run records `trigger` (`initial`, `late_receipt`, `deadline`) and `replaces_decision_id`. A rerun that disagrees with an earlier review is `decided_by: rerun`, with escalation reason `review_conflict`. Escalation reasons are a fixed list.
  - **Pending flags carry `due_at`,** so the deadline job can find overdue checks.
  - **The risk screener never creates flags.** It only routes. Flag `source` is `code` or `llm`.
  - **An agent `fail` or `unsure` must cite at least one piece of evidence.** A `fail` must also cite the policy.
  - **Batch intake validates each item separately,** and reports items by position (`index`), so one malformed item can't reject the batch.
  - **Receipt extractions are keyed by `receipt_id`,** so a re-uploaded receipt doesn't collide with the first one.
  - Intake accepts optional `mcc_code` and `business_purpose` now, rather than adding them later.
  - Transaction status ("open", "waiting", "decided") is worked out from the newest run, not stored. Plan 17 defines it.
- **Why:** Each one closes a gap the review found, which would have been costly to change once wave 1 builds on the contract.
- **Rejected:**
  - Rejecting unknown fields everywhere: every new field would be a major bump.
  - Finding a rerun's predecessor by timestamp: two reruns at once can race.
  - Screener flags tied to a placeholder rule: a flag must name a broken rule.
  - Storing transaction status on the run: runs never change.

## 2026-11-07: Dependencies in pyproject.toml

- **Decided:** Dependencies and package metadata live only in `pyproject.toml`, installed with `pip install -e ".[dev,explore]"`. `requirements.txt` is removed. Notebook-only packages are in the `explore` extra.
- **Why:** The `src/flag_it/` layout needs an installable package, which needs `pyproject.toml`. One file means nothing to keep in sync.
- **Rejected:** Keeping `requirements.txt` beside it (two lists to sync). A lock tool such as uv or pip-tools, for now.

## 2026-11-07: Reruns after review, and what gets a version stamp

- **Decided:**
  - When a transaction a person already reviewed is rerun (late receipt or deadline), the new run goes to `human_review` only if its route disagrees with the reviewer's final call. If they agree, the new route stands. This changes the 2026-11-05 contracts entry, which sent every such rerun to a person.
  - `CONTRACT_VERSION` is stamped only on JSON that is saved and read back later: the snapshot, queue jobs, and API responses. It is no longer a column on `decision_run`. This changes the 2026-11-05 contracts entry.
  - Renamed `merchant` to `merchant_name` in the raw transaction, and `cardholder` to `cardholder_id` in the normalized transaction.
- **Why:** A machine still never overrules a person silently, but a person isn't asked to confirm their own decision. Table columns are already kept in step by database migrations, so a stamp adds nothing there. The new names say what the fields hold.
- **Rejected:** Never forcing review on a rerun: a machine could reverse a person unnoticed. Dropping stamps entirely: old snapshots couldn't say which shape they use.

## 2026-11-05: Blockers for the implementation plans

- **Decided:**
  - **Hard failure:** a failed `code` check (result `fail` or `violation`) on a rule with severity `prohibited`, `conditional`, or `documentation`. `guidance` failures are recorded and the run continues. `pending` and `not evaluated` never stop a run.
  - **Deadlines:** a scheduled job finds transactions whose `pending` checks are past their deadline and starts a new snapshot and run, the same way a late receipt does.
  - **Screener threshold:** stored with each trained model version in the model metadata table, chosen at training time. Not in the rules YAML.
  - **Screener before labels exist:** a stand-in returns probability 1.0, so nothing is auto-approved and every transaction that passes the code checks goes to the agent.
  - **Agent tools in v1:** `cardholder_history`, `merchant_history`, and `policy_lookup`. All are read-only and take an `as_of` time. Every call is logged with an ID so `tool_result` citations can be checked. `per_diem_rate` comes once the GSA rate table is loaded. `trip_lookup` waits for travel records.
  - **Receipt matching:** v1 only verifies receipts uploaded against a known transaction. It compares total, date, and merchant within tolerances kept in a config file. `unmatched` means the reader couldn't read enough fields to compare.
  - **Anomaly score:** read by the screener (as a feature) and the agent (as context it may cite). Not read by rule checks. The agent can't flag on it alone: a flag must cite a rule.
  - **Layout:** one package, `src/flag_it/`, with a folder per stage (`contracts/`, `db/`, `intake/`, `understand/`, `decide/`, `review/`, `pipeline/`, `workers/`). `tests/` mirrors it, `fixtures/` is at the root, and the React app is in `web/`.
- **Why:** Deterministic failures need no judgment, so the agent adds nothing. One rerun mechanism covers both late receipts and deadlines. The threshold depends on the model, not the policy. Sending everything to the agent at first is safest and builds labels fastest. Each tool uses data we have. Matching stays reproducible. Rule checks stay pure policy. A folder per stage gives each wave 1 track its own files.
- **Rejected:**
  - Hard failure on `prohibited` only, or a per-rule `stops_run` field.
  - Rechecking `pending` checks inside the existing run: it would edit a run.
  - Holding decisions until deadlines pass.
  - The screener threshold in the rules YAML or in app config.
  - A heuristic screener score, or one trained on synthetic labels.
  - Matching loose receipts to transactions, or LLM-only matching.
  - An "unusual amount" rule check.
  - Separate packages per component, or a flat layout without `src/`.

## 2026-11-05: Data contracts and handoffs between stages

- **Decided:** `docs/contracts.md` is the single contract for records, handoffs, and APIs. `data.md` keeps only facts about the data.
  - Each decision run reads one saved `combined_expense_snapshot` that never changes. All Decide stages, queue jobs, and the decision run point to it by `snapshot_id`. This replaces the plan for the decision record to keep its own frozen copy.
  - Queue jobs carry IDs only. Workers read from and write to Postgres.
  - Routes are `flag`, `auto_approve`, `agent_approve`, `agent_flag`, and `human_review`. "Approve or flag" means the agent decided, with citations.
  - All code checks run and every failure is recorded. A hard failure then routes to `flag` and skips the screener and the agent.
  - A flag's `severity` comes from the rule in the rules YAML. `score` is a confidence from 0 to 1. `evidence` is a list of typed citations that the guardrails can check.
  - The agent returns one verdict per `llm` check (`pass`, `fail`, or `unsure`). The guardrails send the run to a person on `unsure`, low confidence, an unresolved citation, or invalid output.
  - Intake is async and deduplicated on `(source, external_id)`. In a batch, each item succeeds or fails on its own.
  - A transaction without a receipt is decided right away. A receipt that arrives later starts a new snapshot and a new run. If a person already reviewed the old run, the new run goes to a person. (Changed on 2026-11-07: only if the new run disagrees with the reviewer.)
  - There is one semver `CONTRACT_VERSION`. The generated JSON Schemas are committed, and CI fails if they change without a version bump. (Changed on 2026-11-07: stamped only on saved JSON, not on `decision_run`.)
  - A review outcome records the final call, agreement with each flag, missed rules, and a reason.
- **Why:** Snapshots keep every stage on the same input and make the decision auditable. Sending IDs keeps Postgres the only place data lives. Per-check verdicts and typed citations let the guardrails verify answers mechanically. The review fields give labels for the screener and the judge evaluation.
- **Rejected:**
  - Rebuilding the combined expense in each stage: stages can disagree.
  - Full payloads in queue messages: messages go stale.
  - Stopping at the first failed check: reviewers see only one reason.
  - A single overall agent verdict: it can't be traced to a specific rule.
  - Waiting for receipts, or requiring them at intake.
  - A version number for each record: more bookkeeping than this project needs.

## 2026-10-24: Use Evidently for drift instead of hand-written statistics

- **Decided:** Drift (changes in incoming data over time) is measured with Evidently. A scheduled script reads the logged features and predictions and compares them with a reference snapshot saved at training time. Pandera checks inputs to the feature layer. Logging is built first. The monitoring script is built once there is enough logged history.
- **Why:** The drift tests are standard and already exist in Evidently. Our real work is choosing which features to watch and when to alert. The script works on DataFrames, so it needs no extra service.
- **Rejected:**
  - Writing our own PSI and KS tests.
  - whylogs: we already store the raw features.
  - NannyML, for now. Revisit it for the risk screener while labels are scarce.
  - Prometheus and Grafana for drift. They may still be used for operational metrics.
  - LLM judge tracing with Langfuse or Phoenix is postponed.
- **Open:** Check the current Evidently version and API before building. This choice was made from prior knowledge, not checked against current docs.

## 2026-10-24: MinIO, one compose file per machine, and the CI gate

- **Decided:**
  - Receipts are stored in MinIO (which uses the S3 API), behind the storage interface, so both machines can reach them.
  - Each machine has its own Docker Compose file. The laptop runs the pipeline, Postgres, Redis, MinIO, the API, and the UI. The GPU machine runs the receipt-reader worker, pointed at the laptop's services.
  - GitHub Actions runs the CI gate, with Postgres and Redis as service containers.
  - A merge is blocked by any of these: failing unit tests or rule fixtures; a model doing worse on a frozen benchmark; the LLM judge eval set; lint, type checks, or rules YAML validation (including no reused or renumbered IDs).
- **Why:** The GPU worker needs the same receipts as the laptop, and using MinIO now avoids a code change later. One compose file per machine matches how the hardware is actually split, without the overhead of an orchestrator. The gate covers all three kinds of logic: deterministic checks, trained models, and the judge.
- **Rejected:**
  - A shared network drive: fragile across machines.
  - Fetching receipts through the API: the GPU worker would stop whenever the API is down.
  - One compose file with profiles.
  - k3s: too much overhead for two machines.
- **Risk to watch:** The judge eval blocks merges, but its results vary between runs and each run costs API calls. To manage this: keep the set small and fixed, pin the model version, allow a tolerance instead of requiring an exact match, and run it only when prompts, tools, rules, or the judge client change. If it keeps failing at random, make it report-only.
- **Open:** The model benchmark and the judge eval set don't exist yet. Until they do, those parts of the gate only report.

## 2026-10-24: Normalization and features in Python and SQL, with no feature store

- **Decided:**
  - Normalization is Pydantic models plus pure, versioned functions, running in the pipeline container.
  - History totals (rolling spend, how often a merchant is used, time since the last purchase) are SQL queries in Postgres that take an "as of" time. Training, the pipeline, and the agent tools all use the same queries.
  - Per-row changes are Python (pandas).
  - Training and the pipeline share one `compute_features` function. It returns a flat dict, which is logged with a feature-set version.
- **Why:** The main risks are features computed differently in training and production, and training on data from the future. One shared feature function and "as of" queries prevent both. At this volume, nothing needs a separate service.
- **Rejected:**
  - A feature store (Feast, Tecton): more than we need.
  - Spark and Flink.
  - dbt, for now.
  - DuckDB can be added later for training and drift scripts if history queries get slow. Polars is a preference, not a need.

## 2026-10-24: FastAPI and React, receipts on a volume, ML in plain scripts

- **Decided:**
  - FastAPI for the API (endpoints for one transaction and for batches) and for the review app's backend.
  - React + Vite for the review app.
  - Receipt files on a local volume, with their paths in Postgres. They sit behind a storage interface, so an S3-compatible store (MinIO) can replace the volume later.
  - The three trained models use scikit-learn and LightGBM in plain training scripts. Model files are versioned and listed in a metadata table. No experiment-tracking platform.
- **Why:** FastAPI is Python and supports async, like the workers. The storage interface makes the later move to object storage a config change. Plain scripts are enough for three small models at this volume.
- **Rejected:**
  - Django and Flask: heavier, or weaker at async.
  - HTMX and Streamlit: weaker for a review workflow.
  - MinIO from the start: one more container before it was needed.
  - MLflow: one more service to run.
  - Fine-tuning a Hugging Face model for the categorizer. Revisit if merchant names turn out too messy for TF-IDF.
- **Partly replaced:** Receipts now go to MinIO from the start, not a local volume. See "MinIO, one compose file per machine, and the CI gate".

## 2026-10-24: Postgres, a swappable LLM client, a separate GPU machine, and a web review app

- **Decided:**
  - Postgres is the main database. It holds transactions, decision records (only ever added to, never edited, with features, outputs, and versions), and review outcomes.
  - The investigation agent calls the LLM through one client interface. v1 uses a hosted API, and a self-hosted open model can replace it later.
  - The system runs on a laptop plus a separate GPU machine. The receipt reader is the GPU work.
  - Human review happens in a small web app.
- **Why:** Workers on different machines need a database they can reach over the network. Postgres also handles JSON feature logs and later drift queries. The client interface means changing the judge's provider is a config change. The review app is where reviewers' decisions are captured as labels for the screener and for drift monitoring.
- **Rejected:**
  - SQLite: works on one machine only.
  - DuckDB or Parquet as the main store: weak when several writers work at once. Fine later for analytics.
  - Hard-wiring one LLM provider.
  - Reviewing in a notebook or on the command line: no clean way to capture feedback.

## 2026-10-24: A real queue for the slow steps only, and one worker image

- **Decided:**
  - A Redis-backed queue (Arq) for the investigation agent, and probably the receipt reader.
  - The fast steps (matching, categorizer, anomaly detector, rule checks, risk screener, guardrails) run directly, as batch function calls in one pipeline process.
  - One worker codebase, with a registry of step handlers. The `WORKER_STAGES` setting picks which steps each deployment runs.
  - A job carries only the transaction ID and the step. Transaction status and decision records stay in the database. Every step can safely run twice.
- **Why:** Only the LLM judge and the receipt reader are slow, rate-limited, or likely to fail. Volume is about 1k transactions a day, with spikes at month end, so the queue is for retries, backoff, and isolating failures, not for speed. A real queue also gives delayed retries and a dead-letter queue without writing that logic ourselves.
- **Rejected:**
  - A queue for each model: adds delay and new ways to fail to steps that take milliseconds.
  - A Postgres job table: simpler, but we'd have to write the retry and job-claiming logic ourselves.
  - Kafka and RabbitMQ: far more than this volume needs.
  - A worker autoscaler: a fixed number of workers is enough. Revisit if GPU machines are rented on demand.

## 2026-10-24: Synthetic data is test data, kept separate from the real dataset

- **Decided:** Generate pass, fail, and boundary test cases for the `code` checks from the rule `params`. Build them by adding violations to real rows, not by inventing whole transactions. Anomaly test data is a separate set, built later.
- **Why:** The public data has no correct answers attached, so a rule that never fires looks the same as a broken one. Test cases generated from `params` stay in step with the policy.
- **Rejected:**
  - Adding test cases to the real dataset itself: mixes test data with the baseline.
  - Waiting until after the architecture to build synthetic data: then there's no way to tell engine bugs from rule bugs.
