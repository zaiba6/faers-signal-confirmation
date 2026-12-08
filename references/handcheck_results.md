# The 52-positive hand-check

Every positive in the lock-box window (2022Q3-2023Q2), adjudicated by the
author under the decision 142 rule: a row is judged on whether the match is
semantically valid, not on whether the labelling change was new.

| Figure | Count | Share | 95% CI* |
|---|---|---|---|
| Matcher precision | 48/52 | **92.3%** | 81.8% - 97.0% |
| Baseline leakage | 10/52 | **19.2%** | 10.8% - 31.9% |
| Change genuinely added it | 40/52 | **76.9%** | 63.9% - 86.3% |
| Drug mapping wrong | 4/52 | **7.7%** | 3.0% - 18.2% |

\* The 52 are the whole population of lock-box positives, so each share is
EXACT for that window. The interval applies only to generalising the matcher's
behaviour to other windows (decision 143).

## Two splits that are easy to conflate

The table above is computed on all 52. "Change genuinely added it" (40) and
"Baseline leakage" (10) are SEPARATE columns of the worksheet, not complements,
and neither is restricted to the real matches:

| | count |
|---|---|
| Real match AND the change added the effect | 38 |
| Real match, change did not add it, effect already on the label | 8 |
| Real match, change did not add it, effect not previously on the label (ids 3, 9) | 2 |
| False positive | 4 |

So 40/52 counts two false-positive rows whose change did add *something*, and
the 10-row leakage figure counts two false positives as well. On the real
matches alone the split is 38 + 10. Quoting "38" and "40/52" side by side is
not a contradiction, but either one needs its base stated.

## The four false positives

- **TALAZOPARIB TOSYLATE + TRANSFUSION** (id 2) - Author: transfusion is a PROCEDURE triggered by anaemia, not an adverse event. Same bucket as stem cell transplant in id 10.
- **DARATUMUMAB\HYALURONIDASE-FIHJ + STEM CELL TRANSPLANT** (id 10) - PT matched the trial-population heading "Eligible for Autologous Stem Cell Transplant". Author marked mapping yes with a caveat: the hyaluronidase component also pulls in AMPHADASE / HERCEPTIN HYLECTA / OCREVUS ZUNOVO / OPDIVO QVANTIG, excluded from the evidence columns.
- **EMPAGLIFLOZIN + DIABETES MELLITUS** (id 24) - PT matched inside "Patients with Type 1 Diabetes Mellitus", the population of the ketoacidosis warning. 41 prior mentions; diabetes is the indication.
- **EMPAGLIFLOZIN\LINAGLIPTIN + DIABETIC FOOT** (id 30) - Failed on mapping. Diabetic foot appears as a precipitating condition and as baseline history for the amputation risk, not as the adverse event.

## Caveat on the leakage figure

19.2% is a LOWER BOUND, not an estimate. Three of the ten (ids 6, 48, 49) were
caught only by reading the confirming text and recognising an approval-era
adverse reaction; nothing in the data flags them. SrLC stores label CHANGES,
never the approval label, and the DailyMed baseline that was meant to cover
that attaches one product per ingredient - a different product from the
confirming one on 19 of the 52. There is no systematic way to count the rest.
