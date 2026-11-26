"""Score the event matcher against every hand judgement this project holds. Seconds, not minutes.

Run: /usr/local/bin/python3 scripts/matcher_regression.py snapshot   -> freeze the current verdicts
     /usr/local/bin/python3 scripts/matcher_regression.py            -> compare against the snapshot

Out: references/matcher_regression_<label>.json

This is the acceptance gate decision 119 pre-registered. 309 rows, each a (drug, PT, quarter,
change, section) tuple with a human verdict and the full label text, cached by
`matcher_regression_set.py`. Re-running `event_match` over them takes a second, so a matcher change
can be tested before it is believed.

WHAT THE NUMBERS MEAN, AND WHAT THEY DO NOT. The judged rows are not a random sample of the
candidate set: they were drawn stratified, three of the five sets deliberately enriched for matched
rows and one for lexically near unmatched rows. So the precision and recall printed here are
precision and recall ON THE JUDGED ROWS, useful for comparing two matchers against each other and
useless as an estimate of either quantity in the population. The population figures come from
`eval_event_matcher.py` and `eval_event_recall.py`, which carry the stratum weights.

The gate itself is the two counts at the bottom: rows judged `no` that the matcher newly accepts
(false positives introduced) and rows judged `yes` that it newly accepts (misses recovered).
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys, json
from pathlib import Path
import duckdb, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P, REF = ROOT / "data/processed", ROOT / "references"
SRC = P / "matcher_regression_set.parquet"
SNAP = REF / "matcher_regression_baseline.json"
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from event_match import event_match, pt_regex

KEY = ["drug_ai", "pt_clean", "detection_quarter", "cd", "section_code"]
label = next((a for a in sys.argv[1:] if not a.startswith("-")), "")
mode = "snapshot" if label == "snapshot" else "compare"
out_label = sys.argv[2] if mode == "compare" and len(sys.argv) > 2 else (
    "current" if mode == "compare" else "baseline")

d = duckdb.connect().execute(f"select * from read_parquet('{SRC}')").df()
rx = {t: pt_regex(t) for t in d.pt_clean.unique()}
d["matched"] = [event_match(x, p, rx[p], sc)[0]
                for p, x, sc in zip(d.pt_clean, d.label_text, d.section_code)]
d["reason"] = [event_match(x, p, rx[p], sc)[1]
               for p, x, sc in zip(d.pt_clean, d.label_text, d.section_code)]
d["rowid"] = d[KEY].astype(str).agg("|".join, axis=1)

yes, no = d.judgement == "yes", d.judgement == "no"
res = dict(rows=len(d), judged_yes=int(yes.sum()), judged_no=int(no.sum()),
           matched_and_yes=int((d.matched & yes).sum()),
           matched_and_no=int((d.matched & no).sum()),
           unmatched_and_yes=int((~d.matched & yes).sum()),
           unmatched_and_no=int((~d.matched & no).sum()))
res["precision_on_judged_rows_pct"] = round(
    100 * res["matched_and_yes"] / max(res["matched_and_yes"] + res["matched_and_no"], 1), 1)
res["recall_on_judged_rows_pct"] = round(
    100 * res["matched_and_yes"] / max(res["judged_yes"], 1), 1)
res["by_set"] = {k: dict(n=len(g), yes=int((g.judgement == "yes").sum()),
                         matched_yes=int((g.matched & (g.judgement == "yes")).sum()),
                         matched_no=int((g.matched & (g.judgement == "no")).sum()))
                 for k, g in d.groupby("judged_set")}
verdicts = dict(zip(d.rowid, d.matched.astype(bool)))

if mode == "snapshot":
    SNAP.write_text(json.dumps(dict(summary=res, verdicts=verdicts), indent=1))
    print("snapshot written:", SNAP.name)
    print(json.dumps(res, indent=1))
    sys.exit()

base = json.loads(SNAP.read_text())
bv = base["verdicts"]
d["was"] = d.rowid.map(bv)
newly = d[(d.matched) & (~d.was.fillna(False))]
lost = d[(~d.matched) & (d.was.fillna(False))]
gate = dict(
    newly_matched_judged_no=int((newly.judgement == "no").sum()),
    newly_matched_judged_yes=int((newly.judgement == "yes").sum()),
    no_longer_matched_judged_yes=int((lost.judgement == "yes").sum()),
    no_longer_matched_judged_no=int((lost.judgement == "no").sum()))
# Decision 119: a widening class passes only on zero new false positives; the bidirectional-cue
# class additionally has to recover at least one judged `yes`.
gate["passes_no_harm"] = gate["newly_matched_judged_no"] == 0 and \
    gate["no_longer_matched_judged_yes"] == 0
res["gate_vs_baseline"] = gate
res["baseline"] = base["summary"]
res["newly_matched_rows"] = newly[["judged_set", "judgement", "drug_ai", "pt_clean",
                                   "section_code", "reason"]].to_dict("records")
res["no_longer_matched_rows"] = lost[["judged_set", "judgement", "drug_ai", "pt_clean",
                                      "section_code", "reason"]].to_dict("records")
(REF / f"matcher_regression_{out_label}.json").write_text(json.dumps(res, indent=1))
print(json.dumps({k: v for k, v in res.items() if k != "newly_matched_rows"}, indent=1))
for r in res["newly_matched_rows"]:
    print("  NEW ", r["judgement"], r["judged_set"], r["drug_ai"], "/", r["pt_clean"], r["reason"])
for r in res["no_longer_matched_rows"]:
    print("  LOST", r["judgement"], r["judged_set"], r["drug_ai"], "/", r["pt_clean"], r["reason"])
