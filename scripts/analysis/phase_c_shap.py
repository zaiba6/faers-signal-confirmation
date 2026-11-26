"""Grouped SHAP for the phase C logistic model, with a stability check across folds.

Run: /usr/local/bin/python3 scripts/phase_c_shap.py [confirmed_event_3y] [--rule evans|strict]
Out: references/phase_c_shap_<rule>_<target>.json
     figures/phase_c_shap_<rule>_<target>.png

WHY THIS REPLACES THE COEFFICIENT TABLE. The individual L2 coefficients are not stable: the 2x2
cells, ROR, PRR and chi-squared are near-collinear, so the penalty splits weight between them
differently in every fit, and `ror_lcl` can come out strongly positive on one fold and strongly
negative on the next. Reading a direction off any single disproportionality coefficient is reading
noise. Grouping fixes exactly that failure: when two collinear terms trade weight, the trade cancels
inside their group, and the group's total contribution is what the model actually relies on. The
stability block below measures whether that is true here instead of assuming it.

THE SHAP VALUES ARE EXACT, NOT SAMPLED. The model is linear on the transformed features, so the
Shapley value has a closed form - phi_j(x) = beta_j * (z_j - mean(z_j)) on the scaled matrix, with
the background distribution supplying the mean. No `shap` package, no sampling error, nothing to
converge. The background is the fold's own test set, so a contribution reads as "relative to a
typical signal in this test window".

Direction is reported per group as the correlation between the group's summed SHAP and the model's
log-odds, which is signed and meaningful even when the member coefficients are not.

Development folds only. The lock-box is never read.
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
from scipy.stats import spearmanr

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
# Decisions 60 and 113, shared with the other phase C scripts so the three cannot drift apart.
from phase_c_folds import FOLDS, C_FIXED, qi

# Four groups, assigned on what the feature MEASURES, not on how it behaved.
GROUPS = {
    "disproportionality": ["ror", "ror_lcl", "prr", "chi2", "q_value", "log_ror", "log_prr"],
    "volume":             ["a", "b", "c", "d", "log_a", "n_cases", "drug_sum_a", "event_sum_a",
                           "a_growth_1q", "a_growth_1q_rel"],
    "report quality":     ["frac_death", "frac_serious", "frac_hcp", "frac_consumer",
                           "frac_lawyer", "burst_share", "source_clustered"],
    "context":            ["drug_n_events", "event_n_drugs", "drug_event_share",
                           "event_drug_share", "n_quarters_observed", "is_combo", "frac_us",
                           "median_age", "frac_female"],
}
OF = {f: g for g, fs in GROUPS.items() for f in fs}


def parent(name):
    """An imputer indicator column belongs to the feature whose missingness it flags."""
    return name[len("missingindicator_"):] if name.startswith("missingindicator_") else name


f = duckdb.connect().execute(f"select * from read_parquet('{FEAT}')").df()
tgt = duckdb.connect().execute(f"""
    select drug_ai, pt_clean, detection_quarter, first_confirm_date as first_confirm
    from read_parquet('{CT}')""").df()
f = f.merge(tgt, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
f["qi"] = f.detection_quarter.map(qi)
COLS = [c for c in f.columns
        if c not in DROP | {"qi", "first_confirm"} and not any(p in c for p in OUTCOME)]
COLS = [c for c in COLS if f[c].nunique(dropna=False) >= 2]
unassigned = [c for c in COLS if c not in OF]
assert not unassigned, f"features with no group: {unassigned}"

out = {"rule": describe(RULE), "target": TARGET,
       "method": "exact Shapley values for a linear model: phi_j = beta_j * (z_j - mean_background(z_j)) "
                 "on the imputed+scaled matrix; background = the fold's own test set",
       "groups": {g: [c for c in fs if c in COLS] for g, fs in GROUPS.items()},
       "status": "development folds; the lock-box was not read", "folds": []}
per_feat, per_group = {}, {}

for fd in FOLDS:
    trlo, trhi = fd["train"]; telo, tehi = fd["test"]
    tr = f[(f.qi >= qi(trlo)) & (f.qi <= qi(trhi))]
    te = f[(f.qi >= qi(telo)) & (f.qi <= qi(tehi))]
    pipe = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                         LogisticRegression(penalty="l2", C=C_FIXED, max_iter=2000,
                                            class_weight="balanced"))
    pipe.fit(tr[COLS], tr[TARGET].values)
    imp, sc, lr = pipe[0], pipe[1], pipe[2]
    names = [str(n) for n in imp.get_feature_names_out(COLS)]
    Z = sc.transform(imp.transform(te[COLS]))
    beta = lr.coef_[0]
    phi = (Z - Z.mean(0)) * beta                      # exact, one column per transformed feature
    logodds = phi.sum(1)                              # equals the model's centred log-odds

    mabs = np.abs(phi).mean(0)
    feat = {n: float(m) for n, m in zip(names, mabs)}
    gsum = {g: np.zeros(len(te)) for g in GROUPS}
    for j, n in enumerate(names):
        gsum[OF[parent(n)]] += phi[:, j]
    gabs = {g: float(np.abs(v).mean()) for g, v in gsum.items()}
    tot = sum(gabs.values())
    row = dict(name=fd["name"], train=f"{trlo}-{trhi}", test=f"{telo}-{tehi}",
               n_test=int(len(te)), pos_test=int(te[TARGET].sum()), groups={}, top_features=[])
    for g in GROUPS:
        r = float(np.corrcoef(gsum[g], logodds)[0, 1])
        row["groups"][g] = dict(mean_abs_shap=round(gabs[g], 4),
                                share_pct=round(100 * gabs[g] / tot, 1),
                                corr_with_log_odds=round(r, 3),
                                direction=("raises the predicted probability" if r > 0
                                           else "lowers the predicted probability"))
    for n, m in sorted(feat.items(), key=lambda x: -x[1])[:8]:
        j = names.index(n)
        row["top_features"].append(dict(feature=n, group=OF[parent(n)],
                                        mean_abs_shap=round(float(m), 4),
                                        coef=round(float(beta[j]), 3)))
    out["folds"].append(row)
    per_feat[fd["name"]] = feat
    per_group[fd["name"]] = {g: 100 * gabs[g] / tot for g in GROUPS}

# ------------------------------------------------------------------ stability
# Generalised to however many folds `phase_c_folds.py` defines. With three folds a single pair of
# numbers no longer describes stability, so every statistic below is the WORST or the MEAN over all
# fold pairs: a group that looks steady between folds 1 and 2 and then moves on fold 3 must not be
# able to hide behind an average.
names = [fd["name"] for fd in FOLDS]
pairs = [(i, j) for i in range(len(names)) for j in range(i + 1, len(names))]


def rho(d1, d2):
    common = sorted(set(d1) & set(d2))
    return float(spearmanr([d1[k] for k in common], [d2[k] for k in common]).statistic)


feat_rhos = [rho(per_feat[names[i]], per_feat[names[j]]) for i, j in pairs]
grp_rhos = [float(spearmanr([per_group[names[i]][g] for g in GROUPS],
                            [per_group[names[j]][g] for g in GROUPS]).statistic) for i, j in pairs]
shares = {g: {n: round(per_group[n][g], 1) for n in names} for g in GROUPS}
spread = {g: round(max(per_group[n][g] for n in names) - min(per_group[n][g] for n in names), 1)
          for g in GROUPS}
sign = {g: {n: next(r for r in out["folds"] if r["name"] == n)["groups"][g]["corr_with_log_odds"] > 0
            for n in names} for g in GROUPS}
out["stability"] = dict(
    folds=names,
    group_share_pct={g: dict(by_fold=shares[g], spread=spread[g]) for g in GROUPS},
    max_group_share_spread_pct=round(max(spread.values()), 1),
    rank_correlation_group_shares=dict(
        pairs={f"{names[i]}~{names[j]}": round(r, 3) for (i, j), r in zip(pairs, grp_rhos)},
        mean=round(sum(grp_rhos) / len(grp_rhos), 3), worst=round(min(grp_rhos), 3)),
    rank_correlation_feature_level=dict(
        pairs={f"{names[i]}~{names[j]}": round(r, 3) for (i, j), r in zip(pairs, feat_rhos)},
        mean=round(sum(feat_rhos) / len(feat_rhos), 3), worst=round(min(feat_rhos), 3)),
    direction_agrees_on_every_fold={g: len(set(sign[g].values())) == 1 for g in GROUPS},
    direction_by_fold=sign,
    read_as="a group whose share barely moves across every fold is what the model genuinely leans "
            "on; a feature-level correlation far below the group-level one is the collinearity the "
            "grouping exists to absorb. With three folds, read `worst`, not `mean`.")

fig, ax = plt.subplots(1, 2, figsize=(12, 4.6))
gs = list(GROUPS)
x = np.arange(len(gs))
w = .8 / len(names)
for i, n in enumerate(names):
    fd = next(f for f in FOLDS if f["name"] == n)
    ax[0].bar(x + (i - (len(names) - 1) / 2) * w, [per_group[n][g] for g in gs], w,
              label=f"{n} (test {fd['test'][0][:4]})")
ax[0].set_xticks(x); ax[0].set_xticklabels(gs, fontsize=8)
ax[0].set_ylabel("share of mean |SHAP| (%)")
ax[0].set_title("Grouped contribution, logistic model", fontsize=10); ax[0].legend(fontsize=8)
top = out["folds"][-1]["top_features"][::-1]
ax[1].barh([t["feature"] for t in top], [t["mean_abs_shap"] for t in top], color="#4a6fa5")
ax[1].set_xlabel("mean |SHAP| (log-odds)")
ax[1].set_title(f"{names[-1]}: individual features (unstable; shown for reference)", fontsize=10)
ax[1].tick_params(labelsize=8)
plt.tight_layout()
plt.savefig(FIG / artifact("phase_c_shap", RULE, f"_{TARGET}.png"), dpi=150); plt.close()

(REF / artifact("phase_c_shap", RULE, f"_{TARGET}.json")).write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
