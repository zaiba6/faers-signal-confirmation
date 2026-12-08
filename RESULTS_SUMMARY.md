# Results summary

FAERS signal confirmation classifier, updated 2026-11-25. Every number here is in
[`results.json`](results.json) with its source file and provenance flag; the decision behind each
is in [`DECISIONS.md`](DECISIONS.md). **The lock-box (2022Q3–2023Q2) was opened and scored once, on
2026-11-25, on the specification frozen in [`FROZEN.md`](FROZEN.md).**

## The held-out result

27,690 pairs, 52 confirmed (0.188%), 1,470 drugs. Drug-clustered bootstrap, 2,000 draws, seed 0.
Measured random-scoring noise floor p95 = 1.63.

| Spec | Lift [95% CI] | AUROC [95% CI] | P@100 |
|---|---|---|---|
| **logistic_l2** (primary) | **4.84** [2.62, 8.37] | **0.780** [0.709, 0.843] | **0.00** |
| firth | 5.60 [2.86, 10.67] | 0.789 | 0.02 |
| lightgbm_amended | 5.49 [2.87, 11.64] | 0.795 | 0.02 |
| pca3 (pre-registered secondary) | 4.59 [2.58, 8.04] | 0.790 | 0.01 |
| lightgbm_original | 2.66 [1.38, 6.18] | 0.686 | 0.01 |
| ror_lcl baseline | 2.89 [0.71, 23.05] | 0.477 | 0.01 |

## What we can claim

1. **The model ranks.** On a window never used for anything, lift excludes 1 and clears the
   measured floor, and AUROC excludes 0.5 (decision 139). It replicates the three development folds
   and is the strongest of the four — on the smallest test set.
2. **Disproportionality alone does not rank.** `ror_lcl`'s AUROC is 0.477 on the lock-box, below
   chance for the fourth window running (decisions 110, 120E, 139).
3. **The model leans on context, not on the signal statistic.** Exact grouped Shapley values; the
   GBM's largest contributors on the lock-box are `drug_event_share` and `event_n_drugs`
   (decisions 111, 120F; `references/tables/gbm_top10.csv`).
4. **PCA-3 is indistinguishable from the primary**, replicating decision 124.

## What we cannot claim

1. **That it is usable at the operating point — or that it isn't.** Precision@100 = 0.00: zero of
   the top 100 ranked signals were confirmed, and the best-ranked confirmation sits at rank 112 of
   27,690. Decision 139 called this an operational failure. That reading does not hold: at the lift
   this model shows, **P(zero in the top 100) = 0.39** (`references/review_checks.md`), so an empty
   hundred is the single most likely outcome and separates nothing. 52 positives in 27,690 rows is
   too sparse to measure K = 100 at all. What the same file does measure, at k where the arithmetic
   works: 4 found by 250 (8.5x random), 13 by 1,000 (6.9x, 25% of all positives).
2. **That it beats LightGBM.** That was a development-fold result (+2.24 [+0.55, +5.22], decision
   120E) and the held-out window did not reproduce it (−0.64 [−3.80, +0.51]). Both numbers are
   printed; neither is averaged.
3. **That it beats the baseline a team already has.** The paired interval against `ror_lcl` does not
   exclude zero, on the dev folds or on the lock-box.
4. **That any output is a probability.** Nothing is calibrated; every slope is far below 1
   (decision 116C). The threshold is a review budget, not a probability cut-off.
5. **That any of it survives a complete Y — see below.**

## The limitation that governs everything else

The event matcher under-counts confirmations. Against the primary **strict** target (the label
names the event, decision 138) measured recall is **66.7%**, but on two judged rows of 78, with a
bootstrap interval of 44.5–100.0 — which decision 133 describes in prose as *too few confirmed
events to estimate*. A broader umbrella construct would imply 8.6%.

