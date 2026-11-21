# Pre-lock-box diagnostics

2026-11-21. **READ-ONLY. EXPLORATORY. Development folds only.** No decision is recorded here;
nothing below is a decision until you make it one.

The lock-box (2022Q3-2023Q2) was **not opened**. `scripts/diagnostics/prelockbox.py` drops those
27,690 rows at load and asserts `detection_quarter.max() < 2022Q3` before anything descends from
the frame. No count, base rate, label check, calibration figure or model fit in this memo touches
a lock-box row. Pinned artifacts were opened read-only; hashes re-verified at the end.

Numbers: `references/prelockbox_diagnostics.json`. Figures: `figures/diagnostics/`.

Working set: **213,737 pre-lock-box rows, 912 positives, 32 features.**

---

## A. Data scope
*Quarters touched: 2016Q1-2022Q2.*

**241,443 is neither "all years" nor "train+test" — it is a stale number.** It is the cohort over
*all* quarters 2016Q1-2023Q2, lock-box included, as it stood *before* the decision 119 matcher
rebuild. The current figure is **241,427** with 964 positives (decision 120C).

It reconciles exactly:

| Segment | Quarters | Rows | Positives |
|---|---|---|---|
| Phase G training window | 2016Q1-2019Q2 | 118,080 | 650 |
| Middle (dev test folds live here) | 2019Q3-2022Q2 | 95,657 | 262 |
| Lock-box | 2022Q3-2023Q2 | 27,690 | 52 (pre-registered, not recomputed) |
| **Total** | 2016Q1-2023Q2 | **241,427** | **964** |

Dev folds: fold 1 test 92 positives of 34,429 (0.267%); fold 2 63 of 29,712 (0.212%); fold 3 43 of
13,925 (0.309%). Training positives 275 / 446 / 587.

**Takeaway:** use 241,427; 241,443 is pre-rebuild and should not appear anywhere.

## B. Base rate over time
*Quarters touched: 2016Q1-2022Q2.* Figure: `diag_B_base_rate_by_quarter.png`.

0.812% (2016), 0.537, 0.400, 0.366, 0.267, 0.212 (2021), 0.309 (2022 H1). Spearman against time
**-0.851**.

It falls steadily until 2021 and then **turns up** in 2022 H1 — the first rise in the series. On
13,925 rows and 43 positives that is well inside noise, but it is worth naming because the
lock-box sits immediately after it at a pre-registered 0.188%, which is *below* the whole dev
range. Whatever is happening in 2022 is not a simple continuation.

**Takeaway:** the decline is real and monotone through 2021; 2022 breaks the monotonicity and the
lock-box prevalence is lower than any dev fold.

## C. Feature `d` — the database-size clock
*Quarters touched: 2016Q1-2022Q2.*

**`d` is a clock.** Spearman with detection quarter **0.9992**, Pearson 0.9991. Its median runs
2.2M (2016) to 10.2M (2022) — it is the count of cases with neither the drug nor the event, which
grows monotonically as FAERS accumulates.

EXPLORATORY ablation, primary model with vs without `d`, drug-clustered 2,000 draws, 0% discarded:

| Fold | lift with `d` | lift without | paired difference | AUROC with / without |
|---|---|---|---|---|
| 1 | 4.40 [1.69, 14.04] | 3.27 [1.76, 10.56] | +0.43 [-0.30, +5.91] | 0.7056 / 0.7079 |
| 2 | 3.45 [1.77, 7.49] | 2.62 [1.54, 4.99] | **+0.89 [+0.10, +2.85]** | 0.6607 / 0.6507 |
| 3 | 2.13 [1.23, 4.28] | 1.99 [1.16, 3.76] | +0.14 [-0.16, +0.81] | 0.6708 / 0.6652 |

Dropping `d` costs lift on all three folds and the fold 2 interval excludes zero, but **AUROC
barely moves and on fold 1 it slightly improves**. So `d` helps the very top of the ranked list
and contributes nothing to global discrimination.

