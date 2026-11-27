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

Judgement columns are left blank. They are the author's (decision 125).
"""
import re
from pathlib import Path
import duckdb, pandas as pd
from datetime import date

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261127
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


def comps(s):
    """Ingredient tokens of a drug string, salts and combination parts split out."""
    return {c.strip() for c in re.split(r"[\\/;,]| AND ", str(s).upper()) if c.strip()}


def stem(term):
    """Longest word of the PT, trimmed, as a loose search stem (HAEMORRHAGE -> HAEMORRHAG)."""
    words = [w for w in re.findall(r"[A-Z]{4,}", term.upper())
             if w not in {"WITH", "FROM", "THAT", "THIS", "DRUG"}]
    w = max(words, key=len) if words else term.upper()
    return w[:-1] if len(w) > 6 and w.endswith(("S", "E", "Y")) else w


def window(text, term, n=260):
    """A readable slice of `text` around the first hit of `term` or its stem."""
    for probe in (term.upper(), stem(term)):
        i = text.upper().find(probe)
        if i >= 0:
            return "…" + re.sub(r"\s+", " ", text[max(0, i-n//2): i+n]).strip() + "…"
    return ""


rows = []
for p in pos.itertuples():
    want = comps(p.drug_ai)
    mine = chg[chg.apply(lambda r: bool(want & (comps(r.drug_name) | comps(r.active_ingredient))),
                         axis=1)]
    qend = f"{p.detection_quarter[:4]}-{3*int(p.detection_quarter[-1]):02d}-28"

    cdate = pd.Timestamp(p.confirm_date).strftime("%Y-%m-%d")
    conf = mine[mine.change_date_iso == cdate]
    conf = conf[conf.section_code == p.confirm_section] if len(conf) else conf
    ctext = conf.iloc[0].label_text if len(conf) else ""
    stub = bool(conf.iloc[0].is_stub) if len(conf) else None

    st = stem(p.pt_clean)
    prior = mine[(mine.change_date_iso < qend)
                 & (mine.label_text.str.upper().str.contains(re.escape(st), na=False))]
    prior = prior.sort_values("change_date_iso")

    rows.append(dict(
        drug=p.drug_ai, adverse_event=p.pt_clean, flagged=p.detection_quarter, reports=p.reports,
        confirm_date=cdate, confirm_section=p.confirm_section, confirm_is_stub=stub,
        search_stem=st,
        prior_mentions=len(prior),
        earliest_prior_date=prior.change_date_iso.iloc[0] if len(prior) else "",
        earliest_prior_section=prior.section_name.iloc[0] if len(prior) else "",
        earliest_prior_text=window(prior.label_text.iloc[0], p.pt_clean) if len(prior) else "",
        srlc_names_matched=" | ".join(sorted(set(mine.drug_name))[:4]),
        n_srlc_changes_for_drug=len(mine),
        confirm_evidence=window(ctext, p.pt_clean),
        confirm_text=re.sub(r"\s+", " ", ctext)[:6000],
        already_on_label_before=(""), change_added_it=(""), mapping_ok=(""),
        verdict=(""), note=(""),
    ))

d = pd.DataFrame(rows).sample(frac=1, random_state=SEED).reset_index(drop=True)
d.insert(0, "id", range(1, len(d) + 1))
out = ROOT / "references/positives_handcheck.csv"
d.to_csv(out, index=False)

print(f"wrote {out.relative_to(ROOT)}  ({len(d)} rows, seed {SEED}, no rank or score column)")
print(f"\n{int((d.prior_mentions > 0).sum())} of {len(d)} already have the event's word stem in "
      f"that drug's label history BEFORE the flag quarter — start with those.")
print(f"{int(d.confirm_is_stub.fillna(False).sum())} confirming changes are stubs with no text.")
print(f"{int((d.confirm_evidence == '').sum())} rows where the term is not findable in the "
      f"confirming section text.")
