"""Decision 123: the pre-registered test of the 3-component PCA logistic, on fold 3.

Run: /usr/local/bin/python3 scripts/pca3_confirmatory.py
Out: references/pca3_confirmatory.json
     figures/pca3_confirmatory.png

Decision 122(4) found that PCA to 3 components was the only one of 65 exploratory configurations
whose fitted model agreed with itself across training windows. That was found by searching, on
folds 1, 2 and the truncated no-gap split, so it cannot be believed on those rows. Fold 3 was
deliberately not in that set and is the test.

THE EVIDENCE BEING TESTED IS WEAK AND THE METRIC IS DELIBERATELY NOT THE ONE THAT PRODUCED IT.
Decision 122's stability number for PCA-3 is a correlation over THREE coefficients, which three
numbers will produce by accident often enough to be worth nothing on its own, and it was compared
against a 36-coefficient model's correlation, which is not a like-for-like comparison. Worse, the
PCA basis is refitted per training window, so component 1 of one fit is not the same axis as
component 1 of another and their coefficients are not commensurable at all.

So stability is measured at the PREDICTION level instead, where dimensionality does not enter: fit
each specification on three training windows, score all three fits on the SAME rows, and correlate
the rankings. A stable model ranks the same rows the same way whoever trained it.

Both halves of the pre-committed reading are applied mechanically at the end, and both arms are
printed whichever way they fall.
"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd, duckdb
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
P, REF, FIG = ROOT / "data/processed", ROOT / "references", ROOT / "figures"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from signal_rule import PRIMARY, artifact
from phase_c_folds import FOLDS, qi, C_FIXED

TARGET = "confirmed_event_3y"
OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
B_DRAWS, SEED, NULL_DRAWS, K = 2000, 0, 200, 3

FOLD3 = next(fd for fd in FOLDS if fd["name"] == "fold3")
# The three training windows the stability metric uses. Every one of them ends at least 12
# quarters before fold 3's test window opens (2022Q1), so none of the three fits can see a label
# that had not resolved - the same gap rule the folds themselves carry.
TRAIN_WINDOWS = [("w2016", ("2016Q1", "2016Q4")), ("w2017", ("2016Q1", "2017Q4")),
                 ("w2018", ("2016Q1", "2018Q4"))]

f = duckdb.connect().execute(
    f"select * from read_parquet('{artifact(str(P / 'features'), PRIMARY, '.parquet')}')").df()
f = f[[c for c in f.columns if not any(p in c for p in OUTCOME)]]
tgt = duckdb.connect().execute(
    f"select drug_ai, pt_clean, detection_quarter, {TARGET} "
    f"from read_parquet('{artifact(str(P / 'confirmation_target'), PRIMARY, '.parquet')}')").df()
f = f.merge(tgt, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns if c not in DROP | {"qi"} and not any(p in c for p in OUTCOME)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]

te = f[(f.qi >= qi(FOLD3["test"][0])) & (f.qi <= qi(FOLD3["test"][1]))]
yte = te[TARGET].values
assert te.detection_quarter.max() < "2022Q3", "fold 3 must not reach the lock-box"


def fit_score(train_window, spec):
    """Fit `spec` on one training window and score fold 3's test rows.

    Imputer, scaler and PCA are all fitted on the training rows only - that is the whole point of
    refitting per window rather than transforming once up front.
    """
    tr = f[(f.qi >= qi(train_window[0])) & (f.qi <= qi(train_window[1]))]
    ytr = tr[TARGET].values
    imp = SimpleImputer(strategy="median", add_indicator=True).fit(tr[COLS])
    sc = StandardScaler().fit(imp.transform(tr[COLS]))
    Ztr, Zte = sc.transform(imp.transform(tr[COLS])), sc.transform(imp.transform(te[COLS]))
    if spec == "pca3":
        pca = PCA(n_components=K, random_state=0).fit(Ztr)
        Ztr, Zte = Ztr @ pca.components_.T, Zte @ pca.components_.T
    m = LogisticRegression(penalty="l2", C=C_FIXED, max_iter=5000,
                           class_weight="balanced").fit(Ztr, ytr)
    return m.predict_proba(Zte)[:, 1], len(tr), int(ytr.sum())


SPECS = ("logistic_l2", "pca3")
scores, meta = {}, {}
for spec in SPECS:
    for name, win in TRAIN_WINDOWS:
        s, n, pos = fit_score(win, spec)
        scores[(spec, name)] = s
        meta[name] = dict(train=f"{win[0]}-{win[1]}", n_train=n, pos_train=pos)

# ---- part 1 of the pre-committed reading: prediction-level stability -------------------------
stab = {}
for spec in SPECS:
    pairs = {}
    for i in range(len(TRAIN_WINDOWS)):
        for j in range(i + 1, len(TRAIN_WINDOWS)):
            a, b = TRAIN_WINDOWS[i][0], TRAIN_WINDOWS[j][0]
            pairs[f"{a}~{b}"] = round(float(
                spearmanr(scores[(spec, a)], scores[(spec, b)]).statistic), 4)
    stab[spec] = dict(pairwise_spearman=pairs, minimum=round(min(pairs.values()), 4),
                      mean=round(float(np.mean(list(pairs.values()))), 4))

# ---- part 2: performance on fold 3, using fold 3's own pre-registered training window ---------
prev = float(yte.mean())
rng = np.random.default_rng(SEED)
null = np.array([average_precision_score(yte, rng.random(len(yte))) / prev
                 for _ in range(NULL_DRAWS)])
floor = float(np.percentile(null, 95))

S3 = {spec: fit_score(FOLD3["train"], spec)[0] for spec in SPECS}
perf = {}
for spec, s in S3.items():
    ap = float(average_precision_score(yte, s))
    perf[spec] = dict(auprc=round(ap, 5), lift=round(ap / prev, 3),
                      auroc=round(float(roc_auc_score(yte, s)), 4),
                      p_at_100=round(float(yte[np.argsort(-s)[:100]].mean()), 3),
                      clears_noise_floor=bool(ap / prev > floor))

# Paired, drug-clustered, exactly as decisions 109 and 112 settled: one resampled index set
# scores both specifications, so the difference is measured on common rows.
pos_idx = np.arange(len(te))
by_drug = [v.values for _, v in pd.Series(pos_idx).groupby(te.drug_ai.values)]
rng = np.random.default_rng(SEED)
d = np.full(B_DRAWS, np.nan)
for i in range(B_DRAWS):
    idx = np.concatenate([by_drug[j] for j in rng.integers(0, len(by_drug), len(by_drug))])
    yb = yte[idx]
    if yb.sum() < 2 or yb.sum() == len(yb):
        continue
    d[i] = (average_precision_score(yb, S3["pca3"][idx])
            - average_precision_score(yb, S3["logistic_l2"][idx])) / prev
lo, hi = float(np.nanpercentile(d, 2.5)), float(np.nanpercentile(d, 97.5))
paired = dict(unit="drug", draws_usable=int((~np.isnan(d)).sum()),
              point=round(perf["pca3"]["lift"] - perf["logistic_l2"]["lift"], 3),
              lo=round(lo, 3), hi=round(hi, 3),
              p_pca3_better=round(float(np.nanmean(d > 0)), 3),
              excludes_zero_against_pca3=bool(hi < 0))

passes_stability = stab["pca3"]["minimum"] > stab["logistic_l2"]["minimum"]
passes_noninferiority = perf["pca3"]["clears_noise_floor"] and not paired["excludes_zero_against_pca3"]
out = dict(
    decision=123, target=TARGET, test_fold=FOLD3["name"],
    test_window=f"{FOLD3['test'][0]}-{FOLD3['test'][1]}", n_test=int(len(te)),
    pos_test=int(yte.sum()), prevalence_pct=round(100 * prev, 4),
    noise_floor_p95=round(floor, 3), training_windows=meta,
    specification="median impute + indicators, standardise, PCA to 3 components, logistic L2 "
                  "C=1.0 class_weight=balanced; every transform fitted on train rows only",
    stability_prediction_level=stab, performance_fold3=perf,
    paired_pca3_minus_logistic=paired,
    pre_committed_reading=dict(
        rule="both must hold: (1) minimum pairwise Spearman higher for pca3 than for the primary "
             "logistic; (2) pca3 clears fold 3's noise floor AND the paired interval does not "
             "exclude zero against it",
        stability_holds=bool(passes_stability),
        non_inferiority_holds=bool(passes_noninferiority),
        verdict="pca3 becomes a pre-registered SECONDARY specification; the primary model for the "
                "lock-box is unchanged" if (passes_stability and passes_noninferiority)
                else "decision 122(4) does NOT replicate; pca3 is dropped"))
(REF / "pca3_confirmatory.json").write_text(json.dumps(out, indent=1))

fig, ax = plt.subplots(1, 2, figsize=(11, 4.3))
w = 0.35
labels = list(stab["logistic_l2"]["pairwise_spearman"])
x = np.arange(len(labels))
for i, spec in enumerate(SPECS):
    ax[0].bar(x + (i - 0.5) * w, [stab[spec]["pairwise_spearman"][l] for l in labels], w, label=spec)
ax[0].set_xticks(x); ax[0].set_xticklabels(labels); ax[0].set_ylim(0, 1.02)
ax[0].set_ylabel("Spearman correlation of fold 3 scores")
ax[0].set_title("Agreement between fits trained on different windows", fontsize=9)
ax[0].legend(fontsize=8)
ax[1].hist(d[~np.isnan(d)], bins=60, color="#4a6fa5", alpha=.75)
ax[1].axvline(0, ls="--", c="crimson")
ax[1].set_xlabel("paired lift difference, pca3 - logistic (drug-clustered)")
ax[1].set_title(f"fold 3: {paired['point']:+.2f} [{paired['lo']:+.2f}, {paired['hi']:+.2f}]",
                fontsize=9)
plt.tight_layout(); plt.savefig(FIG / "pca3_confirmatory.png", dpi=150); plt.close()
print(json.dumps(out, indent=1))
