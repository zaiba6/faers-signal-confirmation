"""MEASUREMENT ONLY (writes nothing to the repo). How many Y=1 rows would read as already-labelled
if the baseline matcher tolerated string-form variants of the SAME word? Three relaxations, each
measured on its own and together:

  A  possessive        "Fanconi's Syndrome"            vs PT  FANCONI SYNDROME
  B  token separator   hyphen / space interchangeable  between PT words
  C  compound split    "gamma-glutamyl transferase"    vs PT  GAMMA-GLUTAMYLTRANSFERASE
                       (optional separator inside any token longer than 10 characters)

None of these is synonymy. Each is the same word written differently.
"""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys, json, re
from pathlib import Path
import duckdb
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import phase_b2_label_history as B
import event_match as EM

POSS, SEP = r"(?:['’]s)?", r"[\s\-]?"
LONG = 10


def _split_tokens(body):
    """Body is a regex; split on literal spaces that sit between word characters."""
    return re.split(r"\\?\s+", body)


def _loosen_token(tok):
    """Insert an optional separator between plain letters of a long literal run."""
    if len(re.sub(r"[^A-Za-z]", "", tok)) <= LONG:
        return tok
    out, i = [], 0
    while i < len(tok):
        c = tok[i]
        out.append(c)
        if c.isalpha() and i + 1 < len(tok) and tok[i + 1].isalpha():
            out.append(r"[ \-]?")
        i += 1
    return "".join(out)


def relaxed(pt, modes):
    p = EM.pt_regex(pt).pattern
    assert p.startswith(r"\b") and p.endswith(r"\b")
    toks = _split_tokens(p[2:-2])
    if "C" in modes:
        toks = [_loosen_token(t) for t in toks]
    if "B" in modes:
        toks = [t.replace(r"\-", SEP).replace("-", SEP) for t in toks]
    glue = (POSS if "A" in modes else "") + (r"[ \-]+" if "B" in modes else r"\ ")
    return re.compile(r"\b" + glue.join(toks) + r"\b", re.I)


ct = duckdb.connect().execute(
    f"select * from read_parquet('{ROOT}/data/processed/confirmation_target.parquet') "
    "where confirmed_event_3y=1 and baseline_setid is not null").df()

MODES = ["A", "B", "C", "ABC"]
flips = {m: [] for m in MODES}
notext = 0
cache = {}
for r in ct.itertuples():
    f = B.SEC / f"{r.baseline_setid}_{int(r.baseline_version)}.json"
    if not f.exists():
        notext += 1
        continue
    secs = json.loads(f.read_text())
    for mode in MODES:
        key = (r.pt_clean, mode)
        if key not in cache:
            cache[key] = relaxed(r.pt_clean, mode)
        rx = cache[key]
        for name, text in secs.items():
            ok, why = EM.event_match(text, r.pt_clean, rx, B.SECTION_CODE.get(name, ""))
            if ok:
                flips[mode].append((r.drug_ai, r.pt_clean, r.detection_quarter, name, why))
                break

n = len(ct) - notext
print(f"Y=1 rows with baseline text: {n}   (missing text: {notext})\n")
for mode in MODES:
    k = len(flips[mode])
    print(f"  {mode:4} -> {k:3} positives would read as already-labelled  ({100*k/n:.2f}%)")
print("\n--- distinct PTs flipped under ABC ---")
seen = {}
for d, pt, q, sec, why in flips["ABC"]:
    seen.setdefault(pt, []).append(d)
for pt, ds in sorted(seen.items(), key=lambda x: -len(x[1]))[:40]:
    print(f"  {len(ds):3}x  {pt:46} e.g. {ds[0][:34]}")
