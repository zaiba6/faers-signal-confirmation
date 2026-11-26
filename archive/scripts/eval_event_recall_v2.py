"""FRESH matcher-recall sample under the decision 119/120 matcher, and its scorer.

Run: /usr/local/bin/python3 scripts/eval_event_recall_v2.py sample   -> worksheet, judgement blank
     /usr/local/bin/python3 scripts/eval_event_recall_v2.py score    -> reads judgements, scores

WHY THIS EXISTS. Decision 119 changed `pt_regex` and committed, in advance, to drawing a FRESH
judged sample before any recall figure from the new matcher could be quoted. Decision 118's
37.7% / 35.0% and decision 42's 33.8% all predate that change (decision 120G). This draws the
sample. It does NOT score it: the judgement column is left empty for the human.

DESIGN: decision 42's, unchanged, so the two estimates are comparable.
  Candidate set  = every (in-window signal x risk-section SrLC change for that drug within 36
                   months), rebuilt under the CURRENT matcher.
  Strata on the UNMATCHED side, by the fraction of the PT's content tokens present in the text:
      near  >= 0.5    far  (0, 0.5)    none  == 0
  Sizes near 40 / far 25 / none 25, as decision 42. Recall = TP / (TP + FN), TP from the matched
  stratum's measured precision, FN reweighted from the per-stratum adjudicated miss rate.

TWO THINGS THAT ARE NOT DECISION 42'S (both pre-registered in decision 125):
  1. NEW SEED, 20261120, so this is a genuinely fresh draw.
  2. The 90 rows already adjudicated in `references/recall_judged.csv` are EXCLUDED from the draw.
     Classes 1 and 3 of the decision 119 fix were each derived from a miss in that sample, so
     those rows are the fix's training data and cannot measure its benefit. Exclusion is on
     (drug_ai, pt_clean, detection_quarter, cd), the row identity the old worksheet carries.

The worksheet carries BOTH a 300-character evidence window (for fast reading) and the full
`label_text` of the change, so a judgement never rests on a truncated quote.
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys, json
from pathlib import Path
import duckdb, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from eval_event_recall import candidates, stratify, evidence, wilson, _latest_precision

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "references"
WORK = REF / "recall_judged_v2.csv"          # the worksheet IS the file the human fills in
SIZES = REF / "recall_stratum_sizes_v2.json"
OUT = REF / "recall_eval_v2.json"
OLD_JUDGED = REF / "recall_judged.csv"

SEED = 20261120                               # decision 125
N = dict(near=40, far=25, none=25)            # decision 42's sizes, unchanged
KEY = ["drug_ai", "pt_clean", "detection_quarter", "cd"]


def do_sample():
    con = duckdb.connect()
    j = stratify(candidates(con))

    # Exclude the rows the decision 119 fix was derived from (see the module docstring).
    before = len(j)
    if OLD_JUDGED.exists():
        old = pd.read_csv(OLD_JUDGED, keep_default_na=False)[KEY].astype(str)
        seen = set(map(tuple, old.values))
        mask = [tuple(map(str, t)) not in seen for t in j[KEY].itertuples(index=False)]
        j = j[mask].reset_index(drop=True)
    excluded = before - len(j)

    sizes = {k: int((j.stratum == k).sum()) for k in ("matched", "near", "far", "none")}
    sizes["total"] = len(j)
    sizes["excluded_already_judged"] = excluded
    sizes["seed"] = SEED
    sizes["matcher"] = "decision 119/120 pt_regex"

    rows = []
    for st, n in N.items():
        sub = j[j.stratum == st]
        if not len(sub):
            continue
        s = sub.sample(min(n, len(sub)), random_state=SEED).copy()
        s["evidence"] = [evidence(r) for r in s.itertuples()]
        rows.append(s)
    out = pd.concat(rows, ignore_index=True)[
        ["stratum", "tok_frac", "drug_ai", "drug_name", "pt_clean", "detection_quarter", "cd",
         "section_code", "is_stub", "evidence", "label_text"]]
    out["judgement"] = ""      # yes = this change really does confirm this event; else no
    out["judge_note"] = ""
    out.insert(0, "id", range(1, len(out) + 1))
    out.to_csv(WORK, index=False)
    SIZES.write_text(json.dumps(sizes, indent=1))
    print(json.dumps(sizes, indent=1))
    print("sampled:", out.stratum.value_counts().to_dict(), "->", WORK.relative_to(ROOT))
    print("\njudgement column is EMPTY and must be filled in by hand before `score` will run.")


def do_score():
    d = pd.read_csv(WORK, keep_default_na=False)
    judged = d[d.judgement.isin(["yes", "no"])]
    if len(judged) == 0:
        raise SystemExit(f"{WORK.name}: no judgements yet. Fill the `judgement` column with "
                         f"yes / no (blank or anything else is treated as not yet judged).")
    blank = len(d) - len(judged)

    sizes = json.loads(SIZES.read_text())
    prec = _latest_precision()
    TP = prec * sizes["matched"]
    fn = lo_fn = hi_fn = 0.0
    per = {}
    for st in ("near", "far", "none"):
        sub = judged[judged.stratum == st]
        k, n = int((sub.judgement == "yes").sum()), len(sub)
        r = k / n if n else 0.0
        lo, hi = wilson(k, n)
        fn += r * sizes[st]; lo_fn += lo * sizes[st]; hi_fn += hi * sizes[st]
        per[st] = dict(judged=n, true_confirmations=k, rate_pct=round(100 * r, 1),
                       stratum_size=sizes[st], implied_misses=int(r * sizes[st]),
                       implied_misses_ci=[int(lo * sizes[st]), int(hi * sizes[st])])

    res = dict(
        decision=125,
        sample="v2, drawn after the decision 119 matcher change",
        seed=SEED,
        rows_unjudged=blank,
        method="lexically enriched stratified sample; strata by fraction of PT content tokens present",
        precision_used_for_TP=round(100 * prec, 1),
        stratum_sizes=sizes, per_stratum=per,
        estimated_TP=int(TP), estimated_FN=int(fn),
        recall_pct=round(100 * TP / (TP + fn), 1) if TP + fn else None,
        recall_ci95=[round(100 * TP / (TP + hi_fn), 1) if TP + hi_fn else None,
                     round(100 * TP / (TP + lo_fn), 1) if TP + lo_fn else None],
        prior_estimates=dict(decision_42_pct=33.8, decision_118_all_quarters_pct=37.7,
                             decision_118_pre_lockbox_pct=35.0),
        note="CI propagates only the per-stratum binomial uncertainty; it does not cover "
             "adjudication error or the assumption that the strata are exhaustive. The rows "
             "adjudicated for decision 42 are excluded from this draw, so this estimate is "
             "independent of the sample the decision 119 fixes were written against.")
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    if blank:
        print(f"\nWARNING: {blank} of {len(d)} rows are still unjudged; the estimate above is "
              f"computed on the judged subset only and must not be quoted until it is complete.")


if __name__ == "__main__":
    {"sample": do_sample, "score": do_score}[sys.argv[1] if len(sys.argv) > 1 else "sample"]()
