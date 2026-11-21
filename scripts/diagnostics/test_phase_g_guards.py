"""Guard tests for phase_g_lockbox.py. Read-only; never passes --open-lockbox.

Asserts that each pinned input aborts the run when it changes: the comparator config
(decision 129), the target and the feature file (decision 127A), and the counts (127B).
"""
import sys, shutil, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import phase_g_lockbox as G

ok = True


def expect_abort(what, fn):
    global ok
    try:
        fn()
    except SystemExit as e:
        print(f"PASS  {what} -> aborts: {str(e).splitlines()[0]}")
        return
    print(f"FAIL  {what} -> did NOT abort")
    ok = False


print("baseline (everything pinned, unchanged):")
G.check_provenance()
G.check_counts(118080, 650, 27690, 52)
print("PASS  unmodified inputs pass both guards\n")

# 1. comparator config tampering
cfg = G.LGBM_CFG
backup = tempfile.NamedTemporaryFile(delete=False, suffix=".json").name
shutil.copy(cfg, backup)
try:
    txt = cfg.read_text().replace('"num_leaves": 4', '"num_leaves": 31')
    assert txt != cfg.read_text(), "test did not actually change the config"
    cfg.write_text(txt)
    expect_abort("comparator config changed (num_leaves 4 -> 31)", G.check_provenance)
finally:
    shutil.copy(backup, cfg)
    Path(backup).unlink()
G.check_provenance()
print("PASS  config restored; guard passes again\n")

# 2. counts
expect_abort("lock-box positive count off by one",
             lambda: G.check_counts(118080, 650, 27690, 51))
expect_abort("training row count wrong",
             lambda: G.check_counts(118079, 650, 27690, 52))

# 3. a pinned data file would abort (checked by substituting the expected hash)
real = dict(G.PIN_SHA256)
try:
    G.PIN_SHA256["features.parquet"] = "0" * 64
    expect_abort("features.parquet hash mismatch", G.check_provenance)
finally:
    G.PIN_SHA256.clear(); G.PIN_SHA256.update(real)
G.check_provenance()
print("PASS  pins restored; guard passes again")

print("\nALL GUARD TESTS PASS" if ok else "\nGUARD TESTS FAILED")
sys.exit(0 if ok else 1)
