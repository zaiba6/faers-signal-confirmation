# FAERS Signal Confirmation Classifier

Will a statistical drug safety signal turn into a real FDA label change, or fade into noise?

A supervised classifier that predicts, using only information available at the quarter a
drug-adverse event signal is first detected in FAERS, whether an FDA safety labelling change
will name that event within the next 36 months. Applied statistics course project.

Every methodological choice, its evidence and the order it was made in is in
[`DECISIONS.md`](DECISIONS.md) (124 numbered decisions plus a limitations block). Headline
numbers and figures are in [`RESULTS_SUMMARY.md`](RESULTS_SUMMARY.md) and `figures/story/`.

> **Status:** cohort, target, features, leakage audit and all development-fold modelling are
> done. The lock-box (2022Q3-2023Q2) has never been scored and stays shut until phase G is run
> with `--open-lockbox`. Two items wait on human adjudication: a fresh matcher-recall sample
> and the umbrella-term rule.

## Research question

Using only information available at the time a signal is first detected, can we predict whether
it will be confirmed by an FDA safety-related labelling change within a fixed follow-up window?

## Approach

**One detection rule.** A pair is a signal when `a >= 3` and the lower 95% CI of its ROR exceeds
1, computed on cumulative 2x2 counts quarter by quarter using only cases received up to that
quarter. This is "the signal rule" (decision 107). Two stricter rules, Evans and a
BH-FDR-corrected one, are kept and run only as sensitivity analyses, writing to
`_sensitivity_<key>` artifacts so they can never be mistaken for the headline.

**Absent-at-detection outcome.** Y = 1 means the event was absent from the drug's DailyMed label
in force at the detection quarter, and a Safety-related Labeling Change named it in a risk
section within 36 months. Pairs whose label already carried the event are dropped from the
cohort, not scored as negatives, so no positive is a restatement of something already known.
SrLC decides Y; DailyMed supplies only the baseline. A pair is only checked against a label for
the same product.

**Gapped temporal folds plus a lock-box.** Training must end at least 36 months before a test
window opens, so every training label has resolved. Three folds: train 2016, test 2020; train
2016-2017, test 2021; train 2016-2018, test 2022H1. The third window is forced, not chosen, and
the report says so. 2022Q3-2023Q2 is a lock-box, scored once at the very end.

**Models.** L2 logistic regression at C = 1.0 is the primary specification. LightGBM, Firth
penalised logistic and raw `ror_lcl` are comparators; a 3-component PCA logistic is a
pre-registered secondary (decisions 123-124). Hyperparameters are fixed, not tuned: no gapped
inner CV fits inside a four-quarter training window.

**Evaluation.** Lift (AUPRC divided by test prevalence) with a drug-clustered paired bootstrap,
2,000 draws, one index set shared by every model so differences are paired. Lift rather than
AUPRC because the folds' base rates differ. Every lift is read against a measured random-scoring
noise floor, not against 1.0. AUROC and precision@100 are reported alongside.

**Interpretability.** Exact grouped Shapley values. The model is linear on the transformed
features, so phi_j = beta_j (z_j - mean z_j) is closed form; no sampling and no `shap`
dependency.

## Headline results

Read each line with its caveat; none is a clinical claim.

- **The model ranks.** Logistic lift 4.40, 3.45, 2.13 across the three folds, every
  drug-clustered CI excluding 1.0 and every AUROC CI excluding 0.5. The top of the ranked list
  is roughly three times richer in future label changes than the cohort average.
- **It beats the tree.** Pooled paired lift difference over three folds, logistic minus
  LightGBM, +2.24 [+0.55, +5.22] drug-clustered, excluding zero against a rule written before
  fold 3 was fitted.
- **It does NOT beat the baseline a PV team already has.** Logistic minus `ror_lcl` pools to
  -0.93 [-10.21, +4.86]. The claim is unestablished and visibly unstable: one positive moving in
  fold 3 flipped its sign.
- **Disproportionality does not rank confirmation.** `ror_lcl`'s AUROC is 0.430, 0.483, 0.522 -
  never meaningfully above chance, and on fold 1 its CI sits wholly below 0.5.
- **Nothing here is a probability.** The weighted models run 18-82x the observed rate with
  negative Brier skill; a known offset fixes the level but every calibration slope is 0.16-0.56.
  Firth is the only model whose raw output reads as a probability.
- **Every lift is conditional on Y's completeness, and the pre-registered test of that failed on
  two folds of three.** Matcher recall is the binding constraint on the whole project.

## Repository structure

```
faers-signal-confirmation/
    README.md  DATA_PLAN.md  DECISIONS.md  RESULTS_SUMMARY.md  requirements.txt
    data/
        raw/            # dailymed/ and labels/ only. NO FAERS tables here.
        interim/        # faers_raw.duckdb - the only local copy of the raw FAERS tables
        processed/      # case table, pair stats, target, features (not committed)
    scripts/            # the pipeline, one concern per file
    references/         # data dictionaries, hand-judged samples, result JSONs
    results/            # phase reports, archived pre-rebuild snapshots
    figures/            # figures/story/ is the report figure set
    report/  slides/  notebooks/  app/
```

### Pipeline, in run order