This is not leakage under the freeze rule — `d` is known at detection. But a near-perfect proxy
for calendar time, inside a test window spanning four quarters whose base rate is itself falling,
lets the model sort partly by *when* rather than by *what*. The effect is largest on fold 1 (four
test quarters) and smallest on fold 3 (two), which is what the time-trend reading predicts.

**Takeaway:** `d` is a calendar proxy that buys top-of-list lift and no discrimination; its
contribution is real on one fold of three.

## D. Leakage audit
*Code audit plus a re-run of `scripts/audit_leakage.py` (all 7 checks PASS, rule now correctly
labelled; `references/leakage_audit_rerun_2026-11-21.json`). The tagged `leakage_audit.json` still
says `"rule": "T1"` and was restored unmodified.*

Every feature and its cutoff:

| Feature group | Features | Source | Cutoff logic |
|---|---|---|---|
| 2x2 cells + statistics | `a b c d ror ror_lcl prr chi2 q_value log_ror log_prr log_a` | `confirmation_target` <- `pair_quarter_stats` | cumulative counts built per quarter with `init_quarter >= 2014Q3 AND init_quarter <= t`, `build_pair_stats.py:220`; the row taken is the pair's own detection quarter |
| Pair history | `n_quarters_observed is_combo a_growth_1q a_growth_1q_rel` | `pair_quarter_counts` | `q.quarter <= t.detection_quarter`, `build_features.py:49`; `a_prev1` uses `x.quarter < t.detection_quarter`, line 46 |
| Drug breadth | `drug_n_events drug_sum_a` | `pair_quarter_counts` | joined on `db.quarter = t.detection_quarter`, line 103 |
| Event breadth | `event_n_drugs event_sum_a` | `pair_quarter_counts` | joined on `eb.quarter = t.detection_quarter`, line 104 |
| Shares | `drug_event_share event_drug_share` | arithmetic on `a b c` | inherits the cells' cutoff |
| Case mix | `n_cases frac_death frac_serious frac_hcp frac_consumer frac_lawyer frac_us median_age frac_female` | `ps_drug_event_cases` + `case_table` | `l.in_counting_universe AND l.init_quarter <= t.detection_quarter`, `build_features.py:81` |
| Burst | `burst_share` (+`source_clustered`) | `build_burst_stats.py` | `p.in_counting_universe and p.init_quarter <= t.detection_quarter`, line 37 |

The SQL uses an explicit allowlist at both ends (`build_features.py:26-30`), so a column added to
the target later cannot become a predictor by accident.

**One documented look-ahead remains and the audit cannot remove it:** case *content* comes from
the latest version of a case but is placed in its `init_fda_dt` quarter, so a case's fields can
reflect information added after the detection quarter it is counted in. This is recorded in
DECISIONS.md and in the audit's own `known_limitation`.

**Takeaway:** every feature's cutoff is explicit in source and the audit passes; the only
leakage left is the known case-version one, which is structural.

## E. Quarterly persistence
*Quarters touched: 2016Q1-2022Q2.*

**Not feasible as stated, for a structural reason.** `detection_quarter` *is* the first quarter the
signal rule fires (`build_pair_stats.py:183` takes `row_number() = 1`), so "how long it has been a
signal so far" is 1 for every row by construction. **163,028 of 213,737 rows** have
`first_quarter_at_3 == detection_quarter`, and the median `n_quarters_observed` is 1. Any count of
quarters the pair *remained* a signal necessarily reads quarters after detection and would leak.

The legitimate pre-detection quantity already exists: `n_quarters_observed`, quarters the pair has
been observed at a >= 3 up to and including detection (`build_features.py:38-49`).

EXPLORATORY: adding the derived gap (`n_quarters_observed - 1`) to the primary model changes
nothing — paired differences +0.001 [-0.003, +0.013], +0.065 [-0.004, +0.419], -0.008 [-0.087,
+0.042]. All straddle zero.

**Takeaway:** persistence-at-detection is degenerate, the non-degenerate version is already a
feature, and adding a derived variant does nothing.

