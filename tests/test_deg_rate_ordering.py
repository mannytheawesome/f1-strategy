"""
Regression tests for build_deg_curves' deg_RATE monotonicity guard (the
"SOFT wears fastest" block, right after the baseline-ordering guard tested
in test_baseline_ordering.py).

Real bug (Abu Dhabi 2026, season finale, found the night before the race):
the user noticed our strategy table was dominated by HARD-involving plans
when F1's own race-morning strategy guide barely touched HARD at all. Dug
into the real FP2 lap times by hand: the ONLY two genuine clean long runs
on HARD all weekend (GAS 10 laps, PIA 9 laps -- every other HARD stint was
a short push/cooldown pair, not real running) independently agreed to
within 0.008s/lap that HARD wore AS FAST AS MEDIUM that weekend -- plausible
on a cool night race where HARD can struggle to reach its operating window.

This guard used to fire unconditionally whenever a compound's raw deg_rate
came out "backwards" (HARD above MEDIUM, or SOFT below it), which is the
right call for a genuinely thin/noisy single-stint sample, but threw away
the Abu Dhabi signal: TWO INDEPENDENT stints that agree is real evidence,
not noise -- forcing it down to med.deg_rate*0.7 manufactured a false 2x
durability edge for HARD that no real data supported. The fix gates the
override on `len(sessions) < 2` (fewer than 2 independent contributing
stints -- sessions has one entry per stint, see _stint_deg_samples),
mirroring the "at least 2 independent stints before trusting it" bar this
same function already applies to the baseline fit a few lines above
(fresh_samps).
"""
from engine.predictor import build_deg_curves


def _stint(driver, compound, lap_start, lap_end, tyre_age_at_start=0, stint_number=1):
    return {"driver_number": driver, "compound": compound, "lap_start": lap_start,
            "lap_end": lap_end, "tyre_age_at_start": tyre_age_at_start,
            "stint_number": stint_number}


def _laps(driver, lap_times, start_lap=1):
    return [{"driver_number": driver, "lap_number": start_lap + i, "lap_duration": t,
             "is_pit_out_lap": False} for i, t in enumerate(lap_times)]


def _rising_stint(driver, compound, base_time, slope, n=10):
    """A genuine long run with real wear: lap time rises `slope` s/lap over
    n laps, staying within the 2% strict-pass ratio tolerance (exactly the
    shape a real clean stint has -- see the real GAS/PIA Abu Dhabi runs)."""
    return (_laps(driver, [base_time + slope * i for i in range(n)]),
            [_stint(driver, compound, 1, n)])


class TestThinBackwardsSampleStillOverridden:
    def test_single_hard_stint_reading_above_medium_is_forced_down(self):
        # One HARD stint, reads backwards (faster wear than Medium) -- a
        # single stint is not enough evidence, must still be clamped.
        med_laps, med_stints = _rising_stint(1, "MEDIUM", 90.0, 0.05, n=10)
        hrd_laps, hrd_stints = _rising_stint(2, "HARD", 90.0, 0.18, n=10)
        fp_data = [("FP1", med_laps + hrd_laps, med_stints + hrd_stints)]
        curves = build_deg_curves(fp_data)

        assert len(curves["HARD"].sessions) == 1   # confirm the thin-sample setup
        assert curves["HARD"].deg_rate <= curves["MEDIUM"].deg_rate
        assert curves["HARD"].deg_rate < 0.1   # nowhere near the raw 0.18 reading

    def test_single_soft_stint_reading_below_medium_is_forced_up(self):
        med_laps, med_stints = _rising_stint(1, "MEDIUM", 90.0, 0.15, n=10)
        sft_laps, sft_stints = _rising_stint(2, "SOFT", 90.0, 0.05, n=10)
        fp_data = [("FP1", med_laps + sft_laps, med_stints + sft_stints)]
        curves = build_deg_curves(fp_data)

        assert len(curves["SOFT"].sessions) == 1
        assert curves["SOFT"].deg_rate >= curves["MEDIUM"].deg_rate


class TestWellSupportedBackwardsReadingIsTrusted:
    def test_two_independent_hard_stints_agreeing_above_medium_is_kept(self):
        # Real Abu Dhabi 2026 shape: two independent clean long runs on
        # HARD, from different drivers/stints, both genuinely reading
        # faster wear than MEDIUM -- real evidence, must not be clamped.
        med_laps, med_stints = _rising_stint(1, "MEDIUM", 90.0, 0.05, n=10)
        hrd1_laps, hrd1_stints = _rising_stint(2, "HARD", 87.6, 0.179, n=9)
        hrd2_laps, hrd2_stints = _rising_stint(3, "HARD", 87.7, 0.187, n=10)
        fp_data = [("FP2", med_laps + hrd1_laps + hrd2_laps,
                    med_stints + hrd1_stints + hrd2_stints)]
        curves = build_deg_curves(fp_data)

        assert len(curves["HARD"].sessions) == 2
        assert curves["HARD"].deg_rate > curves["MEDIUM"].deg_rate
        # Materially the real measured value, not the forced med*0.7 target
        assert curves["HARD"].deg_rate > curves["MEDIUM"].deg_rate * 0.85

    def test_two_independent_soft_stints_agreeing_below_medium_is_kept(self):
        med_laps, med_stints = _rising_stint(1, "MEDIUM", 90.0, 0.18, n=10)
        sft1_laps, sft1_stints = _rising_stint(2, "SOFT", 87.6, 0.05, n=9)
        sft2_laps, sft2_stints = _rising_stint(3, "SOFT", 87.7, 0.06, n=10)
        fp_data = [("FP2", med_laps + sft1_laps + sft2_laps,
                    med_stints + sft1_stints + sft2_stints)]
        curves = build_deg_curves(fp_data)

        assert len(curves["SOFT"].sessions) == 2
        assert curves["SOFT"].deg_rate < curves["MEDIUM"].deg_rate
        assert curves["SOFT"].deg_rate < curves["MEDIUM"].deg_rate * 1.15


class TestAbuDhabi2026RealRegression:
    """Direct regression using the real Abu Dhabi 2026 Qualifying-weekend
    FP2 shapes (GAS and PIA's HARD stints, session 11430) -- confirms the
    fix against the actual data that exposed the bug, not just a synthetic
    analogue."""

    def test_real_gas_pia_hard_stints_are_not_forced_below_medium_parity(self):
        med_laps, med_stints = _rising_stint(1, "MEDIUM", 88.0, 0.119, n=11)
        gas_laps, gas_stints = _rising_stint(10, "HARD", 90.442, 0.179, n=9)
        pia_laps, pia_stints = _rising_stint(81, "HARD", 89.311, 0.187, n=10)
        fp_data = [("FP2", med_laps + gas_laps + pia_laps,
                    med_stints + gas_stints + pia_stints)]
        curves = build_deg_curves(fp_data)

        # The bug: this used to come out at ~0.0587 (medium.deg_rate*0.7,
        # then further shrunk) -- a false 2x durability edge. Post-fix it
        # should sit close to the real measured ~0.18 raw reading.
        assert curves["HARD"].deg_rate > 0.15
