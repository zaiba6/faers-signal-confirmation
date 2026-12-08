"""The report figure set: nine plain-language figures into figures/story/.

Reads result files in references/ and data/processed. Computes nothing new, so a
number here can only differ from the text if a result file changed.
"""
import json, textwrap
from pathlib import Path
import numpy as np, pandas as pd, duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
REF, FIG, P = ROOT / "references", ROOT / "figures/story", ROOT / "data/processed"
FIG.mkdir(parents=True, exist_ok=True)
T = "confirmed_event_3y"

plt.rcParams.update({
    "figure.dpi": 160, "font.size": 10, "axes.grid": True, "grid.alpha": .25,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 12,
    "axes.titleweight": "bold", "legend.frameon": False, "figure.facecolor": "white",
})
C = dict(primary="#2f5f8f", secondary="#7b4fa0", tree="#d08a2e", ror="#9aa0a6",
         firth="#2e8b74", bad="#c2432a", floor="#c2432a", ink="#333333", light="#cfd6dd")
NAMES = dict(logistic_l2="Logistic (primary)", pca3="PCA-3 (secondary)", lightgbm="LightGBM",
             ror_lcl_baseline="ROR alone (current practice)", firth="Firth logistic")
FOLDL = {"fold1": "Trained on 2016\nTested on 2020", "fold2": "Trained on 2016-17\nTested on 2021",
         "fold3": "Trained on 2016-18\nTested on 2022 H1"}


def j(name):
    return json.loads((REF / name).read_text())


def save(fig, name, note=None):
    """Save with the note wrapped.

    A single long line of fig.text widens the tight bounding box to the width of the text, which
    is what produced the first draft's absurd aspect ratios. Wrapping to the figure's own width
    keeps the panel the shape it was designed at.
    """
    if note:
        width = int(fig.get_size_inches()[0] * 15)
        txt = "\n".join(textwrap.wrap(note, width))
        fig.text(0.5, 0.01, txt, fontsize=7.8, color="#666666", ha="center", va="top")
    fig.savefig(FIG / name, bbox_inches="tight", pad_inches=0.3)
    plt.close(fig)
    print("wrote", name)


pc, boot = j(f"phase_c_{T}.json"), j(f"phase_c_bootstrap_{T}.json")
FLOOR = {f["name"]: f["random_lift_null"]["p95"] for f in pc["folds"]}
POS = {f["name"]: f["pos_test"] for f in pc["folds"]}


# ---------------------------------------------------------------- 1. cohort funnel
def fig1():
    casc = json.loads((P / "labels/confirmation_target_report.json").read_text())["cohort_cascade"]["signal"]
    det = duckdb.connect().execute(
        f"select status, count(*) n from read_parquet('{P}/detected_pairs.parquet') group by 1").df()
    st = dict(zip(det.status, det.n))
    steps = [("Drug-event pairs ever reaching 3 reports", int(det.n.sum()), None),
             ("Flagged by the signal rule at some quarter",
              int(det.n.sum()) - st["never"], "disproportionality threshold not met"),
             ("First flagged inside the study window",
              st["in_window"], "flagged in 2014-15, or too recent for 36 months of follow-up")]
    label = {"nonclinical_pts": "event term is not a clinical outcome",
             "source_clustered": "reports come from a single source",
             "no_baseline_version": "no label history to read at detection",
             "baseline_text_unavailable": "label text could not be retrieved",
             "already_labelled_at_detection": "the label ALREADY named the event"}
    running = [("After removing " + label[s["step"]], s["after"], None) for s in casc]
    steps += running
    steps[-1] = ("FINAL COHORT, after removing pairs whose\nlabel ALREADY named the event",
             casc[-1]["after"], None)

    fig, ax = plt.subplots(figsize=(10.5, 5.6))
    ys = np.arange(len(steps))[::-1]
    vals = [s[1] for s in steps]
    cols = [C["light"]] * len(steps)
    cols[0] = "#e6e9ec"; cols[-1] = C["primary"]
    ax.barh(ys, vals, color=cols, height=.62)
    for y, (lab, v, _) in zip(ys, steps):
        ax.text(v + max(vals) * .012, y, f"{v:,}", va="center", fontsize=9.5,
                color=C["primary"] if y == ys[-1] else C["ink"],
                fontweight="bold" if y == ys[-1] else "normal")
    ax.set_yticks(ys); ax.set_yticklabels([s[0] for s in steps], fontsize=9)
    ax.set_xlim(0, max(vals) * 1.16)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{int(x):,}"))
    ax.set_xlabel("Drug-event pairs")
    ax.set_title("How 1.1 million drug-event pairs become a cohort of 241,427")
    ax.grid(axis="y", visible=False)
    save(fig, "story_01_cohort_funnel.png",
         "Each bar is what survives the filter named on its left. The largest single loss is pairs "
         "with no readable label history at the quarter they were detected.")


