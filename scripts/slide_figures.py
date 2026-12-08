"""The three slide figures the story set does not cover, into slide_pics/.

Reads result files only; computes nothing new, so a number here can differ from
the text only if a result file changed.

The nine figures in figures/story/ are all built on the DEVELOPMENT folds
(tested on 2020, 2021, 2022 H1). Nothing in the repo draws the lock-box
(2022Q3-2023Q2), which is the result the report leads with, because
phase_g_lockbox.py writes a JSON and no figure. These three fill that gap:

  slide_01_lockbox_result.png  the held-out result, lift and AUROC
  slide_02_recall_at_k.png     what a reviewer gets for reading k rows
  slide_03_handcheck.png       how much of the held-out Y survives adjudication

Sources, in order: references/phase_g_lockbox.json (decision 127, scored once),
references/review_checks.md section 2 (decision 146), and the adjudicated
worksheet references/positives_handcheck.csv (decisions 142-144).
"""
import json, re, textwrap
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
REF, FIG = ROOT / "references", ROOT / "slide_pics"
FIG.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "figure.dpi": 200, "font.size": 11, "axes.grid": True, "grid.alpha": .25,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 13,
    "axes.titleweight": "bold", "legend.frameon": False, "figure.facecolor": "white",
})
C = dict(primary="#2f5f8f", secondary="#7b4fa0", tree="#d08a2e", ror="#9aa0a6",
         firth="#2e8b74", bad="#c2432a", floor="#c2432a", ink="#333333", light="#cfd6dd")


def save(fig, name, note=None):
    if note:
        width = int(fig.get_size_inches()[0] * 15)
        fig.text(0.5, 0.01, "\n".join(textwrap.wrap(note, width)),
                 fontsize=8.5, color="#666666", ha="center", va="top")
    fig.savefig(FIG / name, bbox_inches="tight", pad_inches=0.3)
    plt.close(fig)
    print("wrote", name)


G = json.loads((REF / "phase_g_lockbox.json").read_text())
BOOT = G["bootstrap_drug_clustered"]["models"]
FLOOR = G["random_lift_null"]["p95"]
NTEST, NPOS = G["n_test"], G["pos_test"]
PREV = G["prevalence_test_pct"]

ORDER = [("logistic_l2", "Logistic\n(primary)", C["primary"]),
         ("pca3", "PCA-3\n(secondary)", C["secondary"]),
         ("firth", "Firth\nlogistic", C["firth"]),
         ("lightgbm_amended", "LightGBM\n(amended)", C["tree"]),
         ("lightgbm_original", "LightGBM\n(original)", C["tree"]),
         ("ror_lcl_baseline", "ROR alone\n(current\npractice)", C["ror"])]


# ---- 1. the lock-box result ------------------------------------------------------------------
def lockbox_result():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5.4))
    x = range(len(ORDER))

    for ax, metric, ref, reflab in ((a1, "lift", 1.0, "no better than the cohort average"),
                                    (a2, "auroc", 0.5, "coin flip")):
        for i, (k, _, col) in enumerate(ORDER):
            b = BOOT[k][metric]
            face = col if k != "lightgbm_amended" else "white"
            ax.plot([i, i], [b["lo"], b["hi"]], color=col, lw=2.2, zorder=2)
            ax.plot([i], [b["point"]], "o", ms=10, color=col, mfc=face, mew=2, zorder=3)
        ax.axhline(ref, color=C["ink"], lw=1.1, zorder=1)
        ax.set_xticks(list(x))
        ax.set_xticklabels([n for _, n, _ in ORDER], fontsize=8.5)
        ax.set_xlim(-0.6, len(ORDER) - 0.4)
        ax.text(len(ORDER) - 0.45, ref, reflab, fontsize=8.5, color=C["ink"],
                ha="right", va="bottom")

    a1.set_yscale("log")
    a1.axhline(FLOOR, color=C["floor"], ls="--", lw=1.3, zorder=1)
    a1.text(len(ORDER) - 0.45, FLOOR * 1.06, f"noise floor {FLOOR}", fontsize=8.5,
            color=C["floor"], ha="right", va="bottom")
    a1.set_ylabel("Lift: how much richer the top of the\nranked list is than the cohort average")
    a1.set_title("Ranking")
    a2.set_ylabel("AUROC: chance of ranking a confirmed\nsignal above an unconfirmed one")
    a2.set_title("Separation")

    p = BOOT["logistic_l2"]
    fig.suptitle(f"Held out once, never tuned: {NPOS} confirmations in {NTEST:,} flagged pairs "
                 f"({PREV}%)\n"
                 f"The primary model lifts {p['lift']['point']:.2f}x "
                 f"[{p['lift']['lo']:.2f}, {p['lift']['hi']:.2f}]; "
                 f"ROR alone cannot be told from chance",
                 fontsize=13, fontweight="bold", y=1.04)
    fig.tight_layout()
    save(fig, "slide_01_lockbox_result.png",
         "Lock-box 2022Q3-2023Q2, scored once on the frozen spec (decision 127). Bars are "
         "drug-clustered 95% intervals from 2,000 bootstrap draws over 1,470 drugs. A model is "
         "above chance on lift only if it clears the dashed noise floor, not merely 1.0. ROR's "
         "lift point sits above the floor, but its interval spans it [0.71, 23.05] and its "
         "AUROC interval spans the coin flip [0.39, 0.56]: both of ROR's intervals cover the "
         "null, so it cannot be told from chance on either measure. "
         "LightGBM (original) is the PRE-REGISTERED comparator; LightGBM (amended) is an "
         "after-the-fact re-specification (decision 129), so it is drawn hollow and its "
         "advantage over the primary model is reported, never read as a claim.")


