"""Read-only synonym hand-check: for 30 random Y=1 rows, was the PT already on the PRE-detection
label under a different word? Prints the matched sentence so a human adjudicates, never the script."""
# ARCHIVED 2026-11-25. Moved out of scripts/ during the repo tidy-up; it is not part of
# rebuild.sh and nothing live imports it. Paths below were rewritten for the new depth so
# it still runs from the repo root. See README.md -> Archive.

import sys, json, re
from pathlib import Path
import duckdb
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import phase_b2_label_history as B

# Candidate synonyms / near-terms per sampled PT. Hand-written, deliberately OVER-broad: a false
# alarm costs one line of reading, a miss costs the whole check.
SYN = {
 "GANGRENE": ["gangren", "necrotizing fasciitis", "fournier", "necrosis", "tissue death"],
 "INJECTION SITE PAIN": ["injection site", "injection-site", "tenderness", "soreness", "discomfort at"],
 "CUTANEOUS VASCULITIS": ["vasculitis", "leukocytoclastic", "cutaneous vascul", "purpura"],
 "EOSINOPHILIA": ["eosinophil", "dress", "drug reaction with eosinophilia"],
 "HYPERKERATOSIS": ["keratosis", "keratoacanthoma", "hyperkerat", "skin thickening", "callus"],
 "CHOLECYSTECTOMY": ["cholecyst", "cholelith", "gallstone", "gallbladder", "biliary", "bile duct"],
 "RASH": ["rash", "eruption", "exanthem", "dermatitis", "skin reaction", "stevens-johnson"],
 "COMPULSIVE SHOPPING": ["compulsive", "impulse control", "gambling", "hypersexual", "binge eating", "urges", "spending"],
 "WOUND NECROSIS": ["wound", "necrosis", "impaired healing", "dehiscence", "delayed healing"],
 "PREGNANCY": ["pregnan", "fetal", "foetal", "embryo", "lactation", "teratogen", "in utero"],
 "INFESTATION": ["infestation", "parasit", "scabies", "lice", "helminth"],
 "CONJUNCTIVAL BLEB": ["bleb", "conjunctiv", "filtering"],
 "FANCONI SYNDROME": ["fanconi", "renal tubul", "proximal tubul", "tubulopathy", "glycosuria", "phosphaturia", "aminoaciduria"],
 "ERECTILE DYSFUNCTION": ["erectile", "impotence", "sexual dysfunction", "libido"],
 "MYOCLONUS": ["myoclon", "twitch", "jerk", "fasciculation"],
 "MOOD ALTERED": ["mood", "depress", "affect lability", "emotional", "dysphoria", "irritab"],
 "NECROSIS": ["necro", "gangren", "tissue death"],
 "MOVEMENT DISORDER": ["movement disorder", "dyskinesia", "extrapyramidal", "tremor", "akathisia", "dystonia", "parkinson"],
 "GAMMA-GLUTAMYLTRANSFERASE INCREASED": ["gamma-glutamyl", "gamma glutamyl", "ggt", "liver enzyme", "transaminase", "hepatic enzyme", "liver function test", "alt ", "ast "],
 "NEUTROPENIA": ["neutropen", "leukopen", "agranulocyt", "white blood cell", "granulocyt", "neutrophil", "wbc"],
 "AORTITIS": ["aortitis", "aort", "vasculitis", "large vessel", "arteritis"],
 "URTICARIA": ["urticaria", "hives", "angioedema", "hypersensitivity", "allergic", "anaphyla"],
 "PERFORATION": ["perforation", "perforat", "ulcer"],
 "BRONCHITIS": ["bronchitis", "respiratory tract infection", "upper respiratory", "pneumonia", "respiratory infection"],
 "THROAT IRRITATION": ["throat", "pharyn", "oropharyn", "cough", "laryn"],
 "TREMOR": ["tremor", "shaking", "shiver", "chills", "trembl"],
 "INSOMNIA": ["insomnia", "sleep", "sleeplessness"],
 "TUMOUR LYSIS SYNDROME": ["tumor lysis", "tumour lysis", "hyperuricemia", "uric acid"],
 "TOOTH EXTRACTION": ["tooth", "teeth", "dental", "caries", "osteonecrosis of the jaw"],
}

def sentences(t):
    t = re.sub(r"\s+", " ", t)
    return [s.strip() for s in re.split(r"(?<=[.;:])\s+|•", t) if s.strip()]

ct = duckdb.connect().execute(
    f"select * from read_parquet('{ROOT}/data/processed/confirmation_target.parquet') "
    "where confirmed_event_3y=1 and baseline_setid is not null").df()
s = ct.sample(30, random_state=2)

for i, r in enumerate(s.itertuples(), 1):
    f = B.SEC / f"{r.baseline_setid}_{int(r.baseline_version)}.json"
    secs = json.loads(f.read_text()) if f.exists() else {}
    terms = SYN[r.pt_clean]
    print(f"\n{'='*90}\n[{i}] {r.drug_ai}  |  PT = {r.pt_clean}  |  detected {r.detection_quarter}"
          f"  |  label v{int(r.baseline_version)}")
    any_hit = False
    for name, text in secs.items():
        low = text.lower()
        for sent in sentences(text):
            sl = sent.lower()
            hit = [t for t in terms if t in sl]
            if hit:
                any_hit = True
                print(f"  <{name}> [{','.join(hit)}] {sent[:260]}")
    if not any_hit:
        print("  -- no candidate term anywhere in the counted sections --")
