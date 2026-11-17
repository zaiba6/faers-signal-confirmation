# Event-matcher recall — enriched estimate (2026-10-27)

Produced by `scripts/eval_event_recall.py` against the matcher at commit `1699ab8`.
Judgements: `references/recall_judged.csv`. Raw numbers: `references/recall_eval.json`.

## Why the first attempt failed

A uniform draw from the unmatched side of a 1,404,122-row candidate set found 1 true miss in 49
rows. Extrapolated over a stratum 200× larger, that gave recall 19% with a 95% interval of 4–55% —
too wide to quote.

## Design

Unmatched candidates were split by how many of the PT's content tokens (4+ letters, stop-words
removed) appear in the label text:

| Stratum | Rule | Size |
|---|---|---|
| matched | the matcher said yes | 6,868 |
| **near** | ≥ half the PT's content tokens present | 69,960 |
| **far** | some present, fewer than half | 47,189 |
| **none** | no content token present | 1,280,105 |

40 / 25 / 25 were sampled from near / far / none, adjudicated by reading the label text, and
reweighted by stratum size. The `none` stratum is not assumed empty — it is sampled, so the
assumption that a confirmation needs *some* shared vocabulary is measured rather than waived.

## Result

| Stratum | Judged | True confirmations | Rate | Implied misses | 95% CI on misses |
|---|---|---|---|---|---|
| near | 40 | 6 | 15.0% | 10,494 | 4,939 – 20,339 |
| far | 25 | 1 | 4.0% | 1,887 | 334 – 9,222 |
| none | 25 | 0 | 0% | 0 | 0 – 170,505 |

**Recall ≈ 32–34%**, depending on which precision is used for the true-positive count
(84% → 31.8%; 92% → 33.8%). 95% interval **3 – 55%**.

## What this does and does not settle

**Settled: the upper bound.** Recall is very unlikely to exceed ~55%. The matcher misses roughly
two-thirds of confirmations. `confirmed_event` is a lower bound, as documented.

**Settled: where the misses are.** 85% of estimated misses sit in `near` — cases where the event's
words *are* in the label text and the matcher still said no. That is a tractable engineering
problem, not a vocabulary problem.

**Not settled: the lower bound.** 0 of 25 in `none` cannot rule out a few percent of 1.28M rows.
More adjudication there, still finding nothing, would tighten it:

| `none` sample | Upper bound on its rate | Recall lower bound |
|---|---|---|
| 25 (current) | 13.3% | 3.1% |
| 100 | 3.7% | 7.6% |
| 300 | 1.3% | 12.1% |
| 1,000 | 0.4% | 15.5% |
| 3,000 | 0.1% | 16.8% |

Diminishing fast: `none` is 91% of the candidate set, so even 3,000 adjudications only lift the
lower bound to ~17%. Quote the point estimate with the upper bound, not the full interval.

## The six near-stratum misses, by cause

Each is a concrete matcher defect, not a vocabulary gap:

1. **Stop-word inside the term.** PT `OSTEONECROSIS OF JAW` vs label "Osteonecrosis of **the** Jaw"
   (SUTENT). Exact-phrase matching breaks on an inserted article.
2. **False population veto.** SYMTUZA / `AUTOIMMUNE HEPATITIS` — the phrase is present verbatim in
   "Autoimmune disorders (such as Graves' disease … and autoimmune hepatitis)", and the veto fired
   anyway. This one is a regression risk introduced by the population fix.
3. **Synonym tail.** `NEUROPSYCHIATRIC SYMPTOMS` vs "neuropsychiatric **events**" (SINGULAIR).
4. **Site subset.** `GASTRIC PERFORATION` vs "gastrointestinal perforation" (RINVOQ).
5. **Hierarchy.** `LUNG DISORDER` vs "interstitial lung disease" (FENOGLIDE) — the label names a
   child of the PT.
6. **Scattered phrase.** `INJECTION SITE EXTRAVASATION` vs "injection site recall reaction … at the
   site of previous extravasation" (TAXOTERE).

Causes 1 and 2 are straightforward fixes. 3–5 need MedDRA structure (synonym lists or a PT→HLT
rollup), which this project does not currently load.

The single `far` miss: LEVEMIR / `WRONG PRODUCT ADMINISTERED` vs "other insulins … accidentally
administered instead of LEVEMIR".

## Caveats

- One non-clinician adjudicator, judging from an evidence window rather than the whole change.
- Precision for the *current* unified matcher is unmeasured (sample 4 is pending), so the
  true-positive count is carried as a sensitivity range rather than a point.
- Stratum sizes are those of commit `1699ab8`. Spelling normalisation and the ingredient-matching
  fix will move the matched/unmatched boundary; `references/recall_judged.csv` keeps `drug_ai`,
  `pt_clean`, change date and section per row so the weights can be recomputed without
  re-adjudicating.

---

# Addendum — re-scored against the current matcher (2026-11-17)

`scripts/eval_event_recall_rescore.py`, raw numbers in `references/recall_eval_rescored.json`.
The 90 adjudications above were **not** redone: they are judgements about whether a label change
confirms an event, which is a property of the text and the PT, not of the matcher. What changed is
the matcher (decisions 99–101) and the cohort rebuild.

## Result

| scope | matched | near | far | none | est. TP | est. FN | **recall** | 95% CI |
|---|---|---|---|---|---|---|---|---|
| decision 42, Oct 2026 | 6,868 | 69,960 | 47,189 | 1,280,105 | 6,318 | 12,381 | **33.8%** | 3.1 – 54.5 |
| all in-window quarters | 9,182 | 78,820 | 54,103 | 1,485,845 | 8,447 | 13,987 | **37.7%** | 3.5 – 58.7 |
| pre-lock-box only | 8,540 | 72,896 | 49,737 | 1,359,837 | 7,856 | 14,568 | **35.0%** | 3.5 – 55.6 |

The candidate set is reported twice because it spans every in-window quarter, 2022Q3–2023Q2
included. Nothing here fits or scores a model, which is the footing decision 42 ran on, but the
pre-lock-box row is there for a reader who wants the stricter reading — and it is the row the
phase C sensitivity uses, since every fold tests pre-lock-box quarters.

## The part that matters

**Not one of the seven adjudicated misses was recovered.** `judged_yes_recovered` is 0 in both
scopes. All of the movement from 33.8% to 37.7% comes from the matched stratum growing, 6,868 →
9,182, which shrinks the pool the misses are extrapolated over — not from the matcher catching
anything it used to miss.

So the limitations line saying recall rose "by an unmeasured amount" after the salt-form and
false-veto fixes was right that it rose and wrong about why. **The six near-stratum defects listed
above are all still live**, including the two this write-up called straightforward:

1. `OSTEONECROSIS OF JAW` vs "Osteonecrosis of **the** Jaw" — an inserted article breaks the
   exact-phrase match.
2. SYMTUZA / `AUTOIMMUNE HEPATITIS` — the phrase is present verbatim and the population veto fires
   anyway.

**No precision was lost.** Zero judged `no` rows are matched by the current matcher, so none of the
changes since October bought recall by loosening the matcher.

## What is still not settled

The interval. `none` is still 91% of the candidate set and still 0 of 25, so the lower bound is
still ~3.5% and the sample-size table above still applies unchanged. Quote the point estimate with
the upper bound, not the interval.
