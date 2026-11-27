# Review checks

Lock-box 27,690 rows, 52 positives, base rate 0.1878%.

## 1. Is an empty top 100 evidence of failure?

| true lift | expected hits in top 100 | P(zero) |
|---|---|---|
| 1x | 0.19 | 0.83 |
| 3x | 0.56 | 0.57 |
| 5x | 0.94 | 0.39 |
| 7.5x | 1.41 | 0.24 |

At the lift this model actually shows, seeing zero in the top 100 has probability around 0.4. It is not a verdict.

## 2. Recall at k, against random

| top k | found | random expects | lift | recall |
|---|---|---|---|---|
| 100 | 0 | 0.19 | 0.0x | 0% |
| 250 | 4 | 0.47 | 8.5x | 8% |
| 500 | 7 | 0.94 | 7.5x | 13% |
| 1,000 | 13 | 1.88 | 6.9x | 25% |
| 2,000 | 18 | 3.76 | 4.8x | 35% |
| 5,000 | 28 | 9.39 | 3.0x | 54% |

## 3. Per-quarter, as a reviewer would work

| quarter | flagged | confirmed | found in that quarter's top 100 |
|---|---|---|---|
| 2022Q3 | 6,689 | 8 | 3 |
| 2022Q4 | 7,165 | 15 | 0 |
| 2023Q1 | 6,772 | 17 | 2 |
| 2023Q2 | 7,064 | 12 | 1 |

100 a quarter for four quarters = 6 of 52 found; the pooled top 400 finds 6. The pooled framing understates what a reviewer would get.

## 4. Is the ranking just report volume?

| ranking | AUROC | lift | top 500 | top 1000 |
|---|---|---|---|---|
| the model | 0.780 | 4.54 | 7 | 13 |
| reports only | 0.568 | 1.96 | 3 | 6 |
| signal strength only | 0.477 | 3.00 | 1 | 1 |
| events flagged for the drug | 0.277 | 0.64 | 0 | 0 |

Volume alone does not reproduce the model. The claim survives.

## 5. Ineligible and duplicated rows in the denominator

- **Ranitidine**: 26 rows, 0 confirmed, best rank 31, **12 of the top 100**. Withdrawn from the US market in April 2020, so a label change is impossible. Dropping them moves the first confirmed pair from rank 112 to 99.
- **Non-ADR terms**: 171 rows (0.62%), 0 confirmed, 13 in the top 500.
- **Salt-form splits**: 161 pairs appear under more than one salt of the same single ingredient, adding 162 duplicate rows.

## 6. The already-labelled filter

Across the whole cohort: 241,427 rows, 241,427 have a baseline label, **0 have a baseline section**, **0 are flagged already_labelled**.

So survivors are all 'not already labelled' by construction - the filter ran at build time and removed the rest. The review's point stands anyway: that filter uses the SAME lexical matcher as the outcome. A label saying 'sedation' where the term is 'somnolence' passes the filter as new, and a later revision using the term then scores as a confirmation. Matcher misses therefore contaminate both sides of Y.


## 7. Follow-up: is it picking drugs or pairs?

The review was right that I misread the drug-level baseline. "Events flagged for the
drug" scored AUROC 0.277, which inverted is **0.723** — drugs flagged for fewer events
get confirmed more often. That is a strong drug-level signal, not "nowhere near".

Two checks settle what it means:

| ranking | AUROC |
|---|---|
| the model, pooled | 0.780 |
| fewer events flagged for the drug | 0.723 |
| the drug's historical label-change rate, pre-lock-box | **0.525** |
| **the model, within drug** | **0.769** |

The historical-rate baseline the review asked for does not work: 0.525, essentially
chance. And within-drug AUROC is 0.769 against a pooled 0.780 — if the model were
mostly picking drugs, this would collapse toward 0.5, and it does not. The pair-level
claim survives.

The caveat is size: only 47 drugs have both a positive and a negative, giving 1,263
comparable within-drug pairs. It is the right test and it is a small one.
