"""Bootstrap confidence intervals for the phase C gapped folds, and a PAIRED test of the model gap.

Run: /usr/local/bin/python3 scripts/phase_c_bootstrap.py [confirmed_event_3y] [--rule evans|strict]
Out: references/phase_c_bootstrap_<rule>_<target>.json
     figures/phase_c_bootstrap_<rule>_<target>.png

Same folds, same features, same fixed hyperparameters as `phase_c_splits.py` - this script adds
uncertainty to those point estimates and nothing else. The lock-box is never read.

WHY PAIRED. Two separate CIs that overlap do NOT mean two models are indistinguishable: both are
measured on the SAME test rows, so their errors are correlated, and the difference can be far better
determined than either term. Every bootstrap draw therefore resamples ONE set of row indices and
scores every model on it, so `delta` is a distribution of the difference on common rows. The CI on
`delta` is the one that answers "is logistic actually better", and `p_logistic_better` is the share
of draws in which it is.

LIFT IS DIVIDED BY THE OBSERVED TEST PREVALENCE, not by each draw's own prevalence. Lift is meant to
say how much better than the base rate a model ranks; letting the denominator wobble would fold
sampling noise in the base rate into a statistic that is supposed to be about the ranking.

A draw with fewer than two positives, or with no negatives, has no defined AUROC and would make
AUPRC meaningless, so it is discarded and counted in `draws_discarded`. With 63 positives in fold 2
that is rare, but it is reported rather than silently dropped.

TWO RESAMPLING UNITS, BOTH REPORTED. Rows are not independent: one drug contributes up to 490 pairs
to a test fold, and its positives rise and fall together, so an i.i.d. row bootstrap treats
correlated rows as fresh information and returns an interval that is too narrow. The `cluster=drug`
variant resamples WHOLE DRUGS with replacement instead, which is the honest unit here - fold 1's 93
positives sit on 72 drugs and fold 2's 63 on 58, so the effective sample is the drug count, not the
row count. `row` is kept alongside because it is what most papers report and the gap between the two
is itself worth seeing. Where they disagree, the clustered interval is the one to quote.

These are development folds. Nothing here is a final held-out estimate; phase G opens the lock-box.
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
from sklearn.metrics import average_precision_score, roc_auc_score
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[1]
P, REF, FIG = ROOT / "data/processed", ROOT / "references", ROOT / "figures"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from signal_rule import rule_from_argv, artifact, describe

RULE = rule_from_argv(sys.argv)
FEAT = artifact(str(P / "features"), RULE, ".parquet")
CT = artifact(str(P / "confirmation_target"), RULE, ".parquet")
TARGET = next((a for a in sys.argv[1:] if a.startswith("confirmed_")), "confirmed_event_3y")
OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}

# decision 60, verbatim, identical to phase_c_splits.py.
FOLDS = [dict(name="fold1", train=("2016Q1", "2016Q4"), test=("2020Q1", "2020Q4")),
         dict(name="fold2", train=("2016Q1", "2017Q4"), test=("2021Q1", "2021Q4"))]
C_FIXED, N_EST_FIXED = 1.0, 100
B_DRAWS, SEED = 2000, 0
MODELS = ("logistic_l2", "lightgbm", "ror_lcl_baseline")


def qi(q):
    return int(q[:4]) * 4 + int(q[-1])


def logit():
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                         LogisticRegression(penalty="l2", C=C_FIXED, max_iter=2000,
                                            class_weight="balanced"))


def ci(v, lo=2.5, hi=97.5):
    v = np.asarray(v, float)
    return dict(point=None, lo=round(float(np.percentile(v, lo)), 4),
                hi=round(float(np.percentile(v, hi)), 4))


f = duckdb.connect().execute(f"select * from read_parquet('{FEAT}')").df()
tgt = duckdb.connect().execute(f"""
    select drug_ai, pt_clean, detection_quarter, first_confirm_date as first_confirm
    from read_parquet('{CT}')""").df()
f = f.merge(tgt, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns
        if c not in DROP | {"qi", "first_confirm"} and not any(p in c for p in OUTCOME)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]

out = {"rule": describe(RULE), "target": TARGET, "draws": B_DRAWS, "seed": SEED,
       "method": "nonparametric bootstrap over test rows; one index set per draw, shared by every "
                 "model, so model differences are paired",
       "lift_denominator": "observed test prevalence, held fixed across draws",
       "hyperparameters": {"logistic_C": C_FIXED, "lightgbm_n_estimators": N_EST_FIXED,
                           "tuned": False},
       "status": "development folds; the lock-box was not read", "folds": []}
panels = []

for fd in FOLDS:
    trlo, trhi = fd["train"]; telo, tehi = fd["test"]
    tr = f[(f.qi >= qi(trlo)) & (f.qi <= qi(trhi))]
    te = f[(f.qi >= qi(telo)) & (f.qi <= qi(tehi))]
    ytr, yte = tr[TARGET].values, te[TARGET].values
    prev = yte.mean()
    pos_w = (len(ytr) - ytr.sum()) / max(ytr.sum(), 1)

    fitted = {
        "logistic_l2": logit().fit(tr[COLS], ytr),
        "lightgbm": lgb.LGBMClassifier(n_estimators=N_EST_FIXED, learning_rate=0.05, num_leaves=31,
                                       min_child_samples=50, subsample=0.8, subsample_freq=1,
                                       colsample_bytree=0.8, scale_pos_weight=pos_w, verbose=-1,
                                       random_state=0).fit(tr[COLS], ytr),
    }
    S = {k: m.predict_proba(te[COLS])[:, 1] for k, m in fitted.items()}
    S["ror_lcl_baseline"] = te.ror_lcl.fillna(te.ror_lcl.min()).values

    point = {k: dict(auprc=round(float(average_precision_score(yte, s)), 4),
                     lift=round(float(average_precision_score(yte, s) / prev), 2),
                     auroc=round(float(roc_auc_score(yte, s)), 4))
             for k, s in S.items()}

    def run(unit, groups):
        """One bootstrap. `groups` is a list of index arrays; a draw resamples those with
        replacement and concatenates them, so unit='row' and unit='drug' share all the code."""
        rng = np.random.default_rng(SEED)
        g = len(groups)
        boot = {k: dict(auprc=[], auroc=[]) for k in MODELS}
        d_auprc, d_auroc, discarded = [], [], 0
        for _ in range(B_DRAWS):
            pick = rng.integers(0, g, g)
            idx = np.concatenate([groups[i] for i in pick])
            yb = yte[idx]
            if yb.sum() < 2 or yb.sum() == len(yb):
                discarded += 1
                continue
            ap = {}
            for k in MODELS:
                sb = S[k][idx]
                ap[k] = average_precision_score(yb, sb)
                boot[k]["auprc"].append(ap[k])
                boot[k]["auroc"].append(roc_auc_score(yb, sb))
            d_auprc.append(ap["logistic_l2"] - ap["lightgbm"])
            d_auroc.append(boot["logistic_l2"]["auroc"][-1] - boot["lightgbm"]["auroc"][-1])

        d_auprc, d_auroc = np.array(d_auprc), np.array(d_auroc)
        res = dict(unit=unit, n_units=g, draws_kept=len(d_auprc), draws_discarded=discarded,
                   models={})
        for k in MODELS:
            a, r = np.array(boot[k]["auprc"]), np.array(boot[k]["auroc"])
            res["models"][k] = dict(
                auprc=dict(point=point[k]["auprc"], lo=round(float(np.percentile(a, 2.5)), 4),
                           hi=round(float(np.percentile(a, 97.5)), 4)),
                lift=dict(point=point[k]["lift"],
                          lo=round(float(np.percentile(a / prev, 2.5)), 2),
                          hi=round(float(np.percentile(a / prev, 97.5)), 2)),
                auroc=dict(point=point[k]["auroc"], lo=round(float(np.percentile(r, 2.5)), 4),
                           hi=round(float(np.percentile(r, 97.5)), 4)))
        res["paired_logistic_minus_lightgbm"] = dict(
            auprc=dict(point=round(point["logistic_l2"]["auprc"] - point["lightgbm"]["auprc"], 4),
                       lo=round(float(np.percentile(d_auprc, 2.5)), 4),
                       hi=round(float(np.percentile(d_auprc, 97.5)), 4)),
            lift=dict(point=round(point["logistic_l2"]["lift"] - point["lightgbm"]["lift"], 2),
                      lo=round(float(np.percentile(d_auprc / prev, 2.5)), 2),
                      hi=round(float(np.percentile(d_auprc / prev, 97.5)), 2)),
            auroc=dict(point=round(point["logistic_l2"]["auroc"] - point["lightgbm"]["auroc"], 4),
                       lo=round(float(np.percentile(d_auroc, 2.5)), 4),
                       hi=round(float(np.percentile(d_auroc, 97.5)), 4)),
            p_logistic_better_auprc=round(float((d_auprc > 0).mean()), 3),
            p_logistic_better_auroc=round(float((d_auroc > 0).mean()), 3))
        ra = np.array(boot["ror_lcl_baseline"]["auroc"])
        res["ror_lcl_auroc_vs_chance"] = dict(
            point=point["ror_lcl_baseline"]["auroc"],
            lo=round(float(np.percentile(ra, 2.5)), 4), hi=round(float(np.percentile(ra, 97.5)), 4),
            excludes_0_5=bool(np.percentile(ra, 2.5) > 0.5 or np.percentile(ra, 97.5) < 0.5))
        return res, np.array(boot["logistic_l2"]["auprc"]), d_auprc

    pos = np.arange(len(te))
    by_drug = [v.values for _, v in pd.Series(pos).groupby(te.drug_ai.values)]
    row = dict(name=fd["name"], train=f"{trlo}-{trhi}", test=f"{telo}-{tehi}",
               n_test=int(len(te)), pos_test=int(yte.sum()),
               n_drugs=len(by_drug),
               n_drugs_with_a_positive=int(te.loc[yte == 1, "drug_ai"].nunique()),
               prevalence_test_pct=round(100 * float(prev), 3), bootstrap={})
    keep = {}
    for unit, groups in (("row", [np.array([i]) for i in pos]), ("drug", by_drug)):
        res, lifts, dl = run(unit, groups)
        row["bootstrap"][unit] = res
        keep[unit] = (lifts / prev, dl / prev)

    out["folds"].append(row)
    panels.append((fd["name"], keep))

fig, ax = plt.subplots(2, len(panels), figsize=(5.4 * len(panels), 6.6))
for j, (name, keep) in enumerate(panels):
    a = ax[0, j]
    for unit, c in (("row", "#4a6fa5"), ("drug", "#c2532a")):
        a.hist(keep[unit][0], bins=60, alpha=.55, color=c, label=f"{unit} bootstrap")
    a.axvline(1, ls="--", c="grey")
    a.set_title(f"{name}: logistic lift, 2,000 draws", fontsize=9)
    a.set_xlabel("AUPRC / test prevalence"); a.legend(fontsize=7)
    a = ax[1, j]
    for unit, c in (("row", "#4a6fa5"), ("drug", "#c2532a")):
        a.hist(keep[unit][1], bins=60, alpha=.55, color=c, label=f"{unit} bootstrap")
    a.axvline(0, ls="--", c="crimson")
    a.set_title(f"{name}: paired lift difference (logistic - LightGBM)", fontsize=9)
    a.set_xlabel("difference on the same resampled units"); a.legend(fontsize=7)
plt.tight_layout()
plt.savefig(FIG / artifact("phase_c_bootstrap", RULE, f"_{TARGET}.png"), dpi=150); plt.close()

(REF / artifact("phase_c_bootstrap", RULE, f"_{TARGET}.json")).write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