| Step | Script | Writes |
|---|---|---|
| 1 | `profile_raw_data.py` | `data/interim/faers_raw.duckdb` + column profile |
| 2 | `build_case_table.py` | `case_table.parquet`, `ps_drug_event_cases.parquet` |
| 3 | `build_pair_stats.py` | `pair_quarter_counts/stats.parquet`, `detected_pairs.parquet` |
| 4 | `build_burst_stats.py` | `burst_stats.parquet` (single-source clustering guard) |
| 5 | `parse_labels_s1/s2.py`, `labels_s3_dsc.py` | SrLC, Section 921 and DSC tables |
| 6 | `phase_b1_map_setids.py` | `drug_ai` to DailyMed set ids |
| 7 | `phase_b2_label_history.py` | label version history; `--step rule` writes `baseline_label.parquet` |
| 8 | `build_confirmation_target.py` | `confirmation_target.parquet` (Y, cohort cascade) |
| 9 | `build_features.py` | `features.parquet`, 32 features frozen at detection |
| 10 | `audit_leakage.py` | leakage audit; exits 1 on failure. Run before trusting any number |
| 11 | `phase_c_splits.py` | fold fits; builds the lock-box without opening it |
| 12 | `phase_c_bootstrap.py` | paired row and drug bootstraps, pooled across folds |
| 13 | `phase_c_shap.py`, `phase_c_rare_event.py`, `pca3_confirmatory.py` | SHAP, Firth/AUPRG/calibration, PCA-3 |
| 14 | `phase_c_y_incompleteness.py` | the two-arm Y-recall sensitivity |
| 15 | `phase_g_lockbox.py` | **refuses to run without `--open-lockbox`** |

`signal_rule.py` holds the rule definition and the artifact naming convention; `phase_c_folds.py`
holds the split design. Both exist because three scripts once carried their own copies and drifted.

## Data

**Raw FAERS is not in `data/raw/`.** `data/raw/` holds only `dailymed/` and `labels/`. The DEMO,
DRUG, REAC and OUTC tables live in two places and nowhere else:

- `data/interim/faers_raw.duckdb` (6.6 GB, gitignored). The only local copy. **Do not delete it**
  - see the standing note at the end of `DECISIONS.md`. Only `profile_raw_data.py`,
  `clean_demo.py`, `build_case_table.py` and `spot_checks.py` read it; the rebuild chain does not.
- `~/Developer/faers-raw-archive` (1.87 GB zstd parquet, outside the repo, not in git), written by
  `scripts/archive_raw_faers.py` with a MANIFEST and verified table by table. Parquet rather than
  a copy of the `.duckdb` file, because a DuckDB database is tied to its storage format version.
  This archive still needs copying off the machine.

To rebuild from scratch, download the quarterly ASCII extracts into `data/raw/` (one
`faers_ascii_YYYYqQ` folder per quarter) and start at step 1. Output columns are described in
`references/case_tables_data_dictionary.md`.

| Purpose | Source |
|---|---|
| Adverse event reports | [FAERS quarterly extracts](https://fis.fda.gov/extensions/FPD-QDE-FAERS/FPD-QDE-FAERS.html) |
| Drug names | FAERS `prod_ai`, used as is; no RxNorm or brand-to-generic mapping |
| Outcome (Y) | [SrLC database](https://www.accessdata.fda.gov/scripts/cder/safetylabelingchanges/index.cfm) |
| Baseline label at detection | [DailyMed SPL version history](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm) |
| Secondary flags only | [Section 921 potential signals](https://www.fda.gov/drugs/fdas-adverse-event-reporting-system-faers/potential-signals-serious-risksnew-safety-information-identified-fda-adverse-event-reporting-system), [Drug Safety Communications](https://www.fda.gov/drugs/drug-safety-and-availability/drug-safety-communications) |

## Getting started

```bash
python3 -m venv .venv && source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

`pyarrow` is deliberately absent. Parquet is written through DuckDB's `COPY ... (format parquet)`
throughout, so `DataFrame.to_parquet` will not work in this environment.

## Deliverables roadmap

- [x] Project proposal
- [x] Data collection and cleaning
- [x] EDA and baseline model
- [x] Target definition, baseline-label rule and leakage audit
- [x] Advanced modelling and temporal validation (phase C: folds, bootstraps, SHAP, Firth, PCA-3)
- [ ] Umbrella-term rule (candidates drafted, awaiting a pick)
- [ ] Fresh matcher-recall sample (`references/recall_judged_v2.csv`, awaiting adjudication)
- [ ] Lock-box evaluation (pre-registered, script guarded, not run)
- [ ] Interactive app
- [ ] Final report
- [ ] Presentation and reflection

## Limitations

FAERS is a spontaneous reporting system: reports do not prove causation, and reporting rates move
with media attention, drug age and reporter behaviour. An FDA labelling change is a proxy for a
true safety signal, not ground truth. Beyond that, three limits bind hardest here: the event
matcher is lexical and its recall is roughly a third, so Y is incomplete in a way that the
pre-registered sensitivity could not survive on two folds of three; no model in the project is
calibrated, so results are rankings and never risks; and the coefficient table cannot be read as
effect sizes, because near-collinear disproportionality terms trade weight between folds without
moving the ranking.

The full list, with the decision number behind each line, is the **Limitations** block of
[`DECISIONS.md`](DECISIONS.md). Read it before quoting any number from this repository.

## Author

Zaiba. Built for an applied statistics course project.

## Rebuilding every reported result

```bash
./rebuild.sh
```

One command, from `data/processed`. Deterministic: fixed seeds, no tuning, no network. It writes
`results.json` (every headline number with its CI, source file and provenance flag),
`references/tables/*.csv` and `.tex`, and the figures under `figures/`.

It deliberately does **not** rebuild `data/processed` from raw FAERS and DailyMed - that is days of
scraping, and the pinned sha256 of `confirmation_target.parquet` and `features.parquet` is exactly
what `scripts/phase_g_lockbox.py` verifies before it will run. It also does not re-score the
lock-box: that ran once, on 2026-11-25, and the script refuses a second run by design (decision 127).
`references/phase_g_lockbox.json` is that single scoring.

Start with `results.json` and `FROZEN.md`; `DECISIONS.md` is the full record, and every number in
`results.json` names the decision it came from.
