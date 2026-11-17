# Synonym hand-check on the label matcher

**Question.** For a row the pipeline calls Y = 1, was the event *already* on the pre-detection
label under a different word — "impotence" for ERECTILE DYSFUNCTION, "anorexia" for DECREASED
APPETITE? If so the pair should never have entered the cohort at all, and it inflates both the
denominator and the positive count.

**Method.** 30 rows drawn at random (seed 2) from the 966 Y = 1 rows, all of which have a cached
pre-detection label. For each row the label's counted sections (boxed warning, contraindications,
warnings and precautions, adverse reactions) were searched for a hand-written, deliberately
over-broad list of near-terms for that PT, and every matching sentence was read and adjudicated.
Scripts: `scripts/synonym_handcheck_sample.py`; raw evidence in
`results/synonym_handcheck_evidence.txt`.

## Result: 3 definite, 3 arguable, 24 clean

| verdict | n | rows |
|---|---|---|
| **Already labelled — definite** | 3 | DEFERASIROX / FANCONI SYNDROME; ANIDULAFUNGIN / GAMMA-GLUTAMYLTRANSFERASE INCREASED; ESOMEPRAZOLE / ERECTILE DYSFUNCTION |
| **Arguable (umbrella or procedure term)** | 3 | CABOTEGRAVIR\RILPIVIRINE / INJECTION SITE PAIN; LANREOTIDE / CHOLECYSTECTOMY; LITHIUM / MYOCLONUS |
| **Clean** | 24 | the rest |

So **10% definite, up to 20% if the arguable three count**. By the advisor's rule that is not
"few". It is, however, three different problems wearing one coat, and only one of them is synonymy.

### The three definite cases are not all the same kind of error

1. **DEFERASIROX / FANCONI SYNDROME.** The label says *"Renal tubular damage, including
   **Fanconi's Syndrome**, has been reported"*, in Warnings and Precautions. That is the PT. The
   matcher missed it on a curly apostrophe and a possessive `s`.
2. **ANIDULAFUNGIN / GAMMA-GLUTAMYLTRANSFERASE INCREASED.** The label lists
   *"**gamma-glutamyl transferase increased**"*. MedDRA writes the PT as one compound word; the
   label splits it. Again the same word, written differently.
3. **ESOMEPRAZOLE / ERECTILE DYSFUNCTION.** The label lists *"impotence"*. **This one is real
   synonymy** — a different word for the same thing, with no string relationship at all.

Cases 1 and 2 are cheap to fix and were measured across the whole cohort; case 3 is the hard,
irreducible class.

### Cohort-wide cost of the string-form classes

`scripts/measure_stringform_misses.py` re-ran the baseline match over all 966 positives with three
relaxations, each measured alone and together:

| relaxation | positives that would become "already labelled" | share |
|---|---|---|
| A — optional possessive (`Fanconi's`) | 1 | 0.10% |
| B — hyphen / space interchangeable between PT words | 2 | 0.21% |
| C — optional separator inside a token over 10 characters (compound splits) | 1 | 0.10% |
| **A + B + C** | **4** | **0.41%** |

The four are DEFERASIROX / FANCONI SYNDROME, ANIDULAFUNGIN / GAMMA-GLUTAMYLTRANSFERASE INCREASED,
ALEMTUZUMAB / GRAFT VERSUS HOST DISEASE and TRAMADOL / MENTAL STATUS CHANGES.

**Read this number carefully.** The relaxations were written *from* the two cases the 30-row sample
turned up, so those two are in the four by construction. What the scan establishes is that these
two specific string patterns are rare in the cohort — not that string-form misses as a class cost
only 0.41%.

### The arguable three

- **INJECTION SITE PAIN** — the label already headlines *"injection site reactions"* as the most
  common adverse reaction, and has a *Local Injection Site Reactions* subsection. Pain is inside
  that umbrella, but it is a distinct PT and the umbrella term names no specific symptom.
- **CHOLECYSTECTOMY** — cholelithiasis and gallbladder sludge are labelled at length. The PT is the
  *operation* for the labelled condition, not the condition. Decision 68 already treats procedure
  PTs as a distinct problem.
- **MYOCLONUS** — the label lists *"muscle hyperirritability (fasciculations, twitching, clonic
  movements of whole limbs)"*. Clinically that is myoclonus described rather than named.

All three turn on whether an umbrella or a paraphrase counts as "already labelled". The project has
no stated rule for that, which is itself the finding.

### What the check could not cover

The decisive resource is a MedDRA LLT (Lowest Level Term) dictionary, which maps "impotence" to the
PT ERECTILE DYSFUNCTION by construction. It is licensed from MSSO and is not available here —
the same constraint that already blocks the SOC hierarchy. Without it, true synonymy can only ever
be hand-adjudicated a sample at a time, and no automated fix is on the table.

## What this means for Y

Direction: **Y is inflated**, both in the positive count and in the cohort that forms the
denominator. Magnitude, from one 30-row sample: a central estimate of 10%, with the Wilson 95%
interval on 3 of 30 running **3% to 26%**. 20% if umbrella terms are counted as labelled.

This stacks with the residual from decision 105 (~3.4% of positives possibly carried by a sibling
label), and the two are measured on different samples, so they do not simply add.

Nothing in `references/phase_c_*.json` is corrected for this. Every model number in this project is
conditional on the current Y.
