"""Cache the full label text behind every hand-judged matcher row, so matcher changes can be
regression-tested in seconds instead of rebuilding a 1.6M-row candidate set each time.

Run: /usr/local/bin/python3 scripts/matcher_regression_set.py
Out: data/processed/matcher_regression_set.parquet

The five judged files - `event_matcher_judged{,_v2,_v3,_v4}.csv` (400 rows, precision samples) and
`recall_judged.csv` (90 rows, the recall sample) - are the only ground truth this project has about
the event matcher. Each row is a (drug, PT, detection quarter, change date, section) tuple with a
human verdict. What they do NOT carry is the label text the verdict was formed against: the CSVs
hold a 300-character evidence window, and the matcher reads the whole change.

So the join is rebuilt once, here, WITHOUT running the matcher - that is the slow part and it is
exactly what changes between runs - and only the judged tuples are kept. Any script that wants to
know what a matcher change does to the judged verdicts reads this file and re-runs `event_match`
over a few hundred rows.
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys
from pathlib import Path
import duckdb, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P, REF = ROOT / "data/processed", ROOT / "references"
OUT = P / "matcher_regression_set.parquet"
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from build_confirmation_target import map_drugs

SETS = {"v1": "event_matcher_judged.csv", "v2": "event_matcher_judged_v2.csv",
        "v3": "event_matcher_judged_v3.csv", "v4": "event_matcher_judged_v4.csv",
        "recall": "recall_judged.csv"}
KEY = ["drug_ai", "pt_clean", "detection_quarter", "cd", "section_code"]

judged = []
for name, fn in SETS.items():
    d = pd.read_csv(REF / fn, keep_default_na=False)
    d = d[d.judgement.isin(["yes", "no"])].copy()
    d["judged_set"] = name
    # v1 has no `stratum` column of the recall kind; keep whatever is there and fill the rest.
    for c in ("stratum", "judge_note"):
        if c not in d:
            d[c] = ""
    judged.append(d[KEY + ["judged_set", "stratum", "judgement", "judge_note"]])
j = pd.concat(judged, ignore_index=True)
for c in KEY:
    j[c] = j[c].astype(str)
print("judged rows:", len(j), j.judged_set.value_counts().to_dict())

con = duckdb.connect()
changes, _ = map_drugs(con)
con.register("ch", changes)
con.register("j", j)
# The matcher is NOT run here. This is the join only: every judged tuple paired with the full text
# of the change it was judged against.
out = con.execute("""
    select j.judged_set, j.stratum, j.judgement, j.judge_note,
           j.drug_ai, j.pt_clean, j.detection_quarter, j.cd, j.section_code,
           any_value(ch.drug_name) as drug_name, any_value(ch.is_stub) as is_stub,
           any_value(ch.label_text) as label_text
    from j left join ch
      on ch.drug_ai = j.drug_ai
     and ch.change_date_iso = j.cd
     and ch.section_code = j.section_code
    group by all""").df()
miss = int(out.label_text.isna().sum())
print(f"rows with no label text recovered: {miss} (dropped from the regression set)")
out = out[out.label_text.notna()]
con.register("o", out)
con.execute(f"copy o to '{OUT}' (format parquet)")
print("wrote", OUT, len(out), out.groupby(['judged_set', 'judgement']).size().to_dict())
