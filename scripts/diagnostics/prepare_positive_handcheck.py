"""Build the hand-check worksheet for the 52 lock-box positives.

Run: /usr/local/bin/python3 scripts/diagnostics/prepare_positive_handcheck.py
Out: references/positives_handcheck.csv

Matcher RECALL has been estimated (decisions 125-134). Matcher PRECISION on the
outcome never has: decision 57's 90% came from a different sample. These 52 rows
are what Y is made of on the held-out window, so checking them is the cheapest
way to find out how much of it is real.

Three things make the worksheet usable without biasing it:

  * No rank, no score. Rows are shuffled on a fixed seed, so nothing on the page
    hints at what the model thought.
  * `prior_mentions` searches the drug's own SrLC history BEFORE the flag quarter
    for the event term and its word stem. A hit is direct evidence the effect was
    already on the label and the pair should never have entered the cohort - the
    failure mode the review raised, where the baseline filter and the outcome use
    the same lexical matcher, so a synonym miss passes as new.
  * `confirm_text` is the full section text of the change that scored the pair, so
    "did it add the effect, or just mention it" can be answered from the page.

Judgement columns are left blank. They are the author's (decision 125). A rebuild
keeps any judgement already entered, matched on `id`.

Two bugs in the first build (2026-11-26) are fixed here:

  * The drug matcher split on separators but not spaces, so LIDOCAINE
    HYDROCHLORIDE ANHYDROUS never matched LIDOCAINE and ten rows came out with no
    confirming text at all. Salt and hydrate words are now dropped, and the FDA
    four-letter biologic suffix (-VMJW) with them.
  * The evidence search used the MedDRA spelling. MedDRA is British (HAEMORRHAGE,
    HYPOCALCAEMIA) and FDA labels are American (hemorrhage, hypocalcemia), so the
    term was reported "not findable" on rows where it was plainly there. Every
    probe now gets an Americanised twin.
"""
import re
from pathlib import Path
import duckdb, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261127
OUT = ROOT / "references/positives_handcheck.csv"
JUDGEMENT = ["already_on_label_before", "change_added_it", "mapping_ok", "verdict", "note"]

# Dropped from a drug name after the first word: they name the salt, hydrate or
# counter-ion, not the ingredient. Kept when they lead, so POTASSIUM CHLORIDE
# still reduces to POTASSIUM rather than to nothing.
SALT = {
    "SODIUM", "DISODIUM", "POTASSIUM", "CALCIUM", "MAGNESIUM", "CHLORIDE", "HYDROCHLORIDE",
    "HYDROBROMIDE", "BROMIDE", "SULFATE", "SULPHATE", "PHOSPHATE", "NITRATE", "ACETATE",
    "CITRATE", "TARTRATE", "FUMARATE", "MALEATE", "MALATE", "OXALATE", "SUCCINATE",
    "ASPARTATE", "SACCHARATE", "MESYLATE", "BESYLATE", "TOSYLATE", "TROMETHAMINE",
    "PAMOATE", "STEARATE", "PALMITATE", "FUROATE", "PROPIONATE", "VALERATE", "DIPROPIONATE",
    "ANHYDROUS", "HYDRATE", "MONOHYDRATE", "DIHYDRATE", "TRIHYDRATE",
}
# Too generic to be evidence on their own: a hit on one of these says nothing.
STOP = {"WITH", "FROM", "THAT", "THIS", "DRUG", "SITE", "TEST", "CELL", "RATE", "TYPE",
        "SIGN", "CASE", "LIKE", "NEAR", "PART", "FORM", "LEVEL", "OTHER", "THERAPY"}


def comps(s):
    """Ingredient keys of a drug string: combination parts split out, salts dropped.

    LIDOCAINE HYDROCHLORIDE ANHYDROUS -> {LIDOCAINE}
    DARATUMUMAB\\HYALURONIDASE-FIHJ   -> {DARATUMUMAB, HYALURONIDASE}
    EMPAGLIFLOZIN\\LINAGLIPTIN        -> {EMPAGLIFLOZIN, LINAGLIPTIN}
    """
    out = set()
    for part in re.split(r"[\\/;,+]| AND ", str(s).upper()):
        part = re.sub(r"-[A-Z]{4}\b", "", part)          # FDA biologic suffix
        toks = re.findall(r"[A-Z][A-Z0-9]*", part)
        if not toks:
            continue
        toks = [toks[0]] + [t for t in toks[1:] if t not in SALT]
        out.add(" ".join(toks))
        if len(toks) == 1:
            out.add(toks[0])
    return {o for o in out if len(o) > 2}


