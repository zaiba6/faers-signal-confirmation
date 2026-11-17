# Slide number check — signal rule only (a ≥ 3, ror_lcl > 1)

Verified 2026-11-16 against the committed pipeline outputs. **No code, data or decisions were
changed. The lock-box (2022Q3–2023Q2) was not opened.**

| # | claim | slide value | confirmed value | source | status |
|---|---|---|---|---|---|
| 1 | Final cohort | 241,443 pairs, 966 positives, 0.40% | 241,443 / 966 / 0.4001% | `data/processed/confirmation_target.parquet` (matches `features.parquet`) | **OK** |
| 2 | Y definition | absent at detection AND named by an SrLC within 36 months | exactly that; 0 rows with `already_labelled=1` survive | `DECISIONS.md` 74–78, 99–101; `figures/sample_rows_caption.txt` | **OK** |
| 3 | Split, 12-quarter gap | — | **2 folds.** f1: train 2016Q1–2016Q4 → test 2020Q1–2020Q4. f2: train 2016Q1–2017Q4 → test 2021Q1–2021Q4. Gap = 12 quarters in both | `references/phase_c_confirmed_event_3y.json` | **OK** |
| 4 | No label leak across the gap | — | Audit 5/5 PASS. Separately, per fold: last train label resolves 2019-12-26 (test opens 2020-01-01) and 2020-11-27 (opens 2021-01-01) | `references/leakage_audit.json`; `phase_c_*.json` `last_train_label_resolved` | **OK** |
| 5 | Per-fold positives | — | f1 train 33,882 / 277 / 0.818%; test 34,440 / 93 / 0.270%. f2 train 65,718 / 446 / 0.679%; test 29,711 / 63 / 0.212% | `phase_c_confirmed_event_3y.json` | **OK** |
| 6 | Logistic 3.60×, LightGBM 2.12× | presented as "the" result | **Neither is a fold result.** Both come from the **no-gap** single split (train ≤2020Q4, test 2021Q1–2023Q2). Gapped folds: logistic **4.33×** (f1) and **3.60×** (f2); LightGBM **2.33×** (f1) and **1.69×** (f2) | `references/model_results_confirmed_event_3y.json` vs `phase_c_*.json` | **WRONG** |
| 7 | "Logistic 6 of 6, LightGBM 1 of 6" | — | Across all 3 rules × 2 folds: logistic **6/6**, LightGBM **5/6** (only strict-rule fold 2 fails, 1.64 vs 1.66). **For the signal rule alone: logistic 2/2 and LightGBM 2/2** | `phase_c_*.json`, `random_lift_null.p95` | **WRONG** |
| 8 | ror_lcl AUROC 0.40–0.52 | range across 3 rules | Signal rule only: **0.4259** (f1), **0.4828** (f2). The 0.40 and 0.52 ends belong to the strict rule | `phase_c_confirmed_event_3y.json` | **NEEDS CAVEAT** |
| 9 | AUROC/AUPRC per fold | — | f1 logistic AUPRC 0.0117 / AUROC 0.7002; LightGBM 0.0063 / 0.6852. f2 logistic 0.0076 / 0.6589; LightGBM 0.0036 / 0.6106 | `phase_c_confirmed_event_3y.json` | **OK** |
| 9b | Bootstrap 95% CIs | — | **Do not exist.** No bootstrap has been run; that is a later phase | — | **NEEDS CAVEAT** |
| 10 | CV preferred logistic before the test set | — | True for the no-gap run: CV AP 0.01186 (logistic, C=0.01) vs 0.00900 (LightGBM), inside train only. **The gapped folds do no tuning at all** — hyperparameters fixed a priori at C=1.0 and 100 trees | `model_results_confirmed_event_3y.json` `cv_*`; `phase_c_*.json` `hyperparameters.tuned=false` | **NEEDS CAVEAT** |
| 11 | Top 5 logistic coefficients | — | See below — and they are **not stable across folds** | refit of the committed spec, read-only | **NEEDS CAVEAT** |

## What must change on the slides

1. **The headline pair "3.60× / 2.12×" is from the no-gap split, not the gapped folds.** Pick one
   and say which. If the slide is about the gapped design, the numbers are 4.33× and 2.33× (fold 1)
   and 3.60× and 1.69× (fold 2). The 3.60 appearing in both places is a coincidence, not agreement.
2. **"LightGBM clears the noise floor in 1 of 6" is wrong — it is 5 of 6.** And for the single rule
   you are now reporting, **both models clear in 2 of 2**. The claim that logistic separates itself
   from LightGBM on the noise floor does not hold for this rule. What does distinguish them is the
   size of the lift (4.33 and 3.60 against 2.33 and 1.69) and the CV result in item 10.
3. **"6 of 6" counted 3 rules × 2 folds.** With one rule there are only 2 folds. Any "of 6" on a
   slide has to become "of 2", and the other four cells are sensitivity runs on rules you no longer
   report.
4. **ROR lower CI as a ranker: say 0.43 and 0.48, not "0.40 to 0.52."** The wider range mixes in the
   strict rule. The point survives and is stronger when stated cleanly: on this rule the
   disproportionality statistic ranks at or slightly below chance.
