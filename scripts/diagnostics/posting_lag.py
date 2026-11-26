"""Step 3: is the fall in confirmation rate a posting lag at the 36-month edge, or real drift?

Run: /usr/local/bin/python3 scripts/diagnostics/posting_lag.py
Out: references/posting_lag.json, references/tables/posting_lag.csv (+ .tex)
     figures/diagnostics/posting_lag.png

THE QUESTION. Decision 127 notes the lock-box base rate (0.188%) sits below all three dev folds.
Two explanations compete. If SrLC postings lag, only the most recent cohorts lose confirmations,
and they lose them at the 36-month horizon while looking normal at 12 and 24 months. If the fall
is real drift, it shows at every horizon.

WHAT THIS RUNS ON, AND WHY NOT ON THE LOCK-BOX. The brief asked for every cohort through 2023Q2,
i.e. including the lock-box quarters. Reading lock-box confirmation rates BEFORE the freeze is the
one thing the lock-box exists to prevent: a base rate seen now can steer what gets frozen, and no
later statement can undo that. So this runs on 2016 - 2022Q2 only. It still answers the drift half
outright, because drift is a trend across cohorts we are allowed to see. The two lock-box cohort
lines are computed in phase G, after FROZEN.md is committed, where they cannot influence anything.

The 12/24/36-month marks are `confirmed_event_{1,2,3}y`, built in one pass with the same clock
(end of the detection quarter), so no horizon is computed differently from another.
"""
import json, sys
from pathlib import Path
import duckdb, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from phase_c_folds import LOCKBOX

con = duckdb.connect()
T = f"read_parquet('{ROOT}/data/processed/confirmation_target.parquet')"
d = con.execute(f"""select detection_quarter, confirmed_event_1y y1, confirmed_event_2y y2,
                           confirmed_event_3y y3 from {T}
                    where detection_quarter < '{LOCKBOX[0]}'""").df()
assert d.detection_quarter.max() < LOCKBOX[0], "LOCK-BOX ROW SURVIVED THE FILTER"
d["cohort"] = d.detection_quarter.str[:4]
d.loc[d.detection_quarter.str[:4] == "2022", "cohort"] = "2022 H1"


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p = k / n; den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


rows = []
for c, g in d.groupby("cohort"):
    r = {"cohort": c, "n": len(g)}
    for h, col in ((12, "y1"), (24, "y2"), (36, "y3")):
        k = int(g[col].sum()); lo, hi = wilson(k, len(g))
        r[f"{h}m_pct"] = round(100 * k / len(g), 3)
        r[f"{h}m_ci"] = [round(100 * lo, 3), round(100 * hi, 3)]
        r[f"{h}m_n"] = k
    rows.append(r)
t = pd.DataFrame(rows).sort_values("cohort")

# How much of the 36-month total has arrived by 12 and by 24 months. A posting lag eats the LAST
# slice, so it shows as a RISING share-at-24m in the newest cohorts, not as a lower 12m rate.
t["share_by_12m_pct"] = (100 * t["12m_pct"] / t["36m_pct"]).round(1)
t["share_by_24m_pct"] = (100 * t["24m_pct"] / t["36m_pct"]).round(1)

FIG = ROOT / "figures/diagnostics"; FIG.mkdir(parents=True, exist_ok=True)
fig, ax = plt.subplots(figsize=(9, 5.2))
for h, col, m in ((12, "12m_pct", "o"), (24, "24m_pct", "s"), (36, "36m_pct", "^")):
    lo = [r[f"{h}m_ci"][0] for r in rows]; hi = [r[f"{h}m_ci"][1] for r in rows]
    ax.errorbar(t.cohort, t[col], yerr=[t[col] - lo, np.array(hi) - t[col]],
                marker=m, capsize=3, lw=1.6, label=f"{h} months")
ax.set_ylabel("confirmed_event, cumulative %"); ax.set_xlabel("detection cohort")
ax.set_title("Confirmation rate by cohort and horizon (pre-lock-box only)")
ax.legend(title="since quarter end"); ax.grid(alpha=.3)
fig.tight_layout(); fig.savefig(FIG / "posting_lag.png", dpi=200); plt.close(fig)

(ROOT / "references/tables").mkdir(exist_ok=True)
cols = ["cohort", "n", "12m_pct", "24m_pct", "36m_pct", "share_by_12m_pct", "share_by_24m_pct"]
t[cols].to_csv(ROOT / "references/tables/posting_lag.csv", index=False)
(ROOT / "references/tables/posting_lag.tex").write_text(t[cols].to_latex(index=False))
(ROOT / "references/posting_lag.json").write_text(json.dumps(
    {"scope": f"detection quarters 2016Q1 - {LOCKBOX[0]} exclusive; lock-box deferred to phase G",
     "cohorts": rows}, indent=1))
print(t[cols].to_string(index=False))
