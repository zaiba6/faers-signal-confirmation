"""Phase 1b: strip the AI first pass out of the worksheet so the review is blind.

Run:  /usr/local/bin/python3 scripts/diagnostics/blind_recall_review.py            # blind it
      /usr/local/bin/python3 scripts/diagnostics/blind_recall_review.py --restore  # put it back

WHY. Decision 125 wants the owner's judgements to be independent of the AI pass. Leaving
`claude_draft` beside the empty `judgement` column is faster to review but anchors the reviewer,
and an anchored review is not the independent one the decision is asking for.

Nothing is thrown away: the drafts move to references/recall_v2_ai_drafts.csv, keyed on `id`, and
scripts/diagnostics/recall_weighting.py merges them back at scoring time, so the `claude_draft`
arm and the you-vs-draft disagreement count survive blinding untouched.

Row order, priority blocks and lock-box flags are left exactly as prepare_recall_review.py set them.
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
