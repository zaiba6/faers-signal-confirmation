"""The signal rule, defined once, and the naming convention for everything built from it.

Decision 107: the project reports ONE detection rule - a >= 3 and ror_lcl > 1 - and calls it
"the signal rule". The two stricter rules it was chosen over are not deleted; they are kept
behind a flag so either can be rerun as a one-off sensitivity check.

Naming. The primary rule's artifacts carry NO suffix: `features.parquet`, not `features_T1`.
A sensitivity run writes to `<stem>_sensitivity_<key>`, so its output can never be mistaken for
the headline and can never silently overwrite it. That is the whole reason the suffix survives
for the non-primary rules: dropping it everywhere would make a flagged rerun clobber the result
it is supposed to be compared against.

Using it:

    from signal_rule import rule_from_argv, artifact
    KEY = rule_from_argv(sys.argv)              # "signal" unless --rule says otherwise
    path = artifact(P / "features", KEY, ".parquet")

T1 / T2 / T3 are accepted as deprecated aliases, with a notice, because they appear throughout
DECISIONS.md and the commit history. They are not written to any output.
"""
import sys

PRIMARY = "signal"

# key -> (human description, SQL predicate over the pair-quarter stats table)
RULES = {
    "signal": ("the signal rule: a >= 3, ror_lcl > 1", "a >= 3 AND ror_lcl > 1"),
    "evans": ("sensitivity, Evans: a >= 3, PRR >= 2, chi2 >= 4", "a >= 3 AND prr >= 2 AND chi2 >= 4"),
    "strict": ("sensitivity, strict: a >= 5, ror_lcl > 1, q_value < 0.05",
               "a >= 5 AND ror_lcl > 1 AND q_value < 0.05"),
}
ALIASES = {"t1": "signal", "t2": "evans", "t3": "strict"}
LABEL = {"signal": "the signal rule", "evans": "Evans rule (sensitivity)",
         "strict": "strict rule (sensitivity)"}


def normalise(name):
    """Accept a rule key, or a deprecated T1/T2/T3 alias, and say so once."""
    k = str(name).strip().lower()
    if k in ALIASES:
        k = ALIASES[k]
        print(f"note: '{name}' is a deprecated alias for the rule key '{k}'", file=sys.stderr)
    if k not in RULES:
        raise SystemExit(f"unknown rule {name!r}; choose from {', '.join(RULES)}")
    return k


def rule_from_argv(argv):
    """`--rule evans` -> 'evans'. Absent -> the primary rule.

    A bare positional argument is still read, so `fit_models.py T1 <target>` keeps working, but
    only when it names a rule; anything else is left for the caller's own arguments.
    """
    if "--rule" in argv:
        return normalise(argv[argv.index("--rule") + 1])
    for a in argv[1:]:
        if not a.startswith("-") and str(a).strip().lower() in set(RULES) | set(ALIASES):
            return normalise(a)
    return PRIMARY


def suffix(key):
    return "" if key == PRIMARY else f"_sensitivity_{key}"


def artifact(stem, key, ext=""):
    """Path or name for `stem` under rule `key`. Primary gets no suffix; others are marked."""
    return f"{stem}{suffix(key)}{ext}"


def describe(key):
    return RULES[key][0]


def predicate(key):
    return RULES[key][1]
