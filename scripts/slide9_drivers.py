"""Slide 9, "What drives predictions", rebuilt on grouped SHAP instead of coefficients.

Run: /usr/local/bin/python3 scripts/slide9_drivers.py
Out: figures/story/slide9_what_drives_predictions.png   (dark, for the deck)
     figures/story/slide9_what_drives_predictions_light.png

WHY THIS REPLACES THE COEFFICIENT VERSION. The earlier slide showed "top 5 standardized
coefficients". Three things were wrong with it: the numbers came from the superseded no-gap fit
rather than the pre-registered gapped model; they were not the five largest coefficients in any
window (chi2, ror_lcl, prr and ror dominate the table everywhere); and the per-feature directions
it narrated are not stable - ror_lcl is +2.48 on fold 1 and -5.07 on fold 2, and the fold 1 ~ fold
2 coefficient correlation is -0.49. Decisions 111 and 124 forbid reading that table as effect
sizes or quoting any individual disproportionality direction.

Grouped SHAP says the thing the slide was trying to say, and says it defensibly: the values are
EXACT for a linear model (phi_j = beta_j * (z_j - mean z_j)), groups are assigned on what each
feature MEASURES rather than on how it behaved, and context's dominance holds on all three
windows. Reads straight from references/phase_c_shap_confirmed_event_3y.json; computes nothing.
"""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
SHAP = json.loads((ROOT / "references/phase_c_shap_confirmed_event_3y.json").read_text())
FIG = ROOT / "figures/story"
FIG.mkdir(parents=True, exist_ok=True)

GROUPS = ["context", "disproportionality", "volume", "report quality"]
LABEL = {
    "context": "Context\nwhat else this drug and this\nevent are already flagged for",
    "disproportionality": "Disproportionality\nthe ROR / PRR statistics",
    "volume": "Volume\nreport counts and growth",
    "report quality": "Report quality\nwho reported, how serious",
}
WIN = ["Tested 2020", "Tested 2021", "Tested 2022 H1"]
shares = {g: [next(f for f in SHAP["folds"] if f["name"] == n)["groups"][g]["share_pct"]
              for n in ("fold1", "fold2", "fold3")] for g in GROUPS}

THEMES = {
    "dark": dict(bg="#1f1f1f", panel="#2a2a2a", ink="#f2f2f2", mute="#a8a8a8",
                 bars=["#7ea6d8", "#4a7ab5", "#2f5f8f"], accent="#e8b04b",
                 grid="#3a3a3a", suffix=""),
    "light": dict(bg="white", panel="#f4f6f8", ink="#1a1a1a", mute="#5a6570",
                  bars=["#9dbbdd", "#5b89bd", "#2f5f8f"], accent="#b5801f",
                  grid="#d8dde2", suffix="_light"),
}


def build(t):
    fig = plt.figure(figsize=(12.6, 7.4), facecolor=t["bg"])
    ax = fig.add_axes([0.30, 0.315, 0.655, 0.495])
    ax.set_facecolor(t["bg"])

    y = np.arange(len(GROUPS))[::-1]
    h = 0.24
    for i, (w, col) in enumerate(zip(WIN, t["bars"])):
        vals = [shares[g][i] for g in GROUPS]
        pos = y + (1 - i) * h
        ax.barh(pos, vals, height=h, color=col, label=w, zorder=3)
        for p, v in zip(pos, vals):
            ax.text(v + 1.1, p, f"{v:.0f}%", va="center", ha="left",
                    color=t["ink"], fontsize=10.5, zorder=4)

    ax.set_yticks(y)
    ax.set_yticklabels([LABEL[g] for g in GROUPS], fontsize=10.5, color=t["ink"],
                       linespacing=1.45)
    ax.tick_params(axis="y", length=0, pad=10)
    ax.tick_params(axis="x", colors=t["mute"], labelsize=9.5)
    ax.set_xlim(0, 72)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.xaxis.grid(True, color=t["grid"], lw=.8, zorder=0)
    ax.set_axisbelow(True)
    leg = ax.legend(loc="lower right", bbox_to_anchor=(1.0, 1.02), ncol=3, frameon=False,
                    fontsize=10, labelcolor=t["ink"], handlelength=1.1, columnspacing=1.6)
    leg.set_zorder(5)

    fig.text(0.055, 0.915, "What drives predictions", color=t["ink"], fontsize=27,
             fontweight="bold", va="top")
    fig.text(0.055, 0.858, "Share of the model's explanation by feature group, "
                           "on each held-out window", color=t["mute"], fontsize=13, va="top")

    # two takeaway panels, mirroring the deck's layout
    boxes = [
        (0.055, "Context dominates every window",
         "51% → 57% → 62% of the explanation, rising\n"
         "each time. The only group that is both\nlarge and stable."),
        (0.525, "Disproportionality fades",
         "24% → 7% → 5%. The strength of the\n"
         "signal that triggered detection is not\nwhat predicts FDA action."),
    ]
    for x0, title, body in boxes:
        fig.add_artist(FancyBboxPatch((x0, 0.035), 0.42, 0.185,
                                      boxstyle="round,pad=0.012,rounding_size=0.016",
                                      transform=fig.transFigure, facecolor=t["panel"],
                                      edgecolor="none", zorder=1))
        fig.text(x0 + 0.022, 0.188, title, color=t["ink"], fontsize=13.5,
                 fontweight="bold", va="top", zorder=2)
        fig.text(x0 + 0.022, 0.146, body, color=t["mute"], fontsize=10.8, va="top",
                 linespacing=1.5, zorder=2)

    fig.text(0.055, 0.012,
             "Exact Shapley values for the linear model, grouped by what each feature measures. "
             "Not coefficients: those are near-collinear and flip sign between windows, so no "
             "single feature's direction is quoted.",
             color=t["mute"], fontsize=8.6, va="bottom")

    out = FIG / f"slide9_what_drives_predictions{t['suffix']}.png"
    fig.savefig(out, dpi=200, facecolor=t["bg"], bbox_inches="tight", pad_inches=0.28)
    plt.close(fig)
    print("wrote", out.relative_to(ROOT))


for t in THEMES.values():
    build(t)
