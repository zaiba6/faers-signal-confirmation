"""Decision 117(B): what Y's missing positives would do to the phase C results.

PROVISIONAL (decision 126). This runs on the decision 119/120 matcher and the rebuilt Y, but
the recall figure driving the implied miss count is still the PRE-119 one (35.0%, decision
118A): decision 125's fresh sample is drawn and not yet adjudicated. A different recall moves
the implied miss count and so the simulated lift. Every output this script writes carries the
provisional label, and the run is repeated unlabelled once the worksheet is judged.

Run: /usr/local/bin/python3 scripts/phase_c_y_incompleteness.py [confirmed_event_3y]
Out: references/phase_c_y_incompleteness_<rule>_<target>.json
     figures/phase_c_y_incompleteness_<rule>_<target>.png

The event matcher does not find every confirmation, so some true positives are sitting in the
negative class and every lift in this project is measured against a Y that is too small. Whether
that flatters the models or not depends entirely on WHERE the misses are, which is unknowable - so
this brackets it with two arms, both pre-registered in decision 117 before either was run:

  A  uniform             the implied misses are spread evenly over the rows that COULD be misses
  B  lexically concentrated   they are drawn in proportion to each row's stratum's adjudicated
                             miss rate, i.e. concentrated where hand adjudication actually found
                             them

A row can only be a miss if its drug has a risk-bearing label change inside the 36-month window and
nothing matched: those are the candidate rows, and a Y = 0 test row outside that set is not a
candidate for anything. The implied count per fold is positives x (1/recall - 1).

MODEL SCORES ARE NOT RECOMPUTED. The models were trained on the original Y, and retraining under a
simulated Y is a different and much larger question. This measures the effect on EVALUATION only
and must be read that way: it answers "is the measured lift an artifact of an incomplete Y", not
"what would the model be if Y were complete".
"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd, duckdb
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import average_precision_score
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]
P, REF, FIG = ROOT / "data/processed", ROOT / "references", ROOT / "figures"
CACHE = P / "recall_strata_by_pair.parquet"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from signal_rule import rule_from_argv, artifact, describe
from phase_c_folds import FOLDS, C_FIXED, N_EST_FIXED, qi

RULE = rule_from_argv(sys.argv)
FEAT = artifact(str(P / "features"), RULE, ".parquet")
CT = artifact(str(P / "confirmation_target"), RULE, ".parquet")
TARGET = next((a for a in sys.argv[1:] if a.startswith("confirmed_")), "confirmed_event_3y")
OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
REPS, SEED = 200, 0
ORDER = {"near": 3, "far": 2, "none": 1}


def strata_by_pair():
    """One stratum per (drug, PT, quarter): the strongest lexical stratum over its unmatched
    changes. Cached, because rebuilding the 1.4M-row candidate set takes minutes and the result
    depends only on the matcher, not on anything in this script."""
    if CACHE.exists():
        return duckdb.connect().execute(f"select * from read_parquet('{CACHE}')").df()
    import eval_event_recall as R
    j = R.stratify(R.candidates(duckdb.connect()))
    u = j[j.stratum != "matched"].copy()
    u["rank"] = u.stratum.map(ORDER)
    g = (u.sort_values("rank", ascending=False)
           .drop_duplicates(["drug_ai", "pt_clean", "detection_quarter"])
           [["drug_ai", "pt_clean", "detection_quarter", "stratum"]])
    # Written through duckdb, not pandas: pyarrow is not installed in this environment and every
    # other parquet in the project is read and written the same way.
    con = duckdb.connect(); con.register("g", g)
    con.execute(f"copy g to '{CACHE}' (format parquet)")
    return g


rc = json.loads((REF / "recall_eval_rescored.json").read_text())
# The PRE-LOCK-BOX scope, not the headline one. Every fold here tests pre-lock-box quarters, so the
# recall that applies to them is the one measured on the same period - 35.0%, slightly worse than
# the 37.7% over all quarters, which makes this the more conservative of the two anyway.
sc = next(s for s in rc["scopes"] if "lock-box excluded" in s["scope"])
RECALL = sc["recall_pct"] / 100
MISS_RATE = {st: sc["per_stratum"][st]["miss_rate_pct"] / 100 for st in ORDER}
print(f"recall {100*RECALL:.1f}%  stratum miss rates {MISS_RATE}")

f = duckdb.connect().execute(f"select * from read_parquet('{FEAT}')").df()
tgt = duckdb.connect().execute(f"""
    select drug_ai, pt_clean, detection_quarter, first_confirm_date as first_confirm
    from read_parquet('{CT}')""").df()
f = f.merge(tgt, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns
        if c not in DROP | {"qi", "first_confirm"} and not any(p in c for p in OUTCOME)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]
strata = strata_by_pair()

PROVISIONAL = ("provisional: recall from pre-119 sample, replace after 3B "
               "(decision 125's fresh worksheet, references/recall_judged_v2.csv)")

out = {"provisional": PROVISIONAL, "rule": describe(RULE), "target": TARGET,
       "decision": 117, "rerun_under": 126,
       "recall_used_pct": round(100 * RECALL, 1), "recall_source": "recall_eval_rescored.json, "
       + sc["scope"], "stratum_miss_rates_pct": {k: round(100 * v, 1) for k, v in MISS_RATE.items()},
       "replicates": REPS, "seed": SEED,
       "scope_note": "evaluation only; models are NOT retrained under the simulated Y",
       "folds": []}
panels = []

for fd in FOLDS:
    trlo, trhi = fd["train"]; telo, tehi = fd["test"]
    tr = f[(f.qi >= qi(trlo)) & (f.qi <= qi(trhi))]
    te = f[(f.qi >= qi(telo)) & (f.qi <= qi(tehi))].merge(
        strata, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
    ytr, yte = tr[TARGET].values, te[TARGET].values
    prev = float(yte.mean()); pos_w = (len(ytr) - ytr.sum()) / max(ytr.sum(), 1)

    prep = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    Ztr = prep.fit_transform(tr[COLS]); Zte = prep.transform(te[COLS])
    S = {"logistic_l2": LogisticRegression(penalty="l2", C=C_FIXED, max_iter=2000,
                                           class_weight="balanced").fit(Ztr, ytr)
                        .predict_proba(Zte)[:, 1],
         "lightgbm": lgb.LGBMClassifier(n_estimators=N_EST_FIXED, learning_rate=0.05, num_leaves=31,
                                        min_child_samples=50, subsample=0.8, subsample_freq=1,
                                        colsample_bytree=0.8, scale_pos_weight=pos_w, verbose=-1,
                                        random_state=0).fit(tr[COLS], ytr)
                     .predict_proba(te[COLS])[:, 1],
         "ror_lcl_baseline": te.ror_lcl.fillna(te.ror_lcl.min()).values}

    elig = np.where((yte == 0) & te.stratum.notna().values)[0]
    n_miss = int(round(yte.sum() * (1 / RECALL - 1)))
    # The implied miss count can exceed the number of rows that could carry a miss. That is itself
    # a finding - it would mean the recall estimate is inconsistent with the candidate set - so it
    # is recorded rather than quietly clipped, and the draw is capped at what exists.
    drawn = min(n_miss, len(elig))
    w = te.stratum.iloc[elig].map(MISS_RATE).fillna(0).values
    rng = np.random.default_rng(SEED)
    arms = {}
    for arm, probs in (("uniform", None),
                       ("lexically_concentrated", w / w.sum() if w.sum() > 0 else None)):
        res = {k: [] for k in S}
        for _ in range(REPS):
            pick = rng.choice(elig, drawn, replace=False, p=probs)
            ysim = yte.copy(); ysim[pick] = 1
            pv = ysim.mean()
            for k, s in S.items():
                res[k].append(average_precision_score(ysim, s) / pv)
        arms[arm] = {k: dict(median_lift=round(float(np.median(v)), 2),
                             lo=round(float(np.percentile(v, 2.5)), 2),
                             hi=round(float(np.percentile(v, 97.5)), 2))
                     for k, v in res.items()}
        if arm == "uniform":
            panels.append((fd["name"], np.array(res["logistic_l2"])))
        else:
            panels[-1] = (fd["name"], panels[-1][1], np.array(res["logistic_l2"]))

    base = {k: round(float(average_precision_score(yte, s) / prev), 2) for k, s in S.items()}
    row = dict(name=fd["name"], test=f"{telo}-{tehi}", n_test=int(len(te)),
               pos_test=int(yte.sum()), prevalence_test_pct=round(100 * prev, 3),
               eligible_rows=int(len(elig)),
               eligible_by_stratum=te.stratum.iloc[elig].value_counts().to_dict(),
               implied_misses=n_miss, misses_drawn=drawn,
               implied_exceeded_eligible=bool(n_miss > len(elig)),
               simulated_prevalence_pct=round(100 * (yte.sum() + drawn) / len(te), 3),
               measured_lift=base, arms=arms)
    out["folds"].append(row)

# The pre-committed reading of decision 117(B), applied mechanically against the noise floors that
# phase_c_splits.py measured on these same folds.
sp = json.loads((REF / artifact("phase_c", RULE, f"_{TARGET}.json")).read_text())
floor = {r["name"]: r["random_lift_null"]["p95"] for r in sp["folds"]}
verdict = {}
for r in out["folds"]:
    fl = floor[r["name"]]
    holds = {a: r["arms"][a]["logistic_l2"]["lo"] > fl for a in r["arms"]}
    verdict[r["name"]] = dict(noise_floor_p95=fl, logistic_holds_under=holds,
                              holds_under_both=all(holds.values()))
out["pre_committed_reading"] = dict(
    rule="the headline stands if the simulated lift's 2.5th percentile stays above the fold's "
         "measured random-lift p95 under BOTH arms (decision 117B)",
    by_fold=verdict, headline_stands=all(v["holds_under_both"] for v in verdict.values()))

fig, ax = plt.subplots(1, len(panels), figsize=(4.8 * len(panels), 4.2))
for a, (name, uni, conc) in zip(np.atleast_1d(ax), panels):
    r = next(x for x in out["folds"] if x["name"] == name)
    a.hist(uni, bins=40, alpha=.55, color="#4a6fa5", label="arm A: uniform")
    a.hist(conc, bins=40, alpha=.55, color="#c2532a", label="arm B: lexically concentrated")
    a.axvline(r["measured_lift"]["logistic_l2"], c="k", lw=1.4, label="measured (Y as built)")
    a.axvline(floor[name], ls="--", c="crimson", lw=1.2, label=f"noise floor p95 ({floor[name]})")
    a.set_title(f"{name}: logistic lift if {r['misses_drawn']} missed positives were restored",
                fontsize=9)
    a.set_xlabel("AUPRC / prevalence"); a.legend(fontsize=7)
fig.suptitle("PROVISIONAL - recall from the pre-decision-119 sample; replace after the\n"
             "decision 125 worksheet is adjudicated", fontsize=8, color="crimson", y=1.02)
plt.tight_layout()
plt.savefig(FIG / artifact("phase_c_y_incompleteness", RULE, f"_{TARGET}.png"), dpi=150); plt.close()

(REF / artifact("phase_c_y_incompleteness", RULE, f"_{TARGET}.json")).write_text(json.dumps(out, indent=1))
print(json.dumps(out["pre_committed_reading"], indent=1))
