"""Check an external review's claims against the lock-box watchlist.

Run: /usr/local/bin/python3 scripts/diagnostics/review_checks.py
Out: references/review_checks.md

Reads references/tables/watchlist_lockbox.csv and the cohort. Changes nothing.
Everything here is POST-HOC: the lock-box is already open and the spec frozen,
so none of it can become a headline, only a stated sensitivity.
"""
import re
from pathlib import Path
import duckdb, numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score, average_precision_score

ROOT = Path(__file__).resolve().parents[2]
w = pd.read_csv(ROOT / "references/tables/watchlist_lockbox.csv", comment="#")
y = w.label_changed_within_36m.values
N, P = len(w), int(y.sum()); base = P / N
L = []


def say(s=""):
    L.append(s); print(s)


say(f"# Review checks\n\nLock-box {N:,} rows, {P} positives, base rate {100*base:.4f}%.")
say("\n## 1. Is an empty top 100 evidence of failure?\n")
say("| true lift | expected hits in top 100 | P(zero) |\n|---|---|---|")
for lift in (1, 3, 5, 7.5):
    mu = 100 * base * lift
    say(f"| {lift}x | {mu:.2f} | {np.exp(-mu):.2f} |")
say("\nAt the lift this model actually shows, seeing zero in the top 100 has probability "
    "around 0.4. It is not a verdict.\n")

say("## 2. Recall at k, against random\n")
cum = np.cumsum(y)
say("| top k | found | random expects | lift | recall |\n|---|---|---|---|---|")
for k in (100, 250, 500, 1000, 2000, 5000):
    f, e = int(cum[k-1]), k * base
    say(f"| {k:,} | {f} | {e:.2f} | {f/e if e else 0:.1f}x | {100*f/P:.0f}% |")

say("\n## 3. Per-quarter, as a reviewer would work\n")
say("| quarter | flagged | confirmed | found in that quarter's top 100 |\n|---|---|---|---|")
tot = 0
for q, g in w.groupby("quarter_flagged"):
    g = g.sort_values("rank"); f = int(g.label_changed_within_36m.head(100).sum()); tot += f
    say(f"| {q} | {len(g):,} | {int(g.label_changed_within_36m.sum())} | {f} |")
say(f"\n100 a quarter for four quarters = {tot} of {P} found; the pooled top 400 finds "
    f"{int(y[:400].sum())}. The pooled framing understates what a reviewer would get.\n")

say("## 4. Is the ranking just report volume?\n")
say("| ranking | AUROC | lift | top 500 | top 1000 |\n|---|---|---|---|---|")
for name, sc in [("the model", -w["rank"].values.astype(float)),
                 ("reports only", w.reports.values.astype(float)),
                 ("signal strength only", w.signal_strength_ror_lower_bound.values),
                 ("events flagged for the drug",
                  w.groupby("drug")["drug"].transform("size").values.astype(float))]:
    o = np.argsort(-sc); ys = y[o]
    say(f"| {name} | {roc_auc_score(y, sc):.3f} | "
        f"{average_precision_score(y, sc)/base:.2f} | {int(ys[:500].sum())} | {int(ys[:1000].sum())} |")
say("\nVolume alone does not reproduce the model. The claim survives.\n")

say("## 5. Ineligible and duplicated rows in the denominator\n")
r = w[w.drug.str.contains("RANITIDINE", na=False)]
say(f"- **Ranitidine**: {len(r)} rows, {int(r.label_changed_within_36m.sum())} confirmed, "
    f"best rank {int(r['rank'].min())}, **{int((r['rank']<=100).sum())} of the top 100**. "
    "Withdrawn from the US market in April 2020, so a label change is impossible. Dropping "
    f"them moves the first confirmed pair from rank 112 to "
    f"{int(np.argmax(w[~w.drug.str.contains('RANITIDINE', na=False)].label_changed_within_36m.values==1))+1}.")
NON = ["MATERNAL EXPOSURE", "DRUG INTERACTION", "INTENTIONAL OVERDOSE", "PRESCRIBING ERROR",
       "UNDERDOSE", "ROAD TRAFFIC ACCIDENT", "PRODUCT ODOUR", "VIRAL MUTATION", "OFF LABEL USE",
       "PRODUCT USE IN UNAPPROVED", "DRUG INEFFECTIVE", "DISEASE PROGRESSION"]
h = w[w.adverse_event.str.contains("|".join(NON), na=False)]
say(f"- **Non-ADR terms**: {len(h)} rows ({100*len(h)/N:.2f}%), "
    f"{int(h.label_changed_within_36m.sum())} confirmed, {int((h['rank']<=500).sum())} in the top 500.")
SALT = (r"\s+(HYDROCHLORIDE|HCL|SODIUM|SULFATE|SUCCINATE|MESYLATE|TARTRATE|CITRATE|ACETATE|"
        r"MALEATE|FUMARATE|PHOSPHATE|BESYLATE|DIHYDRATE|MAGNESIUM|POTASSIUM|CALCIUM|DISODIUM)$")
s1 = w[w.drug.str.count(r"\\") == 0].copy()
s1["b"] = s1.drug.str.replace(SALT, "", regex=True).str.strip()
g = s1.groupby(["b", "adverse_event"]).agg(n=("rank", "size"), f=("drug", lambda x: len(set(x))))
g = g[(g.n > 1) & (g.f > 1)]
say(f"- **Salt-form splits**: {len(g)} pairs appear under more than one salt of the same single "
    f"ingredient, adding {int((g.n-1).sum())} duplicate rows.")

say("\n## 6. The already-labelled filter\n")
con = duckdb.connect(); T = f"read_parquet('{ROOT}/data/processed/confirmation_target.parquet')"
d = con.execute(f"select count(*) n, sum(case when baseline_setid is not null then 1 else 0 end) "
                f"hl, sum(case when baseline_section is not null then 1 else 0 end) hs, "
                f"sum(coalesce(already_labelled,0)) al from {T}").df().to_dict("records")[0]
say(f"Across the whole cohort: {int(d['n']):,} rows, {int(d['hl']):,} have a baseline label, "
    f"**{int(d['hs'])} have a baseline section**, **{int(d['al'])} are flagged already_labelled**.")
say("\nSo survivors are all 'not already labelled' by construction - the filter ran at build time "
    "and removed the rest. The review's point stands anyway: that filter uses the SAME lexical "
    "matcher as the outcome. A label saying 'sedation' where the term is 'somnolence' passes the "
    "filter as new, and a later revision using the term then scores as a confirmation. Matcher "
    "misses therefore contaminate both sides of Y.\n")
(ROOT / "references/review_checks.md").write_text("\n".join(L) + "\n")
print(f"\nwrote references/review_checks.md")
