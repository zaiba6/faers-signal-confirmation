"""Weight the v2 recall strata back to the population.

Two arms, differing only in whether an umbrella phrase ("ventricular arrhythmia"
over "ventricular extrasystoles") counts as the label covering the event:

    strict           the label names the event itself
    strict+umbrella  strict, plus rows matched only through a broader phrase

Either way of marking an umbrella row gives the same answer:

    judgement "umbrella"                    umbrella arm only
    judgement "yes" + note "umbrella: ..."  umbrella arm only
    judgement "no"  + note "umbrella: ..."  umbrella arm only
    judgement "yes", no umbrella note       both arms
    judgement "no",  no umbrella note       neither

So a bare "yes" is always the strict reading, and "umbrella" at the start of the
note is what moves a row between arms. Each arm's flag comes from its own note,
so the AI pass cannot leak into the judgement column.

Scopes are pre-lock-box only (the default) and all quarters.
"""
import json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_event_recall import wilson, _latest_precision

d = pd.read_csv(ROOT / "references/recall_judged_v2.csv", keep_default_na=False)
SIDE = ROOT / "references/recall_v2_ai_drafts.csv"
if "claude_draft" not in d.columns:        # blinded worksheet: merge the drafts back for scoring
    d = d.merge(pd.read_csv(SIDE, keep_default_na=False), on="id",
                how="left", validate="one_to_one").fillna("")
sizes = json.loads((ROOT / "references/recall_stratum_sizes_v2.json").read_text())
prec = _latest_precision()
# judgement is the owner's column, claude_draft is the AI first pass.
d["call"] = d.judgement.str.strip().str.lower()
d["draft"] = d.claude_draft.str.strip().str.lower()
d["reviewed"] = d.call.isin(["yes", "no", "umbrella"])
# Umbrella flag per arm, from that arm's own note. See the table above.
umb = lambda note: note.str.strip().str.lower().str.startswith("umbrella")
d["umb_mine"] = umb(d.judge_note) | (d.call == "umbrella")
d["umb_draft"] = umb(d.claude_draft_note) | (d.draft == "umbrella")
d["pre_lockbox"] = ~d.detection_quarter.between("2022Q3", "2023Q2")

out = {"precision_used_pct": round(100 * prec, 1), "stratum_sizes": sizes,
       "rows_total": len(d), "rows_reviewed": int(d.reviewed.sum()),
       "rows_unreviewed": int((~d.reviewed).sum()),
       "rows_draft_present": int((d.draft != "").sum()),
       "reviewer_disagrees_with_draft": int((d.reviewed & (d.call != d.draft)).sum()),
       "rows_umbrella_flagged_in_judgement_col": int(d.umb_mine.sum()),
       "rows_umbrella_flagged_by_draft": int(d.umb_draft.sum()),
       "rows_lockbox_quarter": int((~d.pre_lockbox).sum()),
       "status": None,   # set below
       "arms": {}}

# Quotability is per scope: the 10 lock-box rows can be left blank on purpose.
# "Nothing to judge" is settled, not pending: excluded from the arms, but not blocking.
d["not_judgeable"] = d.judged_by.str.contains("not judgeable") if "judged_by" in d.columns \
    else False
d["settled"] = d.reviewed | d.not_judgeable
out["rows_not_judgeable"] = int(d.not_judgeable.sum())
pre = d[d.pre_lockbox]
done_pre, done_all = bool(pre.settled.all()), bool(d.settled.all())
out["quotable_pre_lockbox"], out["quotable_all_quarters"] = done_pre, done_all
out["rows_pre_lockbox_unreviewed"] = int((~pre.reviewed).sum())
out["status"] = (
    "QUOTABLE (both scopes), SUBJECT TO PROVENANCE (decision 130: AI-judged, not yet "
    f"author-verified): all {len(d)} rows settled."
    if done_all else
    f"QUOTABLE for pre_lockbox_only, SUBJECT TO PROVENANCE (decision 130: AI-judged, not yet author-verified): all {len(pre)} pre-lock-box rows settled ({int(pre.reviewed.sum())} judged, {int(pre.not_judgeable.sum())} marked not judgeable). "
    f"The all_quarters arms stay provisional - {int((~d.settled).sum())} lock-box-quarter rows "
    "are unreviewed, which is a legitimate choice."
    if done_pre else
    f"NOT YET QUOTABLE: {int((~pre.settled).sum())} of {len(pre)} pre-lock-box rows unsettled "
    f"({int((~d.settled).sum())} of {len(d)} overall). The `judgement_col` arms use only reviewed rows.")

for scope, sub0 in (("pre_lockbox_only", d[d.pre_lockbox]), ("all_quarters", d)):
    for review in ("judgement_col", "ai_first_pass"):
        sub1 = sub0[sub0.reviewed] if review == "judgement_col" else sub0[sub0.draft != ""]
        src = "call" if review == "judgement_col" else "draft"
        flag = sub1.umb_mine if review == "judgement_col" else sub1.umb_draft
        for rule in ("strict", "strict_plus_umbrella"):
            # strict drops umbrella rows even if written "yes"; the umbrella arm keeps them.
            hit = ((sub1[src] == "yes") & ~flag) if rule == "strict" \
                else ((sub1[src] == "yes") | flag)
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
            # No judged rows means undefined, not zero: fn = 0 would print recall 100%.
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
print("\nrows:", out["rows_total"], "total |", out["rows_reviewed"], "judged |", out["rows_not_judgeable"], "not judgeable |",
      out["rows_unreviewed"], "blank |", out["rows_lockbox_quarter"], "lock-box quarter")
if "judged_by" in d.columns:
    prov = {k: int(v) for k, v in d[d.judged_by != ""].judged_by.value_counts().items()}
    out["judged_by"] = prov
    print("provenance of the judgement column:", prov or "unstated")
print("umbrella-flagged:", out["rows_umbrella_flagged_in_judgement_col"], "in the judgement column |",
      out["rows_umbrella_flagged_by_draft"], "by the AI draft")
if out["rows_reviewed"]:
    print("judgement column differs from the AI first pass on",
          out["reviewer_disagrees_with_draft"], "rows")
print("\n" + out["status"])
