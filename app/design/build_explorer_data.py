"""Build the explorer index for the Signal Checker page.

Run: /usr/local/bin/python3 app/design/build_explorer_data.py
Out: app/design/explorer.json

Reads the flagged cohort straight from data/processed/confirmation_target.parquet,
so the page cannot drift from the analysis. EVERY flagged pair goes in — the older
drugs.json kept only each drug's fifteen strongest plus its label changes, which is
fine for a per-drug view but silently distorts a per-effect one (an effect would
only appear under the drugs it happened to rank top-15 for).

Target column: confirmed_event_3y, the primary Y (decision 138 / decision 107 rule).
Signal strength: ror_lcl, the statistic the flagging rule thresholds.
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[2]
SRC = ROOT / "data/processed/confirmation_target.parquet"
OUT = Path(__file__).parent / "explorer.json"

COLS = ["drug_ai", "pt_clean", "a", "ror_lcl", "detection_quarter", "confirmed_event_3y"]
d = pd.read_parquet(SRC, columns=COLS)

# same display convention the page already used: Title Case, combos split on a backslash
d["drug"] = d.drug_ai.str.replace("\\", " / ", regex=False).str.title()
d["event"] = d.pt_clean.str.title()

drugs = sorted(d.drug.unique())
events = sorted(d.event.unique())
quarters = sorted(d.detection_quarter.unique())
di = {n: i for i, n in enumerate(drugs)}
ei = {n: i for i, n in enumerate(events)}
qi = {n: i for i, n in enumerate(quarters)}

d = d.sort_values("ror_lcl", ascending=False, kind="mergesort")
pairs = [
    [di[r.drug], ei[r.event], int(r.a), round(float(r.ror_lcl), 1),
     qi[r.detection_quarter], int(r.confirmed_event_3y)]
    for r in d.itertuples()
]

payload = {"drugs": drugs, "events": events, "quarters": quarters, "pairs": pairs}
OUT.write_text(json.dumps(payload, separators=(",", ":")))

n_conf = sum(p[5] for p in pairs)
print(f"{len(pairs):,} pairs · {len(drugs):,} drugs · {len(events):,} effects "
      f"· {n_conf:,} label changes ({100 * n_conf / len(pairs):.2f}%)")
print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")