# ---- 2. recall at k --------------------------------------------------------------------------
def recall_at_k():
    rows = []
    body = (REF / "review_checks.md").read_text().split("## 2.")[1].split("## 3.")[0]
    for ln in body.splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) == 5 and re.fullmatch(r"[\d,]+", c[0]):
            rows.append((int(c[0].replace(",", "")), int(c[1]), float(c[2]), c[3], c[4]))
    assert rows, "could not parse the recall table out of review_checks.md"

    k = [r[0] for r in rows]
    found = [r[1] for r in rows]
    rand = [r[2] for r in rows]

    fig, ax = plt.subplots(figsize=(10.5, 5.6))
    ax.plot(k, found, "-o", color=C["primary"], lw=2.4, ms=9, label="The model's ranking", zorder=3)
    ax.plot(k, rand, "-o", color=C["ror"], lw=2.0, ms=7, label="Reading at random", zorder=2)
    ax.fill_between(k, rand, found, color=C["primary"], alpha=.10, zorder=1)

    for kk, f, r, lift, rec in rows:
        if f == 0:
            continue
        ax.annotate(f"{lift}  ({rec} of all {NPOS})", (kk, f), textcoords="offset points",
                    xytext=(-9, 7), ha="right", fontsize=9.5, color=C["primary"])
    ax.annotate("0 in the top 100.\nAt this lift that is the single\nlikeliest outcome: P(zero) = 0.39",
                (100, 0), xytext=(112, 25), textcoords="data", fontsize=9.5,
                color=C["bad"], ha="left", va="center",
                arrowprops=dict(arrowstyle="->", color=C["bad"], lw=1.1))

    ax.set_xscale("log")
    ax.set_xticks(k)
    ax.set_xticklabels([f"{x:,}" for x in k])
    ax.set_xlabel("Rows a reviewer reads, from the top of the ranked list")
    ax.set_ylabel(f"Confirmations found\n(of {NPOS} in the window)")
    ax.set_ylim(-1.5, max(found) + 9)
    ax.legend(loc="upper left")
    ax.set_title("What the ranking buys a reviewer who reads k rows")
    save(fig, "slide_02_recall_at_k.png",
         "Lock-box 2022Q3-2023Q2. 'Reading at random' is k x the 0.188% base rate. The "
         "pre-registered operating point was k = 100, where this window holds too few "
         "confirmations to measure anything (decision 146); the larger k are reported because "
         "the arithmetic supports them, and they are a property of the same single scoring run, "
         "not a second experiment.")


