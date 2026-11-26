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

ROOT = Path(__file__).resolve().parents[2]
P, REF, FIG = ROOT / "data/processed", ROOT / "references", ROOT / "figures"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from signal_rule import rule_from_argv, artifact, describe

RULE = rule_from_argv(sys.argv)
FEAT = artifact(str(P / "features"), RULE, ".parquet")
CT = artifact(str(P / "confirmation_target"), RULE, ".parquet")
TARGET = next((a for a in sys.argv[1:] if a.startswith("confirmed_")), "confirmed_event_3y")
OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}

# Decisions 60 and 113, shared with phase_c_splits.py so the two cannot drift apart.
from phase_c_folds import FOLDS, C_FIXED, N_EST_FIXED, qi
B_DRAWS, SEED = 2000, 0
MODELS = ("logistic_l2", "lightgbm", "ror_lcl_baseline")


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

pooled_draws = {"row": [], "drug": []}
pooled_ror = {"row": [], "drug": []}
pooled_hist = {}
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
        # Draw d of every fold must be poolable with draw d of every other fold, so the per-draw
        # lift difference is kept in a full-length array with NaN where a draw was discarded,
        # rather than in a compacted list whose index no longer means "draw d".
        d_lift_by_draw = np.full(B_DRAWS, np.nan)
        # Fold 3 made this second comparison the one that matters: ror_lcl's point lift (2.90)
        # exceeds logistic's (2.29) there, so "the model beats the statistic a PV team already has"
        # can no longer be read off the point estimates and needs its own paired interval.
        d_ror_by_draw = np.full(B_DRAWS, np.nan)
        d_ror = []
        for d_i in range(B_DRAWS):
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
            d_lift_by_draw[d_i] = d_auprc[-1] / prev
            d_ror.append(ap["logistic_l2"] - ap["ror_lcl_baseline"])
            d_ror_by_draw[d_i] = d_ror[-1] / prev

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
        dr = np.array(d_ror)
        res["paired_logistic_minus_ror_lcl"] = dict(
            auprc=dict(point=round(point["logistic_l2"]["auprc"] - point["ror_lcl_baseline"]["auprc"], 4),
                       lo=round(float(np.percentile(dr, 2.5)), 4),
                       hi=round(float(np.percentile(dr, 97.5)), 4)),
            lift=dict(point=round(point["logistic_l2"]["lift"] - point["ror_lcl_baseline"]["lift"], 2),
                      lo=round(float(np.percentile(dr / prev, 2.5)), 2),
                      hi=round(float(np.percentile(dr / prev, 97.5)), 2)),
            p_logistic_better=round(float((dr > 0).mean()), 3))
        ra = np.array(boot["ror_lcl_baseline"]["auroc"])
        res["ror_lcl_auroc_vs_chance"] = dict(
            point=point["ror_lcl_baseline"]["auroc"],
            lo=round(float(np.percentile(ra, 2.5)), 4), hi=round(float(np.percentile(ra, 97.5)), 4),
            excludes_0_5=bool(np.percentile(ra, 2.5) > 0.5 or np.percentile(ra, 97.5) < 0.5))
        return res, np.array(boot["logistic_l2"]["auprc"]), d_auprc, d_lift_by_draw, d_ror_by_draw

    pos = np.arange(len(te))
    by_drug = [v.values for _, v in pd.Series(pos).groupby(te.drug_ai.values)]
    row = dict(name=fd["name"], train=f"{trlo}-{trhi}", test=f"{telo}-{tehi}",
               n_test=int(len(te)), pos_test=int(yte.sum()),
               n_drugs=len(by_drug),
               n_drugs_with_a_positive=int(te.loc[yte == 1, "drug_ai"].nunique()),
               prevalence_test_pct=round(100 * float(prev), 3), bootstrap={})
    keep = {}
    for unit, groups in (("row", [np.array([i]) for i in pos]), ("drug", by_drug)):
        res, lifts, dl, dl_by_draw, dror_by_draw = run(unit, groups)
        row["bootstrap"][unit] = res
        keep[unit] = (lifts / prev, dl / prev)
        pooled_draws[unit].append(dl_by_draw)
        pooled_ror[unit].append(dror_by_draw)

    out["folds"].append(row)
    panels.append((fd["name"], keep))

