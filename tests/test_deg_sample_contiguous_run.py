"""
Regression tests for _stint_deg_samples' contiguous-run splitting.

Real bug (Abu Dhabi 2026, race morning): investigating why our strategy
table ranked the 1-stop SOFT-MEDIUM/MEDIUM-SOFT dead last of 16 candidates
when F1's own race-morning guide called it the best strategy (see CLAUDE.md,
the entry right before this one), traced SOFT's entire degradation estimate
back to a single 8-lap stint -- thin despite real long Soft runs being all
over FP1-FP3 for half the field.

Root cause: the pit-reconciliation pipeline (data/live.py) correctly merges
a same-physical-tyre stint across an in/out pit-lane visit (a genuine
scrub/banker-lap segment early in a stint, followed by the real committed
long run later) -- confirmed directly against RUS's real Abu Dhabi 2026
FP2 SOFT stint (session 11430): merged as one lap 11-31 span, but laps
11-17 were two isolated ~85.8s banker laps sandwiched between pit-lane
visits, and the genuine committed run was 11 clean laps at 18-28
(89.7-91.2s, real degradation). `_stint_deg_samples` used to take
`ref = min()` over the WHOLE merged span to decide which laps count as
"clean, representative running" -- anchoring that reference to the fast
banker laps makes the real long run (2s+ slower) fail the 2%-of-best
ratio filter entirely, discarding exactly the laps that measure wear. The
same shape silently killed 13 of 14 real Soft long runs across the Abu
Dhabi field, leaving only the one stint that happened to have no early
banker-lap fragment -- a classic thin-sample trap, not because the data
didn't exist but because the filter was throwing it away.

Fixed by splitting a stint's laps into maximal contiguous lap-number runs
(a pit_out lap already excluded earlier leaves a natural gap at exactly
the prep/committed boundary) before computing ref+ratio per run, then
using whichever qualifying run has the most clean laps. A simple,
unfragmented stint is a single run already, so this is a no-op for the
common case -- confirmed by the full existing suite passing unchanged.
"""
from engine.predictor import _stint_deg_samples


def _lap(driver, lap_number, dur, pit_out=False):
    return {"driver_number": driver, "lap_number": lap_number,
            "lap_duration": dur, "is_pit_out_lap": pit_out}


def _stint(driver, compound, lap_start, lap_end, tyre_age_at_start=0):
    return {"driver_number": driver, "compound": compound,
            "lap_start": lap_start, "lap_end": lap_end,
            "tyre_age_at_start": tyre_age_at_start}


class TestBankerLapSegmentDoesNotPoisonTheRealLongRun:
    def test_real_rus_abu_dhabi_shape_recovers_the_committed_run(self):
        # Real shape, session 11430, driver 63: merged SOFT stint lap
        # 11-31. Laps 11/14/17 are pit_out (already excluded upstream by
        # the is_pit_out_lap check, leaving gaps); 12/15 are short, fast
        # banker laps; 18-28 is the genuine 11-lap clean committed run;
        # 29/30 are slow traffic laps right before the real pit stop.
        laps = [
            _lap(63, 12, 85.831), _lap(63, 13, 147.192),
            _lap(63, 15, 85.770), _lap(63, 16, 115.715),
            _lap(63, 18, 89.917), _lap(63, 19, 89.756), _lap(63, 20, 89.832),
            _lap(63, 21, 89.987), _lap(63, 22, 91.169), _lap(63, 23, 90.945),
            _lap(63, 24, 90.030), _lap(63, 25, 90.641), _lap(63, 26, 89.811),
            _lap(63, 27, 90.554), _lap(63, 28, 90.222),
            _lap(63, 29, 157.451), _lap(63, 30, 179.096),
        ]
        stints = [_stint(63, "SOFT", 11, 31, tyre_age_at_start=0)]
        out = _stint_deg_samples(laps, stints, 1.0, "FP2")

        assert "SOFT" in out
        slope, base, weight, n, session, fresh = out["SOFT"][0]
        # The recovered run is the 11-lap committed segment, not the 2
        # isolated banker laps (which alone are below min_laps and would
        # otherwise make this stint contribute nothing at all).
        assert n == 11
        # A real, small positive degradation slope from the 89.7->91.2s
        # rise, not the near-zero/undefined result a 2-point or
        # banker-anchored fit would give.
        assert 0.05 < slope < 0.25

    def test_unfragmented_stint_is_unaffected(self):
        # No pit_out gaps at all -- a single contiguous run, must behave
        # exactly as a plain min-ref fit always did.
        laps = [_lap(1, ln, 90.0 + 0.1 * (ln - 1)) for ln in range(1, 11)]
        stints = [_stint(1, "MEDIUM", 1, 10)]
        out = _stint_deg_samples(laps, stints, 1.0, "FP1")

        slope, base, weight, n, session, fresh = out["MEDIUM"][0]
        assert n == 9   # drops the in-lap (lap 10), as always
        assert 0.12 < slope < 0.16   # raw 0.1/lap plus the fuel-burn add-back

    def test_only_the_banker_segment_present_is_still_too_short(self):
        # If the real long run was never captured at all (e.g. driver
        # pitted before completing one), the short banker fragment alone
        # must not masquerade as a valid degradation sample.
        laps = [_lap(1, 12, 85.831), _lap(1, 13, 147.192),
                _lap(1, 15, 85.770), _lap(1, 16, 115.715)]
        stints = [_stint(1, "SOFT", 11, 17)]
        out = _stint_deg_samples(laps, stints, 1.0, "FP2")

        assert "SOFT" not in out

    def test_the_longest_qualifying_run_wins_when_several_exist(self):
        # Two genuinely separate clean segments (e.g. two different short
        # pit-ins across one merged physical tyre) -- the longer one is
        # the more representative sample and should be the one kept.
        laps = (
            [_lap(1, ln, 90.0 + 0.05 * (ln - 5)) for ln in range(5, 11)] +   # 6 laps
            [_lap(1, ln, 90.0 + 0.05 * (ln - 20)) for ln in range(20, 33)]   # 13 laps
        )
        stints = [_stint(1, "MEDIUM", 5, 34)]
        out = _stint_deg_samples(laps, stints, 1.0, "FP2", min_laps=5)

        slope, base, weight, n, session, fresh = out["MEDIUM"][0]
        assert n == 13