# ---- 3. the hand-check -----------------------------------------------------------------------
def handcheck():
    d = pd.read_csv(REF / "positives_handcheck.csv")
    assert len(d) == NPOS and d.verdict.notna().all(), "worksheet is not fully adjudicated"
    real = d.verdict == "real"
    added = d.change_added_it == "yes"
    seg = [("Real match — the change genuinely added the effect", int((real & added).sum()), C["primary"]),
           ("Real match — but the change did not add the effect", int((real & ~added).sum()), C["tree"]),
           ("False positive — the term matched something that is not the event", int((~real).sum()), C["bad"])]
    assert sum(s[1] for s in seg) == NPOS

    fig, ax = plt.subplots(figsize=(11, 2.3))
    left = 0
    for lab, n, col in seg:
        ax.barh([0], [n], left=left, color=col, height=.5, edgecolor="white", lw=2,
                label=f"{lab}  ({n})")
        ax.text(left + n / 2, 0, str(n), ha="center", va="center", color="white",
                fontsize=16, fontweight="bold")
        left += n

    nmap = int((d.mapping_ok == "no").sum())
    nboth = int(((d.mapping_ok == "no") & ~real).sum())
    alr = d.already_on_label_before == "yes"
    n_alr, n_alr_real = int(alr.sum()), int((real & alr).sum())
    n_neither = int((real & ~added & ~alr).sum())
    assert n_alr_real + n_neither == int((real & ~added).sum())
    ax.set_xlim(0, NPOS)
    ax.set_ylim(-.38, .38)
    ax.set_yticks([]); ax.set_xticks([])
    ax.grid(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_visible(False)
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.06), ncol=1,
              fontsize=10.5, handlelength=1.2, handleheight=1.1,
              borderpad=0, labelspacing=.5)
    fig.suptitle(f"Author-adjudicated: {int(real.sum())} of all {NPOS} lock-box "
                 f"confirmations are real matches ({100 * real.mean():.1f}%)",
                 fontsize=13, fontweight="bold", y=1.52)
    save(fig, "slide_03_handcheck.png",
         f"Every positive in the lock-box window, judged by the author under the decision 142 "
         f"rule: a row is scored on whether the match is semantically valid, not on whether the "
         f"labelling change was new. TWO SPLITS THAT ARE EASY TO CONFLATE. The middle segment is "
         f"'the change did not add the effect' ({int((real & ~added).sum())} rows); the published "
         f"BASELINE LEAKAGE figure is 'the effect was already on the label' ({n_alr} of 52), and "
         f"the two are not the same set - {n_alr_real} of the middle rows were already labelled, "
         f"{n_neither} were neither, and the remaining {n_alr - n_alr_real} already-labelled rows "
         f"are false positives. Leakage is a LOWER BOUND either way: SrLC stores label changes "
         f"only, never the approval label, so there is no systematic way to count the rest "
         f"(decision 145). Separately, {nmap} rows failed on drug mapping, of which "
         f"{nmap - nboth} were still valid matches, so mapping failure and false positive are "
         f"different sets too.")


lockbox_result()
recall_at_k()
handcheck()

