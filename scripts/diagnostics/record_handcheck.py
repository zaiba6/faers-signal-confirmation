"""Write the author's verdicts into the hand-check worksheet.

Run:  /usr/local/bin/python3 scripts/diagnostics/record_handcheck.py verdicts.txt
      ... < verdicts.txt     (reads stdin when no file is given)

One row per line, pipe-separated, blank fields allowed:

    id | verdict | already_on_label_before | change_added_it | mapping_ok | note

    24 | false_positive | yes | no  | yes | matched "type 1 diabetes mellitus", the population
    36 | real           | no  | yes | yes |

verdict is real / false_positive / unsure. The other three are yes / no / unsure.

Judgements are the author's (decision 125). This script only transcribes them:
it does not infer a verdict from the other columns, and it refuses a row whose
id it cannot find. Existing values are overwritten only for the ids named, so
the file can be filled in over several sittings.
"""
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SHEET = ROOT / "references/positives_handcheck.csv"
COLS = ["verdict", "already_on_label_before", "change_added_it", "mapping_ok", "note"]
VERDICTS = {"real", "false_positive", "unsure"}
YN = {"yes", "no", "unsure", ""}

src = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else sys.stdin.read()
d = pd.read_csv(SHEET)
for _c in COLS:                                  # blank columns load as float64
    d[_c] = d[_c].astype("object")

updates, errors = {}, []
for ln, line in enumerate(src.splitlines(), 1):
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    f = [x.strip() for x in line.split("|")]
    if len(f) < 2:
        errors.append(f"line {ln}: need at least 'id | verdict'"); continue
    f += [""] * (6 - len(f))
    rid, verdict, prior, added, mapping, note = f[:6]
    if not rid.isdigit() or int(rid) not in set(d.id):
        errors.append(f"line {ln}: no row with id {rid!r}"); continue
    if verdict.lower() not in VERDICTS:
        errors.append(f"line {ln}: verdict {verdict!r} is not one of {sorted(VERDICTS)}"); continue
    for name, v in (("already_on_label_before", prior), ("change_added_it", added),
                    ("mapping_ok", mapping)):
        if v.lower() not in YN:
            errors.append(f"line {ln}: {name} {v!r} is not yes/no/unsure"); break
    else:
        updates[int(rid)] = [verdict.lower(), prior.lower(), added.lower(), mapping.lower(), note]

if errors:
    print("NOTHING WRITTEN. Fix these first:", file=sys.stderr)
    for e in errors:
        print("  " + e, file=sys.stderr)
    sys.exit(1)

for rid, vals in updates.items():
    for c, v in zip(COLS, vals):
        d.loc[d.id == rid, c] = v
d.to_csv(SHEET, index=False)

done = int(d.verdict.notna().sum())
print(f"recorded {len(updates)} row(s): {', '.join(str(i) for i in sorted(updates))}")
print(f"{done} of {len(d)} adjudicated, {len(d) - done} to go")
if done:
    print()
    print(d[d.verdict.notna()].verdict.value_counts().to_string())