## F. DSC label rule
*Quarters touched: 2016Q1-2022Q2.*

**The premise does not hold.** `confirmed_event_3y` is built from SrLC label changes only.
`dsc_drug_3y` and `s921_drug_3y` are **drug-level supplementary flags** carried beside Y, never
inputs to it. There is no such thing as a DSC-derived positive in this target, so "how many DSCs
fell outside 36 months" has no answer here, and no positive can flip under a DSC rule change.

What is answerable, on the 912 pre-lock-box positives:

| | n |
|---|---|
| also carry the DSC drug-level flag | 31 |
| also carry the Section 921 flag | 380 |
| carry neither | 524 |
| first confirming section AR / WP / BW / CONTRA | 554 / 342 / 15 / 1 |
| already on the label at detection | **0, by construction** |

The last line is not a finding: already-labelled pairs are *excluded from the cohort* by the
absent-at-detection rule (decision 80), not scored Y = 0.

**Takeaway:** there is nothing for a DSC rule change to operate on; drop this candidate.

## G. Censoring after 2023Q2
*Quarters touched: 2016Q1-2022Q2 for rows; gap check reads training windows only.*

Zero rows detected after 2023Q2 and none with an incomplete window — the cohort **ends** at 2023Q2
by construction (decision 59: H = 36 means it cannot extend further). SrLC coverage runs to
2026-10-06; the last in-window detection's window shuts 2026-06-30.

Gap margins under the strict quarter-end rule: fold 1 latest resolution 2019-12-31 vs open
2020-01-01; fold 2 2020-12-31 vs 2021-01-01; fold 3 2021-12-31 vs 2022-01-01. **1 day each, zero
unresolved.** Matches the lock-box's own 1-day margin. Twelve quarters is exactly 36 months, so
this is tight by design, not by luck.

**Takeaway:** censoring is handled by design; nothing to change.

## H. Calibration
*Quarters touched: 2016Q1-2022Q2.* Figure: `diag_H_calibration.png`.

| Fold | Model | Brier raw | Brier corrected | mean pred raw | mean corrected | observed |
|---|---|---|---|---|---|---|
| 1 | logistic | 0.00955 | 0.00288 | 0.0487 | 0.00079 | 0.00267 |
| 1 | PCA-3 | **0.23119** | 0.01137 | **0.4258** | 0.02229 | 0.00267 |
| 2 | logistic | 0.04409 | 0.00232 | 0.1448 | 0.00184 | 0.00212 |
| 2 | PCA-3 | 0.19934 | 0.00924 | 0.3885 | 0.01767 | 0.00212 |
| 3 | logistic | 0.06815 | 0.00317 | 0.1939 | 0.00229 | 0.00309 |
| 3 | PCA-3 | 0.21579 | 0.00930 | 0.4122 | 0.01656 | 0.00309 |

**PCA-3 is far worse calibrated than the primary, and not only in the level.** Its raw mean
prediction is 0.39-0.43 against an observed 0.002-0.003 — it predicts a coin flip for the average
signal. After the exact weight offset it still lands 5-8x above observed, where the primary lands
at 0.3-1.1x. Decision 127 scores PCA-3 on the lock-box as the pre-registered secondary; that is
fine for *ranking*, which is all it was ever claimed for, but its probabilities are unusable and
the write-up must not present them.

**Takeaway:** the primary's calibration story is unchanged; PCA-3's is materially worse and needs
saying out loud.

## I. LightGBM class weights and regularisation
*Quarters touched: 2016Q1-2022Q2.* EXPLORATORY, dev folds only. 0% of draws discarded everywhere.

"Regularised" = 4 leaves, `min_child_samples` 200, `reg_lambda` 10, `reg_alpha` 1, weighted.
"Unweighted regularised" = the same without `scale_pos_weight`.

