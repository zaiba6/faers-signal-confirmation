"""Phase G: score the lock-box ONCE, exactly as decision 127 pre-registered it.

    /usr/local/bin/python3 scripts/phase_g_lockbox.py                  -> dry run; prints the plan
    /usr/local/bin/python3 scripts/phase_g_lockbox.py --open-lockbox   -> opens it. Irreversible.
    ... --open-lockbox --rerun                                         -> replaces an existing result

THE GUARD IS THE POINT OF THIS FILE. The lock-box is 2022Q3-2023Q2 and has never been scored by
any model. Its whole value is that nothing in this project was chosen after seeing it, which a
single accidental run destroys permanently and silently. So:

  * without `--open-lockbox` the script prints the pre-registered plan and exits 2. It reads the
    lock-box row COUNT (decision 103 already recorded it) and nothing else.
  * with the flag, it refuses to start if `references/phase_g_lockbox.json` already exists, so a
    second run cannot quietly replace the first. `--rerun` is required and is recorded in the
    output, because a second opening is a different thing from a first one and the report has to
    say which it is reading.

Everything else here is decision 127, implemented and not decided: the training window, the five
specifications, the metrics, the bootstrap and the reading of the result are all fixed there.
Nothing in this file selects anything.
"""
import sys, json, hashlib
from pathlib import Path
import numpy as np, pandas as pd, duckdb
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import average_precision_score, roc_auc_score
import lightgbm as lgb

ROOT = Path(__file__).resolve().parents[1]
P, REF = ROOT / "data/processed", ROOT / "references"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from signal_rule import rule_from_argv, artifact, describe
from phase_c_folds import LOCKBOX, H_MONTHS, GAP_Q, C_FIXED, N_EST_FIXED, qi
from firth import FirthLogisticRegression

RULE = rule_from_argv(sys.argv)
TARGET = next((a for a in sys.argv[1:] if a.startswith("confirmed_")), "confirmed_event_3y")
OUT = REF / "phase_g_lockbox.json"

# ---- decision 127, fixed in advance -----------------------------------------------------------
TRAIN = ("2016Q1", "2019Q2")      # latest quarter clearing the 12-quarter gap to 2022Q3
# Decision 127(A)/(B): the Y this run scores is pinned, and the counts are asserted. A mismatch
# means the target underneath moved, so the pre-registration no longer describes what would run.
PIN_COMMIT = "1d2cccd"
PIN_SHA256 = {
    "confirmation_target.parquet":
        "871164ac68a2db16603f383df2e04df8e1a39d91d40a75b6aa600667d66adf2f",
    "features.parquet":
        "3c08d6791bb1d2d15e59cf3b181845a43127dc0b6e1d3253fdf1217f185384c3",
}
EXPECT = dict(n_test=27690, pos_test=52, n_train=118080, pos_train=650)
# Decision 129: the AMENDED LightGBM comparator lives in its own file and is pinned exactly as Y
# and the features are. Editing it without amending the decision aborts the run.
LGBM_CFG = REF / "phase_g_lgbm_amended_config.json"
PIN_LGBM_SHA = "6db222738d0f08bcfccde0f2ce576bc3e716c069c3ffef75ddb8bd8397e7d719"
B_DRAWS, SEED, NULL_DRAWS, K_PCA = 2000, 0, 200, 3
SPECS = ("logistic_l2", "pca3", "lightgbm_amended", "lightgbm_original",
         "ror_lcl_baseline", "firth")
PRIMARY_SPEC, SECONDARY_SPEC = "logistic_l2", "pca3"

