"""Summarise the adjudicated 52-positive hand-check.

Run: /usr/local/bin/python3 scripts/diagnostics/handcheck_results.py
Out: references/handcheck_results.md

Two figures, never one (decision 142). The 52 are every positive in the lock-box
window, so each proportion is EXACT for that window; the Wilson interval is for
generalising beyond it and is labelled as such (decision 143).
"""
from pathlib import Path
import pandas as pd
from math import sqrt

ROOT = Path(__file__).resolve().parents[2]
d = pd.read_csv(ROOT / "references/positives_handcheck.csv")
assert d.verdict.notna().all(), "sheet is not fully adjudicated"


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


n = len(d)
rows = []
for name, mask, note in [
    ("Matcher precision", d.verdict == "real",
     "the match names a genuine adverse effect of the drug"),
    ("Baseline leakage", d.already_on_label_before == "yes",
     "the effect was already on the label before the flag quarter"),
    ("Change genuinely added it", d.change_added_it == "yes", ""),
    ("Drug mapping wrong", d.mapping_ok == "no", ""),
]:
    k = int(mask.sum())
    lo, hi = wilson(k, n)
    rows.append((name, k, n, k / n, lo, hi, note))

out = ["# The 52-positive hand-check", "",
       "Every positive in the lock-box window (2022Q3-2023Q2), adjudicated by the",
       "author under the decision 142 rule: a row is judged on whether the match is",
       "semantically valid, not on whether the labelling change was new.", "",
       "| Figure | Count | Share | 95% CI* |", "|---|---|---|---|"]
for name, k, nn, p, lo, hi, _ in rows:
    out.append(f"| {name} | {k}/{nn} | **{p:.1%}** | {lo:.1%} - {hi:.1%} |")
out += ["",
        "\\* The 52 are the whole population of lock-box positives, so each share is",
        "EXACT for that window. The interval applies only to generalising the matcher's",
        "behaviour to other windows (decision 143).", "",
        "## The four false positives", ""]
for r in d[d.verdict == "false_positive"].itertuples():
    out.append(f"- **{r.drug} + {r.adverse_event}** (id {r.id}) - {r.note}")
out += ["", "## Caveat on the leakage figure", "",
        "19.2% is a LOWER BOUND, not an estimate. Three of the ten (ids 6, 48, 49) were",
        "caught only by reading the confirming text and recognising an approval-era",
        "adverse reaction; nothing in the data flags them. SrLC stores label CHANGES,",
        "never the approval label, and the DailyMed baseline that was meant to cover",
        "that attaches one product per ingredient - a different product from the",
        "confirming one on 19 of the 52. There is no systematic way to count the rest."]
p = ROOT / "references/handcheck_results.md"
p.write_text("\n".join(out) + "\n")
print("\n".join(out[:14]))
print(f"\nwrote {p.relative_to(ROOT)}")
