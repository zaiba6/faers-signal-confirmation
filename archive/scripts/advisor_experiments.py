"""Advisor experiment set (decision 121). EXPLORATORY - nothing here changes a pre-registered choice.

Run: /usr/local/bin/python3 scripts/advisor_experiments.py [1|2|3|4|all]
Out: references/advisor_experiments/*.csv and *.json

Four parts, every configuration reported, no winner picked:

  1  outcome window      how fast confirmations arrive, and a 24-month target run beside the 36
  2  LightGBM complexity num_leaves x min_child_samples, 10 configurations
  3  regularisation      L2, L1 and elastic net, 4 strengths each
  4  dimensionality      PCA on the disproportionality block, and across all features

RULES THAT APPLY TO EVERY PART, from decision 121:
  * the signal rule only, and the lock-box is never read - the no-gap split's test window is
    TRUNCATED at 2022Q2 for exactly that reason and is labelled `nogap_trunc` throughout
  * imputation, scaling and PCA are fitted on each split's TRAIN rows and only those
  * the noise floor is measured the same way phase C measures it: 200 random scorings of the
    actual test labels, reported at p95, because at these prevalences a single random baseline
    moves by more than the differences being discussed
  * nothing is dropped for looking bad
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys, json, warnings
from pathlib import Path
import numpy as np, pandas as pd, duckdb
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.exceptions import ConvergenceWarning
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]
P, OUT = ROOT / "data/processed", ROOT / "references/advisor_experiments"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from signal_rule import PRIMARY, artifact
from phase_c_folds import qi

FEAT = artifact(str(P / "features"), PRIMARY, ".parquet")
CT = artifact(str(P / "confirmation_target"), PRIMARY, ".parquet")
OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
LOCKBOX_FROM = "2022Q3"
NULL_DRAWS, SEED = 200, 0

# Decision 121: the no-gap test window stops at 2022Q2. Everything after it is the lock-box.
SPLITS_36 = [
    dict(name="fold1", train=("2016Q1", "2016Q4"), test=("2020Q1", "2020Q4"), gap_q=12),
    dict(name="fold2", train=("2016Q1", "2017Q4"), test=("2021Q1", "2021Q4"), gap_q=12),
    dict(name="nogap_trunc", train=("2016Q1", "2020Q4"), test=("2021Q1", "2022Q2"), gap_q=0),
]
# Decision 61: a sensitivity horizon builds its own splits with a gap equal to its own H.
# H = 24 months is 8 quarters, so each train window may run four quarters later than its
# 36-month counterpart.
SPLITS_24 = [
    dict(name="fold1_24", train=("2016Q1", "2017Q4"), test=("2020Q1", "2020Q4"), gap_q=8),
    dict(name="fold2_24", train=("2016Q1", "2018Q4"), test=("2021Q1", "2021Q4"), gap_q=8),
    dict(name="nogap_trunc_24", train=("2016Q1", "2020Q4"), test=("2021Q1", "2022Q2"), gap_q=0),
]
BLOCK = ["ror", "ror_lcl", "prr", "chi2", "a", "b", "c", "d"]

f = duckdb.connect().execute(f"select * from read_parquet('{FEAT}')").df()
tgt = duckdb.connect().execute(f"""
    select drug_ai, pt_clean, detection_quarter, confirmed_event_2y, confirmed_event_3y,
           days_to_confirm, first_confirm_date
    from read_parquet('{CT}')""").df()
# `features.parquet` already carries its own copy of the outcome columns. Merging the target on
# top without dropping them first silently produces `confirmed_event_3y_x` / `_y`, and the first
# thing that reads the plain name gets an AttributeError - or, worse, the wrong column. Drop them
# here so the target file is the single source of Y.
f = f[[c for c in f.columns if not any(p in c for p in OUTCOME)]]
f = f.merge(tgt, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
f["qi"] = f.detection_quarter.map(qi)
assert (f.detection_quarter < LOCKBOX_FROM).sum() < len(f), "cohort sanity"
COLS = [c for c in f.columns
        if c not in DROP | {"qi"} and not any(p in c for p in OUTCOME)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]


def slice_split(sp, target):
    tr = f[(f.qi >= qi(sp["train"][0])) & (f.qi <= qi(sp["train"][1]))]
    te = f[(f.qi >= qi(sp["test"][0])) & (f.qi <= qi(sp["test"][1]))]
    assert te.detection_quarter.max() < LOCKBOX_FROM, f"{sp['name']} reaches the lock-box"
    return tr, te, tr[target].values, te[target].values


def prep(tr, te):
    """Impute then scale, fitted on TRAIN only. Returns the matrices and the column names.

    `add_indicator` appends one column per feature that had a missing value in train, so the
    name list is the original columns followed by those indicators - needed by part 4, which
    has to know which transformed columns belong to the disproportionality block.
    """
    imp = SimpleImputer(strategy="median", add_indicator=True).fit(tr[COLS])
    names = list(COLS) + [f"missingindicator_{COLS[i]}" for i in imp.indicator_.features_]
    sc = StandardScaler().fit(imp.transform(tr[COLS]))
    return sc.transform(imp.transform(tr[COLS])), sc.transform(imp.transform(te[COLS])), names


def p_at_k(y, s, k=100):
    return float(np.asarray(y)[np.argsort(-np.asarray(s))[:k]].mean())


_null_cache = {}


def noise_floor(yte, key):
    """p95 of the lift a RANDOM scoring of these same labels achieves. Cached per test set."""
    if key not in _null_cache:
        rng = np.random.default_rng(SEED)
        prev = yte.mean()
        v = np.array([average_precision_score(yte, rng.random(len(yte))) / prev
                      for _ in range(NULL_DRAWS)])
        _null_cache[key] = dict(median=round(float(np.median(v)), 3),
                                p95=round(float(np.percentile(v, 95)), 3), draws=NULL_DRAWS)
    return _null_cache[key]


def metrics(yte, score, key):
    prev = float(yte.mean())
    ap = float(average_precision_score(yte, score))
    nf = noise_floor(yte, key)
    return dict(auprc=round(ap, 5), lift=round(ap / prev, 3),
                auroc=round(float(roc_auc_score(yte, score)), 4),
                p_at_100=round(p_at_k(yte, score), 3),
                noise_floor_p95=nf["p95"], clears_noise_floor=bool(ap / prev > nf["p95"]))


def base_row(sp, tr, te, yte):
    return dict(split=sp["name"], train=f"{sp['train'][0]}-{sp['train'][1]}",
                test=f"{sp['test'][0]}-{sp['test'][1]}", gap_quarters=sp["gap_q"],
                n_train=len(tr), n_test=len(te), pos_test=int(yte.sum()),
                test_prevalence_pct=round(100 * float(yte.mean()), 4))


def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"  -> {name}.csv  ({len(df)} rows)")


def stability(coefs, labels, names):
    """Coefficient agreement across the three fits of one configuration.

    `sign_flips` counts coefficients that are not the same sign in all three fits, ignoring any
    that are effectively zero in every fit (L1 at a strong penalty zeroes most of them, and a
    zero has no sign to flip). Correlations are Pearson between the full coefficient vectors.
    """
    M = np.vstack(coefs)
    live = (np.abs(M) > 1e-10).any(0)
    S = np.sign(M[:, live])
    flips = int((~(S == S[0]).all(0)).sum())
    cors = {}
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            cors[f"corr_{labels[i]}~{labels[j]}"] = round(float(np.corrcoef(M[i], M[j])[0, 1]), 3)
    return dict(n_coefficients=int(M.shape[1]), n_nonzero_in_any=int(live.sum()),
                sign_flips_across_fits=flips, **cors)


def coef_table(coefs, labels, names, config):
    return pd.DataFrame({"config": config, "feature": names,
                         **{lab: np.round(c, 4) for lab, c in zip(labels, coefs)}})


# ------------------------------------------------------------------ part 1: outcome window
def logistic_default(Ztr, ytr):
    return LogisticRegression(penalty="l2", C=1.0, max_iter=2000,
                              class_weight="balanced").fit(Ztr, ytr)


def lgbm_default(tr, ytr):
    w = (len(ytr) - ytr.sum()) / max(ytr.sum(), 1)
    return lgb.LGBMClassifier(n_estimators=100, learning_rate=0.05, num_leaves=31,
                              min_child_samples=50, subsample=0.8, subsample_freq=1,
                              colsample_bytree=0.8, scale_pos_weight=w, verbose=-1,
                              random_state=0).fit(tr[COLS], ytr)


def part1():
    print("PART 1: outcome window")
    pos = f[f.confirmed_event_3y == 1].copy()
    pos["months"] = pos.days_to_confirm / 30.4375
    pos["year"] = pos.detection_quarter.str[:4]
    cuts = [12, 18, 24, 30, 36]

    def pct(g):
        r = {"n_positives": len(g)}
        for c in cuts:
            r[f"within_{c}m_pct"] = round(100 * float((g.months <= c).mean()), 1)
        r["median_months"] = round(float(g.months.median()), 1)
        return r
    rows = [dict(scope="all detection years", **pct(pos))]
    for y, g in pos.groupby("year"):
        rows.append(dict(scope=y, **pct(g)))
    a = pd.DataFrame(rows)
    save(a, "part1a_time_to_confirmation")

    lost = int(((f.confirmed_event_3y == 1) & (f.confirmed_event_2y == 0)).sum())
    n36, n24 = int(f.confirmed_event_3y.sum()), int(f.confirmed_event_2y.sum())
    b = pd.DataFrame([
        dict(target="confirmed_event_3y", horizon_months=36, cohort_rows=len(f), positives=n36,
             positive_rate_pct=round(100 * n36 / len(f), 4), gap_quarters=12,
             folds="; ".join(f"{s['name']}: train {s['train'][0]}-{s['train'][1]}, "
                             f"test {s['test'][0]}-{s['test'][1]}" for s in SPLITS_36)),
        dict(target="confirmed_event_2y", horizon_months=24, cohort_rows=len(f), positives=n24,
             positive_rate_pct=round(100 * n24 / len(f), 4), gap_quarters=8,
             folds="; ".join(f"{s['name']}: train {s['train'][0]}-{s['train'][1]}, "
                             f"test {s['test'][0]}-{s['test'][1]}" for s in SPLITS_24)),
    ])
    b["positives_lost_vs_36m"] = [0, lost]
    b["note"] = ["", "same cohort rows as the 36-month target: it inherits the 3-year censoring, "
                     "so it is conservative rather than re-censored (decision 121)"]
    save(b, "part1b_target_comparison")

    rows = []
    for target, splits in (("confirmed_event_3y", SPLITS_36), ("confirmed_event_2y", SPLITS_24)):
        for sp in splits:
            tr, te, ytr, yte = slice_split(sp, target)
            Ztr, Zte, _ = prep(tr, te)
            key = (target, sp["name"])
            for mname, score in (
                    ("logistic_l2_C1", logistic_default(Ztr, ytr).predict_proba(Zte)[:, 1]),
                    ("lightgbm_default", lgbm_default(tr, ytr).predict_proba(te[COLS])[:, 1]),
                    ("ror_lcl_baseline", te.ror_lcl.fillna(te.ror_lcl.min()).values)):
                rows.append(dict(target=target, model=mname, **base_row(sp, tr, te, yte),
                                 **metrics(yte, score, key)))
            print(f"  {target} {sp['name']}: {int(yte.sum())} positives")
    save(pd.DataFrame(rows), "part1c_24m_vs_36m_models")
    return rows


# ------------------------------------------------------------------ part 2: LightGBM complexity
def part2():
    print("PART 2: LightGBM complexity grid")
    rows = []
    for sp in SPLITS_36:
        tr, te, ytr, yte = slice_split(sp, "confirmed_event_3y")
        key = ("confirmed_event_3y", sp["name"])
        w = (len(ytr) - ytr.sum()) / max(ytr.sum(), 1)
        for leaves in (2, 4, 8, 16, 31):
            for mcs in (20, 100):
                m = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=leaves,
                                       min_child_samples=mcs, scale_pos_weight=w, verbose=-1,
                                       random_state=0).fit(tr[COLS], ytr)
                rows.append(dict(num_leaves=leaves, min_child_samples=mcs, n_estimators=300,
                                 learning_rate=0.05, **base_row(sp, tr, te, yte),
                                 **metrics(yte, m.predict_proba(te[COLS])[:, 1], key)))
        print(f"  {sp['name']}: 10 configs")
    save(pd.DataFrame(rows), "part2_lightgbm_complexity")
    return rows


# ------------------------------------------------------------------ part 3: regularisation
def part3():
    print("PART 3: logistic regularisation")
    rows, coefs, stab = [], [], []
    Z = {sp["name"]: (slice_split(sp, "confirmed_event_3y"), ) for sp in SPLITS_36}
    cache = {}
    for sp in SPLITS_36:
        tr, te, ytr, yte = slice_split(sp, "confirmed_event_3y")
        Ztr, Zte, names = prep(tr, te)
        cache[sp["name"]] = (sp, tr, te, ytr, yte, Ztr, Zte, names)
    configs = ([("l2", c, None) for c in (1, 0.1, 0.01, 0.001)]
               + [("l1", c, None) for c in (1, 0.1, 0.01, 0.001)]
               + [("elasticnet", c, 0.5) for c in (1, 0.1, 0.01, 0.001)])
    for pen, C, l1r in configs:
        label = f"{pen}_C{C}" + (f"_l1r{l1r}" if l1r is not None else "")
        cs, labs, nm = [], [], None
        for sp in SPLITS_36:
            _, tr, te, ytr, yte, Ztr, Zte, names = cache[sp["name"]]
            nm = names
            kw = dict(penalty=pen, C=C, max_iter=5000, class_weight="balanced")
            kw["solver"] = "liblinear" if pen == "l1" else ("saga" if pen == "elasticnet" else "lbfgs")
            if pen == "elasticnet":
                kw["l1_ratio"] = l1r
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                m = LogisticRegression(**kw).fit(Ztr, ytr)
            cs.append(m.coef_[0]); labs.append(sp["name"])
            rows.append(dict(penalty=pen, C=C, l1_ratio=l1r, config=label,
                             n_nonzero_coefs=int((np.abs(m.coef_[0]) > 1e-10).sum()),
                             **base_row(sp, tr, te, yte),
                             **metrics(yte, m.predict_proba(Zte)[:, 1], ("confirmed_event_3y", sp["name"]))))
        coefs.append(coef_table(cs, labs, nm, label))
        stab.append(dict(config=label, **stability(cs, labs, nm)))
        print(f"  {label}")
    save(pd.DataFrame(rows), "part3_regularisation")
    save(pd.concat(coefs, ignore_index=True), "part3_coefficients")
    save(pd.DataFrame(stab), "part3_stability")
    return rows


# ------------------------------------------------------------------ part 4: PCA
def align(pca):
    """Force each component's largest-magnitude loading positive.

    An eigenvector and its negation are the same component, so without this a `sign_flips` count
    across folds would be measuring numpy's sign convention rather than any instability in the
    model. Decision 121 requires the alignment to be stated wherever part 4's stability columns
    are read.
    """
    s = np.sign(pca.components_[np.arange(len(pca.components_)),
                                np.argmax(np.abs(pca.components_), axis=1)])
    s[s == 0] = 1
    return s[:, None]


def part4():
    print("PART 4: dimensionality reduction")
    rows, loadings, coefs, stab = [], [], [], []
    cache = {}
    for sp in SPLITS_36:
        tr, te, ytr, yte = slice_split(sp, "confirmed_event_3y")
        Ztr, Zte, names = prep(tr, te)
        cache[sp["name"]] = (sp, tr, te, ytr, yte, Ztr, Zte, names)

    def run(label, build):
        """`build` maps (Ztr, Zte, names) -> (Xtr, Xte, feature names, fitted PCA or None)."""
        cs, labs, nm = [], [], None
        for sp in SPLITS_36:
            _, tr, te, ytr, yte, Ztr, Zte, names = cache[sp["name"]]
            Xtr, Xte, fn, pca = build(Ztr, Zte, names)
            nm = fn
            m = LogisticRegression(penalty="l2", C=1.0, max_iter=5000,
                                   class_weight="balanced").fit(Xtr, ytr)
            cs.append(m.coef_[0]); labs.append(sp["name"])
            rows.append(dict(config=label, n_input_features=Xtr.shape[1],
                             **base_row(sp, tr, te, yte),
                             **metrics(yte, m.predict_proba(Xte)[:, 1],
                                       ("confirmed_event_3y", sp["name"]))))
            if pca is not None:
                src = BLOCK if label.startswith("block") else names
                for i, (ev, evr) in enumerate(zip(pca.explained_variance_,
                                                  pca.explained_variance_ratio_), 1):
                    r = dict(config=label, split=sp["name"], component=f"PC{i}",
                             explained_variance=round(float(ev), 4),
                             explained_variance_ratio_pct=round(100 * float(evr), 2),
                             cumulative_pct=round(100 * float(
                                 pca.explained_variance_ratio_[:i].sum()), 2))
                    if i <= 2:              # loadings of the first two, as asked
                        r.update({f"load_{c}": round(float(v), 4)
                                  for c, v in zip(src, pca.components_[i - 1])})
                    loadings.append(r)
        # `PCA(n_components=0.90)` keeps however many components reach 90% of variance, and that
        # count is fitted on each split's TRAIN rows, so it can differ between splits - which it
        # does. The coefficient vectors then have different lengths and cannot be put side by
        # side. Components are ordered by variance explained, so PC1..PCmin mean the same thing in
        # every fit; the comparison is truncated to that common prefix and the per-split counts
        # are recorded, rather than the configuration being dropped for being awkward.
        ks = [len(c) for c in cs]
        note = ""
        if len(set(ks)) > 1:
            m = min(ks)
            note = (f"component counts differ by split ({dict(zip(labs, ks))}); coefficients "
                    f"compared over the common first {m}")
            cs = [c[:m] for c in cs]
            nm = nm[:m]
        coefs.append(coef_table(cs, labs, nm, label))
        stab.append(dict(config=label, **stability(cs, labs, nm), note=note))
        print(f"  {label}{(' - ' + note) if note else ''}")

    # (a) PCA on the disproportionality block only; everything else passes through untouched.
    def block_builder(k):
        def b(Ztr, Zte, names):
            bi = [names.index(c) for c in BLOCK]
            oi = [i for i in range(len(names)) if i not in set(bi)]
            kk = k if isinstance(k, int) else 0.90
            pca = PCA(n_components=kk, random_state=0).fit(Ztr[:, bi])
            s = align(pca)
            Ptr, Pte = (Ztr[:, bi] @ (pca.components_ * s).T), (Zte[:, bi] @ (pca.components_ * s).T)
            fn = [f"blockPC{i+1}" for i in range(Ptr.shape[1])] + [names[i] for i in oi]
            return (np.hstack([Ptr, Ztr[:, oi]]), np.hstack([Pte, Zte[:, oi]]), fn, pca)
        return b

    for k in (1, 2, 3):
        run(f"block_pca_k{k}", block_builder(k))
    run("block_pca_var90", block_builder("var90"))

    # (b) PCA across every feature.
    def all_builder(k):
        def b(Ztr, Zte, names):
            pca = PCA(n_components=k, random_state=0).fit(Ztr)
            s = align(pca)
            return (Ztr @ (pca.components_ * s).T, Zte @ (pca.components_ * s).T,
                    [f"allPC{i+1}" for i in range(k)], pca)
        return b

    for k in (3, 5, 10):
        run(f"all_pca_k{k}", all_builder(k))

    save(pd.DataFrame(rows), "part4_pca")
    save(pd.DataFrame(loadings), "part4_pca_components")
    save(pd.concat(coefs, ignore_index=True), "part4_coefficients")
    save(pd.DataFrame(stab), "part4_stability")
    return rows


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    fns = {"1": part1, "2": part2, "3": part3, "4": part4}
    for k in (fns if which == "all" else [which]):
        fns[k]()
    print("done ->", OUT)