PLAN = f"""
PHASE G PRE-REGISTERED PLAN (decision 127). Nothing below is decided at run time.

  lock-box        {LOCKBOX[0]}-{LOCKBOX[1]}, opened once
  training window {TRAIN[0]}-{TRAIN[1]}  (gap {GAP_Q} quarters, horizon {H_MONTHS} months)
  target          {TARGET}
  rule            {describe(RULE)}

  primary         L2 logistic, C = {C_FIXED}, class_weight balanced        <- stays primary regardless
  secondary       PCA-{K_PCA} logistic (decisions 123-124)
  comparators     LightGBM AMENDED (decision 129, pinned config) + LightGBM ORIGINAL
                  (decision 127, descriptive only), raw ror_lcl, Firth penalised logistic

  metrics         AUPRC, lift vs lock-box prevalence, AUROC, precision@100,
                  measured random-scoring lift null ({NULL_DRAWS} draws, median and p95)
  intervals       drug-clustered nonparametric bootstrap, {B_DRAWS} draws, seed {SEED},
                  one index set per draw shared by every model
  paired          primary - LightGBM AMENDED (the one rule 2 is read from),
                  primary - LightGBM ORIGINAL (descriptive only),
                  primary - ror_lcl, primary - Firth, secondary - primary

  reading, pre-committed:
   1 "the model ranks" holds only if the primary lift CI excludes 1.0 AND the point lift
     exceeds the measured p95 noise floor
   2 "it beats LightGBM" holds only if the paired difference against the AMENDED
     comparator excludes zero (decision 129). The ORIGINAL comparator is reported but
     no claim is read from it. This is a fresh test of decision 120E's pooled
     +2.24 [+0.55, +5.22] - which was measured against the UNTUNED comparator - not a
     confirmation of it
   3 "it beats the disproportionality baseline" is ALREADY unestablished across folds
     (decision 120E, -0.93 [-10.21, +4.86]); one window cannot settle it either way
   4 PCA-3 stays secondary whatever it scores

  dev-fold numbers for the AMENDED comparator are optimistic: folds 1-3 chose it.
  Only its lock-box number is out of sample.

  a failure is reported as a failure: no post-hoc subgroup, metric, horizon or rule is run
  to rescue it. The qualifications travel with the result: decision 118B (the Y-completeness
  sensitivity failed on two folds of three), decision 125 (recall ~1/3, fresh sample pending),
  decision 116C (no model here is calibrated).
"""


def check_provenance():
    """Decision 127(A): refuse to run against a Y other than the pinned one."""
    got = {}
    h = hashlib.sha256(LGBM_CFG.read_bytes()).hexdigest()
    if h != PIN_LGBM_SHA:
        raise SystemExit(
            f"ABORT: {LGBM_CFG.name} is not the frozen comparator config.\n"
            f"  expected {PIN_LGBM_SHA}\n  found    {h}\n"
            f"Decision 129 freezes this file. Changing the comparator means amending that "
            f"decision first, not editing the hash.")
    got[LGBM_CFG.name] = h
    for fn, want in PIN_SHA256.items():
        h = hashlib.sha256((P / fn).read_bytes()).hexdigest()
        got[fn] = h
        if h != want:
            raise SystemExit(
                f"ABORT: {fn} is not the pinned build.\n  expected {want}\n  found    {h}\n"
                f"Decision 127(A) pins the Y this run scores. Rebuilding Y means re-writing the\n"
                f"pre-registration before opening the lock-box, not editing this hash.")
    return got


def check_counts(n_train, pos_train, n_test, pos_test):
    """Decision 127(B): the counts were stated in advance; a mismatch aborts."""
    got = dict(n_train=n_train, pos_train=pos_train, n_test=n_test, pos_test=pos_test)
    bad = {k: (EXPECT[k], got[k]) for k in EXPECT if EXPECT[k] != got[k]}
    if bad:
        raise SystemExit("ABORT: counts differ from the pre-registered ones "
                         f"(expected, found): {bad}")


def qstart(q):
    return pd.Timestamp(int(q[:4]), 1 + 3 * (int(q[-1]) - 1), 1)


