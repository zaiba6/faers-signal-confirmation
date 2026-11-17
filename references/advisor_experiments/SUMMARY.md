# Advisor experiment set — what each part shows

Decision 121 (design, written first) and 122 (results). **Exploratory.** Nothing here changes a
pre-registered choice: the primary target is still `confirmed_event_3y`, the primary model is still
the L2 logistic at C = 1.0, and no configuration below may become a headline without being
pre-registered and run again.

Two things to carry into every table. The **no-gap split's test window is truncated at 2022Q2**
(`nogap_trunc`), because 2022Q3–2023Q2 is the lock-box — so it is not comparable with the no-gap
numbers in `model_results_*.json`. And **fold 3 is not in this set**, because the request named
fold 1, fold 2 and no-gap.

## Part 1 — outcome window

Confirmations arrive with a long tail. Half of them land by month 15.5, 73.4% by month 24, and the
last year of the 36-month window carries the remaining 26.6%. **Shortening the window to 24 months
drops 256 of 964 positives.** The tail is not stable across detection years: 2016 confirms 77.1%
within 24 months, 2018 only 65.2%, 2023 only 62.1%.

Run on the 24-month target, the logistic holds its ranking on roughly a third fewer positives —
lift 4.33, 3.50, 3.16 against 4.40, 3.45, 2.99 at 36 months — while LightGBM falls below its noise
floor on the 24-month fold 2 (1.43 against a floor of 1.77). The ROR baseline is erratic in both:
below the floor on both gapped folds, and above every model on both no-gap splits (3.67 at 36
months, 6.81 at 24).

## Part 2 — LightGBM complexity

All 30 configurations clear their noise floor. Depth behaves completely differently on each split.
On fold 1 the shallowest model is far the strongest (2 leaves: lift 9.19, AUROC 0.759) and lift
falls monotonically as leaves are added, down to 1.46 at the default 31. On fold 2 depth barely
matters at all — every configuration lands between 1.79 and 2.33. On the no-gap split the best is 8
leaves at 3.29 and the spread is 2.29 to 3.29.

The 9.19 on fold 1 is a single-split result: the same 2-leaf model scores 2.27 on fold 2 and 3.02
on no-gap. `min_child_samples` does nothing at 2 leaves (the two rows are identical) and has no
consistent direction elsewhere.

## Part 3 — regularisation

Every one of the 36 fits clears its noise floor, and the spread of lift within a split is narrow:
2.94–4.41 on fold 1, 3.24–3.62 on fold 2, 2.95–3.31 on no-gap. Penalty type makes less difference
than the split does.

Two things move in opposite directions as the penalty is tightened. **AUPRC-based lift tends to
fall** on fold 1 (4.40 at C=1 to 2.94 at C=0.001 under L2) while **AUROC rises** on every split and
under every penalty (fold 1: 0.706 → 0.734 L2, 0.708 → 0.746 L1; fold 2: 0.661 → 0.681; no-gap:
0.683 → 0.691). Heavier shrinkage trades the top of the ranking for the middle of it.

L1 at C=0.001 keeps 7 coefficients on fold 1, 10 on fold 2 and 20 on no-gap — the sparse models
disagree about *which* features to keep.

**Coefficient stability is the clearest result in this part, and it is not flattering.** At C=1 the
fold 1 and fold 2 coefficient vectors correlate **−0.49** under L2 and **−0.36** under L1: the two
fits point in opposite directions. Correlation rises steadily as the penalty tightens, reaching
0.95 (L2, C=0.001) and 0.96 (L1, C=0.001) between folds 1 and 2. Sign flips across the three fits
run 7–10 out of 36 coefficients at every setting, and rise to 18 for L1 at C=0.001, where most
coefficients are zero in some fits and not others.

## Part 4 — dimensionality reduction

Every configuration clears its noise floor.

**Block PCA.** The eight disproportionality features are not one thing: PC1 takes 43–49% of their
variance and three components reach only 73–79%. PC1 loads almost purely on the four ratio
statistics (ror 0.51, ror_lcl 0.51, chi2 0.50, prr 0.48) with the 2×2 cells near zero; PC2 is the
cell counts (a 0.70, c 0.71). Collapsing the block to 1 component costs performance on all three
splits (3.48, 2.80, 2.77); 3 components restores fold 1 to 4.40, matching the untouched feature
set. Keeping 90% of variance needs a different number of components on fold 2 than on the other two
splits.

**All-feature PCA.** The feature set has no dominant direction — PC1 takes 17.2% and three
components reach 37.7%. Three components nonetheless score 3.59, 3.68 and 3.32, close to the full
32-feature model, with **higher AUROC on fold 1 than any part 3 configuration except sparse L1**
(0.727 at k=3, 0.744 at k=5). PC1 mixes volume (log_a 0.32, n_quarters_observed 0.31) against
disproportionality (log_prr −0.29, log_ror −0.29); PC2 is the ratio statistics alone (chi2 0.41,
ror_lcl 0.41, ror 0.40, prr 0.37).

**The 3-component model is the only configuration in this entire set whose coefficients are stable
across all three fits**: correlations 0.99, 1.00 and 0.98, zero sign flips. Stability degrades
immediately as components are added — k=5 drops to 0.62/0.65/0.96 with 2 sign flips, k=10 to
0.70/0.70/0.89 with 4. Component signs were aligned before comparison (decision 121), so these are
not an artefact of eigenvector sign.