# ---------------------------------------------------------------- 2. positive rate by year
def fig2():
    d = pd.read_csv(REF / "C_signals_per_year.csv")   # a data table, so it lives in references/
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    ax.bar(d.year, d.pct_confirmed, color=C["primary"], width=.62)
    for x, y, n in zip(d.year, d.pct_confirmed, d.confirmed):
        ax.text(x, y + .015, f"{y:.2f}%\n({int(n)})", ha="center", fontsize=8.5, color=C["ink"])
    ax.set_xlabel("Year the signal was first detected")
    ax.set_ylabel("Share later confirmed by a label change")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.1f}%"))
    ax.set_ylim(0, d.pct_confirmed.max() * 1.32)
    ax.set_title("Signals detected early are four times likelier to be confirmed")
    save(fig, "story_02_positive_rate_by_year.png",
         "Not a follow-up artefact: every pair here has the full 36 months, and the supply of label "
         "changes is flat across these years. Early detections are a backlog of long-standing "
         "associations already ripe for labelling; a 2022 detection is a genuinely new one.")


# ---------------------------------------------------------------- 3. time to label change
def fig3():
    d = duckdb.connect().execute(f"""
        select days_to_confirm from read_parquet('{P}/confirmation_target.parquet')
        where {T} = 1 and days_to_confirm is not null""").df()
    m = d.days_to_confirm / 30.44
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    ax.hist(m, bins=36, range=(0, 36), color=C["primary"], alpha=.85)
    for x, lab, c in [(12, "1 year", C["ror"]), (24, "2 years", C["ror"]), (36, "3 years", C["bad"])]:
        ax.axvline(x, ls="--", lw=1.3, color=c)
        ax.text(x - .4, ax.get_ylim()[1] * .96, lab, rotation=90, ha="right", va="top",
                fontsize=8.5, color=c)
    ax.text(.02, .96, f"median {m.median():.1f} months\n{(m<=12).mean()*100:.0f}% within 1 year\n"
                      f"{(m<=24).mean()*100:.0f}% within 2 years",
            transform=ax.transAxes, va="top", fontsize=9.5,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec=C["light"]))
    ax.set_xlabel("Months from detection to the label change")
    ax.set_ylabel("Confirmed signals")
    ax.set_title("Half the label changes arrive after the first 15 months")
    save(fig, "story_03_time_to_label_change.png",
         f"All {len(d)} confirmed pairs. The 36-month window is not a neutral choice: shortening it "
         "to 24 months would discard about a quarter of the positives, and the share arriving "
         "late itself moves with detection year.")


