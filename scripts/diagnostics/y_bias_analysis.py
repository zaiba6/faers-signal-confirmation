"""How far could AUROC and AUPRC move if Y under-counts confirmations?

Out: references/y_bias_analysis.json, references/tables/y_bias_analysis.csv/.tex

For a recall r, the implied miss count on a fold is positives x (1/r - 1). Those
misses are drawn from rows that could carry one - Y = 0 rows whose drug had a
risk-bearing label change in the window that nothing matched - and flipped to 1.

Three arms. `uniform` and `conc` (decision 117) never look at the model's score,
which is the non-differential assumption and the worst case: positives sprayed
into the negative class can only dilute ranking. `differential` draws the misses
so their score distribution matches the observed positives' bin by bin, i.e. the
misses look to the model like the confirmations it can already see. That is the
favourable case, and it is here to test whether the collapse under the other two
is just an artifact of assuming the misses are score-blind.

200 draws, seed 0. Models are not retrained: only Y moves. The table reports
`conc` and `differential`; `uniform` is in the JSON.

The range swept, 3.5% to 87.9%, is wide because the audit cannot do better
(decisions 133, 134).
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd, duckdb
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import average_precision_score, roc_auc_score
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]
P, REF = ROOT / "data/processed", ROOT / "references"
sys.path.insert(0, str(ROOT / "scripts"))
from signal_rule import PRIMARY, artifact, describe
from phase_c_folds import FOLDS, C_FIXED, N_EST_FIXED, qi

RULE, TARGET, REPS, SEED = PRIMARY, "confirmed_event_3y", 200, 0
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
ORDER = {"near": 3, "far": 2, "none": 1}

rf = json.loads((REF / "recall_final.json").read_text())["arms"]
SCEN = [  # (label, recall %) - the ends and the points of the range decision 134 reports
    ("worst case: strict+umbrella CI low", rf["as judged|strict_plus_umbrella"]["recall_ci_boot"][0]),
    ("strict+umbrella point",              rf["as judged|strict_plus_umbrella"]["recall_pct"]),
    ("strict point",                       rf["as judged|strict"]["recall_pct"]),
    ("best case: strict CI high",          rf["as judged|strict"]["recall_ci_wilson"][1]),
]
MISS_RATE = {st: json.loads((REF / "prelockbox_recall_weighting.json").read_text())
             ["arms"]["pre_lockbox_only|judgement_col|strict_plus_umbrella"]
             ["per_stratum"][st]["rate_pct"] / 100 for st in ORDER}

con = duckdb.connect()
f = con.execute(f"select * from read_parquet('{artifact(str(P / 'features'), RULE, '.parquet')}')").df()
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns if c not in DROP | {"qi"} and not any(p in c for p in OUTCOME)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]
strata = con.execute(f"select * from read_parquet('{P / 'recall_strata_by_pair.parquet'}')").df()

rows, out = [], {"decision": "117B, re-run across decision 134's range", "replicates": REPS,
                 "seed": SEED, "target": TARGET, "rule": describe(RULE),
                 "stratum_miss_rates_pct": {k: round(100 * v, 1) for k, v in MISS_RATE.items()},
                 "scope_note": "evaluation only; models are NOT retrained under the simulated Y",
                 "provenance": "recall is AI-judged, not author-verified (decisions 130, 131)",
                 "folds": []}

for fd in FOLDS:
    trlo, trhi = fd["train"]; telo, tehi = fd["test"]
    tr = f[(f.qi >= qi(trlo)) & (f.qi <= qi(trhi))]
    te = f[(f.qi >= qi(telo)) & (f.qi <= qi(tehi))].merge(
        strata, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
    ytr, yte = tr[TARGET].values, te[TARGET].values
    prev = float(yte.mean()); pos_w = (len(ytr) - ytr.sum()) / max(ytr.sum(), 1)
    prep = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    Ztr, Zte = prep.fit_transform(tr[COLS]), prep.transform(te[COLS])
    S = {"logistic_l2": LogisticRegression(penalty="l2", C=C_FIXED, max_iter=2000,
             class_weight="balanced").fit(Ztr, ytr).predict_proba(Zte)[:, 1],
         "lightgbm": lgb.LGBMClassifier(n_estimators=N_EST_FIXED, learning_rate=0.05, num_leaves=31,
             min_child_samples=50, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
             scale_pos_weight=pos_w, verbose=-1, random_state=0).fit(tr[COLS], ytr)
             .predict_proba(te[COLS])[:, 1]}
    elig = np.where((yte == 0) & te.stratum.notna().values)[0]
    w = te.stratum.iloc[elig].map(MISS_RATE).fillna(0).values
    # Weight candidates by decile so a draw reproduces the positives' score profile.
    DW = {}
    for k, s_ in S.items():
        q = np.quantile(s_, np.linspace(0, 1, 11)); q[0], q[-1] = -np.inf, np.inf
        b = np.digitize(s_, q[1:-1])
        pos_share = np.array([(b[yte == 1] == i).sum() for i in range(10)], float)
        pos_share = pos_share / pos_share.sum() if pos_share.sum() else np.ones(10) / 10
        cnt = np.array([(b[elig] == i).sum() for i in range(10)], float)
        per = np.where(cnt > 0, pos_share / np.maximum(cnt, 1), 0.0)
        w_ = per[b[elig]]
        DW[k] = w_ / w_.sum() if w_.sum() else None

    base = {k: dict(auroc=round(float(roc_auc_score(yte, s)), 3),
                    auprc_lift=round(float(average_precision_score(yte, s) / prev), 2))
            for k, s in S.items()}
    frow = dict(name=fd["name"], test=f"{telo}-{tehi}", n_test=int(len(te)),
                pos_test=int(yte.sum()), prevalence_pct=round(100 * prev, 3),
                eligible_rows=int(len(elig)), measured=base, scenarios={})

    for label, rec in SCEN:
        r = rec / 100
        n_miss = int(round(yte.sum() * (1 / r - 1)))
        drawn = min(n_miss, len(elig))
        rng = np.random.default_rng(SEED)
        ARMS = ("uniform", "conc", "differential")
        res = {(k, a): {"auroc": [], "auprc_lift": []} for k in S for a in ARMS}
        for a in ARMS:
            for k, s in S.items():
                probs = (None if a == "uniform" else
                         (w / w.sum() if w.sum() else None) if a == "conc" else DW[k])
                for _ in range(REPS):
                    pick = rng.choice(elig, drawn, replace=False, p=probs)
                    ysim = yte.copy(); ysim[pick] = 1; pv = ysim.mean()
                    res[(k, a)]["auroc"].append(roc_auc_score(ysim, s))
                    res[(k, a)]["auprc_lift"].append(average_precision_score(ysim, s) / pv)
        sc = {}
        for (k, a), v in res.items():
            sc[f"{k}|{a}"] = {m: dict(median=round(float(np.median(x)), 3 if m == "auroc" else 2),
                                      lo=round(float(np.percentile(x, 2.5)), 3 if m == "auroc" else 2),
                                      hi=round(float(np.percentile(x, 97.5)), 3 if m == "auroc" else 2))
                              for m, x in v.items()}
        sc.update(recall_pct=rec, implied_misses=n_miss, misses_drawn=drawn,
                  capped=bool(n_miss > len(elig)),
                  simulated_prevalence_pct=round(100 * (yte.sum() + drawn) / len(te), 3))
        frow["scenarios"][label] = sc
        for k in S:
            for a, aname in (("conc", "non-differential (worst case)"),
                             ("differential", "differential (favourable)")):
                c = sc[f"{k}|{a}"]
                rows.append(dict(fold=fd["name"], model=k, scenario=label, recall_pct=rec,
                                 assumption=aname, capped="YES" if sc["capped"] else "",
                                 sim_prev_pct=sc["simulated_prevalence_pct"],
                                 auroc_measured=base[k]["auroc"],
                                 auroc_sim=f'{c["auroc"]["median"]} ({c["auroc"]["lo"]}-{c["auroc"]["hi"]})',
                                 auprc_lift_measured=base[k]["auprc_lift"],
                                 auprc_lift_sim=f'{c["auprc_lift"]["median"]} ({c["auprc_lift"]["lo"]}-{c["auprc_lift"]["hi"]})'))
    out["folds"].append(frow)
    print("done", fd["name"])

t = pd.DataFrame(rows)
(ROOT / "references/tables").mkdir(exist_ok=True)
t.to_csv(ROOT / "references/tables/y_bias_analysis.csv", index=False)
(ROOT / "references/tables/y_bias_analysis.tex").write_text(t.to_latex(index=False))
(REF / "y_bias_analysis.json").write_text(json.dumps(out, indent=1))
print(t.to_string(index=False))
