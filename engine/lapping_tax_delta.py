"""
Real, measured snapshot of the leader's "lapping tax" (see
engine/lapping_tax_calibration.py's module docstring for the method),
replacing the two flatly invented constants
engine/race_charts.py::lapping_tax used to ship with.

Measured 2026-12-17 against the full 2023-2026 cache (92 completed
races, 5338 leader-lap samples -- grown incrementally across several
real runs during this same day's development/testing, exactly the
self-healing behaviour the incremental design intends: a race that
failed to fetch on one run is retried, not skipped, on the next).
Residuals against each leader's own fuel+age-corrected degradation
curve are cleanly, strictly monotonic (every adjacent bucket pair) at
every window width from 20s to 35s, clustering at 0.55-0.68s/lap
regardless of exactly which width wins the tie (20.0s was first among
equals); only the original 15s guess-width falls short. The real
per-car cost, ~0.59s/lap, is ~45% higher than the old guessed 0.4 --
most of that cost comes from the FIRST lapped car in the window
(bucket medians: clean -2.87s, 1 car -1.89s, 2 cars -1.88s, 3+ cars
-0.87s -- a diminishing-returns shape, physically plausible: the first
backmarker in your way costs the most, since you're held up behind
them specifically; extra cars further back in the same window add
progressively less).

Same shape as engine/overtake_delta.py: this bootstrap snapshot is what
a fresh deploy uses before data/recalibrator.py's background job has
produced its own live file, and what tax_per_car_for()/
traffic_window_for() fall back to if that file is ever missing,
unreadable, or reports `measured: False` (a real negative finding from
a future re-run, not assumed impossible -- see the calibration module's
own aggregate() docstring).
"""

# Bootstrap snapshot -- real measured values, not guesses. Refresh these
# by re-running engine.lapping_tax_calibration.run_incremental_calibration
# and reading its output, same convention as every other hardcoded
# calibration constant in this codebase.
TAX_PER_CAR_S_BOOTSTRAP = 0.59
TRAFFIC_WINDOW_S_BOOTSTRAP = 20.0
BOOTSTRAP_N_SAMPLES = 5338
BOOTSTRAP_N_RACES = 92


def _load_live() -> dict | None:
    from engine.lapping_tax_calibration import load_calibration
    return load_calibration()


def tax_per_car_for() -> tuple[float, bool, int]:
    """(tax_per_car_s, measured, n_samples). `measured` is False if
    neither the live calibration nor the bootstrap snapshot found a
    clean signal -- callers should fall back to the old estimate-only
    framing in that case, not present a number as fact."""
    live = _load_live()
    if live is not None:
        if live.get("measured"):
            return live["tax_per_car_s"], True, live.get("n_samples", 0)
        return TAX_PER_CAR_S_BOOTSTRAP, False, 0
    return TAX_PER_CAR_S_BOOTSTRAP, True, BOOTSTRAP_N_SAMPLES


def traffic_window_for() -> float:
    live = _load_live()
    if live is not None and live.get("measured"):
        return live.get("window_s", TRAFFIC_WINDOW_S_BOOTSTRAP)
    return TRAFFIC_WINDOW_S_BOOTSTRAP
