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
SHORT = {"context": "Context", "disproportionality": "Disproportionality",
         "volume": "Volume", "report quality": "Report quality"}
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
    """One bar per group. Length is the mean across the three windows; the spread is stated
    beside it rather than drawn, because four groups x three windows is twelve bars and a slide
    can carry four. Nothing is averaged away silently - the range is on the slide."""
    fig = plt.figure(figsize=(12.0, 6.4), facecolor=t["bg"])
    ax = fig.add_axes([0.27, 0.30, 0.66, 0.46])
    ax.set_facecolor(t["bg"])

    order = sorted(GROUPS, key=lambda g: -np.mean(shares[g]))
    y = np.arange(len(order))[::-1]
    for yi, g in zip(y, order):
        v = shares[g]
        m = float(np.mean(v))
        col = t["accent"] if g == "context" else t["bars"][1]
        ax.barh(yi, m, height=.52, color=col, zorder=3)
        ax.text(m + 1.3, yi + .10, f"{m:.0f}%", va="center", ha="left",
                color=t["ink"], fontsize=15, fontweight="bold", zorder=4)
        ax.text(m + 1.3, yi - .20, f"{min(v):.0f}\u2013{max(v):.0f} across windows",
                va="center", ha="left", color=t["mute"], fontsize=9.5, zorder=4)

    ax.set_yticks(y)
    ax.set_yticklabels([SHORT[g] for g in order], fontsize=13, color=t["ink"])
    ax.tick_params(axis="y", length=0, pad=12)
    ax.set_xticks([]); ax.set_xlim(0, 80)
    for sp in ax.spines.values():
        sp.set_visible(False)

    fig.text(0.055, 0.93, "What drives predictions", color=t["ink"], fontsize=28,
             fontweight="bold", va="top")
    fig.text(0.055, 0.862, "Share of the model's explanation, averaged over three held-out windows",
             color=t["mute"], fontsize=13.5, va="top")

    fig.text(0.055, 0.175, "The strength of the signal that triggered detection is "
                           "not what predicts FDA action.",
             color=t["ink"], fontsize=15, va="top")
    fig.text(0.055, 0.112, "The model leans on context \u2014 what else this drug and this event "
                           "are already flagged for.",
             color=t["mute"], fontsize=13, va="top")

    fig.text(0.055, 0.025,
             "Exact Shapley values, grouped by what each feature measures. Context leads on all "
             "three windows; the percentages themselves move, so the ranges are shown.",
             color=t["mute"], fontsize=8.8, va="bottom")

    out = FIG / f"slide9_what_drives_predictions{t['suffix']}.png"
    fig.savefig(out, dpi=200, facecolor=t["bg"], bbox_inches="tight", pad_inches=0.3)
    plt.close(fig)
    print("wrote", out.relative_to(ROOT))


for t in THEMES.values():
    build(t)
