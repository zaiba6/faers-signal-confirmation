"""Step 7: what the lock-box models use, and three worked signals.

Run: /usr/local/bin/python3 scripts/diagnostics/interpretation.py
Out: references/interpretation.json
     references/tables/{gbm_top10,baseline_coefficients,worked_examples}.csv (+ .tex)
     figures/story/gbm_shap_summary.png

Refits the two frozen specs on the frozen training window (2016Q1-2019Q2) and explains the SAME
lock-box predictions decision 139 reports. Nothing is retuned and no number here can change a
result: this reads the models that were already scored.

SHAP for the GBM comes from LightGBM's own `pred_contrib=True`, which returns exact tree SHAP, so
there is no extra dependency and no sampling. For the logistic the comparison column is the
STANDARDISED coefficient, which is not an effect size and is not read as one: decisions 111, 122(3)
and 124 established that these terms are near-collinear and trade weight between windows, and the
figure is ordered by |contribution|, not by any causal claim.

The three worked signals are chosen MECHANICALLY from the lock-box, so there is no curation: the
highest-ranked confirmed pair (a hit), the highest-ranked unconfirmed pair (a false alarm at the
top of the queue), and the confirmed pair the primary model ranked WORST (the miss). Each is
reported with its rank, both models' scores, and its four largest grouped SHAP contributions.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd, duckdb
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[2]
P, REF = ROOT / "data/processed", ROOT / "references"
sys.path.insert(0, str(ROOT / "scripts"))
from signal_rule import PRIMARY, artifact
from phase_c_folds import LOCKBOX, C_FIXED, qi

TRAIN, TARGET = ("2016Q1", "2019Q2"), "confirmed_event_3y"
DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
OUT = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
GROUP = {"context": ["drug_n_events", "drug_sum_a", "event_n_drugs", "event_sum_a",
                     "drug_event_share", "event_drug_share"],
         "disproportionality": ["ror", "ror_lcl", "prr", "chi2", "q_value", "log_ror", "log_prr"],
         "volume": ["a", "b", "c", "d", "n_cases", "log_a", "a_growth_1q", "a_growth_1q_rel",
                    "n_quarters_observed", "burst_share", "is_combo"],
         "report quality": ["frac_death", "frac_serious", "frac_hcp", "frac_consumer",
                            "frac_lawyer", "frac_us", "median_age", "frac_female"]}

f = duckdb.connect().execute(
    f"select * from read_parquet('{artifact(str(P / 'features'), PRIMARY, '.parquet')}')").df()
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns if c not in DROP | {"qi"} and not any(p in c for p in OUT)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]
tr = f[(f.qi >= qi(TRAIN[0])) & (f.qi <= qi(TRAIN[1]))]
te = f[(f.qi >= qi(LOCKBOX[0])) & (f.qi <= qi(LOCKBOX[1]))].reset_index(drop=True)
ytr, yte = tr[TARGET].values, te[TARGET].values
assert len(te) == 27690 and yte.sum() == 52, "lock-box does not match the pinned counts"

cfg = json.loads((REF / "phase_g_lgbm_amended_config.json").read_text())["params"]
g = lgb.LGBMClassifier(**cfg).fit(tr[COLS], ytr)
sv = g.booster_.predict(te[COLS], pred_contrib=True)[:, :len(COLS)]   # exact tree SHAP
prep = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
Ztr, Zte = prep.fit_transform(tr[COLS]), prep.transform(te[COLS])
lr = LogisticRegression(penalty="l2", C=C_FIXED, max_iter=2000, class_weight="balanced").fit(Ztr, ytr)
s_lr, s_gb = lr.predict_proba(Zte)[:, 1], g.predict_proba(te[COLS])[:, 1]

mean_abs = np.abs(sv).mean(0)
beta = dict(zip(COLS, lr.coef_[0][:len(COLS)]))
top = (pd.DataFrame({"feature": COLS, "mean_abs_shap": mean_abs,
                     "standardised_coefficient": [round(beta[c], 3) for c in COLS]})
       .sort_values("mean_abs_shap", ascending=False).reset_index(drop=True))
top["mean_abs_shap"] = top.mean_abs_shap.round(4)
top10 = top.head(10)

fig, ax = plt.subplots(figsize=(9, 5.4))
t10 = top10.iloc[::-1]
ax.barh(t10.feature, t10.mean_abs_shap, color="#2f5f8f")
ax.set_xlabel("mean |SHAP| on the lock-box (log-odds)")
ax.set_title("GBM: top 10 features, lock-box 2022Q3-2023Q2")
ax.grid(axis="x", alpha=.3); fig.tight_layout()
fig.savefig(ROOT / "figures/story/gbm_shap_summary.png", dpi=200); plt.close(fig)

rank = pd.Series(s_lr).rank(ascending=False, method="min").astype(int).values
pos, neg = np.where(yte == 1)[0], np.where(yte == 0)[0]
PICK = {"true positive (best-ranked confirmed)": pos[np.argmax(s_lr[pos])],
        "false positive (best-ranked unconfirmed)": neg[np.argmax(s_lr[neg])],
        "miss (worst-ranked confirmed)": pos[np.argmin(s_lr[pos])]}
gidx = {k: [COLS.index(c) for c in v if c in COLS] for k, v in GROUP.items()}
ex = []
for label, i in PICK.items():
    gs = {k: float(sv[i, ix].sum()) for k, ix in gidx.items()}
    ex.append(dict(role=label, drug=te.drug_ai[i], event=te.pt_clean[i],
                   quarter=te.detection_quarter[i], confirmed=int(yte[i]),
                   rank_of_27690=int(rank[i]), logistic_score=round(float(s_lr[i]), 5),
                   gbm_score=round(float(s_gb[i]), 5), a=int(te.a[i]),
                   ror_lcl=round(float(te.ror_lcl[i]), 2),
                   **{f"shap_{k}": round(v, 3) for k, v in gs.items()}))
ex = pd.DataFrame(ex)

(REF / "tables").mkdir(exist_ok=True)
for name, df in (("gbm_top10", top10), ("baseline_coefficients",
                  top[["feature", "standardised_coefficient"]]), ("worked_examples", ex)):
    df.to_csv(REF / f"tables/{name}.csv", index=False)
    (REF / f"tables/{name}.tex").write_text(df.to_latex(index=False))
(REF / "interpretation.json").write_text(json.dumps(
    {"train": TRAIN, "lockbox": LOCKBOX, "n_test": int(len(te)), "pos_test": int(yte.sum()),
     "shap": "exact tree SHAP via LightGBM pred_contrib",
     "caveat": "standardised coefficients are NOT effect sizes (decisions 111, 122(3), 124)",
     "top10": top10.to_dict("records"), "worked_examples": ex.to_dict("records")}, indent=1))
print(top10.to_string(index=False)); print(); print(ex.to_string(index=False))
