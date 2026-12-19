"""
Degradation-model structural question (CLAUDE.md, raised 2026-12-06 fixing
Abu Dhabi's SOFT/HARD readings): does the contiguous-run-splitting fix in
`_stint_deg_samples` (engine/predictor.py, commit d5dba89, parent 05af69b)
recover meaningfully more degradation data for OTHER circuits/compounds
too, or was Abu Dhabi's SOFT a one-circuit anomaly?

Method: extract the PRE-FIX `_stint_deg_samples` directly from git (commit
05af69b, the fix's parent) into an isolated module, and run both the old
and new function against every weekend's cached FP + race laps/stints --
fully offline (`backtest_full.load_weekend(cache_only=True)`, no network)
-- comparing the total clean-lap sample count (`n`, the 4th element of
each returned tuple) recovered per (weekend, session, compound).

Answer, run 2026-12-17 against the full cache (96 weekends, 82 usable):
recovery is BROAD, not Abu-Dhabi-specific -- 50 (weekend, session,
compound) combinations went from zero samples to real data, 41 more got
substantially more data, across 23 distinct circuits spanning 2023-2026,
for a net +1578 clean-lap samples gained calendar-wide. 27 combinations
showed a (mostly small) decrease, consistent with the fix's own
documented "pick the single best contiguous run, not the union of
fragments" design trade-off (confirmed in
tests/test_deg_sample_contiguous_run.py::
test_the_longest_qualifying_run_wins_when_several_exist) rather than a
new bug. Re-run this script (same cache, or after `backtest_full.py
collect` pulls in new races) if revisiting.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
PRE_FIX_COMMIT = "05af69b"   # parent of d5dba89, the Abu Dhabi fix commit


def _load_pre_fix_stint_deg_samples():
    """Extracts engine/predictor.py as it stood at PRE_FIX_COMMIT and loads
    it as an isolated module (registered in sys.modules under its own name
    so the dataclass machinery it uses can resolve correctly), so the OLD
    `_stint_deg_samples` can be called directly without disturbing the
    actual working tree or the currently-imported engine.predictor."""
    content = subprocess.run(
        ["git", "show", f"{PRE_FIX_COMMIT}:engine/predictor.py"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False)
    tmp.write(content)
    tmp.close()
    spec = importlib.util.spec_from_file_location("predictor_pre_fix", tmp.name)
    module = importlib.util.module_from_spec(spec)
    sys.modules["predictor_pre_fix"] = module
    spec.loader.exec_module(module)
    os.unlink(tmp.name)
    return module._stint_deg_samples


def total_n(samples_by_compound: dict) -> dict[str, int]:
    return {c: sum(s[3] for s in rows) for c, rows in samples_by_compound.items()}


def main():
    sys.path.insert(0, REPO_ROOT)
    from backtest_full import enumerate_weekends, load_weekend
    from engine.predictor import _stint_deg_samples as new_fn

    old_fn = _load_pre_fix_stint_deg_samples()

    weekends = enumerate_weekends()
    print(f"{len(weekends)} weekends enumerated")

    rows = []  # (circuit, year, session_name, compound, old_n, new_n)
    skipped = 0
    for w in weekends:
        data = load_weekend(w, cache_only=True)
        if data is None:
            skipped += 1
            continue
        circuit, year = w.get("circuit", ""), w.get("year", "")
        sessions = list(data["fp_data"])
        if data.get("race_laps") and data.get("race_stints"):
            sessions.append(("RACE", data["race_laps"], data["race_stints"]))
        for session_name, laps_raw, stints_raw in sessions:
            old_n = total_n(old_fn(laps_raw, stints_raw, 1.0, session_name))
            new_n = total_n(new_fn(laps_raw, stints_raw, 1.0, session_name))
            for c in set(old_n) | set(new_n):
                o, n = old_n.get(c, 0), new_n.get(c, 0)
                if o != n:
                    rows.append((circuit, year, session_name, c, o, n))

    print(f"{skipped} weekends skipped (not cache_only-loadable)")
    print(f"{len(rows)} (weekend, session, compound) rows changed at all")

    recovered_from_zero = [r for r in rows if r[4] == 0 and r[5] > 0]
    increased = [r for r in rows if r[4] > 0 and r[5] > r[4]]
    decreased = [r for r in rows if r[5] < r[4]]
    net_delta = sum(r[5] - r[4] for r in rows)

    print()
    print(f"Recovered from ZERO samples to some real samples: {len(recovered_from_zero)}")
    print(f"Increased (already had samples, got MORE):        {len(increased)}")
    print(f"Decreased (fewer samples than before):            {len(decreased)}")
    print(f"NET total clean-lap samples gained across the whole cache: {net_delta:+d}")

    circuits_touched = {r[0] for r in rows}
    print()
    print(f"Distinct circuits affected at all: {len(circuits_touched)}")
    print(sorted(circuits_touched))


if __name__ == "__main__":
    main()
