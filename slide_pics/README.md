# slide_pics

Everything that could go on a slide, in one folder. The `slide_*` files are built
here; the rest are COPIES of `figures/`, so regenerate the source and re-copy
rather than editing anything in this folder.

Refresh:

    /usr/local/bin/python3 scripts/slide_figures.py
    cp figures/story/*.png figures/diagnostics/*.png figures/*.png slide_pics/

## Built for the deck — the lock-box, which nothing else draws

| file | shows |
|---|---|
| `slide_01_lockbox_result.png` | lift and AUROC, all six models, held-out window |
| `slide_02_recall_at_k.png` | confirmations found for k rows read, against random |
| `slide_03_handcheck.png` | the 52 positives split 38 / 10 / 4 |
| `slide_04_study_design.png` | train / 12-quarter gap / test, all four windows |
| `slide_05_not_just_volume.png` | the model vs report volume, ROR, events-per-drug |

## The plain-language set — DEVELOPMENT folds, not the lock-box

Tested on 2020, 2021 and 2022 H1. Good slides, but do not present them as the
held-out result.

| file | shows |
|---|---|
| `story_01_cohort_funnel.png` | 1.1M pairs down to 241,427 |
| `story_02_positive_rate_by_year.png` | early detections 4x likelier to confirm |
| `story_03_time_to_label_change.png` | median 15.5 months; justifies the 36-month horizon |
| `story_04_lift_per_fold.png` | lift per fold against each window's noise floor |
| `story_05_ror_as_ranker.png` | ROR does not rank confirmation |
| `story_06_what_the_model_uses.png` | grouped SHAP, PRIMARY logistic — use this one |
| `story_07_stability.png` | unstable coefficients, stable predictions |
| `story_08_y_incompleteness.png` | holds on two windows of three (decision 150) |
| `story_09_calibration.png` | scores are a ranking, never a probability |
| `gbm_shap_summary.png` | lock-box, but the GBM COMPARATOR with raw column names |
| `sample_rows.png` | eight worked rows, four confirmed and four not |

## Technical and exploratory — backup slides and the appendix

`phase_c_*` are the phase C analysis outputs on the development folds
(2026-11-17, consistent with the current data). `diag_*` and `posting_lag` are
marked EXPLORATORY in the scripts that write them. `pca3_confirmatory` is the
secondary model's agreement across training windows.

## Deliberately not copied

`phase_c_pr_sensitivity_evans_*.png` and `phase_c_pr_sensitivity_strict_*.png`
are the alternative signal-rule arms, built 2026-11-15 from cohorts that predate
the decision 119 matcher fix applied on 11-17 (decision 152). No current
artefact cites them. If you ever show them, say they are on the pre-119 matcher.
