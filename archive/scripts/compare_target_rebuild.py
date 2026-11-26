"""Old vs new confirmation target, row by row. What a matcher change actually cost or bought.

Run: /usr/local/bin/python3 scripts/compare_target_rebuild.py <old.parquet> [new.parquet]
Out: printed, and references/target_rebuild_diff.json

`pt_regex` serves BOTH sides of Y - the already-labelled exclusion that decides whether a pair
enters the cohort at all, and the confirmation match that decides whether it is a positive - so a
widening moves rows in two directions at once and the net count hides both. This splits them:

  entered     in the new cohort, not in the old      (the exclusion stopped firing)
  left        in the old cohort, not in the new      (the exclusion now fires: already labelled)
  gained_y    in both, 0 -> 1                        (a confirmation the matcher used to miss)
  lost_y      in both, 1 -> 0                        (a confirmation it now reads as pre-existing)
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys, json
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[2]
OLD = sys.argv[1]
NEW = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "data/processed/confirmation_target.parquet")
T = "confirmed_event_3y"
con = duckdb.connect()
d = con.execute(f"""
    with o as (select drug_ai, pt_clean, detection_quarter, {T} as y from read_parquet('{OLD}')),
         n as (select drug_ai, pt_clean, detection_quarter, {T} as y from read_parquet('{NEW}'))
    select coalesce(o.y, -1) as oy, coalesce(n.y, -1) as ny, count(*) as k
    from o full outer join n using (drug_ai, pt_clean, detection_quarter)
    group by 1, 2 order by 1, 2""").df()
cell = {(int(r.oy), int(r.ny)): int(r.k) for r in d.itertuples()}
tot = lambda src, col: int(con.execute(
    f"select count(*) from read_parquet('{src}')").df().iloc[0, 0])
pos = lambda src: int(con.execute(
    f"select sum({T}) from read_parquet('{src}')").df().iloc[0, 0])
res = dict(
    old=dict(rows=tot(OLD, T), positives=pos(OLD)),
    new=dict(rows=tot(NEW, T), positives=pos(NEW)),
    entered_cohort=cell.get((-1, 0), 0) + cell.get((-1, 1), 0),
    entered_as_positive=cell.get((-1, 1), 0),
    left_cohort=cell.get((0, -1), 0) + cell.get((1, -1), 0),
    left_having_been_positive=cell.get((1, -1), 0),
    gained_y=cell.get((0, 1), 0), lost_y=cell.get((1, 0), 0),
    unchanged_positive=cell.get((1, 1), 0))
res["old"]["prevalence_pct"] = round(100 * res["old"]["positives"] / res["old"]["rows"], 4)
res["new"]["prevalence_pct"] = round(100 * res["new"]["positives"] / res["new"]["rows"], 4)
(ROOT / "references/target_rebuild_diff.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
