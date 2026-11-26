# FROZEN — pre-lock-box specification

**Frozen state: commit `c07f8f1` plus this file. Nothing below changes again.**
Tags: `prelockbox-final` (original), `prelockbox-final-v2` (reissue, 2026-11-25).

**REISSUE, recorded rather than silently applied.** After the original tag, one row of section 1 was
amended on the author's instruction to state that the PRIMARY target is strict Y and that
strict+umbrella is a sensitivity on a broader construct (decision 138), and section 6 was rewritten
to match. This changes NOTHING that phase G computes: the target was already `confirmed_event_3y`
and still is. It is a clarification of what the number means, made before the lock-box was opened,
and the diff is in commit `28c1ff8`. If any line here has to change, the lock-box run does not happen until
a new `DECISIONS.md` entry says why, and this file is reissued with a new hash.

This file does not replace the pre-registrations. Decisions **127** (what phase G scores, the
metrics, the intervals, the reading of every comparison, including non-replication) and **129**
(the LightGBM amendment) already bind, and where this file restates them it is a restatement, not
a new choice. One thing here is new and is marked as such: the decision threshold.

## 1. Cohort and signal rule

| Item | Value | Source |
|---|---|---|
| Signal rule | `a >= 3 AND ror_lcl > 1` | decision 107, `scripts/signal_rule.py` |
| Retired | the T1 / T2 / T3 labels; `evans` and `strict` survive only as named sensitivity arms | decision 107 |
| Cohort | 241,427 pairs, 964 confirmed (0.40%) | decision 120C |
| Detection window | 2016Q1 – 2023Q2; pairs first firing later are **excluded**, never labelled 0 | decisions 80, 132 |
| Target (**primary**) | `confirmed_event_3y` - STRICT Y: the SrLC change names the event - H = 36 months, clock from the END of the detection quarter | decisions 117, 128, **138** |
| Target (sensitivity only) | strict+umbrella is a BROADER CONSTRUCT, reported as a sensitivity and never as the corrected truth | decision 138 |
| Excluded | `source_clustered = 1` (burst pairs) | decision 87 |

## 2. Feature set — 33 features, fixed

`a`, `b`, `c`, `d`, `ror`, `ror_lcl`, `prr`, `chi2`, `q_value`, `burst_share`, `source_clustered`,
`n_quarters_observed`, `is_combo`, `a_growth_1q`, `a_growth_1q_rel`, `drug_n_events`, `drug_sum_a`,
`event_n_drugs`, `event_sum_a`, `drug_event_share`, `event_drug_share`, `n_cases`, `frac_death`,
`frac_serious`, `frac_hcp`, `frac_consumer`, `frac_lawyer`, `frac_us`, `median_age`, `frac_female`,
`log_ror`, `log_prr`, `log_a`.

Dropped by rule, not by result: the identifier columns, `first_quarter_at_3` (degenerate — the
detection quarter IS the first firing quarter for 163,028 of 213,737 rows), and every outcome-derived
column. **`d` stays in**, although it is a calendar clock (Spearman 0.9992 with detection quarter)
and dropping it improves AUROC on two folds: that change was found after the folds were scored, so
it is a post-hoc extension and is not made here.

## 3. Models and hyperparameters

| Spec | Configuration | Source |
|---|---|---|
| `logistic_l2` (**primary**) | L2, `C = 1.0`, `max_iter = 2000`, `class_weight = "balanced"`, median imputation + indicator, standardised | decision 103, `phase_c_folds.C_FIXED` |
| `lightgbm_amended` | `n_estimators 100`, `lr 0.05`, `num_leaves 4`, `min_child_samples 200`, `subsample 0.8/freq 1`, `colsample 0.8`, `reg_lambda 10.0`, `reg_alpha 1.0`, no class weighting, `random_state 0` | decision 129; sha256 `6db222738d0f08bc…` pinned in `phase_g_lockbox.py` |
| `lightgbm_original` | the pre-registered 31-leaf configuration, scored as well | decision 129 |
| `pca3` | 3 components, pre-registered secondary | decisions 123, 124 |
| `ror_lcl_baseline` | `ror_lcl`, no model | decision 110 |
| `firth` | penalised logistic, `scripts/firth.py` | decision 115 |

Phase G scores **all six**. The wrap-up brief said "both models"; that is narrower than decision 127
and the pre-registration wins — dropping four specs after seeing dev results is selection.

Training window for phase G: **2016Q1 – 2019Q2**, 118,080 rows, 650 positives. Test: **2022Q3 – 2023Q2**,
27,690 rows, 52 positives, 0.188%.

## 4. Decision threshold — NEW, and set without reference to any outcome

Nothing here is calibrated: every slope is 0.16–0.56 and raw probabilities run one to two orders of
magnitude high (decision 116C). A probability cut-off would therefore be meaningless, so the
threshold is defined as a **review budget**:

> **K = 100 signals per test window**, taken in descending model score. The operating threshold is
> the score of the 100th-ranked signal, whatever that score is.

K = 100 is a workload statement, not a tuned value: it is roughly one working week of manual review
and it was fixed before any lock-box number existed. Reported at K: precision@100, recall@100, and
the count of confirmations captured. P@100 gets a drug-clustered bootstrap interval on the same
2,000 draws, seed 0, as every other interval here.

## 5. Evaluation, intervals, and what counts as a result

- AUROC and AUPRC; **AUPRC lift = AUPRC ÷ test prevalence**, reported for the lock-box and all three
  dev folds side by side, because the lock-box prevalence (0.188%) is below every fold and raw AUPRC
  is not comparable across them.
- Drug-clustered paired bootstrap, 2,000 draws, seed 0, one index set shared across models.
- Lift is read against a **measured** random-scoring noise floor (200 draws, p95), not against 1.0.
- Calibration: Brier, BSS, intercept and slope, plus a calibration plot.
- Non-replication is a result and is reported as one (decision 127). No retuning after the run, for
  any reason, including a bad one.

## 6. What is frozen but NOT settled

The freeze fixes the specification. It does not fix the two things that decide what the numbers mean:

1. **Y is incomplete by an amount this project cannot pin down.** Against the primary strict target
   matcher recall is **66.7%** (bootstrap 44.5 – 100.0), on 2 judged rows of 78, which decision 133
   describes in prose as too few confirmed events to estimate; the broader umbrella construct would
   imply 8.4% (decisions 134, 138). Decisions 136 and 137 bracket what that costs: under a
   non-differential assumption the ranking collapses, under a favourable differential one AUROC is
   flat and only lift falls. Nothing measures which holds. Phase G scores against the same Y, so a
   good lock-box result inherits this whole.
2. **The recall judgements are AI-made and not author-verified** (decisions 130, 131). The line
   "Author spot-checked rows: ___" in decision 130 is still blank.

Neither is a reason to delay the freeze; both are reasons the lock-box result cannot be read as a
clean verdict.
