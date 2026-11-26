# FAERS signal confirmation

Does a drug–adverse-event signal flagged by disproportionality analysis in FAERS go on to be
confirmed by an FDA safety labelling change within 36 months? This repository builds the cohort,
fits the models, and reports what happened on a held-out window that was opened exactly once.

**Start here:** [`results.json`](results.json) for every headline number with its confidence
interval, source file and provenance flag — then [`FROZEN.md`](FROZEN.md) for the specification
that produced them. [`DECISIONS.md`](DECISIONS.md) is the full record, 139 numbered entries, and
every number in `results.json` names the decision it came from.

## The result in four lines

- On the lock-box (2022Q3–2023Q2, 27,690 pairs, 52 confirmed, 0.188%) the primary logistic model
  ranks: **lift 4.84 [2.62, 8.37]**, **AUROC 0.780 [0.709, 0.843]**, both clearing a measured noise
  floor. It is the strongest window in the project and also the smallest.
- At the frozen operating point it **fails**: **precision@100 = 0.00**. The best-ranked confirmed
  pair sits at rank 112 of 27,690 — twelve places outside a 100-signal review budget.
- "Beats LightGBM", a development-fold result, **did not replicate** (−0.64 [−3.80, +0.51]).
- Everything above is measured against a Y that the event matcher under-counts by an amount this
  project could not pin down. Decisions 136–138 bracket what that costs.

## Layout

```
results.json          every headline number: value, CI, source file, provenance flag
FROZEN.md             the frozen specification + the one new choice (decision threshold)
DECISIONS.md          139 numbered decisions, in order, with the reasoning
RESULTS_SUMMARY.md    one page, prose
rebuild.sh            one command, rebuilds every result from data/processed
requirements.txt      pinned

scripts/              the live layer — eight modules the rest imports, plus the lock-box run
  phase_g_lockbox.py    the held-out scoring. Guarded; refuses to run twice
  signal_rule.py        a >= 3 AND ror_lcl > 1 (decision 107)
  phase_c_folds.py      the split design: folds, lock-box, 12-quarter gap
  event_match.py        PT-in-label-text matching, with the population-term veto
  eval_event_recall.py  the stratified recall sample
  firth.py              penalised logistic
  build_confirmation_target.py / match_srlc_ingredients.py / nonclinical_pts.py
  story_figures.py / slide9_drivers.py / build_results.py
  diagnostics/          what rebuild.sh runs: recall audit, posting-lag, bias analysis,
                        interpretation, the guard tests
  analysis/             the development-fold work the decisions cite (phase A, phase C,
                        PCA-3, leakage audit). Run once; outputs live in references/
  pipeline/             builds data/processed from raw FAERS and DailyMed. Days of work,
                        not run day to day — but it is the provenance of the pinned files
                        whose sha256 phase_g_lockbox.py verifies

references/           every result file the reports read, plus tables/ as CSV and LaTeX
figures/story/        the twelve report figures
figures/diagnostics/  posting-lag and pre-lock-box diagnostics
results/              phase A/B run logs and the hand-check worksheets
data/                 raw and processed (git-ignored; large parquet via LFS)
archive/              superseded work, kept rather than deleted — see below
```

## Rebuilding

```bash
./rebuild.sh
```

Deterministic: fixed seeds, no tuning, no network. Writes `results.json`,
`references/tables/*.csv` and `.tex`, and the figures.

It deliberately does **not** rebuild `data/processed` from raw FAERS and DailyMed — that is days of
scraping, and the pinned sha256 of `confirmation_target.parquet` and `features.parquet` is exactly
what the lock-box run verifies before it will start. It also does not re-score the lock-box: that
ran once, on 2026-11-25, and `scripts/phase_g_lockbox.py` refuses a second run by design
(decision 127). `references/phase_g_lockbox.json` is that single scoring.

To rebuild the processed data from scratch, the order is
`pipeline/clean_demo.py` → `build_case_table.py` → `build_pair_stats.py` →
`parse_labels_s1.py` / `parse_labels_s2.py` / `labels_s3_dsc.py` → `phase_b1_map_setids.py` →
`phase_b2_label_history.py` → `build_confirmation_target.py` → `build_features.py`.

## Archive

`archive/` holds work that is finished or superseded. Nothing was deleted: everything is still
here, and git history has it either way.

| Path | What |
|---|---|
| `archive/scripts/` | 18 one-off scripts — matcher regression checks, sanity scripts, superseded recall samplers, the advisor experiments. Each carries an `ARCHIVED` header and its paths were rewritten so it still runs from the repo root |
| `archive/scripts/scrape/` | the overnight DailyMed scrape helpers and the launchd plist. That collection is done |
| `archive/results/` | superseded output sets: `v2_pre_combo_fix` (119 MB), `v3_pre_nonclinical`, `v4_pre_baseline_rule`, and two dated archives of replaced worksheets |
| `archive/figures/` | phase A/B exploratory tables and the pre-rebuild model figures |
| `archive/references/` | event-matcher evaluation versions 1–3; `_v4` is current |

`archive/results/v2_pre_combo_fix` is 119 MB of parquet from a superseded cohort build. It is kept
because three decisions cite it by path. If you want the working tree smaller, `git rm -r` it — the
content stays in history.

## Reading the provenance flags

`results.json` flags every number, and the flags matter more than the values:

- `held_out` — the lock-box, scored once on the frozen spec.
- `dev_folds` — development windows, used to choose things, so optimistic.
- `ai_judged` — judged by Claude, **not author-verified** (decisions 130, 131). Every matcher-recall
  number carries this, and decision 130's line *"Author spot-checked rows: ___"* is still blank.
- `simulated` — a sensitivity analysis, not a measurement.
