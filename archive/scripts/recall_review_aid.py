"""A review aid for references/recall_judged_v2.csv. Does NOT modify the worksheet.

For each drafted row: if your review FLIPS that one row, what happens to the weighted recall
estimate? Rows are ranked by that, so review effort can go where it changes the answer.

The point this surfaces: leverage is wildly unequal across strata, because each judged row stands
for stratum_size / n_judged population rows. A `none` row is worth ~30 `near` rows.
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_event_recall import _latest_precision

d = pd.read_csv(ROOT / "references/recall_judged_v2.csv", keep_default_na=False)
sizes = json.loads((ROOT / "references/recall_stratum_sizes_v2.json").read_text())
prec = _latest_precision()
d["is_umbrella"] = d.judge_note.str.lower().str.contains("umbrella")
d["pre_lockbox"] = ~d.detection_quarter.between("2022Q3", "2023Q2")
sub = d[d.pre_lockbox].copy()          # hard rule 1: default scope
TP = prec * sizes["matched"]
STR = ("near", "far", "none")
n_by = {s: int((sub.stratum == s).sum()) for s in STR}

print("LEVERAGE: one judged row stands for this many population rows\n")
for s in STR:
    print(f"  {s:5s} stratum {sizes[s]:>9,}  judged {n_by[s]:2d}  "
          f"-> one flip moves implied misses by {sizes[s]/n_by[s]:>9,.0f}")


def recall(flagged):
    fn = sum((flagged[sub.stratum == s].sum() / n_by[s]) * sizes[s] for s in STR)
    return 100 * TP / (TP + fn) if TP + fn else None


base_yes = (sub.judgement == "yes")
rows = []
for rule, base in (("strict", base_yes),
                   ("strict_plus_umbrella", base_yes | sub.is_umbrella)):
    r0 = recall(base)
    for i in sub.index:
        flip = base.copy(); flip[i] = ~flip[i]
        rows.append(dict(rule=rule, id=int(sub.id[i]), stratum=sub.stratum[i],
                         drafted=sub.judgement[i], umbrella=bool(sub.is_umbrella[i]),
                         drug=sub.drug_name[i], pt=sub.pt_clean[i],
                         quarter=sub.detection_quarter[i],
                         recall_base=round(r0, 1), recall_if_flipped=round(recall(flip), 1),
                         delta=round(recall(flip) - r0, 1),
                         note=sub.judge_note[i][:160]))
out = pd.DataFrame(rows)
out["abs_delta"] = out.delta.abs()
out = out.sort_values(["rule", "abs_delta"], ascending=[True, False])
out.drop(columns="abs_delta").to_csv(ROOT / "references/recall_review_aid.csv", index=False)

for rule in ("strict", "strict_plus_umbrella"):
    r = out[out.rule == rule]
    print(f"\n=== {rule}: base recall {r.recall_base.iloc[0]}% ===")
    print("highest-leverage rows to review first:")
    for t in r.head(6).itertuples():
        print(f"  id{t.id:<3d} [{t.stratum:5s}] drafted={t.drafted:3s} "
              f"delta={t.delta:+6.1f}pp  {t.drug} / {t.pt}")
    print(f"  ... median |delta| over the {len(r)} rows: "
          f"{r.delta.abs().median():.1f}pp")
print("\nwrote references/recall_review_aid.csv")