| Fold | current | regularised | unweighted reg. | logistic (primary) |
|---|---|---|---|---|
| 1 lift | 1.63 [1.12, 2.46] | 3.92 [2.13, 11.38] | 4.30 [2.33, 11.34] | 4.40 [1.69, 14.04] |
| 1 AUROC | 0.6282 | 0.7358 | **0.7720** | 0.7056 |
| 2 lift | 2.11 [1.40, 3.83] | 2.38 [1.58, 3.93] | 2.27 [1.57, 3.62] | 3.45 [1.77, 7.49] |
| 2 AUROC | 0.6471 | 0.6807 | 0.6845 | 0.6607 |
| 3 lift | 0.87 [0.61, 1.30] | 4.13 [1.49, 13.03] | **6.95 [1.98, 24.11]** | 2.13 [1.23, 4.28] |
| 3 AUROC | 0.4561 | 0.6744 | 0.7145 | 0.6708 |

Paired against the primary logistic:

| Fold | current - logistic | regularised - logistic | unweighted reg. - logistic |
|---|---|---|---|
| 1 | **-2.59 [-12.18, -0.10]** | +0.09 [-9.72, +7.63] | +0.49 [-9.16, +7.45] |
| 2 | -1.39 [-4.81, +0.66] | -1.15 [-4.25, +0.28] | -1.26 [-4.57, +0.15] |
| 3 | **-1.32 [-3.27, -0.48]** | +2.12 [-0.70, +10.43] | **+5.07 [+0.04, +21.64]** |

**This is the finding that matters most in the memo.** The LightGBM the project has been
comparing against is badly mis-specified: 31 leaves on 275-587 training positives. Regularising it
raises fold 3 from 0.87 (below chance, AUROC 0.456) to 4.13, and fold 1 from 1.63 to 3.92.
Unweighted and regularised, it **beats the primary logistic on fold 3** with an interval that
excludes zero.

Decision 120E's pooled claim — "logistic ranks better than LightGBM, +2.24 [+0.55, +5.22]" — is
therefore a claim about *an untuned LightGBM*, not about gradient boosting. Decision 103 declined
to tune on the grounds that no gapped inner CV fits in a four-quarter training window, which is
true and applies to both models; but it does not make `num_leaves=31` a neutral default at this
sample size. Decision 122(2) already saw fold 1 fall monotonically from 9.19 at 2 leaves to 1.46 at
31 and left it, correctly, as exploratory — it now bears on a pre-registered comparator.

**Takeaway:** the headline model-comparison claim rests on a comparator that a defensible default
would beat on one fold of three.

## J. Recall check weighting
**BLOCKED — the worksheet is empty.**

`references/recall_judged_v2.csv` is byte-identical to the file written 2026-11-20 17:07: all 90
rows have a blank `judgement`, no row is marked `claude draft:`, and git reports no modification
since commit `ea18d51`. No filled copy exists under the repo, `~/Downloads`, `~/Desktop` or
`~/Documents`. Nothing can be weighted.

Two things to settle before it is filled in:

1. **10 of the 90 rows have lock-box detection quarters.** Adjudicating them is a label check on
   lock-box rows, which hard rule 1 forbids. Decision 117 took the view that this reads no model
   and selects nothing; that is defensible, but it is your rule. Unless told otherwise the
   estimate will be computed on the 80 pre-lock-box rows, with the lock-box scope reported
   separately only on request.
2. **Decision 125 requires the judgements to be yours.** If any arrive as an AI first pass pending
   review they must be distinguishable, so the estimate can be given twice: all rows, and
   reviewed-only. An unreviewed draft row is not an adjudication, and the independence of this
   sample is its entire purpose.

When it arrives: the strata are `near` 78,619, `far` 54,017, `none` 1,485,624, `matched` 9,229
(`recall_stratum_sizes_v2.json`), sampled 40 / 25 / 25. Note the sampled rows are **unmatched
candidate rows** — (pair, change) combinations the matcher rejected — not "Y = 0 rows". A pair can
be Y = 1 through a different change while one of its candidate rows is unmatched, so the stratum
miss rate bounds *matcher* error, and translates into Y error only through the confirmation side.
The baseline side (an umbrella or variant phrase on the pre-detection label) is a separate error
path this sample cannot see at all (decision 128).

---

# Decision table

