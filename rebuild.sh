#!/bin/bash
# Rebuild every reported result from data/processed. One command:
#
#     ./rebuild.sh
#
# What it does NOT do, on purpose:
#   * it does not rebuild data/processed from raw FAERS or DailyMed - that is days of scraping and
#     the pinned sha256 of confirmation_target.parquet / features.parquet is what phase G verifies;
#   * it does not re-run the lock-box. scripts/phase_g_lockbox.py refuses a second run without
#     --rerun by design (decision 127), and references/phase_g_lockbox.json is the single scoring.
# Everything below is deterministic: fixed seeds, no tuning, no network.
set -euo pipefail
PY=/usr/local/bin/python3
cd "$(dirname "$0")"

echo "== recall audit =========================================================="
$PY scripts/diagnostics/recall_weighting.py
$PY scripts/diagnostics/recall_final.py

echo "== pre-lock-box diagnostics =============================================="
$PY scripts/diagnostics/posting_lag.py
$PY scripts/diagnostics/y_bias_analysis.py

echo "== interpretation (reads the frozen specs, retunes nothing) =============="
$PY scripts/diagnostics/interpretation.py

echo "== figures ==============================================================="
$PY scripts/story_figures.py
$PY scripts/slide9_drivers.py

echo "== one source of truth ==================================================="
$PY scripts/build_results.py

echo
echo "OK. results.json, references/tables/*.csv|.tex, figures/story/*.png, figures/diagnostics/*.png"