# ---------------------------------------------------------------------------------------------
# POOLED ACROSS-FOLD PAIRED TEST (decision 113).
#
# Draw d resampled every fold's test set independently, so the mean of draw d's three per-fold lift
# differences is one draw from the sampling distribution of "how much better logistic ranks, on
# average across the design's folds". LIFT, not AUPRC: the folds' base rates differ (0.270%,
# 0.212%, 0.302%) and AUPRC is not comparable across base rates. UNWEIGHTED mean: weighting by fold
# size would let fold 1, which is both the largest and the most favourable, decide the answer alone.
# A draw is usable only if every fold kept it; the count is reported.
out["pooled_across_folds"] = {
    "statistic": "unweighted mean over folds of (logistic lift - LightGBM lift), one bootstrap draw "
                 "per row, folds resampled independently within the draw",
    "folds_pooled": [fd["name"] for fd in FOLDS], "units": {}}
for unit, mats in pooled_draws.items():
    M = np.vstack(mats)                       # folds x draws
    ok = ~np.isnan(M).any(0)
    pooled = M[:, ok].mean(0)
    out["pooled_across_folds"]["units"][unit] = dict(
        draws_usable=int(ok.sum()), draws=B_DRAWS,
        mean_lift_difference=round(float(pooled.mean()), 3),
        lo=round(float(np.percentile(pooled, 2.5)), 3),
        hi=round(float(np.percentile(pooled, 97.5)), 3),
        excludes_zero=bool(np.percentile(pooled, 2.5) > 0 or np.percentile(pooled, 97.5) < 0),
        p_logistic_better=round(float((pooled > 0).mean()), 3),
        per_fold_p_logistic_better=[round(float(np.nanmean(m > 0)), 3) for m in mats])
    R = np.vstack(pooled_ror[unit])
    okr = ~np.isnan(R).any(0)
    pr = R[:, okr].mean(0)
    out["pooled_across_folds"]["units"][unit]["vs_ror_lcl"] = dict(
        mean_lift_difference=round(float(pr.mean()), 3),
        lo=round(float(np.percentile(pr, 2.5)), 3), hi=round(float(np.percentile(pr, 97.5)), 3),
        excludes_zero=bool(np.percentile(pr, 2.5) > 0 or np.percentile(pr, 97.5) < 0),
        p_logistic_better=round(float((pr > 0).mean()), 3),
        per_fold_p_logistic_better=[round(float(np.nanmean(m > 0)), 3) for m in pooled_ror[unit]])
    pooled_hist[unit] = pooled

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

plt.figure(figsize=(6.4, 4.2))
for unit, c in (("row", "#4a6fa5"), ("drug", "#c2532a")):
    v = pooled_hist[unit]
    plt.hist(v, bins=60, alpha=.55, color=c,
             label=f"{unit}: {v.mean():+.2f} [{np.percentile(v, 2.5):+.2f}, {np.percentile(v, 97.5):+.2f}]")
plt.axvline(0, ls="--", c="crimson")
plt.title(f"Pooled over {len(FOLDS)} folds: mean lift difference (logistic - LightGBM)", fontsize=9)
plt.xlabel("unweighted mean of the per-fold paired differences"); plt.legend(fontsize=7)
plt.tight_layout()
plt.savefig(FIG / artifact("phase_c_bootstrap_pooled", RULE, f"_{TARGET}.png"), dpi=150); plt.close()

(REF / artifact("phase_c_bootstrap", RULE, f"_{TARGET}.json")).write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
