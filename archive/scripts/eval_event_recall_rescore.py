"""Re-score the decision 42 recall estimate against the CURRENT matcher. No new adjudication.

Run: /usr/local/bin/python3 scripts/eval_event_recall_rescore.py
Out: references/recall_eval_rescored.json

WHY THIS IS NOT A FRESH STUDY. Decision 42 estimated matcher recall at 33.8% (CI 3-55%) on
2026-10-26. Decisions 99-101 then changed the matcher - salt forms, the false XREF veto, the SOC
heading veto - and the limitations section has since said only that recall rose by "an unmeasured
amount". It need not stay unmeasured. The 90 adjudications in `references/recall_judged.csv` are
judgements about whether a particular label change really does confirm a particular event; they are
properties of the label text and the PT, NOT of the matcher, so the current matcher can be scored
against them without asking a human anything again. `do_sample` kept `drug_ai` in the worksheet for
exactly this.

WHAT CHANGES, THEN. Two things, and they move recall in opposite directions:
  1. Stratum sizes. A better matcher moves rows from near/far/none into `matched`, which raises the
     estimated true-positive count and shrinks the pool misses are extrapolated over.
  2. The judged rows themselves. A judged `yes` that the old matcher missed and the new one catches
     is a recovered miss: it must come OUT of the per-stratum miss rate, not merely be recounted.
  A judged `no` that the new matcher now MATCHES is the opposite - a new false positive, and it is
  reported separately rather than quietly folded into recall.

THE LOCK-BOX. The candidate set spans every in-window detection quarter, which includes
2022Q3-2023Q2. This is a measurement of the LABEL MATCHER against hand judgements: no model is
fitted, no model is scored, and no feature or threshold is chosen from it, which is the same footing
decision 42 ran on. The result is nonetheless reported twice - over all quarters, for comparability
with decision 42, and restricted to pre-lock-box detection quarters - so that a reader who wants
the stricter reading has it.
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys, json
from pathlib import Path
import duckdb, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import eval_event_recall as R

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "references"
OUT = REF / "recall_eval_rescored.json"
LOCKBOX_FROM = "2022Q3"
KEY = ["drug_ai", "pt_clean", "detection_quarter", "cd", "section_code"]


def _latest_precision():
    """Measured matcher precision, from the most recent `event_matcher_eval*.json`.

    Decision 119 found this being read from a filename that has never existed, with a silent
    fallback to 0.92, so every true-positive count in decisions 42 and 118 was about 2% high
    against the measured 90.0%. It now fails loudly rather than guessing.
    """
    files = sorted(REF.glob("event_matcher_eval*.json"))
    if not files:
        raise SystemExit("no event_matcher_eval*.json: run scripts/eval_event_matcher.py first")
    best = max(files, key=lambda f: f.stat().st_mtime)
    return float(json.loads(best.read_text())["precision_pct"]) / 100


def wilson(k, n):
    return R.wilson(k, n)


def score(j, judged, label):
    """Recall from a candidate frame `j` (already carrying the current matcher's verdict).

    TP is the matched stratum scaled by the matcher's measured precision, exactly as decision 42
    did it. FN is the sum over the three unmatched strata of (adjudicated miss rate x stratum size),
    where the miss rate is now computed over the judged rows THAT THE CURRENT MATCHER STILL MISSES.
    """
    sizes = {k: int((j.stratum == k).sum()) for k in ("matched", "near", "far", "none")}
    sizes["total"] = len(j)
    prec = _latest_precision()
    TP = prec * sizes["matched"]
    fn = lo_fn = hi_fn = 0.0
    per, recovered = {}, 0
    for st in ("near", "far", "none"):
        sub = judged[judged.stratum == st]
        # A judged row the current matcher now catches is no longer a miss. `now_matched` is the
        # current verdict joined onto the judged worksheet.
        still_missed = sub[~sub.now_matched.fillna(False)]
        rec = int(((sub.judgement == "yes") & sub.now_matched.fillna(False)).sum())
        recovered += rec
        k, n = int((still_missed.judgement == "yes").sum()), len(still_missed)
        r = k / n if n else 0.0
        lo, hi = wilson(k, n)
        fn += r * sizes[st]; lo_fn += lo * sizes[st]; hi_fn += hi * sizes[st]
        per[st] = dict(judged_originally=len(sub), judged_still_missed=n,
                       yes_recovered_by_current_matcher=rec, yes_still_missed=k,
                       miss_rate_pct=round(100 * r, 1), stratum_size=sizes[st],
                       implied_misses=int(r * sizes[st]),
                       implied_misses_ci=[int(lo * sizes[st]), int(hi * sizes[st])])
    newfp = int(((judged.judgement == "no") & judged.now_matched.fillna(False)).sum())
    return dict(
        scope=label, precision_used_for_TP=round(100 * prec, 1), stratum_sizes=sizes,
        per_stratum=per, judged_yes_recovered=recovered,
        judged_no_now_matched=newfp,
        judged_no_now_matched_note="judged NO that the current matcher accepts: new false "
                                   "positives, reported here and NOT folded into recall",
        estimated_TP=int(TP), estimated_FN=int(fn),
        recall_pct=round(100 * TP / (TP + fn), 1) if TP + fn else None,
        recall_ci95=[round(100 * TP / (TP + hi_fn), 1) if TP + hi_fn else None,
                     round(100 * TP / (TP + lo_fn), 1) if TP + lo_fn else None],
        note="binomial error per stratum only; no adjudication error, and the strata are assumed "
             "exhaustive")


con = duckdb.connect()
print("building the candidate set under the current matcher ...", flush=True)
j = R.stratify(R.candidates(con))
print("candidates:", len(j), j.stratum.value_counts().to_dict(), flush=True)

judged = pd.read_csv(REF / "recall_judged.csv", keep_default_na=False)
judged = judged[judged.judgement.isin(["yes", "no"])].copy()
cur = j[KEY + ["matched"]].drop_duplicates(KEY).rename(columns={"matched": "now_matched"})
for c in KEY:
    judged[c] = judged[c].astype(str); cur[c] = cur[c].astype(str)
judged = judged.merge(cur, on=KEY, how="left")
missing = int(judged.now_matched.isna().sum())

res = dict(
    purpose="decision 42's recall estimate re-scored against the current matcher, using the same "
            "90 adjudications; no human was asked anything new",
    judged_rows=len(judged), judged_rows_not_found_in_current_candidate_set=missing,
    not_found_note="a judged row can vanish if the rebuilt cohort no longer contains that pair or "
                   "that change; it is dropped from the rate rather than counted as a hit or miss",
    decision_42_recall_pct=33.8, decision_42_recall_ci95=[3.1, 54.5],
    scopes=[score(j, judged, "all in-window detection quarters (comparable to decision 42)")])

pre = j[j.detection_quarter < LOCKBOX_FROM]
jpre = judged[judged.detection_quarter < LOCKBOX_FROM]
res["scopes"].append(score(pre, jpre, f"detection quarters before {LOCKBOX_FROM} (lock-box excluded)"))
OUT.write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
