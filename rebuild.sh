#!/bin/bash
# Rebuild every reported result from data/processed. Fixed seeds, no network.
#
# It does not rebuild data/processed from raw FAERS and DailyMed, and it does not
# re-score the lock-box: that ran once and phase_g_lockbox.py refuses a second run.
set -euo pipefail
PY=/usr/local/bin/python3
cd "$(dirname "$0")"

echo "== recall audit =========================================================="
$PY scripts/diagnostics/recall_weighting.py
$PY scripts/diagnostics/recall_final.py

echo "== pre-lock-box diagnostics =============================================="
$PY scripts/diagnostics/posting_lag.py
$PY scripts/diagnostics/y_bias_analysis.py

echo "== interpretation ========================================================"
$PY scripts/diagnostics/interpretation.py

echo "== figures ==============================================================="
$PY scripts/story_figures.py

echo "== watchlist export ======================================================"
$PY scripts/export_watchlist.py

echo "== collect the results ==================================================="
$PY scripts/build_results.py

echo
echo "OK. results.json, references/tables/*.csv|.tex (watchlist included),"
echo "    figures/story/*.png, figures/diagnostics/*.png"