# ---- 4. the study design ---------------------------------------------------------------------
def design():
    """Train / gap / test for the three development folds and the lock-box.

    Windows are read from scripts/phase_c_folds.py so this cannot drift from what ran.
    """
    import ast
    src = (ROOT / "scripts/phase_c_folds.py").read_text()
    folds, lockbox, gap = [], None, None
    for node in ast.parse(src).body:
        if not isinstance(node, ast.Assign):
            continue
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if isinstance(node.targets[0], ast.Tuple):
            names = [e.id for e in node.targets[0].elts if isinstance(e, ast.Name)]
        if names == ["FOLDS"]:
            folds = [{k.arg: ast.literal_eval(k.value) for k in c.keywords}
                     for c in node.value.elts]
        elif names == ["LOCKBOX"]:
            lockbox = ast.literal_eval(node.value)
        elif names == ["H_MONTHS", "GAP_Q"]:
            gap = ast.literal_eval(node.value)[1]
    assert folds and lockbox and gap, "could not read the split definitions"

    def qi(q):
        return int(q[:4]) * 4 + int(q[-1]) - 1

    rows = [(f"Development fold {i + 1}", f["train"], f["test"], False)
            for i, f in enumerate(folds)]
    rows.append(("LOCK-BOX", (G["train"].split("-")[0], G["train"].split("-")[1]), lockbox, True))

    fig, ax = plt.subplots(figsize=(12, 4.2))
    for y, (lab, tr, te, is_lb) in enumerate(reversed(rows)):
        a, b, c, d = qi(tr[0]), qi(tr[1]), qi(te[0]), qi(te[1])
        assert c - b - 1 == gap, f"{lab}: gap is {c - b - 1} quarters, expected {gap}"
        ax.barh(y, b - a + 1, left=a, height=.55, color=C["primary"] if is_lb else "#8fa8c2",
                edgecolor="white")
        ax.barh(y, c - b - 1, left=b + 1, height=.55, color="#e8ebee", edgecolor="white",
                hatch="///")
        ax.barh(y, d - c + 1, left=c, height=.55,
                color=C["bad"] if is_lb else C["tree"], edgecolor="white")
        ax.text(a + (b - a + 1) / 2, y, "train", ha="center", va="center",
                fontsize=9, color="white", fontweight="bold")
        ax.text(b + 1 + gap / 2, y, f"{gap}-quarter gap", ha="center", va="center",
                fontsize=8.5, color="#6b7278")
        ax.text(c + (d - c + 1) / 2, y, "test", ha="center", va="center",
                fontsize=9, color="white", fontweight="bold")
        ax.text(a - .6, y, lab, ha="right", va="center", fontsize=10,
                fontweight="bold" if is_lb else "normal")

    ticks = [qi(f"{yr}Q1") for yr in range(2016, 2024)]
    ax.set_xticks(ticks)
    ax.set_xticklabels([str(yr) for yr in range(2016, 2024)])
    ax.set_xlim(qi("2016Q1") - 13, qi("2023Q2") + 1.5)
    ax.set_yticks([])
    ax.grid(axis="y", b=False) if False else ax.grid(False)
    ax.grid(axis="x", alpha=.25)
    for sp in ("left",):
        ax.spines[sp].set_visible(False)
    ax.set_title("Every test window sits a full 36 months after the last quarter trained on",
                 pad=14)
    save(fig, "slide_04_study_design.png",
         f"The {gap}-quarter gap is the 36-month outcome horizon: a pair detected in the last "
         f"training quarter has its label outcome fully resolved before the test window opens, so "
         f"no outcome can be known at training time. The three development folds are where every "
         f"choice was made. The lock-box was scored once, after the spec was frozen (decision 127).")


# ---- 5. is the ranking just report volume? ---------------------------------------------------
def not_just_volume():
    body = (REF / "review_checks.md").read_text().split("## 4.")[1]
    rows = []
    for ln in body.splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) == 5 and re.fullmatch(r"[\d.]+", c[1]):
            rows.append((c[0], float(c[1]), int(c[4])))
    assert len(rows) == 4, f"expected 4 rankings in section 4, parsed {len(rows)}"

    LAB = {"the model": "The model",
           "reports only": "Report volume alone",
           "signal strength only": "Signal strength (ROR) alone",
           "events flagged for the drug": "Events the drug is flagged for"}
    rows = [(LAB.get(n, n), a, t) for n, a, t in rows]

    fig, ax = plt.subplots(figsize=(10.5, 5.0))
    y = range(len(rows))
    for i, (n, a, t) in enumerate(rows):
        col = C["primary"] if i == 0 else (C["ror"] if a >= .5 else C["bad"])
        ax.barh(i, a, color=col, height=.46)
        ax.text(a + .012, i, f"{a:.3f}", va="center", fontsize=11.5, fontweight="bold", color=col)
        ax.text(0, i - .36, f"{n}   —   {t} of the 52 in the top 1,000", va="bottom",
                fontsize=10.5, color=C["ink"])
    ax.axvline(.5, color=C["ink"], ls="--", lw=1.3)
    ax.text(.505, -.85, "coin flip", fontsize=9, color=C["ink"], va="bottom")
    ax.set_yticks([]); ax.invert_yaxis()
    ax.set_ylim(len(rows) - .5, -.95)
    ax.set_xlim(0, .92)
    ax.set_xlabel("AUROC: chance of ranking a confirmed signal above an unconfirmed one")
    ax.grid(axis="y", alpha=0)
    ax.spines["left"].set_visible(False)
    ax.set_title("The ranking is not report volume wearing a hat", pad=12)
    save(fig, "slide_05_not_just_volume.png",
         "Lock-box 2022Q3-2023Q2, same single scoring run. Each row ranks the same 27,690 pairs by "
         "one thing only. Report volume on its own is a weak ranker and signal strength is no "
         "ranker at all; counting how many events a drug is flagged for ranks INVERSELY, well "
         "below the coin flip, which is why the model's use of context is not a proxy for either.")


design()
not_just_volume()