| Candidate | Effect on dev folds (drug-clustered 95%) | Changes Y? | Changes feature hashes? | Recommendation |
|---|---|---|---|---|
| **DSC rule change** | none available — no DSC-derived positives exist | No | No | **Drop entirely.** The premise does not hold; nothing to change. |
| **Censoring handling** | none — 0 rows affected, 1-day margins, 0 unresolved | No | No | **Leave.** Already handled by design (decision 59). |
| **Drop feature `d`** | lift -1.13 / -0.83 / -0.14; paired +0.43 [-0.30, +5.91], **+0.89 [+0.10, +2.85]**, +0.14 [-0.16, +0.81]; AUROC flat or better | No | **Yes** — features.parquet rebuild, breaks the pin | **Post-hoc extension.** It costs top-of-list lift for no discrimination gain and the evidence that it is a time artefact is circumstantial, not a measured bias. Rebuilding Y-adjacent artifacts now invalidates the pin and the fresh recall sample. Report it as a named sensitivity instead. |
| **Add persistence** | +0.001 / +0.065 / -0.008, all straddling zero | No | **Yes** | **Drop.** Degenerate at detection; the real quantity is already a feature. |
| **LightGBM weights / regularisation** | lift 1.63→3.92, 2.11→2.38, 0.87→4.13; unweighted reg. beats the primary on fold 3, **+5.07 [+0.04, +21.64]** | No | No | **Change before the lock-box** — see below. |

**The only one I would change before opening, and the reasoning.** The LightGBM comparator is not
a result, it is a *setting*, and it is currently one no one would choose deliberately for 275-587
positives. Scoring the lock-box against it produces a comparison that is uninformative at best and
misleading at worst, and because the lock-box opens once, it cannot be fixed afterwards. It costs
nothing to fix: LightGBM is a comparator, not the primary, so changing it touches no Y, no
feature file and neither pinned hash — only the comparator's hyperparameters in decision 127 and
`phase_g_lockbox.py`.

The honest options are (a) re-specify the comparator with a pre-registered justification keyed to
sample size rather than to any dev-fold score, or (b) score both the current and a regularised
configuration and report both, which avoids choosing on performance altogether. **(b) is the
cleaner one** — it picks nothing, and it makes decision 120E's weakness visible rather than
quietly repaired.

Either way decision 120E's pooled claim needs restating as "beats an untuned LightGBM", in the
development-fold write-up, whatever the lock-box later says.

---

*Pinned artifacts re-verified after all of the above: see the closing hash check.*

---

# Addendum, 2026-11-21: section J computed, and the comparator amendment

## J. Recall check weighting — computed, but NOT an adjudication
`scripts/diagnostics/recall_weighting.py`, `references/prelockbox_recall_weighting.json`.

The worksheet arrived filled: 88 `no`, 2 `yes`. **All 90 rows are marked `claude draft`, so zero
are reviewed.** Decision 125 requires the judgements to be the owner's, so nothing below is a
recall estimate yet. The reviewed-only arm is UNDEFINED, not 100% — with no judged rows the miss
rate has no value, and reporting the arithmetic would be a fabricated number.

| Scope | Rule | n | Recall | 95% CI | implied FN |
|---|---|---|---|---|---|
| pre-lock-box | strict | 80 | 66.7% | 3.4 – 87.9 | ~4,137 |
| pre-lock-box | strict + umbrella | 80 | **9.1%** | 2.3 – 27.7 | ~83,212 |
| all quarters | strict | 90 | 67.9% | 3.7 – 88.4 | ~3,930 |
| all quarters | strict + umbrella | 90 | 9.3% | 2.4 – 27.3 | ~81,240 |
| either | reviewed only | 0 | UNDEFINED | — | — |

The 10 lock-box-quarter rows are excluded from the default scope per hard rule 1; all 10 were
drafted `no`, so including them barely moves the all-quarters arm.