# ---------------------------------------------------------------- 4. lift per fold
def fig4():
    pca = j("pca3_confirmatory.json")
    rare = {f["name"]: f for f in j(f"phase_c_rare_event_{T}.json")["folds"]}
    order = ["logistic_l2", "pca3", "lightgbm", "firth", "ror_lcl_baseline"]
    col = dict(logistic_l2=C["primary"], pca3=C["secondary"], lightgbm=C["tree"],
               firth=C["firth"], ror_lcl_baseline=C["ror"])
    folds = [f["name"] for f in boot["folds"]]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 5.0), sharey=True)
    for ax, fn in zip(axes, folds):
        b = next(x for x in boot["folds"] if x["name"] == fn)["bootstrap"]["drug"]["models"]
        for i, k in enumerate(order):
            if k in b:
                v = b[k]["lift"]
                ax.errorbar(i, v["point"], yerr=[[v["point"] - v["lo"]], [v["hi"] - v["point"]]],
                            fmt="o", ms=7, color=col[k], capsize=4, lw=1.6)
            elif k == "firth":
                ax.plot(i, rare[fn]["ranking"]["firth"]["lift"], marker="D", ms=6.5,
                        color=col[k], ls="none")
            elif k == "pca3" and fn == pca["test_fold"]:
                ax.plot(i, pca["performance_fold3"]["pca3"]["lift"], marker="D", ms=6.5,
                        color=col[k], ls="none")
        ax.axhline(1.0, color=C["ink"], lw=1, ls="-")
        ax.axhline(FLOOR[fn], color=C["floor"], lw=1.2, ls="--")
        ax.text(len(order) - .45, FLOOR[fn], f" noise floor {FLOOR[fn]}", color=C["floor"],
                fontsize=8, va="bottom", ha="right")
        ax.set_xticks(range(len(order)))
        ax.set_xticklabels([NAMES[k].replace(" (", "\n(") for k in order], fontsize=8.2)
        ax.set_title(FOLDL[fn].replace("\n", "  |  ") + f"\n{POS[fn]} confirmed of "
                     f"{next(x for x in pc['folds'] if x['name']==fn)['n_test']:,}",
                     fontsize=10, fontweight="normal")
        ax.set_yscale("log")
    axes[0].set_ylabel("Lift: how much richer the top of the\nranked list is than the cohort average")
    fig.suptitle("The logistic model clears the noise floor on all three windows.\nThe ROR baseline is erratic: below chance on two, far above it on the third",
                 fontweight="bold", y=1.04, fontsize=12)
    save(fig, "story_04_lift_per_fold.png",
         "Circles carry drug-clustered 95% intervals from 2,000 bootstrap draws. Diamonds are point "
         "estimates only: Firth has no marginal interval in this project, and PCA-3 is plotted only "
         "on 2022 H1, the one window where it was pre-registered and tested. A model is only above "
         "chance if it clears the dashed noise floor, not merely 1.0.")


# ---------------------------------------------------------------- 5. ROR as a ranker
def fig5():
    folds = [f["name"] for f in boot["folds"]]
    fig, ax = plt.subplots(figsize=(8.4, 4.8))
    for i, fn in enumerate(folds):
        m = next(x for x in boot["folds"] if x["name"] == fn)["bootstrap"]["drug"]["models"]
        for k, dx, c in (("logistic_l2", -.16, C["primary"]), ("ror_lcl_baseline", .16, C["ror"])):
            v = m[k]["auroc"]
            ax.errorbar(i + dx, v["point"], yerr=[[v["point"] - v["lo"]], [v["hi"] - v["point"]]],
                        fmt="o", ms=8, color=c, capsize=5, lw=1.8,
                        label=NAMES[k] if i == 0 else None)
    ax.axhline(.5, color=C["bad"], lw=1.4, ls="--")
    ax.text(2.45, .503, "coin flip", color=C["bad"], fontsize=9, ha="right")
    ax.set_xticks(range(len(folds)))
    ax.set_xticklabels([FOLDL[f] for f in folds], fontsize=9)
    ax.set_ylabel("AUROC: chance of ranking a confirmed signal\nabove an unconfirmed one")
    ax.set_ylim(.33, .80)
    ax.legend(loc="upper right", fontsize=9)
    ax.set_title("The disproportionality statistic does not rank confirmation")
    save(fig, "story_05_ror_as_ranker.png",
         "Drug-clustered 95% intervals. On the 2020 window ROR's whole interval sits BELOW the coin "
         "flip - it ranks slightly backwards there. On the other two it simply cannot be told apart "
         "from chance. This says nothing about ROR as a detector; every pair here was already "
         "detected by it.")


