"""Draw a blinded 20-row spot-check from the AI-judged recall worksheet.

Run: /usr/local/bin/python3 scripts/diagnostics/prepare_recall_spotcheck.py
Out: references/recall_spotcheck.csv

Decision 130 left "Author spot-checked rows: ___" blank, so every recall number
carries `ai_judged`. This draws the 20 rows where the author's time buys the most.

NOT A RANDOM SAMPLE, on purpose. The worksheet's `near` stratum (token overlap
>= 0.5) holds both `yes` rows and 10 of the 12 `umbrella` rows; `far` and `none`
are 46 rows of almost pure `no`. So the draw is purposive:

  * BOTH `yes` rows - they are the entire numerator of the 66.7% strict figure,
    and overturning either moves it by tens of points.
  * 6 `umbrella` rows - the 8.4% arm rests on these.
  * 12 `no` rows, weighted to `near` - the only place a MISSED confirmation can
    hide. If the author finds a `yes` here, recall falls.

Agreement must therefore be reported per group, never pooled: a purposive sample
has no single meaningful agreement rate.

BLINDED. The AI's judgement and note are withheld from the output file. They stay
in recall_judged_v2.csv and are joined back only at scoring time, so the author's
call is independent of the pass it is checking.
"""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261201
src = pd.read_csv(ROOT / "references/recall_judged_v2.csv")
j = src[src.judgement.notna() & (src.lockbox_quarter != True)]

picks = []
picks.append(j[j.judgement == "yes"])                                   # both
picks.append(j[(j.judgement == "umbrella") & (j.stratum == "near")]
             .sample(6, random_state=SEED))
picks.append(j[(j.judgement == "no") & (j.stratum == "near")]
             .sample(8, random_state=SEED))
picks.append(j[(j.judgement == "no") & (j.stratum == "far")]
             .sample(2, random_state=SEED))
picks.append(j[(j.judgement == "no") & (j.stratum == "none")]
             .sample(2, random_state=SEED))
s = pd.concat(picks)
assert len(s) == 20 and s.id.is_unique

# Shuffle so position carries no hint of which group a row came from, and drop
# every column that would reveal the pass being checked.
s = s.sample(frac=1, random_state=SEED).reset_index(drop=True)
out = s[["id", "drug_name", "pt_clean", "detection_quarter", "cd", "section_code",
         "is_stub", "tok_frac", "evidence", "label_text"]].copy()
out.insert(0, "n", range(1, 21))
out["author_judgement"] = ""
out["author_note"] = ""
p = ROOT / "references/recall_spotcheck.csv"
out.to_csv(p, index=False)

print(f"wrote {p.relative_to(ROOT)}  (20 rows, blinded, seed {SEED})")
print(f"  hidden group sizes - yes {int((s.judgement=='yes').sum())}, "
      f"umbrella {int((s.judgement=='umbrella').sum())}, no {int((s.judgement=='no').sum())}")
print(f"  strata - {dict(s.stratum.value_counts())}")
print(f"  label_text length: median {int(s.label_text.str.len().median())}, "
      f"max {int(s.label_text.str.len().max())} chars")
