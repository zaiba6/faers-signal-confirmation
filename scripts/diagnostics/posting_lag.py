"""Is the falling confirmation rate a posting lag, or real drift?

Out: references/posting_lag.json, references/tables/posting_lag.csv/.tex
     figures/diagnostics/posting_lag.png

A posting lag can only eat the last slice of a window, so it would show up at 36
months while 12 and 24 look normal. Real drift shows at every horizon.

Runs on 2016-2022Q2 only. The brief asked for cohorts through 2023Q2, but reading
lock-box confirmation rates before the freeze is what the lock-box exists to
prevent, so those two lines are computed in phase G instead.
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

# Share of the 36-month total in by 12 and 24 months. A lag eats the last slice,
# so it would show as a rising share-at-24m in recent cohorts.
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