# ---------------------------------------------------------------- 6. grouped SHAP
def fig6():
    sh = j(f"phase_c_shap_{T}.json")
    groups = ["context", "disproportionality", "volume", "report quality"]
    nice = {"context": "Context: what else this drug and this event\nare already flagged for",
            "disproportionality": "Disproportionality: the ROR / PRR statistics",
            "volume": "Volume: report counts and growth",
            "report quality": "Report quality: who reported, how serious"}
    cols = [C["primary"], C["tree"], C["firth"], C["secondary"]]
    folds = [f["name"] for f in sh["folds"]]
    vals = {g: [next(x for x in sh["folds"] if x["name"] == f)["groups"][g]["share_pct"]
                for f in folds] for g in groups}
    fig, ax = plt.subplots(figsize=(9.2, 5.0))
    bottom = np.zeros(len(folds))
    x = np.arange(len(folds))
    for g, c in zip(groups, cols):
        v = np.array(vals[g])
        ax.bar(x, v, bottom=bottom, color=c, width=.55, label=nice[g])
        for xi, (b, vi) in enumerate(zip(bottom, v)):
            if vi > 4:
                ax.text(xi, b + vi / 2, f"{vi:.0f}%", ha="center", va="center",
                        color="white", fontsize=9.5, fontweight="bold")
        bottom += v
    ax.set_xticks(x); ax.set_xticklabels([FOLDL[f] for f in folds], fontsize=9)
    ax.set_ylabel("Share of the model's total explanation")
    ax.set_ylim(0, 100)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, .5), fontsize=8.5)
    ax.set_title("The model leans on context, not on the disproportionality statistic")
    save(fig, "story_06_what_the_model_uses.png",
         "Exact Shapley values, grouped by what each feature measures. Context dominates on all "
         "three windows and is the only group that is both large and stable; disproportionality "
         "collapses between the first window and the other two, so no individual term's direction "
         "should be quoted.")


# ---------------------------------------------------------------- 7. stability
def fig7():
    pca = j("pca3_confirmatory.json")["stability_prediction_level"]
    p3 = pd.read_csv(REF / "advisor_experiments/part3_stability.csv").set_index("config")
    p4 = pd.read_csv(REF / "advisor_experiments/part4_stability.csv").set_index("config")
    cc = {"logistic_l2": float(p3.loc["l2_C1", "corr_fold1~fold2"]),
          "pca3": float(p4.loc["all_pca_k3", "corr_fold1~fold2"])}
    pp = {k: pca[k]["minimum"] for k in ("logistic_l2", "pca3")}

    fig, ax = plt.subplots(figsize=(8.8, 5.4))
    x = np.arange(2); w = .34
    ax.bar(x - w / 2, [cc["logistic_l2"], cc["pca3"]], w, color=C["bad"],
           label="Agreement of the model's COEFFICIENTS\nbetween two training windows")
    ax.bar(x + w / 2, [pp["logistic_l2"], pp["pca3"]], w, color=C["primary"],
           label="Agreement of the model's PREDICTIONS\nacross three training windows (worst pair)")
    for xi, v in zip(x - w / 2, [cc["logistic_l2"], cc["pca3"]]):
        ax.text(xi, v + (.04 if v >= 0 else -.09), f"{v:+.2f}", ha="center", fontsize=10,
                fontweight="bold", color=C["bad"])
    for xi, v in zip(x + w / 2, [pp["logistic_l2"], pp["pca3"]]):
        ax.text(xi, v + .04, f"{v:+.2f}", ha="center", fontsize=10, fontweight="bold",
                color=C["primary"])
    ax.axhline(0, color=C["ink"], lw=1)
    ax.set_xticks(x); ax.set_xticklabels(["Primary logistic\n(32 features)", "PCA-3\n(3 components)"])
    ax.set_ylabel("Correlation")
    ax.set_ylim(-.75, 1.18)
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.06), fontsize=8.8, ncol=2)
    ax.set_title("An unstable coefficient table does not mean an unstable model", pad=54)
    save(fig, "story_07_stability.png",
         "The primary model's coefficients point opposite ways on two training windows (-0.49) while "
         "its predictions agree almost perfectly (0.92). Near-identical disproportionality features "
         "trade weight between them without moving the ranking. The coefficient table cannot be read "
         "as effect sizes; the ranking was never as fragile as that table made it look. PCA-3 buys a "
         "representation where both are stable, which is presentational, not predictive.")


