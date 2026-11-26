"""Decision 115: Firth, precision-recall-gain and calibration on the phase C folds.

Run: /usr/local/bin/python3 scripts/phase_c_rare_event.py [confirmed_event_3y] [--rule evans|strict]
Out: references/phase_c_rare_event_<rule>_<target>.json
     figures/phase_c_prg_<rule>_<target>.png
     figures/phase_c_calibration_<rule>_<target>.png

Same folds, same features, same fixed hyperparameters as the rest of phase C. Three additions, all
pre-registered in decision 115 before anything here was run:

  A  Firth penalised logistic, fitted UNWEIGHTED, as a sensitivity on the L2 logistic. The primary
     model does not change whatever this returns.
  B  AUPRG alongside AUPRC, because AUPRC is not comparable across the folds' different base rates.
  C  Brier score, skill score, calibration intercept and slope, reliability curves - with the
     weighted models reported both raw and after the exact offset their weighting introduces.

The lock-box is never read.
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
from sklearn.metrics import average_precision_score, roc_auc_score, brier_score_loss
import lightgbm as lgb
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[2]
P, REF, FIG = ROOT / "data/processed", ROOT / "references", ROOT / "figures"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from signal_rule import rule_from_argv, artifact, describe
from phase_c_folds import FOLDS, C_FIXED, N_EST_FIXED, qi
from firth import FirthLogisticRegression

RULE = rule_from_argv(sys.argv)
FEAT = artifact(str(P / "features"), RULE, ".parquet")
CT = artifact(str(P / "confirmation_target"), RULE, ".parquet")
TARGET = next((a for a in sys.argv[1:] if a.startswith("confirmed_")), "confirmed_event_3y")
OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
B_DRAWS, SEED, NBINS = 2000, 0, 10
RANKERS = ("logistic_l2", "firth", "lightgbm", "ror_lcl_baseline")
PROBA = ("logistic_l2", "firth", "lightgbm")      # ror_lcl is a statistic, not a probability


def auprg(y, s):
    """Area under the precision-recall-GAIN curve (Flach and Kull, NeurIPS 2015).

    Gains rescale precision and recall so that the always-positive baseline sits at zero and a
    perfect ranker at one, which makes the number comparable across base rates. AUPRC is not:
    these folds' prevalences run 0.212% to 0.302%, so an AUPRC of 0.0069 means something different
    on each of them.

        precG = 1 - (pi / (1 - pi)) * FP / TP        recG = 1 - (pi / (1 - pi)) * FN / TP

    IMPLEMENTATION NOTE, as decision 115(B) requires it to be stated. This integrates the gain
    curve by trapezoid over the region where both gains are non-negative, anchored at recG = 0 and
    closed at (1, 0), which is where full recall necessarily lands. It does NOT reproduce the
    reference `prg` package's convex-hull interpolation between operating points, so the value is
    close to, but not identical with, `prg.calc_auprg`. Reported as such.
    """
    y = np.asarray(y, int)
    o = np.argsort(-np.asarray(s, float))
    ys = y[o]
    tp = np.cumsum(ys)
    fp = np.cumsum(1 - ys)
    Pz = int(y.sum())
    if Pz == 0 or Pz == len(y):
        return float("nan")
    pi = Pz / len(y)
    r = pi / (1 - pi)
    keep = tp > 0
    tp, fp = tp[keep], fp[keep]
    precg = 1 - r * fp / tp
    recg = 1 - r * (Pz - tp) / tp
    m = recg >= 0
    if m.sum() < 2:
        return float("nan")
    recg, precg = recg[m], precg[m]
    # The curve is traced by a descending threshold, so recG is already non-decreasing; collapse
    # ties to the best precision reached at each recall before integrating.
    df = pd.DataFrame({"recg": recg, "precg": precg}).groupby("recg", as_index=False).precg.max()
    x = np.r_[0.0, df.recg.values, 1.0]
    v = np.r_[df.precg.values[0], df.precg.values, 0.0]
    k = np.argsort(x, kind="stable")
    return float(np.trapezoid(v[k], x[k]))


def logit_of(p, eps=1e-12):
    p = np.clip(np.asarray(p, float), eps, 1 - eps)
    return np.log(p / (1 - p))


def calibration(y, p, baseline_rate):
    """Brier, skill score, and the two standard calibration diagnostics.

    `calibration_intercept` is calibration-in-the-large: a GLM of y on an OFFSET of logit(p) with
    no slope, so it reports purely how far the average predicted odds sit from the observed ones.
    Zero is perfect. `calibration_slope` is the coefficient from a GLM of y on logit(p): one is
    perfect, below one means the predictions are spread too wide.

    BOTH ARE DIAGNOSTICS COMPUTED ON TEST AND ARE NOT USED TO CORRECT ANYTHING (decision 115(C)).
    Fitting a recalibration on the evaluation rows and then reporting the recalibrated score would
    be scoring a model on data it had been fitted to.
    """
    y = np.asarray(y, float)
    b = float(brier_score_loss(y, p))
    base = float(baseline_rate * (1 - baseline_rate))
    z = logit_of(p)
    out = dict(brier=round(b, 8), brier_skill_vs_train_rate=round(1 - b / base, 4),
               mean_predicted=round(float(np.mean(p)), 6), observed_rate=round(float(y.mean()), 6),
               ratio_mean_predicted_to_observed=round(float(np.mean(p) / max(y.mean(), 1e-12)), 2))
    try:
        out["calibration_intercept"] = round(float(
            sm.GLM(y, np.ones((len(y), 1)), family=sm.families.Binomial(), offset=z)
            .fit().params[0]), 4)
        out["calibration_slope"] = round(float(
            sm.GLM(y, sm.add_constant(z), family=sm.families.Binomial()).fit().params[1]), 4)
    except Exception as e:                            # separation in a 42-positive fold is possible
        out["calibration_intercept"] = out["calibration_slope"] = None
        out["calibration_note"] = f"GLM did not fit: {type(e).__name__}"
    return out


def reliability(y, p, nbins=NBINS):
    """Observed rate against mean prediction, in equal-count bins.

    Equal-COUNT, not equal-width: with a 0.3% base rate almost every prediction lands in the first
    equal-width bin and the plot says nothing. Bins with no positives are kept and shown as zero,
    because hiding them would flatter the model.
    """
    q = pd.qcut(pd.Series(p).rank(method="first"), nbins, labels=False)
    d = pd.DataFrame({"p": p, "y": y, "b": q}).groupby("b")
    return [dict(bin=int(k), n=int(len(g)), mean_predicted=round(float(g.p.mean()), 6),
                 observed=round(float(g.y.mean()), 6), positives=int(g.y.sum()))
            for k, g in d]


f = duckdb.connect().execute(f"select * from read_parquet('{FEAT}')").df()
tgt = duckdb.connect().execute(f"""
    select drug_ai, pt_clean, detection_quarter, first_confirm_date as first_confirm
    from read_parquet('{CT}')""").df()
f = f.merge(tgt, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns
        if c not in DROP | {"qi", "first_confirm"} and not any(p in c for p in OUTCOME)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]

out = {"rule": describe(RULE), "target": TARGET, "decision": 115, "draws": B_DRAWS, "seed": SEED,
       "primary_model_unchanged": "logistic_l2; Firth is a sensitivity (decision 115A)",
       "auprg_note": "trapezoid over the non-negative gain region, no convex-hull interpolation; "
                     "close to but not identical with prg.calc_auprg",
       "status": "development folds; the lock-box was not read", "folds": []}
pooled = {"row": [], "drug": []}
prg_curves, cal_curves = {}, {}

for fd in FOLDS:
    trlo, trhi = fd["train"]; telo, tehi = fd["test"]
    tr = f[(f.qi >= qi(trlo)) & (f.qi <= qi(trhi))]
    te = f[(f.qi >= qi(telo)) & (f.qi <= qi(tehi))]
    ytr, yte = tr[TARGET].values, te[TARGET].values
    prev_tr, prev = float(ytr.mean()), float(yte.mean())
    n1, n0 = int(ytr.sum()), int(len(ytr) - ytr.sum())
    pos_w = n0 / max(n1, 1)
    # The exact offset the class weighting puts into the intercept: weighting the positives up by
    # n0/n1 multiplies the fitted odds by the same factor. Known a priori, not fitted on test.
    OFFSET = float(np.log(pos_w))

    prep = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    Ztr = prep.fit_transform(tr[COLS]); Zte = prep.transform(te[COLS])

    lr = LogisticRegression(penalty="l2", C=C_FIXED, max_iter=2000,
                            class_weight="balanced").fit(Ztr, ytr)
    fir = FirthLogisticRegression().fit(Ztr, ytr)
    gbm = lgb.LGBMClassifier(n_estimators=N_EST_FIXED, learning_rate=0.05, num_leaves=31,
                             min_child_samples=50, subsample=0.8, subsample_freq=1,
                             colsample_bytree=0.8, scale_pos_weight=pos_w, verbose=-1,
                             random_state=0).fit(tr[COLS], ytr)

    S = {"logistic_l2": lr.predict_proba(Zte)[:, 1],
         "firth": fir.predict_proba(Zte)[:, 1],
         "lightgbm": gbm.predict_proba(te[COLS])[:, 1],
         "ror_lcl_baseline": te.ror_lcl.fillna(te.ror_lcl.min()).values}
    # Weighted models only. Firth is fitted unweighted, so its probability needs no correction -
    # which is the whole reason it is the only honest one in the table.
    CORR = {k: 1 / (1 + np.exp(-(logit_of(S[k]) - OFFSET))) for k in ("logistic_l2", "lightgbm")}
    CORR["firth"] = S["firth"]

    row = dict(name=fd["name"], train=f"{trlo}-{trhi}", test=f"{telo}-{tehi}",
               n_train=int(len(tr)), pos_train=n1, n_test=int(len(te)), pos_test=int(yte.sum()),
               prevalence_train_pct=round(100 * prev_tr, 3),
               prevalence_test_pct=round(100 * prev, 3),
               weight_offset_logodds=round(OFFSET, 3),
               firth_converged=bool(fir.converged_), firth_iterations=int(fir.n_iter_),
               ranking={}, calibration={})
    for k in RANKERS:
        ap = float(average_precision_score(yte, S[k]))
        row["ranking"][k] = dict(auprc=round(ap, 4), lift=round(ap / prev, 2),
                                 auprg=round(auprg(yte, S[k]), 4),
                                 auroc=round(float(roc_auc_score(yte, S[k])), 4))
    for k in PROBA:
        row["calibration"][k] = dict(
            raw=calibration(yte, S[k], prev_tr),
            weight_corrected=calibration(yte, CORR[k], prev_tr) if k != "firth" else
            "not applicable: fitted unweighted",
            reliability_weight_corrected=reliability(yte, CORR[k]))
    # AUPRG NEEDS A MEASURED NOISE FLOOR, and more urgently than AUPRC did. Normalising by the
    # base rate magnifies sampling noise along with everything else: at this prevalence a random
    # ranker's AUPRG has a standard deviation near 1.0 on fold 1 and 0.6 on fold 3, so a single
    # impressive-looking value - ror_lcl's 0.96 on fold 3, for instance - can be pure noise. Same
    # construction as the lift null in phase_c_splits.py: 200 random scorings of these same rows,
    # no refitting and no selection.
    rng_null = np.random.default_rng(SEED)
    null = np.array([auprg(yte, rng_null.random(len(yte))) for _ in range(200)])
    row["random_auprg_null"] = dict(median=round(float(np.median(null)), 3),
                                    sd=round(float(null.std()), 3),
                                    p95=round(float(np.percentile(null, 95)), 3),
                                    max=round(float(null.max()), 3), draws=200)
    for k in RANKERS:
        row["ranking"][k]["auprg_beats_null_p95"] = bool(
            row["ranking"][k]["auprg"] > row["random_auprg_null"]["p95"])

    out["folds"].append(row)
    prg_curves[fd["name"]] = (yte, S, prev)
    cal_curves[fd["name"]] = (yte, CORR, prev)

    # Paired bootstrap, Firth minus the L2 logistic, on the same resampled units - the only way to
    # read a difference this small. Same machinery and seed as phase_c_bootstrap.py.
    pos = np.arange(len(te))
    by_drug = [v.values for _, v in pd.Series(pos).groupby(te.drug_ai.values)]
    for unit, groups in (("row", [np.array([i]) for i in pos]), ("drug", by_drug)):
        rng = np.random.default_rng(SEED)
        g = len(groups)
        d = np.full(B_DRAWS, np.nan)
        for i in range(B_DRAWS):
            idx = np.concatenate([groups[j] for j in rng.integers(0, g, g)])
            yb = yte[idx]
            if yb.sum() < 2 or yb.sum() == len(yb):
                continue
            d[i] = (average_precision_score(yb, S["firth"][idx])
                    - average_precision_score(yb, S["logistic_l2"][idx])) / prev
        row.setdefault("paired_firth_minus_logistic_lift", {})[unit] = dict(
            point=round(row["ranking"]["firth"]["lift"] - row["ranking"]["logistic_l2"]["lift"], 2),
            lo=round(float(np.nanpercentile(d, 2.5)), 2),
            hi=round(float(np.nanpercentile(d, 97.5)), 2),
            p_firth_better=round(float(np.nanmean(d > 0)), 3),
            draws_usable=int((~np.isnan(d)).sum()))
        pooled[unit].append(d)

out["pooled_across_folds_firth_minus_logistic"] = {}
for unit, mats in pooled.items():
    M = np.vstack(mats); ok = ~np.isnan(M).any(0); v = M[:, ok].mean(0)
    out["pooled_across_folds_firth_minus_logistic"][unit] = dict(
        statistic="unweighted mean over folds of the paired lift difference, as decision 113",
        draws_usable=int(ok.sum()), mean_lift_difference=round(float(v.mean()), 3),
        lo=round(float(np.percentile(v, 2.5)), 3), hi=round(float(np.percentile(v, 97.5)), 3),
        excludes_zero=bool(np.percentile(v, 2.5) > 0 or np.percentile(v, 97.5) < 0),
        p_firth_better=round(float((v > 0).mean()), 3))

n = len(prg_curves)
fig, ax = plt.subplots(1, n, figsize=(4.8 * n, 4.4))
for a, (name, (yte, S, prev)) in zip(np.atleast_1d(ax), prg_curves.items()):
    pi = prev / (1 - prev)
    for k in RANKERS:
        o = np.argsort(-S[k]); ys = yte[o]
        tp, fp = np.cumsum(ys), np.cumsum(1 - ys)
        m = tp > 0
        pg, rg = 1 - pi * fp[m] / tp[m], 1 - pi * (yte.sum() - tp[m]) / tp[m]
        s = rg >= 0
        a.plot(rg[s], pg[s], lw=1.2, label=f"{k} (AUPRG={auprg(yte, S[k]):.3f})")
    a.axhline(0, ls="--", c="grey"); a.set_xlim(0, 1); a.set_ylim(-0.05, 1.02)
    a.set_xlabel("recall gain"); a.set_ylabel("precision gain"); a.legend(fontsize=7)
    a.set_title(f"{name}: precision-recall-gain\nbaseline sits at zero whatever the prevalence",
                fontsize=9)
plt.tight_layout(); plt.savefig(FIG / artifact("phase_c_prg", RULE, f"_{TARGET}.png"), dpi=150)
plt.close()

fig, ax = plt.subplots(1, n, figsize=(4.8 * n, 4.4))
for a, (name, (yte, CORR, prev)) in zip(np.atleast_1d(ax), cal_curves.items()):
    for k in PROBA:
        rl = reliability(yte, CORR[k])
        a.plot([b["mean_predicted"] for b in rl], [b["observed"] for b in rl], "o-", ms=4,
               lw=1.1, label=k)
    lim = max(1e-4, max(b["mean_predicted"] for k in PROBA for b in reliability(yte, CORR[k])))
    a.plot([0, lim], [0, lim], ls="--", c="grey", label="perfect")
    a.axhline(prev, ls=":", c="crimson", lw=1, label=f"base rate ({100*prev:.2f}%)")
    a.set_xscale("log"); a.set_yscale("symlog", linthresh=1e-4)
    a.set_xlabel("mean predicted probability (weight-corrected)")
    a.set_ylabel("observed rate")
    a.set_title(f"{name}: reliability, equal-count deciles", fontsize=9); a.legend(fontsize=7)
plt.tight_layout()
plt.savefig(FIG / artifact("phase_c_calibration", RULE, f"_{TARGET}.png"), dpi=150); plt.close()

(REF / artifact("phase_c_rare_event", RULE, f"_{TARGET}.json")).write_text(json.dumps(out, indent=1))
print(json.dumps(out["pooled_across_folds_firth_minus_logistic"], indent=1))
