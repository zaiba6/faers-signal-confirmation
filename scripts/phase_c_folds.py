"""The phase C split design, in ONE place.

`phase_c_splits.py`, `phase_c_bootstrap.py` and `phase_c_shap.py` each used to carry their own copy
of this list. That is exactly how `compile_presentation_stats.py` came to be running against split
definitions the rest of the pipeline had moved on from, so the list lives here now and the scripts
import it.

Decisions 60 (folds 1-2, the lock-box, the 12-quarter gap) and 113 (fold 3). Nothing here is ever
recomputed from the data.
"""

FOLDS = [
    dict(name="fold1", train=("2016Q1", "2016Q4"), test=("2020Q1", "2020Q4"), decision=60),
    dict(name="fold2", train=("2016Q1", "2017Q4"), test=("2021Q1", "2021Q4"), decision=60),
    # Decision 113. The ONLY window the design leaves: a test quarter needs a train window ending 13
    # quarters earlier, so nothing before 2020Q1 can ever be tested, and 2022Q3 onward is the
    # lock-box. Half a year, because that is all there is between fold 2 and the lock-box.
    dict(name="fold3", train=("2016Q1", "2018Q4"), test=("2022Q1", "2022Q2"), decision=113),
]
LOCKBOX = ("2022Q3", "2023Q2")
H_MONTHS, GAP_Q = 36, 12
C_FIXED, N_EST_FIXED = 1.0, 100          # library defaults, fixed a priori; see decision 103


def qi(q):
    """2016Q1 -> an integer quarter index, so ranges and gaps are plain arithmetic."""
    return int(q[:4]) * 4 + int(q[-1])
