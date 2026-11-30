"""How many confirmations does the -ISE / -OUR spelling gap cost?

Replicates build_confirmation_target's own join on the affected PTs only, scoring
each candidate label change twice: with the shipped SPELLING table, and with the
two missing rule families added. The difference is the cost.
"""
import sys, re
sys.path.insert(0, "/Users/zaiba/Developer/faers-signal-confirmation/scripts")
import duckdb, pandas as pd
import event_match as em
from build_confirmation_target import map_drugs

R = "/Users/zaiba/Developer/faers-signal-confirmation"
con = duckdb.connect()
changes, _ = map_drugs(con)
con.register("ch", changes)

T = f"read_parquet('{R}/data/processed/confirmation_target.parquet')"
pairs = con.execute(f"""select drug_ai, pt_clean, detection_quarter, confirmed_event_3y
                        from {T}""").df()

LACK = [(r'ISATION\b','IZATION'),(r'ISED\b','IZED'),(r'ISING\b','IZING'),(r'ISE\b','IZE'),
        (r'COLOUR','COLOR'),(r'ODOUR','ODOR'),(r'BEHAVIOUR','BEHAVIOR'),(r'HUMOUR','HUMOR'),
        (r'VAPOUR','VAPOR'),(r'LABOUR','LABOR'),(r'YSED\b','YZED'),(r'YSE\b','YZE')]
def us(t):
    for a, b in LACK: t = re.sub(a, b, t)
    return t

affected = {p for p in pairs.pt_clean.unique() if us(str(p).upper()) != str(p).upper()}
sub = pairs[pairs.pt_clean.isin(affected)].reset_index(drop=True)
print(f"affected PTs {len(affected)}, rows {len(sub)}, already confirmed {int(sub.confirmed_event_3y.sum())}")

sub["detect_dt"] = pd.to_datetime(
    sub.detection_quarter.str[:4] + "-" + (3*sub.detection_quarter.str[-1].astype(int)).map("{:02d}".format) + "-28")
con.register("pr", sub)
j = con.execute("""
    select pr.rowid_ rid, ch.change_date_iso::date cd, ch.section_code,
           lower(ch.label_text) txt, lower(pr.pt_clean) pt, pr.detect_dt
    from (select *, row_number() over () - 1 as rowid_ from pr) pr
    join ch on ch.drug_ai = pr.drug_ai and ch.is_risk
    where ch.change_date_iso::date > pr.detect_dt
      and ch.change_date_iso::date <= pr.detect_dt + interval '3 years'""").df()
j["cd"] = pd.to_datetime(j.cd)
j = j[(j.cd - j.detect_dt).dt.days / 365.25 <= 3]
print(f"candidate (pair, change) rows to score: {len(j)}")

def score(label):
    rxs = {t: em.pt_regex(t) for t in j.pt.unique()}
    ev = [em.event_match(x, p, rxs[p], sc)[0] for x, p, sc in zip(j.txt, j.pt, j.section_code)]
    hit = set(j.rid[pd.Series(ev, index=j.index)])
    print(f"  {label}: {len(hit)} of {len(sub)} rows confirmed")
    return hit

print("scoring...")
base = score("shipped SPELLING table")

EXTRA = [("isation","i[sz]ation"),("ising","i[sz]ing"),("ised","i[sz]ed"),("ise","i[sz]e"),
         ("behaviour","behaviou?r"),("colour","colou?r"),("odour","odou?r"),("humour","humou?r"),
         ("vapour","vapou?r"),("labour","labou?r"),("ysed","y[sz]ed"),("yse","y[sz]e")]
em.SPELLING = EXTRA + em.SPELLING          # word-level rules before the ae/oe digraphs
ext = score("with -ISE / -OUR added")

new = ext - base
print(f"\nNEWLY CONFIRMED: {len(new)} rows")
if new:
    n = sub.loc[sorted(new), ["drug_ai", "pt_clean", "detection_quarter", "confirmed_event_3y"]]
    print(f"  of which already confirmed by some other change: {int(n.confirmed_event_3y.sum())}")
    print(f"  GENUINELY NEW positives: {int((n.confirmed_event_3y == 0).sum())}")
    print()
    print(n[n.confirmed_event_3y == 0].head(25).to_string(index=False))