# ---------------------------------------------------------------- 8. Y incompleteness
def fig8():
    y = j(f"phase_c_y_incompleteness_{T}.json")
    folds = [f["name"] for f in y["folds"]]
    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    x = np.arange(len(folds))
    for dx, arm, c, lab in ((-.2, "uniform", C["tree"], "if the missed confirmations are spread evenly"),
                            (.2, "lexically_concentrated", C["secondary"],
                             "if they sit where hand-checking found them")):
        pts = [next(f for f in y["folds"] if f["name"] == n)["arms"][arm]["logistic_l2"] for n in folds]
        ax.errorbar(x + dx, [p["median_lift"] for p in pts],
                    yerr=[[p["median_lift"] - p["lo"] for p in pts],
                          [p["hi"] - p["median_lift"] for p in pts]],
                    fmt="s", ms=7, color=c, capsize=4, lw=1.6, label=lab)
    meas = [next(f for f in y["folds"] if f["name"] == n)["measured_lift"]["logistic_l2"] for n in folds]
    ax.plot(x, meas, marker="o", ms=9, ls="none", color=C["primary"], label="reported lift (Y as built)")
    for xi, n in zip(x, folds):
        ax.hlines(FLOOR[n], xi - .42, xi + .42, color=C["floor"], lw=2.2,
                  label="noise floor (above this = better than chance)" if xi == 0 else None)
    for xi, n in zip(x, folds):
        ok = y["pre_committed_reading"]["by_fold"][n]["holds_under_both"]
        ax.text(xi, .78, "survives" if ok else "FAILS", ha="center", fontsize=10,
                fontweight="bold", color=C["firth"] if ok else C["bad"])
    ax.set_xticks(x); ax.set_xticklabels([FOLDL[f] for f in folds], fontsize=9)
    ax.set_yscale("log"); ax.set_ylim(.7, 9)
    ax.set_yticks([1, 1.5, 2, 3, 5, 8]); ax.set_yticklabels(["1.0", "1.5", "2", "3", "5", "8"])
    ax.minorticks_off()
    ax.set_ylabel("Lift")
    ax.legend(fontsize=8.5, loc="lower center", bbox_to_anchor=(.5, 1.04), ncol=2)
    # Counted from the file rather than typed, so the headline cannot go stale again the way the
    # provisional run's did (decision 150).
    nsurv = sum(v["holds_under_both"] for v in y["pre_committed_reading"]["by_fold"].values())
    WORD = {0: "no", 1: "one", 2: "two", 3: "three"}
    ax.set_title(f"If the event matcher's misses were put back, the result survives\n"
                 f"on {WORD[nsurv]} window{'' if nsurv == 1 else 's'} of {WORD[len(folds)]}",
                 pad=44)
    umb = y["recall_arms"]["strict_plus_umbrella"]
    nu = sum(v["holds_under_both"] for v in umb["pre_committed_reading"]["by_fold"].values())
    save(fig, "story_08_y_incompleteness.png",
         f"Recall {y['recall_used_pct']}% against the strict target (decision 138), from the "
         f"adjudicated worksheet - author spot-checked, decision 147. Both simulated arms assume the "
         f"missed confirmations are invisible to the model, which is the worst case, and it is the "
         f"case that was written down in advance, so it is the one that counts. The pre-committed "
         f"reading asks for ALL {len(folds)} windows, so it is still not met. Under the broader "
         f"umbrella construct ({umb['recall_used_pct']}% recall) it "
         + (f"fails on all {WORD[len(folds)]}. " if nu == 0 else
            f"holds on {WORD[nu]} of {WORD[len(folds)]}. ")
         + "This is the binding limitation on the whole project.")


