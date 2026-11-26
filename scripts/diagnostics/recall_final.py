"""Step 2: close out the pre-lock-box matcher-recall audit.

Run: /usr/local/bin/python3 scripts/diagnostics/recall_final.py
Out: references/recall_final.json
     references/tables/recall_final.csv  (+ .tex)

WHAT IS NEW HERE over recall_weighting.py: a stratified bootstrap, so the implied MISS COUNT
carries an interval of its own rather than only recall, and four pre-specified sensitivity arms.

The bootstrap resamples judged rows WITHIN stratum with replacement (2,000 draws, seed 0), because
the sampling design is stratified: `near`, `far` and `none` were drawn separately and are weighted
back by fixed population sizes. Each draw gives a per-stratum miss rate, which is multiplied by
that stratum's population size and summed to an implied FN. Recall is TP / (TP + FN).

TP is held FIXED at precision x matched-pairs. Its own uncertainty (the 90.0% [78.6, 95.7] matcher
precision of decision 57) is NOT propagated, so every interval here is narrower than the truth.
Stated rather than buried: this is a recall interval conditional on precision, not a joint one.

PROVENANCE: the judgements are AI-made and not author-verified (decisions 130, 131). The arms are
reported as a range, never one headline (decision 133).
"""
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_event_recall import wilson, _latest_precision

B, SEED, STRATA = 2000, 0, ("near", "far", "none")
d = pd.read_csv(ROOT / "references/recall_judged_v2.csv", keep_default_na=False)
sizes = json.loads((ROOT / "references/recall_stratum_sizes_v2.json").read_text())
prec = _latest_precision()
TP = prec * sizes["matched"]

d = d[d.lockbox_quarter != "YES"].copy()           # hard rule: pre-lock-box only
d["call"] = d.judgement.str.strip().str.lower()
d = d[d.call.isin(["yes", "no", "umbrella"])]      # the 2 not-judgeable rows drop out
CONTESTED = [6, 32, 35]                            # the umbrella calls the first pass did not make


def arms(frame):
    """(strict, strict+umbrella) boolean miss masks. Strict excludes umbrella-only rows."""
    return (frame.call == "yes"), (frame.call.isin(["yes", "umbrella"]))


def estimate(frame, rng=None):
    """Implied FN and recall for both arms on `frame`; rng!=None resamples within stratum."""
    out = {}
    for name, hit in zip(("strict", "strict_plus_umbrella"), arms(frame)):
        fn = 0.0
        for st in STRATA:
            s = hit[frame.stratum == st]
            if not len(s):
                continue
            v = s.values
            if rng is not None:
                v = v[rng.integers(0, len(v), len(v))]
            fn += v.mean() * sizes[st]
        out[name] = (fn, 100 * TP / (TP + fn))
    return out


def wilson_band(frame):
    """The analytic band recall_weighting.py reports, kept so the two agree."""
    out = {}
    for name, hit in zip(("strict", "strict_plus_umbrella"), arms(frame)):
        lo = hi = 0.0
        for st in STRATA:
            s = hit[frame.stratum == st]
            l, h = wilson(int(s.sum()), len(s))
            lo += l * sizes[st]; hi += h * sizes[st]
        out[name] = (100 * TP / (TP + hi), 100 * TP / (TP + lo))
    return out


SENS = {
    "as judged":                      lambda f: f,
    "(a) drop id71":                  lambda f: f[f.id != 71],
    "(b) contested umbrella -> no":   lambda f: f.assign(call=np.where(f.id.isin(CONTESTED), "no", f.call)),
    "(c) both":                       lambda f: f[f.id != 71].assign(
                                          call=lambda g: np.where(g.id.isin(CONTESTED), "no", g.call)),
    "(d) id40 -> no  [not requested]": lambda f: f.assign(call=np.where(f.id == 40, "no", f.call)),
}

rows, out = [], {"draws": B, "seed": SEED, "precision_used_pct": round(100 * prec, 1),
                 "estimated_TP": int(TP), "stratum_sizes": sizes,
                 "provenance": "AI-judged, not author-verified (decisions 130, 131)",
                 "note": "TP held fixed; matcher-precision uncertainty not propagated",
                 "arms": {}}
for label, fn in SENS.items():
    f = fn(d)
    point, band = estimate(f), wilson_band(f)
    rng = np.random.default_rng(SEED)
    draws = [estimate(f, rng) for _ in range(B)]
    for arm in ("strict", "strict_plus_umbrella"):
        miss = np.array([x[arm][0] for x in draws])
        rec = np.array([x[arm][1] for x in draws])
        r = dict(sensitivity=label, arm=arm, n_judged=int(len(f)),
                 misses=int(point[arm][0]),
                 misses_ci=[int(np.percentile(miss, 2.5)), int(np.percentile(miss, 97.5))],
                 recall_pct=round(point[arm][1], 1),
                 recall_ci_boot=[round(np.percentile(rec, 2.5), 1), round(np.percentile(rec, 97.5), 1)],
                 recall_ci_wilson=[round(band[arm][0], 1), round(band[arm][1], 1)])
        rows.append(r); out["arms"][f"{label}|{arm}"] = r

t = pd.DataFrame(rows)
t["implied misses (95% CI)"] = [f"{r.misses:,} ({r.misses_ci[0]:,}-{r.misses_ci[1]:,})" for r in t.itertuples()]
t["recall % (bootstrap 95% CI)"] = [f"{r.recall_pct} ({r.recall_ci_boot[0]}-{r.recall_ci_boot[1]})" for r in t.itertuples()]
show = t[["sensitivity", "arm", "n_judged", "implied misses (95% CI)", "recall % (bootstrap 95% CI)"]]
(ROOT / "references/tables").mkdir(exist_ok=True)
show.to_csv(ROOT / "references/tables/recall_final.csv", index=False)
(ROOT / "references/tables/recall_final.tex").write_text(show.to_latex(index=False, escape=True))
(ROOT / "references/recall_final.json").write_text(json.dumps(out, indent=1))
print(show.to_string(index=False))
print(f"\nTP held fixed at {int(TP):,} (precision {100*prec:.1f}%); its uncertainty is NOT in these intervals.")