5. **Add "no confidence intervals yet" wherever a model is compared to another.** With 93 and 63 test
   positives, fold 1 vs fold 2 differences are not interpretable, and neither is logistic vs
   LightGBM on a single fold.
6. **Every number above is a development-fold result.** The lock-box (2022Q3–2023Q2, 27,700 pairs,
   53 positives) has never been scored. Any slide implying a final held-out estimate needs that
   stated.

## Slide 10 — logistic coefficients

Standardized (the pipeline scales every feature before fitting), from the **no-gap** model, which
is the one with a tuned C and the stable fit:

| feature | coef | plain meaning |
|---|---|---|
| `drug_n_events` | **−0.85** | the more distinct events a drug already has signals for, the less likely any one of them is confirmed |
| `a_growth_1q` | **−0.44** | a jump in report count in the quarter just before detection points away from confirmation |
| `event_n_drugs` | **+0.43** | events that are flagged across many different drugs are more likely to be confirmed |
| `log_a` | **+0.36** | more reports behind the signal, more likely confirmed |
| `d` | **−0.35** | the larger the rest of the database at detection, the lower the odds |

**The caveat that has to go on this slide.** These coefficients are not stable. Refitting on the two
gapped folds flips the biggest ones: `ror_lcl` is **+2.26** on fold 1 and **−4.65** on fold 2, and
`chi2` goes **−2.72** then **+1.99**. The 2×2 cells, ROR, PRR and chi-squared are near-collinear, so
the penalty splits weight between them differently in each fit. Read the table as "these features
carry signal", not as effect sizes, and do not state a direction for any disproportionality term.

---

# Addendum, 2026-11-17

## Which sources decide Y = 1 (slide 3 and the report's data section)

`confirmed_event_3y` — the label on every model in this project — is decided by **SrLC
(Safety-related Labeling Changes) alone**, from
`data/processed/labels/s2_label_changes.parquet`. A row is Y = 1 when, within 36 months of the
detection quarter closing:

1. the **same product** (equal normalised component sets) had an SrLC, **and**
2. that change landed in a **risk-bearing section** — boxed warning, warnings and precautions,
   adverse reactions, or contraindications — **and**
3. the **MedDRA PT appears in the changed label text** (`scripts/event_match.py`), **and**
4. the event was **not already on the label in force at detection** (the baseline rule).

**DailyMed is not a source of Y.** It supplies the *baseline* — the SPL version history used to
find which label was in force at detection, for step 4. It never creates a positive.

**Drug Safety Communications and Section 921 postings are not sources of Y either.** They are
carried as the separate drug-level columns `dsc_drug_3y` and `s921_drug_3y`, reported as
supplementary, and no model uses them as a target. DSC matching is name-in-title/URL only, because
the DSC index titles are truncated.

**Slide 3 fix:** list SrLC as the sole decider of Y, DailyMed as the baseline source, and DSC /
Section 921 as supplementary drug-level flags that do not enter the label. Source:
`scripts/build_confirmation_target.py` module docstring and lines 251-268; DECISIONS.md 74-78,
99-101.

## Items now closed

| claim | status at the last check | now |
|---|---|---|
| 9b — bootstrap 95% CIs | did not exist | **done**, `references/phase_c_bootstrap_confirmed_event_3y.json` |
| 8 — ROR as a ranker | point estimates only | **with CIs**: fold 1 AUROC 0.426 [0.365, 0.491] (entirely below chance), fold 2 0.483 [0.408, 0.563] |
| 11 — coefficient table | unstable, flagged | **replaced** by grouped SHAP, `references/phase_c_shap_confirmed_event_3y.json` |
| decision 81 sensitivity check | open | **closed**, shortcut kept at 1.89% against a 10% threshold |

## Further slide changes

7. **"Logistic is better than LightGBM" needs the paired result, not two overlapping CIs.** Say:
   on fold 2 the paired difference in AUPRC is +0.0040 [+0.0006, +0.0120], logistic ahead in 99.1%
   of 2,000 draws; on fold 1 it is +0.0054 [-0.0028, +0.0315], 78%. Established on one fold, not
   both. Paired AUROC straddles zero in both folds.
8. **Slide 9 (coefficients) becomes slide 9 (grouped contribution), and the claim shrinks.**
   The only finding stable across both folds is that **context features dominate** (50.1% and 57.5%
   of mean |SHAP|) while **disproportionality does not** (24.4% then 6.1%). Do not present the four
   group shares as stable; present context's dominance.
9. **Add the Y-inflation limitation to the data slide.** 3 of 30 hand-checked positives were
   already on the label under another name (`results/synonym_handcheck.md`).

## Robustness: clustered bootstrap

The intervals above resample test rows independently, but signals cluster by drug (fold 1: 93
positives on 72 drugs; fold 2: 63 on 58), so a row bootstrap could be too narrow. Resampling whole
drugs instead changes almost nothing — fold 2 logistic lift 3.60 [1.85, 7.87] by row against
[1.82, 8.25] by drug, and every conclusion keeps its sign. Quote the clustered interval; the row
one is reported beside it in `references/phase_c_bootstrap_confirmed_event_3y.json`.