What that costs depends on an assumption nothing here can test (decisions 136, 137). If the missed
confirmations are unrelated to what the model thinks, fold 1's AUROC falls from 0.706 to 0.628 at
66.7% recall and to 0.49 further down the range. If they look to the model like the confirmations
it can see, AUROC is flat at 0.702–0.707 across the whole range and only lift falls. Both are
reported as the bracket they are.

The same question asked of **lift**, across all three development windows, was re-run on the
adjudicated recall (decision 150; the earlier run used the retired 35.0% figure). At 66.7% recall
the implied misses fall from 171/117/80 to 46/31/21 per window, and the simulated lift's 2.5th
percentile clears the window's own noise floor on **two windows of three** — 2.48 vs 1.37 and 2.04
vs 1.55, against 1.43 vs 1.59 on the third. **The pre-committed reading of decision 117(B) asks for
all three, so it is still not met**, and under the umbrella construct's 8.6% recall the result
fails on all three. The direction of travel is better than the provisional run showed; the bar it
was measured against has not moved.

**The recall judgements are AI-made and now partly author-verified** (decisions 130, 131, 147).
Decision 130's blank is filled: on 2026-12-01 the author blind-checked a purposive 20 of the 90
rows, with the AI's call withheld. **Both `yes` rows were upheld** — they are the entire numerator
of the strict figure — along with 12 of 12 `no` rows drawn from the stratum likeliest to hide a
missed confirmation. One `umbrella` was overturned, moving that arm 8.4% → 8.6%.

So 66.7% survives an independent read and is flagged `ai_spotchecked` rather than `ai_judged`.
What it does **not** buy: 70 of the 90 rows are still AI-only, the interval is unmoved, and the
figure still rests on two confirmed misses in 78 judged rows — decision 133's *too few confirmed
events to estimate* stands. The check raises confidence in the pass; it does not narrow anything.
One branch is now refuted rather than merely unused: sensitivity *(d) id40 → no*, which would have
put strict recall at 80.1%, is retired — the author called that row `yes` blind.

## Precision, by contrast, is now author-verified

All 52 lock-box positives were adjudicated by hand, one at a time, on a worksheet carrying no rank
or score (decisions 142, 144; `references/handcheck_results.md`).

| Figure | Count | Share |
|---|---|---|
| **Matcher precision** | 48/52 | **92.3%** |
| **Baseline leakage** (effect already labelled) | 10/52 | **19.2%, a floor** |
| Change genuinely added the effect | 40/52 | 76.9% |
| Drug mapping wrong | 4/52 | 7.7% |

The 52 are every positive in the window, so each share is exact for 2022Q3–2023Q2; the Wilson
interval (precision 81.8–97.0%) applies only to generalising elsewhere (decision 143). All four
false positives are **one** failure mode — the PT matched a procedure, a trial population, an
indication or a baseline risk factor rather than an adverse effect — and a context filter on
*"patients with X"* / *"eligible for"* would catch every one.

**The baseline filter is blind** (decision 145). SrLC stores label *changes*, never the approval
label, and the DailyMed baseline built to cover that attaches one SPL per ingredient — a different
product from the confirming one on **19 of the 52**, often a different route (PRECEDEX for IGALMI,
SALAGEN for VUITY, CETRAXAL for systemic CIPRO). Verified directly: the attached label does not
contain the term and `event_match` correctly returns False on it, so the matcher was handed the
wrong label rather than failing. `already_labelled` = 0 across all 241,427 survivors is therefore
not evidence that none was labelled — it is what a filter returns when it cannot see.

## Settled along the way

- **The falling confirmation rate is real drift, not an SrLC posting lag** (decision 135). The
  12-month rate falls fourfold from 2016 to 2021, at a horizon that closed years ago, and both
  lock-box cohorts sit below 2021 at twelve months. The low lock-box base rate is the trend, not
  missing data.
- **No survival analysis is needed** (decision 132): right-censoring is removed at cohort entry, and
  all 241,427 rows have a complete 36-month window, verified.
- **Umbrella label terms match on neither side of Y** (decision 128); the bias that leaves is
  unknown in sign.
