"""Steps 8-9: assemble ONE source of truth for the report and the app.

Run: /usr/local/bin/python3 scripts/build_results.py
Out: results.json                      every headline number, its CI, its provenance flag
     references/tables/summary.csv/.tex   the same, as a table, with the source file per row

This computes NOTHING. It reads the result files the pipeline already wrote and fails loudly if
one is missing, so a number can never appear here that no run produced. Every entry carries a
`provenance` flag, and the flags are the point: `held_out` is the lock-box, scored once;
`dev_folds` was used to choose things; `ai_judged` has not been checked by a human; `simulated`
comes from a sensitivity, not a measurement.
"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "references"
R = lambda n: json.loads((REF / n).read_text())

g, rf, yb, pl, it = (R("phase_g_lockbox.json"), R("recall_final.json"),
                     R("y_bias_analysis.json"), R("posting_lag.json"), R("interpretation.json"))
b = g["bootstrap_drug_clustered"]["models"]
paired = g["bootstrap_drug_clustered"]["paired"]
rows = []


def add(metric, value, ci, source, provenance, decision, note=""):
    rows.append(dict(metric=metric, value=value, ci_95=ci, source=source,
                     provenance=provenance, decision=decision, note=note))


for k, v in b.items():
    add(f"lock-box lift, {k}", round(v["lift"]["point"], 2),
        [round(v["lift"]["lo"], 2), round(v["lift"]["hi"], 2)],
        "references/phase_g_lockbox.json", "held_out", 139,
        "noise floor p95 = 1.63; clears it" if v["lift"]["lo"] > 1.63 else "interval reaches the floor")
    add(f"lock-box AUROC, {k}", round(v["auroc"]["point"], 3),
        [round(v["auroc"]["lo"], 3), round(v["auroc"]["hi"], 3)],
        "references/phase_g_lockbox.json", "held_out", 139, "")
for k, v in g["point"].items():
    add(f"lock-box precision@100, {k}", v["precision_at_100"], None,
        "references/phase_g_lockbox.json", "held_out", 139,
        "the frozen operating point (FROZEN.md s4)")
for k, v in paired.items():
    add(f"lock-box paired lift, {k}", round(v["point"], 2), [round(v["lo"], 2), round(v["hi"], 2)],
        "references/phase_g_lockbox.json", "held_out", 139,
        "excludes zero" if v["excludes_zero"] else "does NOT exclude zero")
add("lock-box prevalence %", g["prevalence_test_pct"], None, "references/phase_g_lockbox.json",
    "held_out", 139, f"{g['pos_test']} positives in {g['n_test']:,} rows")

for arm in ("strict", "strict_plus_umbrella"):
    a = rf["arms"][f"as judged|{arm}"]
    add(f"matcher recall %, {arm}", a["recall_pct"], a["recall_ci_boot"],
        "references/recall_final.json", "ai_judged", 134,
        "PRIMARY target (decision 138)" if arm == "strict" else "broader construct, sensitivity only")
    add(f"implied matcher misses, {arm}", a["misses"], a["misses_ci"],
        "references/recall_final.json", "ai_judged", 134, "")
a = rf["arms"]["(a) drop id71|strict_plus_umbrella"]
add("matcher recall %, strict+umbrella, id71 dropped", a["recall_pct"], a["recall_ci_boot"],
    "references/recall_final.json", "ai_judged", 134, "one row moves it threefold")

f1 = next(f for f in yb["folds"] if f["name"] == "fold1")
for lab in ("strict point", "best case: strict CI high"):
    for arm, nm in (("conc", "non-differential"), ("differential", "differential")):
        s = f1["scenarios"][lab][f"logistic_l2|{arm}"]
        add(f"fold1 logistic AUROC under Y-incompleteness, {lab}, {nm}", s["auroc"]["median"],
            [s["auroc"]["lo"], s["auroc"]["hi"]], "references/y_bias_analysis.json", "simulated",
            137, f"measured {f1['measured']['logistic_l2']['auroc']}")

for c in pl["cohorts"]:
    add(f"confirmation rate % at 36m, cohort {c['cohort']}", c["36m_pct"], c["36m_ci"],
        "references/posting_lag.json", "dev_folds", 135, f"12m {c['12m_pct']}%")

for r in it["worked_examples"]:
    add(f"worked example: {r['role']}", f"{r['drug']} / {r['event']} {r['quarter']}", None,
        "references/interpretation.json", "held_out", 139,
        f"rank {r['rank_of_27690']:,} of 27,690")

t = pd.DataFrame(rows)
(REF / "tables").mkdir(exist_ok=True)
t.to_csv(REF / "tables/summary.csv", index=False)
(REF / "tables/summary.tex").write_text(t.to_latex(index=False))
(ROOT / "results.json").write_text(json.dumps({
    "generated_from": "result files only; this script computes nothing",
    "provenance_flags": {
        "held_out": "lock-box 2022Q3-2023Q2, scored once on the frozen spec (decision 139)",
        "dev_folds": "development windows; used to choose things, so optimistic",
        "ai_judged": "judged by Claude, NOT author-verified (decisions 130, 131)",
        "simulated": "sensitivity analysis, not a measurement"},
    "app_levers": [
        {"name": "decision threshold K", "default": 100, "frozen_at": 100,
         "note": "review budget; precision@100 is 0.00 for the primary model (decision 139)"},
        {"name": "recall arm", "options": ["strict (primary)", "strict+umbrella (broader)"],
         "default": "strict", "note": "decision 138: these are different constructs"},
        {"name": "cohort year", "options": [c["cohort"] for c in pl["cohorts"]] +
         ["2022 H2 (lock-box)", "2023 H1 (lock-box)"], "note": "base rate falls fourfold"}],
    "numbers": rows}, indent=1))
print(t.to_string(index=False, max_colwidth=46))
print(f"\n{len(rows)} numbers -> results.json, references/tables/summary.csv/.tex")
