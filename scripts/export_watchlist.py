"""Export the lock-box ranking as a watchlist CSV.

Run: /usr/local/bin/python3 scripts/export_watchlist.py
Out: references/tables/watchlist_lockbox.csv

Every pair the model scored on the held-out window, in the order it put them,
with what actually happened to each. This is the file the app hands over, so it
is written to be hard to misread:

  * there is no probability column. The scores are not calibrated (decision
    116C), so a number that looked like "61% chance" would be an invention.
    What the model produces is an order, and the order is what ships.
  * the first rows of the file are a header block stating the result, including
    the part that is unflattering. Open it in Excel and the caveat is the first
    thing on screen, not a footnote somewhere else.
  * `label_changed_within_36m` is included. Anyone can check the ranking against
    the outcome rather than taking the claim on trust.

The scoring is a refit of the frozen spec on the frozen training window, which
reproduces decision 139 - it does not re-open or re-score anything.
"""
import sys
from pathlib import Path
import duckdb, numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from signal_rule import PRIMARY, artifact
from phase_c_folds import LOCKBOX, C_FIXED, qi

TRAIN, TARGET, K = ("2016Q1", "2019Q2"), "confirmed_event_3y", 100
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
OUT = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")

con = duckdb.connect()
f = con.execute(f"select * from read_parquet('{artifact(str(ROOT / 'data/processed/features'), PRIMARY, '.parquet')}')").df()
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns if c not in DROP | {"qi"} and not any(p in c for p in OUT)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]

tr = f[(f.qi >= qi(TRAIN[0])) & (f.qi <= qi(TRAIN[1]))]
te = f[(f.qi >= qi(LOCKBOX[0])) & (f.qi <= qi(LOCKBOX[1]))].reset_index(drop=True)
y = te[TARGET].values
assert len(te) == 27690 and y.sum() == 52, "lock-box does not match the pinned counts"

prep = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
Ztr = prep.fit_transform(tr[COLS])
score = (LogisticRegression(penalty="l2", C=C_FIXED, max_iter=2000, class_weight="balanced")
         .fit(Ztr, tr[TARGET].values).predict_proba(prep.transform(te[COLS]))[:, 1])

order = np.argsort(-score)
d = te.iloc[order].reset_index(drop=True)
d.insert(0, "rank", np.arange(1, len(d) + 1))
d["percentile"] = (100 * (1 - (d["rank"] - 1) / len(d))).round(2)
d["label_changed_within_36m"] = y[order]
first_hit = int(np.argmax(d.label_changed_within_36m.values == 1)) + 1
found_k = int(d.label_changed_within_36m.values[:K].sum())

out = d[["rank", "percentile", "drug_ai", "pt_clean", "detection_quarter",
         "a", "ror_lcl", "label_changed_within_36m"]].rename(columns={
    "drug_ai": "drug", "pt_clean": "adverse_event", "detection_quarter": "quarter_flagged",
    "a": "reports", "ror_lcl": "signal_strength_ror_lower_bound"})
out["signal_strength_ror_lower_bound"] = out.signal_strength_ror_lower_bound.round(2)

HEAD = [
 "# FAERS signal watchlist - held-out window 2022Q3 to 2023Q2",
 "# Ranked by a logistic model trained on 2016Q1-2019Q2. Student project; NOT for clinical",
 "# or regulatory use, and not a judgement about any drug's safety.",
 "#",
 "# HOW IT PERFORMED ON THIS EXACT LIST, which you can verify from the last column:",
 f"#   {len(out):,} flagged pairs, of which {int(y.sum())} did get an FDA label change within 36 months.",
 f"#   Of the top {K} rows, {found_k} were later confirmed.",
 f"#   The first confirmed pair appears at rank {first_hit:,}.",
 "#   An empty top 100 reads like a verdict and is not one: at this model's lift, 0 is the",
    "#   single most likely count there (P = 0.39), because 52 positives in 27,690 rows is too",
    "#   sparse to measure a list that short. Further down, where the arithmetic works: 4 by",
    "#   rank 250, 13 by rank 1,000 - a quarter of all 52, about 7x what random picking gives.",
 "#",
 "# THERE IS NO PROBABILITY COLUMN ON PURPOSE. The model is not calibrated, so any percentage",
 "# next to a drug would be made up. `rank` and `percentile` are positions in a list, nothing more.",
 "#",
 "# `label_changed_within_36m` is the outcome as the matcher found it. The matcher only spots a",
 "# change when the label text names the event, so it misses some - see decisions 130-134.",
    "# When it DOES fire it is usually right: all 52 were hand-checked and 48 hold up (92%),",
    "# decision 144. Recall is the weak side, not precision.",
 "#",
]
dest = ROOT / "references/tables/watchlist_lockbox.csv"
dest.parent.mkdir(exist_ok=True)
with dest.open("w") as fh:
    fh.write("\n".join(HEAD) + "\n")
    out.to_csv(fh, index=False)

print(f"wrote {dest.relative_to(ROOT)}  ({len(out):,} rows, {dest.stat().st_size/1e6:.2f} MB)")
print(f"  top {K}: {found_k} confirmed | first confirmed at rank {first_hit:,} | "
      f"{int(y.sum())} confirmed in all")
print(out.head(5).to_string(index=False))
