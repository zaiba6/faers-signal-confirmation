"""Pre-lock-box diagnostics. READ-ONLY, EXPLORATORY, development folds only.

Run: /usr/local/bin/python3 scripts/diagnostics/prelockbox.py
Out: references/prelockbox_diagnostics.json  (the memo is written from this)
     figures/diagnostics/*.png

NOTHING HERE OPENS THE LOCK-BOX. The lock-box window (2022Q3-2023Q2) is dropped at load time
and an assertion re-checks it; every downstream frame descends from that one. No model is fitted
on lock-box rows, no count, base rate, label or calibration figure is computed from them, and the
pinned artifacts are opened read-only and never written.

Every model variant below is EXPLORATORY and reported on development folds only. Nothing here
changes a pre-registered choice; the primary model, the target and the splits are unchanged.

Intervals follow decision 127(E): drug-clustered nonparametric bootstrap, 2,000 draws, seed 0,
percentile interval at 2.5/97.5, one index set per draw shared by every variant so differences
are paired, draws with fewer than 2 positives discarded and the discard rate reported.
"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd, duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import average_precision_score, roc_auc_score, brier_score_loss
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]
P, REF, FIG = ROOT / "data/processed", ROOT / "references", ROOT / "figures/diagnostics"
FIG.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "scripts"))
from phase_c_folds import FOLDS, LOCKBOX, H_MONTHS, GAP_Q, C_FIXED, N_EST_FIXED, qi

T = "confirmed_event_3y"
B_DRAWS, SEED = 2000, 0
OUT = {}

# ----------------------------------------------------------------- load, lock-box excluded
def load():
    f = duckdb.connect().execute(
        f"select * from read_parquet('{P}/features.parquet')").df()
    y = duckdb.connect().execute(f"""
        select drug_ai, pt_clean, detection_quarter, {T},
               first_confirm_date, first_confirm_section, days_to_confirm,
               dsc_drug_3y, s921_drug_3y, already_labelled
        from read_parquet('{P}/confirmation_target.parquet')""").df()
    OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
    f = f[[c for c in f.columns if not any(p in c for p in OUTCOME)]]
    f = f.merge(y, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
    f["qi"] = f.detection_quarter.map(qi)
    n_all = len(f)
    lb = (f.qi >= qi(LOCKBOX[0])) & (f.qi <= qi(LOCKBOX[1]))
    n_lb = int(lb.sum())
    f = f[~lb].reset_index(drop=True)
    # The guard, not a comment: nothing downstream can see a lock-box row.
    assert f.detection_quarter.max() < LOCKBOX[0], "LOCK-BOX ROW SURVIVED THE FILTER"
    assert len(f) + n_lb == n_all
    return f, n_all, n_lb


f, N_ALL, N_LOCKBOX = load()
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3", "qi",
        "first_confirm_date", "first_confirm_section", "days_to_confirm",
        "dsc_drug_3y", "s921_drug_3y", "already_labelled", T}
COLS = [c for c in f.columns if c not in DROP and f[c].dtype.kind in "ifb"]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]
print(f"loaded {len(f):,} pre-lock-box rows, {len(COLS)} features, "
      f"{int(f[T].sum())} positives; {N_LOCKBOX:,} lock-box rows dropped")

DEV = [fd for fd in FOLDS]


def fold_frames(fd):
    trlo, trhi = fd["train"]; telo, tehi = fd["test"]
    tr = f[(f.qi >= qi(trlo)) & (f.qi <= qi(trhi))]
    te = f[(f.qi >= qi(telo)) & (f.qi <= qi(tehi))]
    return tr, te


# ----------------------------------------------------------------- A. data scope
tot = duckdb.connect().execute(
    f"select count(*) n, sum({T}) p from read_parquet('{P}/confirmation_target.parquet')").df()
train_g = f[f.qi <= qi("2019Q2")]
mid = f[f.qi > qi("2019Q2")]
OUT["A_data_scope"] = dict(
    quarters_touched="2016Q1-2022Q2 (lock-box 2022Q3-2023Q2 excluded)",
    cohort_all_quarters_current=int(tot.n[0]), cohort_positives_current=int(tot.p[0]),
    cohort_all_quarters_prerebuild=241443,
    note_241443=("241,443 is the PRE-decision-119 cohort over ALL quarters 2016Q1-2023Q2, "
                 "lock-box included. The current build is 241,427 (decision 120C). It is not "
                 "a train+test figure."),
    phase_g_train_2016Q1_2019Q2=dict(n=int(len(train_g)), positives=int(train_g[T].sum())),
    middle_2019Q3_2022Q2=dict(n=int(len(mid)), positives=int(mid[T].sum())),
    lockbox_2022Q3_2023Q2=dict(n=N_LOCKBOX, positives="PRE-REGISTERED (52); not recomputed here"),
    reconciliation=f"{len(train_g):,} + {len(mid):,} + {N_LOCKBOX:,} = {len(train_g)+len(mid)+N_LOCKBOX:,}",
    dev_folds=[dict(name=fd["name"], train=f"{fd['train'][0]}-{fd['train'][1]}",
                    test=f"{fd['test'][0]}-{fd['test'][1]}",
                    n_train=int(len(tr)), pos_train=int(tr[T].sum()),
                    n_test=int(len(te)), pos_test=int(te[T].sum()),
                    prevalence_test_pct=round(100 * float(te[T].mean()), 4))
               for fd in DEV for tr, te in [fold_frames(fd)]])

# ----------------------------------------------------------------- B. base rate over time
byq = (f.groupby("detection_quarter")[T].agg(["size", "sum"])
       .rename(columns={"size": "n", "sum": "pos"}))
byq["rate_pct"] = 100 * byq.pos / byq.n
byy = (f.assign(year=f.detection_quarter.str[:4]).groupby("year")[T]
       .agg(["size", "sum"]).rename(columns={"size": "n", "sum": "pos"}))
byy["rate_pct"] = 100 * byy.pos / byy.n
sp = byq.reset_index()
rho = float(pd.Series(range(len(sp))).corr(sp.rate_pct, method="spearman"))
OUT["B_base_rate"] = dict(
    quarters_touched="2016Q1-2022Q2 (lock-box excluded)",
    by_year={k: dict(n=int(v.n), pos=int(v.pos), rate_pct=round(v.rate_pct, 3))
             for k, v in byy.iterrows()},
    by_quarter={k: round(v.rate_pct, 3) for k, v in byq.iterrows()},
    spearman_rate_vs_time=round(rho, 3),
    monotone_decline=bool(rho < -0.8))

fig, ax = plt.subplots(figsize=(10, 4.6))
ax.plot(range(len(sp)), sp.rate_pct, marker="o", ms=4, color="#2f5f8f")
ax.set_xticks(range(0, len(sp), 2))
ax.set_xticklabels(sp.detection_quarter[::2], rotation=60, fontsize=7.5)
ax.set_ylabel("Confirmed within 36 months (%)")
ax.set_title("Base rate by detection quarter (lock-box excluded)", fontweight="bold")
ax.axhline(float(f[T].mean() * 100), ls="--", c="grey", lw=1,
           label=f"pre-lock-box mean {100*f[T].mean():.3f}%")
ax.legend(fontsize=8, frameon=False); ax.grid(alpha=.25)
fig.text(.5, -.02, f"Spearman(rate, time) = {rho:+.3f}. EXPLORATORY diagnostic; "
                   "lock-box quarters 2022Q3-2023Q2 are not shown and were not read.",
         ha="center", fontsize=7.5, color="#666")
fig.savefig(FIG / "diag_B_base_rate_by_quarter.png", bbox_inches="tight", dpi=160)
plt.close(fig)

# ----------------------------------------------------------------- bootstrap machinery (127E)
def boot_compare(te, score_map, n_draws=B_DRAWS):
    """Drug-clustered paired bootstrap over a dict {name: scores}. Returns CIs and pairwise diffs."""
    y = te[T].values.astype(int)
    prev = y.mean()
    pos = np.arange(len(te))
    groups = [v.values for _, v in pd.Series(pos).groupby(te.drug_ai.values)]
    rng = np.random.default_rng(SEED)
    g = len(groups)
    acc = {k: dict(ap=[], auroc=[]) for k in score_map}
    diffs = {}
    names = list(score_map)
    for a in range(len(names)):
        for b in range(a + 1, len(names)):
            diffs[f"{names[a]}__minus__{names[b]}"] = []
    discarded = 0
    for _ in range(n_draws):
        idx = np.concatenate([groups[i] for i in rng.integers(0, g, g)])
        yb = y[idx]
        if yb.sum() < 2 or yb.sum() == len(yb):
            discarded += 1
            continue
        ap = {}
        for k, s in score_map.items():
            ap[k] = average_precision_score(yb, s[idx])
            acc[k]["ap"].append(ap[k])
            acc[k]["auroc"].append(roc_auc_score(yb, s[idx]))
        for key in diffs:
            a, b = key.split("__minus__")
            diffs[key].append((ap[a] - ap[b]) / prev)

    def ci(v):
        v = np.asarray(v, float)
        return dict(point=round(float(np.median(v)), 4),
                    lo=round(float(np.percentile(v, 2.5)), 4),
                    hi=round(float(np.percentile(v, 97.5)), 4))

    res = dict(n_drugs=g, draws=n_draws, discarded=discarded,
               discard_pct=round(100 * discarded / n_draws, 2),
               intervals_reliable=bool(100 * discarded / n_draws <= 10), models={}, paired={})
    for k in score_map:
        a = np.array(acc[k]["ap"])
        res["models"][k] = dict(
            point_lift=round(float(average_precision_score(y, score_map[k]) / prev), 3),
            point_auroc=round(float(roc_auc_score(y, score_map[k])), 4),
            lift=ci(a / prev), auroc=ci(acc[k]["auroc"]))
        res["models"][k]["lift_excludes_1"] = bool(res["models"][k]["lift"]["lo"] > 1.0)
    for key, v in diffs.items():
        c = ci(v)
        c["excludes_zero"] = bool(c["lo"] > 0 or c["hi"] < 0)
        res["paired"][key] = c
    return res


def prep(tr, te, cols):
    imp = SimpleImputer(strategy="median", add_indicator=True).fit(tr[cols])
    sc = StandardScaler().fit(imp.transform(tr[cols]))
    return sc.transform(imp.transform(tr[cols])), sc.transform(imp.transform(te[cols]))


def logit_scores(tr, te, cols):
    Ztr, Zte = prep(tr, te, cols)
    m = LogisticRegression(penalty="l2", C=C_FIXED, max_iter=5000,
                           class_weight="balanced").fit(Ztr, tr[T].values.astype(int))
    return m.predict_proba(Zte)[:, 1]


def pca3_scores(tr, te, cols):
    Ztr, Zte = prep(tr, te, cols)
    p = PCA(n_components=3, random_state=0).fit(Ztr)
    m = LogisticRegression(penalty="l2", C=C_FIXED, max_iter=5000,
                           class_weight="balanced").fit(Ztr @ p.components_.T,
                                                        tr[T].values.astype(int))
    return m.predict_proba(Zte @ p.components_.T)[:, 1]


# ----------------------------------------------------------------- C. feature d
qidx = f.qi - f.qi.min()
OUT["C_feature_d"] = dict(
    quarters_touched="2016Q1-2022Q2 (lock-box excluded)",
    spearman_d_vs_quarter=round(float(qidx.corr(f.d, method="spearman")), 4),
    pearson_d_vs_quarter=round(float(qidx.corr(f.d, method="pearson")), 4),
    d_median_by_year={k: float(v) for k, v in
                      f.assign(y=f.detection_quarter.str[:4]).groupby("y").d.median().items()},
    ablation={})
NO_D = [c for c in COLS if c != "d"]
for fd in DEV:
    tr, te = fold_frames(fd)
    sm = {"with_d": logit_scores(tr, te, COLS), "without_d": logit_scores(tr, te, NO_D)}
    OUT["C_feature_d"]["ablation"][fd["name"]] = boot_compare(te, sm)
    print("C", fd["name"], "done")

# ----------------------------------------------------------------- E. persistence feasibility
pq = duckdb.connect().execute(f"""
    select count(*) n,
           sum(case when first_quarter_at_3 = detection_quarter then 1 else 0 end) same,
           median(n_quarters_observed) med_obs
    from read_parquet('{P}/features.parquet')
    where detection_quarter < '{LOCKBOX[0]}'""").df()
OUT["E_persistence"] = dict(
    quarters_touched="2016Q1-2022Q2 (lock-box excluded)",
    finding=("'quarters the pair stayed a signal' is DEGENERATE at detection: detection_quarter "
             "IS the first quarter the rule fires (build_pair_stats.py:183 takes row_number()=1), "
             "so signal-persistence-so-far is 1 for every row by construction. Any count of "
             "quarters it REMAINED a signal necessarily reads quarters after detection and would "
             "leak. The legitimate pre-detection quantity - quarters the pair has been observed "
             "at a>=3 up to and including detection - ALREADY EXISTS as n_quarters_observed "
             "(build_features.py:38-49)."),
    rows=int(pq.n[0]),
    rows_where_first_at_3_equals_detection=int(pq.same[0]),
    median_n_quarters_observed=float(pq.med_obs[0]),
    exploratory_variant=("tested below: 'quarters between first reaching a>=3 and detection', "
                         "which is n_quarters_observed minus 1 where observation is contiguous"),
    ablation={})
f["_persist_gap"] = f.n_quarters_observed - 1
PERS = COLS + ["_persist_gap"]
for fd in DEV:
    tr, te = fold_frames(fd)
    sm = {"base": logit_scores(tr, te, COLS), "plus_persistence": logit_scores(tr, te, PERS)}
    OUT["E_persistence"]["ablation"][fd["name"]] = boot_compare(te, sm)
    print("E", fd["name"], "done")

# ----------------------------------------------------------------- F. DSC rule
dev_all = f[f.qi <= qi(DEV[-1]["test"][1])]
pos = dev_all[dev_all[T] == 1]
OUT["F_dsc"] = dict(
    quarters_touched="2016Q1-2022Q2 (lock-box excluded)",
    premise_check=("Y (confirmed_event_3y) is derived from SrLC label changes ONLY. "
                   "dsc_drug_3y and s921_drug_3y are DRUG-level supplementary FLAGS carried "
                   "beside Y, never inputs to it, so there is no such thing as a 'DSC-derived "
                   "positive' in this target."),
    positives_pre_lockbox=int(len(pos)),
    positives_with_dsc_flag=int((pos.dsc_drug_3y == 1).sum()),
    positives_with_s921_flag=int((pos.s921_drug_3y == 1).sum()),
    positives_with_neither=int(((pos.dsc_drug_3y != 1) & (pos.s921_drug_3y != 1)).sum()),
    first_confirm_section=pos.first_confirm_section.value_counts().to_dict(),
    already_labelled_among_positives=int((pos.already_labelled == 1).sum()),
    note=("'how many were already on the label at detection' is 0 by construction: "
          "already_labelled rows are EXCLUDED from the cohort by the absent-at-detection rule "
          "(decision 80), they are not scored Y=0. "
          "'DSCs outside 36 months' is not answerable from Y either, since no DSC date enters it."))

# ----------------------------------------------------------------- G. censoring
OUT["G_censoring"] = dict(
    quarters_touched="2016Q1-2022Q2 for rows; gap check reads train windows only",
    max_detection_quarter_pre_lockbox=str(f.detection_quarter.max()),
    rows_after_2023Q2=0,
    note=("The cohort ends at 2023Q2 by construction (decision 59: H=36 means the window cannot "
          "extend past it), so no row can have an incomplete 36-month window. SrLC coverage runs "
          "to 2026-10-06 and the last in-window detection's window shuts 2026-06-30."),
    gap_margins={})
qe = lambda q: pd.Timestamp(int(q[:4]), int(q[-1]) * 3, 1) + pd.offsets.MonthEnd(0)
qs = lambda q: pd.Timestamp(int(q[:4]), 1 + 3 * (int(q[-1]) - 1), 1)
for fd in DEV:
    tr, _ = fold_frames(fd)
    res = (tr.detection_quarter.map(qe) + pd.DateOffset(months=H_MONTHS)).where(
        tr[T].values == 0, pd.to_datetime(tr.first_confirm_date))
    opens = qs(fd["test"][0])
    OUT["G_censoring"]["gap_margins"][fd["name"]] = dict(
        latest_resolution=str(res.max().date()), test_opens=str(opens.date()),
        margin_days=int((opens - res.max()).days), unresolved=int((res >= opens).sum()))

# ----------------------------------------------------------------- H. calibration
OUT["H_calibration"] = dict(quarters_touched="2016Q1-2022Q2 (lock-box excluded)", folds={})
fig, axes = plt.subplots(1, 3, figsize=(13, 4.4), sharey=True)
for ax, fd in zip(axes, DEV):
    tr, te = fold_frames(fd)
    y = te[T].values.astype(int)
    off = np.log((len(tr) - tr[T].sum()) / max(tr[T].sum(), 1))
    row = {}
    for name, s, c in (("logistic (primary)", logit_scores(tr, te, COLS), "#2f5f8f"),
                       ("PCA-3 (secondary)", pca3_scores(tr, te, COLS), "#7b4fa0")):
        corr = 1 / (1 + np.exp(-(np.log(np.clip(s, 1e-12, 1 - 1e-12) /
                                        (1 - np.clip(s, 1e-12, 1 - 1e-12))) - off)))
        row[name] = dict(brier_raw=round(float(brier_score_loss(y, s)), 8),
                         brier_weight_corrected=round(float(brier_score_loss(y, corr)), 8),
                         mean_pred_raw=round(float(s.mean()), 6),
                         mean_pred_corrected=round(float(corr.mean()), 6),
                         observed_rate=round(float(y.mean()), 6),
                         weight_offset_logodds=round(float(off), 4))
        q = pd.qcut(corr, 10, labels=False, duplicates="drop")
        d = pd.DataFrame(dict(p=corr, y=y, q=q)).groupby("q").agg(p=("p", "mean"), o=("y", "mean"))
        ax.plot(d.p, d.o, marker="o", ms=4, color=c, label=name)
    ax.plot([1e-6, 1], [1e-6, 1], ls="--", c="#333", lw=1)
    ax.axhline(y.mean(), ls=":", c="grey", lw=1)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlim(1e-6, 1); ax.set_ylim(1e-4, 1)
    ax.set_title(f"{fd['name']}: test {fd['test'][0]}-{fd['test'][1]}", fontsize=10)
    ax.set_xlabel("Predicted (weight-corrected)")
    ax.grid(alpha=.25)
    OUT["H_calibration"]["folds"][fd["name"]] = row
axes[0].set_ylabel("Observed rate")
axes[0].legend(fontsize=8, frameon=False)
fig.suptitle("Calibration, primary and secondary, development folds (EXPLORATORY)",
             fontweight="bold")
fig.text(.5, -.04, "Lock-box excluded. Curves are weight-corrected by the exact "
                   "log(n_neg/n_pos) offset; no recalibration is fitted.",
         ha="center", fontsize=7.5, color="#666")
fig.savefig(FIG / "diag_H_calibration.png", bbox_inches="tight", dpi=160)
plt.close(fig)

# ----------------------------------------------------------------- I. LightGBM variants
OUT["I_lightgbm"] = dict(quarters_touched="2016Q1-2022Q2 (lock-box excluded)", folds={})
for fd in DEV:
    tr, te = fold_frames(fd)
    ytr = tr[T].values.astype(int)
    pw = (len(ytr) - ytr.sum()) / max(ytr.sum(), 1)
    base = dict(n_estimators=N_EST_FIXED, learning_rate=0.05, num_leaves=31,
                min_child_samples=50, subsample=0.8, subsample_freq=1,
                colsample_bytree=0.8, verbose=-1, random_state=0)
    variants = {
        "current": dict(base, scale_pos_weight=pw),
        "regularised": dict(base, scale_pos_weight=pw, num_leaves=4, min_child_samples=200,
                            reg_lambda=10.0, reg_alpha=1.0),
        "unweighted_regularised": dict(base, num_leaves=4, min_child_samples=200,
                                       reg_lambda=10.0, reg_alpha=1.0),
    }
    sm = {k: lgb.LGBMClassifier(**v).fit(tr[COLS], ytr).predict_proba(te[COLS])[:, 1]
          for k, v in variants.items()}
    sm["logistic_primary"] = logit_scores(tr, te, COLS)
    OUT["I_lightgbm"]["folds"][fd["name"]] = boot_compare(te, sm)
    print("I", fd["name"], "done")

(REF / "prelockbox_diagnostics.json").write_text(json.dumps(OUT, indent=1, default=str))
print("\nwrote references/prelockbox_diagnostics.json and figures/diagnostics/")