**The spread is the finding: a sevenfold swing in measured recall turns entirely on how umbrella
phrases are treated.** Ten of the 38 judged `near` rows are umbrella cases — "label says
ventricular arrhythmia, PT is ventricular extrasystoles"; "serious infections generally, anal
infection not named". Under decision 128 the matcher is *supposed* to reject these, so `strict`
is the arm consistent with the project's own stated rule, and it puts recall far above the 35%
that decisions 118 and 126 use. `strict + umbrella` is not an alternative measurement; it is a
bound on what decision 128 costs.

If `strict` survives review, two things follow and neither can be acted on until it does: the
decision 126 sensitivity is driven by a recall figure roughly half the truth, so its implied miss
counts are roughly double; and decision 118's "recall is the binding constraint" would need
restating. **Do not propagate any of this before the rows are reviewed** — it rests on 2 `yes`
rows in 80, one of which the draft itself calls "closest call, check".

Also note what this sample can and cannot see: the rows are unmatched *candidate* rows, (pair,
change) combinations the matcher rejected. It bounds confirmation-side matcher error. The
baseline-side error path — an umbrella or variant phrase on the pre-detection label that should
have excluded the pair — is invisible to it (decision 128).

## Comparator amendment
Section I's recommendation was taken as a pre-registration amendment, **decision 129**, not an
edit: decision 127's text is untouched, the selection criterion (highest unweighted mean dev-fold
lift; no reference to the primary) was written before it was applied, every variant tried is on
the record, and the disclosure that the primary comparison was already visible when the criterion
was written is in the decision itself.

The lock-box will score **six** specifications, with both LightGBM configurations present. Rule
(2) reads the amended one; the original is descriptive only, so the amendment cannot be
cherry-picked after opening. The amended config is pinned by sha256 and
`scripts/diagnostics/test_phase_g_guards.py` asserts that a changed config, a changed data hash
and a wrong count each abort the run.

## Review guidance for the 90 drafted rows

`references/recall_review_aid.csv` — every pre-lock-box row with the recall estimate it produces
if your review flips it, ranked by that. Produced by `scripts/diagnostics/recall_review_aid.py`;
the worksheet itself is untouched.

**Leverage is wildly unequal, and inversely to the effort a reviewer naturally spends.** Each
judged row stands for `stratum_size / n_judged` population rows:

| Stratum | Population | Judged (pre-lock-box) | One flip moves implied misses by |
|---|---|---|---|
| `near` | 78,619 | 38 | 2,069 |
| `far` | 54,017 | 19 | 2,843 |
| `none` | 1,485,624 | 23 | **64,592** |

A single `none` row is worth **31 `near` rows**. The `none` rows are the ones that look obviously
`no` — no content token of the PT appears in the text at all — so they are the fastest to skim and
the most expensive to get wrong.

**Where each estimate actually comes from:**

- **strict, 66.7%** rests on **2 rows**, both in `near` (id26 GLUMETZA / VITAMIN B12 DECREASED,
  id40 TOPAMAX SPRINKLE / GROWTH RETARDATION — the draft calls the second "closest call, check").
  `far` and `none` contribute nothing. If any **one** `none` row flips to `yes`, recall falls
  **66.7% → 10.8%**.
- **strict + umbrella, 9.1%** is **77.6% driven by one row**: id71 CELLCEPT / CERVIX CARCINOMA,
  the only umbrella-flagged row in `none`. Its `tok_frac` is 0.00 — neither "cervix" nor
  "carcinoma" appears — but the section heading is "Lymphoma and Other Malignancies", which the
  draft read as an umbrella covering a carcinoma. That is a defensible call and it decides the
  arm. Flipping it alone moves the estimate to 30.9%.

So the review order that matters is: **the 23 `none` rows first**, then id71 specifically, then
the 2 drafted `yes` rows, then the 8 umbrella `near` rows. The remaining ~47 rows move the answer
by about 0.3–12pp each and can be checked last.

Both estimates are unstable at n = 80 in a way no confidence interval conveys, because the
instability is in *which* rows are right, not in sampling. The wide CIs (3.4–87.9 strict) are
honest about this; the point estimates are not quotable on their own either way.
