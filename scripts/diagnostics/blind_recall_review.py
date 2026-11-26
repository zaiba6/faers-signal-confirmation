"""Hide the AI draft columns so the recall review is done blind.

    blind_recall_review.py            move the drafts out
    blind_recall_review.py --restore  put them back

Drafts go to references/recall_v2_ai_drafts.csv and recall_weighting.py merges
them back when it scores, so the comparison arm is unaffected. Refuses to run
once any judgement has been filled in.
"""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
F = ROOT / "references/recall_judged_v2.csv"
SIDE = ROOT / "references/recall_v2_ai_drafts.csv"
DRAFT_COLS = ["claude_draft", "claude_draft_note"]
restore = "--restore" in sys.argv

d = pd.read_csv(F, keep_default_na=False)
has = all(c in d.columns for c in DRAFT_COLS)

if restore:
    if has:
        sys.exit(f"{F.name} already carries the draft columns; nothing to restore.")
    if not SIDE.exists():
        sys.exit(f"missing {SIDE}; cannot restore.")
    s = pd.read_csv(SIDE, keep_default_na=False)
    d = d.merge(s, on="id", how="left", validate="one_to_one").fillna("")
    cols = list(d.columns)
    for c in DRAFT_COLS:                       # put them back in front of the owner's columns
        cols.remove(c)
    i = cols.index("judgement")
    d = d[cols[:i] + DRAFT_COLS + cols[i:]]
    d.to_csv(F, index=False)
    sys.exit(f"restored {DRAFT_COLS} into {F.relative_to(ROOT)}")

if not has:
    sys.exit(f"{F.name} is already blind (no draft columns). Nothing to do.")
filled = int((d.judgement.astype(str).str.strip() != "").sum())
if filled:
    sys.exit(f"REFUSING: {filled} judgement cells are already filled. Blinding now would be "
             "pointless and would hide the drafts you reviewed against. Finish, or clear them "
             "yourself first.")

d[["id"] + DRAFT_COLS].to_csv(SIDE, index=False)
d.drop(columns=DRAFT_COLS).to_csv(F, index=False)
print(f"blinded {F.relative_to(ROOT)}: {DRAFT_COLS} -> {SIDE.relative_to(ROOT)} ({len(d)} rows)")
print("the scorer merges them back on `id`; the claude_draft arm is unaffected.")