def us(w):
    """MedDRA's British spelling in the American form FDA labels use."""
    for a, b in (("AE", "E"), ("OE", "E"), ("OUR", "OR"), ("SULPH", "SULF"), ("LEUC", "LEUK")):
        w = w.replace(a, b)
    return w


def trim(w):
    """Crude stem so HAEMORRHAGE also finds HAEMORRHAGIC."""
    return w[:-1] if len(w) > 6 and w.endswith(("S", "E", "Y")) else w


def probes(term):
    """Search probes for a PT, most specific first: whole phrase, then its words.

    Each gets an Americanised twin. Order matters - the caller records which probe
    hit, so a match found only on a short generic word is visible as weak evidence.
    """
    t = term.upper()
    words = sorted({w for w in re.findall(r"[A-Z]{4,}", t) if w not in STOP},
                   key=len, reverse=True)
    out = []
    for p in [t] + words:
        for v in (trim(p), trim(us(p))):
            if v and v not in out:
                out.append(v)
    return out


def window(text, term, n=260):
    """A readable slice of `text` around the first probe that hits. -> (text, probe)."""
    up = text.upper()
    for p in probes(term):
        i = up.find(p)
        if i >= 0:
            return "…" + re.sub(r"\s+", " ", text[max(0, i - n // 2): i + n]).strip() + "…", p
    return "", ""


con = duckdb.connect()
T = f"read_parquet('{ROOT}/data/processed/confirmation_target.parquet')"
S = f"read_parquet('{ROOT}/data/processed/labels/s2_label_changes.parquet')"

pos = con.execute(f"""
    select drug_ai, pt_clean, detection_quarter, a as reports,
           cast(first_confirm_date as date) as confirm_date,
           first_confirm_section as confirm_section
    from {T}
    where detection_quarter between '2022Q3' and '2023Q2' and confirmed_event_3y = 1""").df()
assert len(pos) == 52, f"expected 52 positives, got {len(pos)}"

chg = con.execute(f"""select drug_name, active_ingredient, change_date_iso, section_code,
                             section_name, label_text, is_stub from {S}""").df()
chg["label_text"] = chg.label_text.fillna("")
chg["match_keys"] = [comps(a) | comps(b) for a, b in zip(chg.drug_name, chg.active_ingredient)]

rows = []
for p in pos.itertuples():
    want = comps(p.drug_ai)
    broad = chg[[bool(want & k) for k in chg["match_keys"]]]

    # A combination product matching on ANY ingredient drags in unrelated products:
    # DARATUMUMAB\HYALURONIDASE catches AMPHADASE and HERCEPTIN HYLECTA, which are
    # hyaluronidase but not daratumumab, and their label history is not this drug's.
    # Evidence columns use the lead ingredient only; the strays are reported beside
    # them so the drug mapping can still be judged.
    lead = comps(re.split(r"[\\/;,+]| AND ", str(p.drug_ai).upper())[0])
    mine = chg[[bool(lead & k) for k in chg["match_keys"]]]
    stray = sorted(set(broad.drug_name) - set(mine.drug_name))
    qend = f"{p.detection_quarter[:4]}-{3 * int(p.detection_quarter[-1]):02d}-28"

    pr = probes(p.pt_clean)
    cdate = pd.Timestamp(p.confirm_date).strftime("%Y-%m-%d")
    conf = mine[mine.change_date_iso == cdate]
    conf = conf[conf.section_code == p.confirm_section] if len(conf) else conf

    # One drug can have several products revised on the same day in the same section:
    # cabotegravir has both VOCABRIA and CABENUVA KIT, and only CABENUVA KIT carries
    # the abscess wording. Taking whichever came first showed the wrong product's text
    # and made a scored pair look unsupported. Show the row the term is actually in -
    # that is the one the pipeline scored - and say how many others were on offer.
    if len(conf) > 1:
        order = conf.label_text.str.upper().apply(lambda t: any(x in t for x in pr))
        conf = conf.assign(_hit=order).sort_values("_hit", ascending=False)
    ctext = conf.iloc[0].label_text if len(conf) else ""
    stub = bool(conf.iloc[0].is_stub) if len(conf) else None

    # Any probe for the event, anywhere in this drug's label history before the flag.
    hit = mine.label_text.str.upper().apply(lambda t: any(x in t for x in pr))
    prior = mine[(mine.change_date_iso < qend) & hit].sort_values("change_date_iso")

    # Which probe found it matters as much as whether one did. SUBSTANCE USE DISORDER
    # hits "Nervous System Disorders" on the bare word DISORDER, which is not a prior
    # mention of anything. Record the probe so a generic hit can be dismissed on sight
    # instead of being read out of the full text.
    pp = ""
    if len(prior):
        up = prior.label_text.iloc[0].upper()
        pp = next((x for x in pr if x in up), "")

    ev, ev_probe = window(ctext, p.pt_clean)
    rows.append(dict(
        drug=p.drug_ai, adverse_event=p.pt_clean, flagged=p.detection_quarter, reports=p.reports,
        confirm_date=cdate, confirm_section=p.confirm_section, confirm_is_stub=stub,
        confirm_product=conf.iloc[0].drug_name if len(conf) else "",
        n_candidate_changes=len(conf),
        search_probes=" | ".join(pr[:6]),
        prior_mentions=len(prior),
        prior_probe=pp,
        earliest_prior_date=prior.change_date_iso.iloc[0] if len(prior) else "",
        earliest_prior_section=prior.section_name.iloc[0] if len(prior) else "",
        earliest_prior_text=window(prior.label_text.iloc[0], p.pt_clean)[0] if len(prior) else "",
        srlc_names_matched=" | ".join(sorted(set(mine.drug_name))[:4]),
        n_srlc_changes_for_drug=len(mine),
        srlc_names_other_ingredient=" | ".join(stray[:4]),
        evidence_probe=ev_probe,
        confirm_evidence=ev,
        confirm_text=re.sub(r"\s+", " ", ctext)[:6000],
        **{c: "" for c in JUDGEMENT},
    ))

d = pd.DataFrame(rows).sample(frac=1, random_state=SEED).reset_index(drop=True)
d.insert(0, "id", range(1, len(d) + 1))

# Keep anything already adjudicated. Ids are stable because the seed and the row
# order out of the query are, but the key is checked before any value is carried.
if OUT.exists():
    old = pd.read_csv(OUT)
    if {"id", "drug", "adverse_event"} <= set(old.columns):
        k = old.set_index("id")
        same = [i for i in d.id
                if i in k.index
                and k.loc[i, "drug"] == d.loc[d.id == i, "drug"].iloc[0]
                and k.loc[i, "adverse_event"] == d.loc[d.id == i, "adverse_event"].iloc[0]]
        kept = 0
        for c in JUDGEMENT:
            if c in old.columns:
                for i in same:
                    v = k.loc[i, c]
                    if pd.notna(v) and str(v).strip():
                        d.loc[d.id == i, c] = v
                        kept += 1
        if kept:
            print(f"carried {kept} judgement cells over from the previous worksheet")

d.to_csv(OUT, index=False)

print(f"wrote {OUT.relative_to(ROOT)}  ({len(d)} rows, seed {SEED}, no rank or score column)")
print(f"\n{int((d.prior_mentions > 0).sum())} of {len(d)} already have the event in that drug's "
      f"label history BEFORE the flag quarter — start with those.")
print(f"{int(d.confirm_is_stub.fillna(False).sum())} confirming changes are stubs with no text.")
print(f"{int((d.confirm_text.fillna('') == '').sum())} rows where the confirming change could not "
      f"be located in the label file at all.")
print(f"{int(((d.confirm_text.fillna('') != '') & (d.confirm_evidence == '')).sum())} rows where "
      f"the change was found but the event term is not in it.")
