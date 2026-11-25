"""Task J: weight the v2 recall strata back to the population. EXPLORATORY, NOT AN ADJUDICATION.

Every row in references/recall_judged_v2.csv is currently marked 'claude draft', i.e. an AI first
pass pending the project owner's review. Decision 125 requires the judgements to be the owner's,
so NO number this prints is a recall estimate yet. It is printed twice - all rows, and
reviewed-only - and the reviewed-only arm is empty by construction until review happens.

Scopes: pre-lock-box detection quarters only (the default, hard rule 1), and all quarters.
Rules:  strict          - only rows judged 'yes' count as matcher misses
        strict+umbrella - rows whose note flags an umbrella phrase count as misses too
"""
import json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_event_recall import wilson, _latest_precision

d = pd.read_csv(ROOT / "references/recall_judged_v2.csv", keep_default_na=False)
sizes = json.loads((ROOT / "references/recall_stratum_sizes_v2.json").read_text())
prec = _latest_precision()
# After the Phase 1 reordering the owner's call lives in `judgement` and the AI first pass in
# `claude_draft`. "Reviewed" means the owner filled it in; nothing else counts (decision 125).
d["reviewed"] = d.judgement.str.strip().str.lower().isin(["yes", "no"])
d["call"] = d.judgement.str.strip().str.lower()
d["draft"] = d.claude_draft.str.strip().str.lower()
# Umbrella flag: the AI pass marked 10 rows, and the owner can set or clear it by writing
# "umbrella" in their own note. Declared in the output so the arm is auditable.
d["is_umbrella"] = (d.claude_draft_note.str.lower().str.startswith("umbrella")
                    | d.judge_note.str.lower().str.contains("umbrella"))
d["pre_lockbox"] = ~d.detection_quarter.between("2022Q3", "2023Q2")

out = {"precision_used_pct": round(100 * prec, 1), "stratum_sizes": sizes,
       "rows_total": len(d), "rows_reviewed": int(d.reviewed.sum()),
       "rows_unreviewed": int((~d.reviewed).sum()),
       "rows_draft_present": int((d.draft != "").sum()),
       "reviewer_disagrees_with_draft": int((d.reviewed & (d.call != d.draft)).sum()),
       "rows_umbrella_flagged": int(d.is_umbrella.sum()),
       "rows_lockbox_quarter": int((~d.pre_lockbox).sum()),
       "status": None,   # set below
       "arms": {}}

out["status"] = ("QUOTABLE: all 90 rows reviewed by the project owner (decision 125)."
                 if bool(d.reviewed.all()) else
                 f"NOT YET QUOTABLE: {int((~d.reviewed).sum())} of {len(d)} rows unreviewed. "
                 "The `my_calls` arms use only the reviewed rows.")

for scope, sub0 in (("pre_lockbox_only", d[d.pre_lockbox]), ("all_quarters", d)):
    for review in ("my_calls", "claude_draft"):
        sub1 = sub0[sub0.reviewed] if review == "my_calls" else sub0[sub0.draft != ""]
        src = "call" if review == "my_calls" else "draft"
        for rule in ("strict", "strict_plus_umbrella"):
            hit = (sub1[src] == "yes")
            if rule == "strict_plus_umbrella":
                hit = hit | sub1.is_umbrella
            TP = prec * sizes["matched"]
            fn = lo = hi = 0.0
            per = {}
            for st in ("near", "far", "none"):
                s = sub1[sub1.stratum == st]
                k, n = int(hit[s.index].sum()), len(s)
                r = k / n if n else 0.0
                l, h = wilson(k, n)
                fn += r * sizes[st]; lo += l * sizes[st]; hi += h * sizes[st]
                per[st] = dict(judged=n, misses=k, rate_pct=round(100 * r, 1),
                               stratum_size=sizes[st], implied=int(r * sizes[st]))
            # With no judged rows the miss rate is UNDEFINED, not zero. Reporting the
            # arithmetic (fn = 0 -> recall = 100%) would be a fabricated estimate.
            undef = len(sub1) == 0
            out["arms"][f"{scope}|{review}|{rule}"] = dict(
                per_stratum=per, estimated_TP=int(TP),
                estimated_FN=None if undef else int(fn),
                recall_pct=None if undef else (round(100 * TP / (TP + fn), 1) if TP + fn else None),
                recall_ci95=None if undef else
                            [round(100 * TP / (TP + hi), 1) if TP + hi else None,
                             round(100 * TP / (TP + lo), 1) if TP + lo else None],
                n_judged=int(len(sub1)),
                undefined=undef,
                note="undefined: no judged rows in this arm" if undef else None)

(ROOT / "references/prelockbox_recall_weighting.json").write_text(json.dumps(out, indent=1))
for k, v in out["arms"].items():
    if v["undefined"]:
        print(f"{k:50s} n=  0 UNDEFINED (no judged rows)")
    else:
        print(f"{k:50s} n={v['n_judged']:3d} recall {v['recall_pct']}% "
              f"CI{v['recall_ci95']} FN~{v['estimated_FN']:,}")
print("\nrows:", out["rows_total"], "total |", out["rows_reviewed"], "reviewed by you |",
      out["rows_unreviewed"], "unreviewed |", out["rows_umbrella_flagged"], "umbrella-flagged |",
      out["rows_lockbox_quarter"], "lock-box quarter")
if out["rows_reviewed"]:
    print("your calls differ from the AI draft on", out["reviewer_disagrees_with_draft"], "rows")
print("\n" + out["status"])
