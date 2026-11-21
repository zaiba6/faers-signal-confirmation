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
d["is_draft"] = d.judge_note.str.lower().str.contains("claude draft")
d["is_umbrella"] = d.judge_note.str.lower().str.contains("umbrella")
d["pre_lockbox"] = ~d.detection_quarter.between("2022Q3", "2023Q2")

out = {"precision_used_pct": round(100 * prec, 1), "stratum_sizes": sizes,
       "rows_total": len(d), "rows_draft": int(d.is_draft.sum()),
       "rows_reviewed": int((~d.is_draft).sum()),
       "rows_umbrella_flagged": int(d.is_umbrella.sum()),
       "rows_lockbox_quarter": int((~d.pre_lockbox).sum()),
       "status": ("NOT AN ADJUDICATION: every row is an AI first pass pending review "
                  "(decision 125 requires the owner's judgements). Provisional only."),
       "arms": {}}

for scope, sub0 in (("pre_lockbox_only", d[d.pre_lockbox]), ("all_quarters", d)):
    for review in ("all_rows", "reviewed_only"):
        sub1 = sub0 if review == "all_rows" else sub0[~sub0.is_draft]
        for rule in ("strict", "strict_plus_umbrella"):
            hit = (sub1.judgement == "yes")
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
print("\nrows: total", out["rows_total"], "draft", out["rows_draft"],
      "reviewed", out["rows_reviewed"], "umbrella-flagged", out["rows_umbrella_flagged"],
      "lock-box-quarter", out["rows_lockbox_quarter"])