def load():
    f = duckdb.connect().execute(
        f"select * from read_parquet('{artifact(str(P / 'features'), RULE, '.parquet')}')").df()
    tgt = duckdb.connect().execute(f"""
        select drug_ai, pt_clean, detection_quarter, first_confirm_date as first_confirm
        from read_parquet('{artifact(str(P / 'confirmation_target'), RULE, '.parquet')}')""").df()
    OUTCOME = ("confirmed_", "first_confirm", "days_to_confirm", "dsc_drug", "s921_drug")
    # The target file is the single source of Y (decision 122): features.parquet carries its own
    # stale copy of the outcome columns and merging on top of it silently produces _x / _y.
    keep_y = duckdb.connect().execute(f"""
        select drug_ai, pt_clean, detection_quarter, {TARGET}
        from read_parquet('{artifact(str(P / 'confirmation_target'), RULE, '.parquet')}')""").df()
    f = f[[c for c in f.columns if not any(p in c for p in OUTCOME)]]
    f = f.merge(tgt, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
    f = f.merge(keep_y, on=["drug_ai", "pt_clean", "detection_quarter"], how="left")
    f["qi"] = f.detection_quarter.map(qi)
    DROP = {"drug_ai", "pt_clean", "detection_quarter", "first_quarter_at_3"}
    cols = [c for c in f.columns
            if c not in DROP | {"qi", "first_confirm", TARGET}
            and not any(p in c for p in OUTCOME)]
    cols = [c for c in cols if f[c].nunique(dropna=False) >= 2]
    return f, cols


def check_gap(tr, test_lo, cols_y):
    """Assert every training label was resolved before the lock-box opens."""
    opens = qstart(test_lo)
    # STRICT: a negative resolves when its 36-month window SHUTS, measured from the quarter END,
    # which is how the target itself dates detection. phase_c_splits.check_gap measures from the
    # quarter START, which is optimistic by up to three months - it would not catch a violation
    # smaller than that. Verified 2026-11-20 before opening: under this strict rule all three
    # development folds AND the lock-box have a margin of exactly one day with zero unresolved
    # labels, so nothing already reported is affected; this copy is strict so the lock-box run
    # cannot rest on the looser check.
    qend = (pd.to_datetime(dict(year=tr.detection_quarter.str[:4].astype(int),
                                month=3 * tr.detection_quarter.str[-1].astype(int),
                                day=1)) + pd.offsets.MonthEnd(0))
    res = qend + pd.DateOffset(months=H_MONTHS)
    res = res.where(cols_y == 0, pd.to_datetime(tr.first_confirm))
    bad = int((res >= opens).sum())
    assert bad == 0, f"{bad} training labels unresolved when {test_lo} opens"
    return str(res.max().date()), str(opens.date())


def fit_all(tr, te, cols, ytr):
    """The five pre-registered specifications. Every transform is fitted on train only."""
    imp = SimpleImputer(strategy="median", add_indicator=True).fit(tr[cols])
    sc = StandardScaler().fit(imp.transform(tr[cols]))
    Ztr, Zte = sc.transform(imp.transform(tr[cols])), sc.transform(imp.transform(te[cols]))
    s = {}
    s["logistic_l2"] = LogisticRegression(penalty="l2", C=C_FIXED, max_iter=5000,
                                          class_weight="balanced").fit(Ztr, ytr).predict_proba(Zte)[:, 1]
    pca = PCA(n_components=K_PCA, random_state=0).fit(Ztr)
    s["pca3"] = LogisticRegression(penalty="l2", C=C_FIXED, max_iter=5000,
                                   class_weight="balanced").fit(
        Ztr @ pca.components_.T, ytr).predict_proba(Zte @ pca.components_.T)[:, 1]
    pos_w = (len(ytr) - ytr.sum()) / max(ytr.sum(), 1)
    # The ORIGINAL pre-registered comparator (decision 127), kept so the amendment cannot be
    # cherry-picked after opening. Reported descriptively; no reading rule binds to it.
    s["lightgbm_original"] = lgb.LGBMClassifier(
        n_estimators=N_EST_FIXED, learning_rate=0.05, num_leaves=31, min_child_samples=50,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, scale_pos_weight=pos_w,
        verbose=-1, random_state=0).fit(tr[cols], ytr).predict_proba(te[cols])[:, 1]
    # The AMENDED comparator (decision 129), frozen in a pinned file. Reading rule (2) binds here.
    s["lightgbm_amended"] = lgb.LGBMClassifier(
        **json.loads(LGBM_CFG.read_text())["params"]).fit(
        tr[cols], ytr).predict_proba(te[cols])[:, 1]
    s["ror_lcl_baseline"] = te.ror_lcl.fillna(te.ror_lcl.min()).values
    s["firth"] = FirthLogisticRegression().fit(Ztr, ytr).predict_proba(Zte)[:, 1]
    return s


def bootstrap(y, S, prev, groups):
    rng = np.random.default_rng(SEED)
    g = len(groups)
    boot = {k: dict(auprc=[], auroc=[]) for k in SPECS}
    pairs = {"primary_minus_lightgbm_amended": ("logistic_l2", "lightgbm_amended"),
             "primary_minus_lightgbm_original": ("logistic_l2", "lightgbm_original"),
             "primary_minus_ror_lcl": ("logistic_l2", "ror_lcl_baseline"),
             "primary_minus_firth": ("logistic_l2", "firth"),
             "secondary_minus_primary": ("pca3", "logistic_l2")}
    diff = {k: [] for k in pairs}
    discarded = 0
    for _ in range(B_DRAWS):
        idx = np.concatenate([groups[i] for i in rng.integers(0, g, g)])
        yb = y[idx]
        if yb.sum() < 2 or yb.sum() == len(yb):
            discarded += 1
            continue
        ap = {}
        for k in SPECS:
            ap[k] = average_precision_score(yb, S[k][idx])
            boot[k]["auprc"].append(ap[k])
            boot[k]["auroc"].append(roc_auc_score(yb, S[k][idx]))
        for name, (a, b) in pairs.items():
            diff[name].append((ap[a] - ap[b]) / prev)

    def ci(v):
        v = np.asarray(v, float)
        return dict(point=round(float(np.median(v)), 4),
                    lo=round(float(np.percentile(v, 2.5)), 4),
                    hi=round(float(np.percentile(v, 97.5)), 4))

    res = dict(unit="drug", n_units=g, draws_kept=B_DRAWS - discarded, draws_discarded=discarded,
               models={}, paired={})
    for k in SPECS:
        a = np.array(boot[k]["auprc"])
        res["models"][k] = dict(auprc=ci(a), lift=ci(a / prev), auroc=ci(boot[k]["auroc"]))
        res["models"][k]["lift_excludes_1"] = bool(res["models"][k]["lift"]["lo"] > 1.0)
        res["models"][k]["auroc_excludes_0_5"] = bool(
            res["models"][k]["auroc"]["lo"] > 0.5 or res["models"][k]["auroc"]["hi"] < 0.5)
    for name, v in diff.items():
        c = ci(v)
        c["excludes_zero"] = bool(c["lo"] > 0 or c["hi"] < 0)
        c["p_first_better"] = round(float(np.mean(np.array(v) > 0)), 3)
        res["paired"][name] = c
    return res


def main():
    open_flag = "--open-lockbox" in sys.argv
    rerun = "--rerun" in sys.argv
    print(PLAN)
    if OUT.exists() and not rerun:
        print(f"REFUSING: {OUT.relative_to(ROOT)} already exists, so the lock-box has already "
              f"been opened. Pass --rerun to replace it, and say in the report that you did.")
        sys.exit(3)

    # EVERY GUARD RUNS BEFORE THE IRREVERSIBLE STEP, including on a dry run. The first version of
    # this file exited on `not open_flag` before reaching the hash and count checks, so a dry run
    # could pass while the real run would abort - which is the opposite of what a dry run is for.
    # Loading the data costs ~30s; surfacing a mismatch while the box is still shut is worth it.
    sha = check_provenance()
    f, cols = load()
    tr = f[(f.qi >= qi(TRAIN[0])) & (f.qi <= qi(TRAIN[1]))]
    te = f[(f.qi >= qi(LOCKBOX[0])) & (f.qi <= qi(LOCKBOX[1]))]
    assert qi(LOCKBOX[0]) - qi(TRAIN[1]) - 1 >= GAP_Q, "training window does not clear the gap"
    ytr, yte = tr[TARGET].values.astype(int), te[TARGET].values.astype(int)
    check_counts(len(tr), int(ytr.sum()), len(te), int(yte.sum()))
    last_resolved, opens = check_gap(tr, LOCKBOX[0], ytr)
    prev = float(yte.mean())

    print(f"GUARDS PASS. target sha {sha['confirmation_target.parquet'][:12]}, "
          f"features sha {sha['features.parquet'][:12]}; "
          f"train {len(tr):,}/{int(ytr.sum())}, lock-box {len(te):,}/{int(yte.sum())} "
          f"({100*prev:.3f}%); last training label resolved {last_resolved}, "
          f"window opens {opens}.")
    if not open_flag:
        print("\nDRY RUN. The lock-box was NOT opened and no model was fitted on it.")
        print("Every guard above ran. Pass --open-lockbox to run it for real. This is irreversible.")
        sys.exit(2)

    S = fit_all(tr, te, cols, ytr)
    rng = np.random.default_rng(SEED)
    null = np.array([average_precision_score(yte, rng.random(len(yte))) / prev
                     for _ in range(NULL_DRAWS)])
    floor_p95 = float(np.percentile(null, 95))

    point = {}
    for k in SPECS:
        ap = average_precision_score(yte, S[k])
        point[k] = dict(auprc=round(float(ap), 4), lift=round(float(ap / prev), 2),
                        auroc=round(float(roc_auc_score(yte, S[k])), 4),
                        precision_at_100=round(float(yte[np.argsort(-S[k])[:100]].mean()), 3),
                        clears_noise_floor=bool(ap / prev > floor_p95))

    pos = np.arange(len(te))
    by_drug = [v.values for _, v in pd.Series(pos).groupby(te.drug_ai.values)]
    boot = bootstrap(yte, S, prev, by_drug)

    pm = boot["models"][PRIMARY_SPEC]
    reading = {
        "1_model_ranks": bool(pm["lift_excludes_1"] and point[PRIMARY_SPEC]["clears_noise_floor"]),
        # Decision 129: rule (2) is read against the AMENDED comparator only.
        "2_beats_lightgbm_amended": bool(
            boot["paired"]["primary_minus_lightgbm_amended"]["excludes_zero"]
            and boot["paired"]["primary_minus_lightgbm_amended"]["point"] > 0),
        "2_original_comparator_descriptive_only": (
            "reported, never read as a claim (decision 129); "
            f"point {boot['paired']['primary_minus_lightgbm_original']['point']}"),
        "3_beats_ror_lcl_this_window": bool(boot["paired"]["primary_minus_ror_lcl"]["excludes_zero"]
                                            and boot["paired"]["primary_minus_ror_lcl"]["point"] > 0),
        "3_note": "decision 120E leaves this unestablished across the development folds "
                  "(-0.93 [-10.21, +4.86]); one window does not settle it either way",
        "4_primary_model_unchanged": True,
        # Decision 127(C): the two differences the original row reported but did not interpret.
        "5_secondary_vs_primary": (
            "pca3 ahead, recorded as a hypothesis and NOT adopted"
            if (boot["paired"]["secondary_minus_primary"]["excludes_zero"]
                and boot["paired"]["secondary_minus_primary"]["point"] > 0) else
            "decision 124 non-inferiority NOT replicated"
            if boot["paired"]["secondary_minus_primary"]["excludes_zero"] else
            "indistinguishable, which replicates decision 124"),
        "6_primary_vs_firth": (
            "differs on this one window; the primary model is unchanged either way (115A)"
            if boot["paired"]["primary_minus_firth"]["excludes_zero"] else
            "indistinguishable, as on all three development folds"),
        "6_firth_auroc_higher_again": bool(
            point["firth"]["auroc"] > point[PRIMARY_SPEC]["auroc"]),
        "6_firth_auroc_note": "a sign count across four windows, never a test (decisions 116A, 120F)",
        # Decision 127(D).
        "7_non_replication": {
            k: ("agrees with the development folds" if v else
                "NOT REPLICATED on the held-out window; print both numbers, average neither")
            for k, v in (("beats_lightgbm_amended",
                          boot["paired"]["primary_minus_lightgbm_amended"]["excludes_zero"]
                          and boot["paired"]["primary_minus_lightgbm_amended"]["point"] > 0),)},
        "7_note": "52 positives: the lock-box is one window held to a stricter standard, "
                  "not a verdict on the other three",
    }

    out = dict(
        decision=127, rule=describe(RULE), target=TARGET,
        pinned_commit=PIN_COMMIT, pinned_sha256=sha,
        comparator_amendment="decision 129; dev-fold numbers for the amended config are optimistic because those folds chose it. Only this lock-box number is clean.",
        lockbox="-".join(LOCKBOX), opened=True, rerun=rerun,
        train=f"{TRAIN[0]}-{TRAIN[1]}", gap_quarters=qi(LOCKBOX[0]) - qi(TRAIN[1]) - 1,
        n_train=len(tr), pos_train=int(ytr.sum()),
        prevalence_train_pct=round(100 * float(ytr.mean()), 3),
        n_test=len(te), pos_test=int(yte.sum()), prevalence_test_pct=round(100 * prev, 3),
        n_drugs=len(by_drug), last_train_label_resolved=last_resolved, lockbox_opens=opens,
        hyperparameters=dict(logistic_C=C_FIXED, lightgbm_n_estimators=N_EST_FIXED,
                             pca_components=K_PCA, tuned=False),
        features=cols, point=point,
        random_lift_null=dict(median=round(float(np.median(null)), 2),
                              p95=round(floor_p95, 2), draws=NULL_DRAWS),
        bootstrap_drug_clustered=boot,
        pre_committed_reading=reading,
        qualifications=["decision 118B: the Y-completeness sensitivity failed on two folds of three",
                        "decision 125: matcher recall is about a third; the fresh sample is pending",
                        "decision 116C: no model in this project is calibrated"])
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "features"}, indent=1))
    print(f"\nwritten to {OUT.relative_to(ROOT)}. The lock-box is now open and cannot be reclosed.")


if __name__ == "__main__":
    main()
