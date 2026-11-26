"""Sort the v2 recall worksheet so the rows that matter come first. Judges nothing.

Blanks the judgement column (decision 125 says it is the owner's), keeps the AI
first pass in claude_draft, and orders the 90 rows into five priority blocks.

A `none` row is worth about 31 `near` rows, because each one stands for 64,592
population rows against 2,069. So they go first, then id71, then the two drafted
`yes`, then the umbrella rows. Lock-box rows are flagged and sort last.
"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
F = ROOT / "references/recall_judged_v2.csv"
d = pd.read_csv(F, keep_default_na=False)
# Guard: this script moves `judgement` into `claude_draft`. Run on an already-prepared (or
# blinded) worksheet it would overwrite the drafts with blanks, so refuse unless there is
# something to move. Re-blind with blind_recall_review.py instead.
if (d.judgement.astype(str).str.strip() == "").all():
    raise SystemExit(f"{F.name}: `judgement` is already blank - nothing to move, and running "
                     "this would wipe the drafts. Use blind_recall_review.py --restore if you "
                     "want the draft columns back in the file.")

d["claude_draft"] = d.judgement
d["claude_draft_note"] = d.judge_note.str.replace(r"^claude draft:\s*", "", regex=True)
d["judgement"] = ""            # yours
d["judge_note"] = ""           # yours
d["lockbox_quarter"] = d.detection_quarter.between("2022Q3", "2023Q2").map({True: "YES", False: ""})
umb = d.claude_draft_note.str.lower().str.startswith("umbrella")


def block(r):
    if r.stratum == "none" and r.id != 71:
        return 1
    if r.id == 71:
        return 2
    if r.id in (26, 40):
        return 3
    if r.stratum == "near" and umb[r.name]:
        return 4
    return 5


LABEL = {1: "1 none-stratum (highest leverage: 64,592 population rows each)",
         2: "2 id71 - sole umbrella row in `none`; 77.6% of the strict+umbrella estimate",
         3: "3 the two drafted `yes` - strict recall rests entirely on these",
         4: "4 umbrella `near` rows - these decide strict vs strict+umbrella",
         5: "5 remainder - ~0.3-12pp each"}
d["priority"] = d.apply(block, axis=1)
d["priority_label"] = d.priority.map(LABEL)
d = d.sort_values(["priority", "lockbox_quarter", "stratum", "id"]).reset_index(drop=True)
d.insert(0, "review_order", range(1, len(d) + 1))

COLS = ["review_order", "priority", "priority_label", "lockbox_quarter", "id", "stratum",
        "tok_frac", "drug_name", "drug_ai", "pt_clean", "detection_quarter", "cd",
        "section_code", "is_stub", "evidence", "label_text",
        "claude_draft", "claude_draft_note", "judgement", "judge_note"]
d[COLS].to_csv(F, index=False)

print(f"{len(d)} rows -> {F.relative_to(ROOT)}")
print("\njudgement column is BLANK. Fill it with yes / no. judge_note is optional.\n")
print(d.groupby(["priority", "priority_label"]).size().to_string())
print(f"\nlock-box-quarter rows flagged: {int((d.lockbox_quarter == 'YES').sum())} "
      f"(sorted last within each block)")
print("\nfirst 10 to review:")
for t in d.head(10).itertuples():
    print(f"  {t.review_order:2d}. id{t.id:<3d} [{t.stratum:5s}] {t.drug_name} / {t.pt_clean}")