# ---------------------------------------------------------------- 9. calibration
def fig9():
    """Reliability curves: logistic raw, logistic after the known offset, and Firth.

    The raw curve is DERIVED, not re-fitted. Class weighting adds exactly log(n_neg/n_pos) to the
    logit, which the JSON records as `weight_offset_logodds`, so raw_p = sigmoid(logit(corrected_p)
    + offset). The shift is monotone, so the bins and their observed rates are unchanged - only the
    predicted value on the x axis moves. That is an identity, not an approximation.
    """
    from scipy.special import expit, logit as _logit
    rare = j(f"phase_c_rare_event_{T}.json")["folds"]
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 5.0), sharey=True)
    for ax, f in zip(axes, rare):
        cal, off = f["calibration"], f["weight_offset_logodds"]
        rel_log = cal["logistic_l2"]["reliability_weight_corrected"]
        obs = [b["observed"] for b in rel_log]
        corr = np.array([b["mean_predicted"] for b in rel_log])
        raw = expit(_logit(np.clip(corr, 1e-12, 1 - 1e-12)) + off)
        ax.plot(raw, obs, marker="o", ms=4.5, color=C["bad"], lw=1.4,
                label="Logistic, raw output" if f is rare[0] else None)
        ax.plot(corr, obs, marker="s", ms=4.5, color=C["primary"], lw=1.4,
                label="Logistic, after the known offset" if f is rare[0] else None)
        rel_f = cal["firth"]["reliability_weight_corrected"]
        ax.plot([b["mean_predicted"] for b in rel_f], [b["observed"] for b in rel_f],
                marker="D", ms=4.5, color=C["firth"], lw=1.4,
                label="Firth (fitted unweighted, no correction)" if f is rare[0] else None)
        ax.plot([1e-6, 1], [1e-6, 1], ls="--", lw=1.1, color=C["ink"],
                label="perfectly calibrated" if f is rare[0] else None)
        ax.axhline(f["prevalence_test_pct"] / 100, ls=":", lw=1.2, color=C["ror"],
                   label="actual rate in this window" if f is rare[0] else None)
        ax.set_xscale("log"); ax.set_yscale("log")
        ax.set_xlim(1e-6, 1); ax.set_ylim(1e-4, 1)
        ax.set_title(FOLDL[f["name"]].replace("\n", "  |  "), fontsize=10, fontweight="normal")
        ax.set_xlabel("Predicted chance")
    axes[0].set_ylabel("Observed rate")
    fig.legend(loc="lower center", ncol=3, fontsize=9, bbox_to_anchor=(.5, -.14))
    fig.suptitle("Raw predicted probabilities sit one to two orders of magnitude above the truth",
                 fontweight="bold", y=1.0)
    fig.subplots_adjust(bottom=.22)
    # the range is READ from the fitted slopes, not typed, for the three series drawn here
    slopes = [c[m][v]["calibration_slope"]
              for f in rare for c in [f["calibration"]]
              for m in ("logistic_l2", "firth")
              for v in ("raw", "weight_corrected")
              if isinstance(c[m].get(v), dict)]   # firth has no weighted fit to correct
    lo, hi = min(slopes), max(slopes)
    save(fig, "story_09_calibration.png",
         "Class weighting inflates the predicted odds by a known factor; subtracting it fixes the "
         f"LEVEL but not the SPREAD - every calibration slope drawn here is between {lo:.2f} and "
         f"{hi:.2f}, so the curves stay flatter than the diagonal. Treat the output as a ranking, "
         "never as a risk. Firth, fitted unweighted, is the only model whose raw output reads as a "
         "probability.")


for fn in (fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, fig9):
    fn()
print("\nfigures in", FIG)
