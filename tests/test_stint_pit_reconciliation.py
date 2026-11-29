"""
Unit tests for data.live._split_stints_on_missing_pit_stops / get_pit_stops --
a real, confirmed data gap found 2026-10-05 comparing this project's own
debrief page against Pirelli's official pit-stop graphic for the 2026
Bahrain GP (meeting 1308, a race with heavy Safety-Car-clustered pit
activity).

OpenF1's `stints` endpoint simply has no row boundary at all for some real,
same-compound pit stops on this race -- confirmed independently against
OpenF1's own separate `pit` endpoint (the real pit-lane timing log) AND
Pirelli's published graphic, both agreeing on stops `stints` was missing
entirely for 4 different drivers checked by hand (the race winner's real
laps-33 and laps-43 stops, among others). Before this fix, `stints` showed
one unbroken 46-lap stint for the winner from lap 10 to the flag; the real
stop count was undercounted by 2.

This is a MISSING-boundary fix only -- it does not second-guess a compound
`stints` already reports for an existing row, only adds a boundary where a
confirmed real pit-lane visit has no stint-row counterpart at all.
"""
import pytest

import data.live as live
from data.live import (_split_stints_on_missing_pit_stops,
                        _confirmed_continuation_lap_starts, get_stints)


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "_cache", {})
    monkeypatch.setattr(live, "_stale", {})
    monkeypatch.setattr(live, "HTTP_CACHE_DB_PATH", str(tmp_path / "http_cache.db"))
    yield


def _stint(driver, compound, lap_start, lap_end, tyre_age=0):
    return {"driver_number": driver, "compound": compound,
            "lap_start": lap_start, "lap_end": lap_end,
            "tyre_age_at_start": tyre_age}


def _pit(driver, lap):
    return {"driver_number": driver, "lap_number": lap}


class TestMissingPitSplit:
    def test_real_winner_shape_two_missing_stops_get_split(self):
        # The actual bug: VER's real race had stops at laps 9, 33, 43, but
        # `stints` only had a boundary for lap 9 -- one 46-lap mega-stint
        # covered laps 10-55 with no row for the other two real stops.
        stints = [
            _stint(3, "INTERMEDIATE", 1, 1),
            _stint(3, "SOFT", 2, 9),
            _stint(3, "SOFT", 10, 55),
        ]
        pits = [_pit(3, 9), _pit(3, 33), _pit(3, 43)]
        result = _split_stints_on_missing_pit_stops(stints, pits)
        shape = sorted((s["compound"], s["lap_start"], s["lap_end"]) for s in result)
        assert shape == [
            ("INTERMEDIATE", 1, 1),
            ("SOFT", 2, 9),
            ("SOFT", 10, 33),
            ("SOFT", 34, 43),
            ("SOFT", 44, 55),
        ]

    def test_split_pieces_get_fresh_tyre_age(self):
        # A real pit visit is strong evidence of a new physical set even
        # when stints never recorded the change -- the second half of a
        # split must not inherit the original stint's growing tyre age.
        stints = [_stint(3, "SOFT", 10, 55, tyre_age=0)]
        pits = [_pit(3, 33)]
        result = _split_stints_on_missing_pit_stops(stints, pits)
        second_half = next(s for s in result if s["lap_start"] == 34)
        assert second_half["tyre_age_at_start"] == 0

    def test_pit_lap_already_matching_a_real_boundary_is_not_re_split(self):
        # A pit that `stints` already correctly reflects (a new stint
        # genuinely starts right after it) must be left completely alone.
        stints = [
            _stint(3, "INTERMEDIATE", 1, 1),
            _stint(3, "SOFT", 2, 55),
        ]
        pits = [_pit(3, 1)]   # already matches stint boundary at lap 2
        result = _split_stints_on_missing_pit_stops(stints, pits)
        assert result == stints

    def test_no_pit_data_is_a_no_op(self):
        stints = [_stint(3, "SOFT", 1, 55)]
        assert _split_stints_on_missing_pit_stops(stints, []) == stints

    def test_unaffected_driver_is_untouched(self):
        # Only the driver(s) with a real, unreflected pit visit should see
        # any change -- a clean driver's stints must pass through exactly.
        stints = [
            _stint(3, "SOFT", 1, 55),      # has a real missing stop
            _stint(12, "SOFT", 1, 20),     # clean, no missing stops
            _stint(12, "MEDIUM", 21, 55),
        ]
        pits = [_pit(3, 30), _pit(12, 20)]   # 12's pit already matches its boundary
        result = _split_stints_on_missing_pit_stops(stints, pits)
        driver_12 = [s for s in result if s["driver_number"] == 12]
        assert driver_12 == [stints[1], stints[2]]

    def test_multiple_drivers_each_reconciled_independently(self):
        stints = [
            _stint(16, "SOFT", 10, 43),
            _stint(6, "SOFT", 10, 44),
        ]
        pits = [_pit(16, 28), _pit(6, 31)]
        result = _split_stints_on_missing_pit_stops(stints, pits)
        lec = sorted((s["lap_start"], s["lap_end"]) for s in result if s["driver_number"] == 16)
        had = sorted((s["lap_start"], s["lap_end"]) for s in result if s["driver_number"] == 6)
        assert lec == [(10, 28), (29, 43)]
        assert had == [(10, 31), (32, 44)]

    def test_pit_near_an_existing_boundary_is_not_re_split(self):
        # Real bug found checking this fix against the full field: a
        # genuine, Pirelli-confirmed lap-33 pit stop was already correctly
        # reflected by an existing stint boundary at lap 35 (one lap later
        # than the naive pit_lap+1=34 check expected -- some of this race's
        # own stint rows land a real stop's boundary a lap or two late). An
        # exact-match check treated lap 33 as still "missing" and inserted
        # a redundant split, fragmenting one real stint into a genuine
        # piece plus a nonsensical 1-lap sliver ending right where the
        # already-correct next stint begins.
        stints = [
            _stint(81, "MEDIUM", 10, 34),
            _stint(81, "HARD", 35, 55),
        ]
        pits = [_pit(81, 33)]
        result = _split_stints_on_missing_pit_stops(stints, pits)
        assert result == stints

    def test_pit_outside_tolerance_within_a_long_stint_still_splits(self):
        # The tolerance guard must not swallow a genuinely-missing split
        # just because it shares a file with a near-boundary one -- a pit
        # lap comfortably inside a stint (nowhere near either edge) still
        # needs its own split.
        stints = [_stint(81, "MEDIUM", 10, 34)]
        pits = [_pit(81, 20)]   # 10 laps from either edge
        result = _split_stints_on_missing_pit_stops(stints, pits)
        shape = sorted((s["lap_start"], s["lap_end"]) for s in result)
        assert shape == [(10, 20), (21, 34)]

    def test_pit_lap_outside_any_stint_span_is_ignored(self):
        # A pit lap that doesn't fall strictly inside any known stint (e.g.
        # pit data slightly misaligned, or a formation-lap artifact) must
        # not raise or fabricate a nonsensical split.
        stints = [_stint(3, "SOFT", 10, 20)]
        pits = [_pit(3, 50)]
        result = _split_stints_on_missing_pit_stops(stints, pits)
        assert result == stints


class TestConfirmedContinuationSuppressesPhantomReset:
    """Real bug found 2026-11-29 against Qatar 2026 data: RUS's FP1 had a
    genuine, OpenF1-confirmed pit-lane visit at lap 7 (47.3s lane time) that
    was a no-tyre-change box stop -- the raw stint row starting right after
    it reported tyre_age_at_start=6, proof the same physical tyre carried
    on. _merge_stint_fragments correctly folds that into one continuous
    span, but _split_stints_on_missing_pit_stops used to see a real pit lap
    with no surviving boundary nearby (the boundary got merged away) and
    "fix" that by re-splitting the span AND resetting tyre_age_at_start to
    0 for the second half -- inventing a MEDIUM set that was never fitted,
    straight from data that had already proven the opposite. This inflated
    tyre-availability counts every time a Practice session had a genuine
    no-tyre-change pit visit, which a season-wide scan found is common."""

    def test_confirmed_continuation_lap_starts_finds_the_shared_fitting_lap(self):
        # Raw (pre-merge) rows: lap_start=7's age(6) implies the same
        # fitting lap (1) as the lap_start=1 row -- same physical tyre.
        rows = [
            _stint(63, "MEDIUM", 1, 6, tyre_age=0),
            _stint(63, "MEDIUM", 7, 11, tyre_age=6),
        ]
        assert _confirmed_continuation_lap_starts(rows) == {63: {7}}

    def test_unrelated_rows_produce_no_confirmed_laps(self):
        rows = [
            _stint(63, "MEDIUM", 1, 6, tyre_age=0),
            _stint(63, "SOFT", 7, 13, tyre_age=0),   # different compound, genuinely fresh
        ]
        assert _confirmed_continuation_lap_starts(rows) == {}

    def test_real_pit_lap_on_a_confirmed_continuation_is_not_split(self):
        # Already merged into one span (as _merge_stint_fragments would
        # produce) -- the real pit lap 7 lands inside it, but it's a
        # confirmed continuation, not a missing boundary.
        stints = [_stint(63, "MEDIUM", 1, 11, tyre_age=0)]
        pits = [_pit(63, 7)]
        confirmed = {63: {7}}
        result = _split_stints_on_missing_pit_stops(stints, pits, confirmed)
        assert result == stints

    def test_confirmed_continuation_does_not_suppress_a_genuinely_different_pit_lap(self):
        # A confirmed continuation at lap 7 must not blanket-suppress an
        # unrelated real pit lap elsewhere in the same stint.
        stints = [_stint(63, "MEDIUM", 1, 20, tyre_age=0)]
        pits = [_pit(63, 7), _pit(63, 15)]
        confirmed = {63: {7}}
        result = _split_stints_on_missing_pit_stops(stints, pits, confirmed)
        shape = sorted((s["lap_start"], s["lap_end"]) for s in result)
        assert shape == [(1, 15), (16, 20)]

    def test_no_confirmed_continuation_param_behaves_exactly_as_before(self):
        # Backward compatible: omitting the new parameter must not change
        # any existing caller's behaviour.
        stints = [_stint(63, "MEDIUM", 1, 11, tyre_age=0)]
        pits = [_pit(63, 7)]
        result = _split_stints_on_missing_pit_stops(stints, pits)
        assert len(result) == 2   # still splits -- no confirmed-continuation evidence given

    def test_get_stints_end_to_end_reproduces_the_real_qatar_rus_fp1_fix(self, monkeypatch):
        # The exact real shapes pulled from OpenF1 for meeting 1301 (Qatar
        # 2026), session 11421 (FP1), driver 63 (RUS): a genuine pit visit
        # at lap 7 with no tyre change, reported by OpenF1 itself via
        # tyre_age_at_start=6 continuing from the prior stint.
        raw_stints = [
            {"driver_number": 63, "stint_number": 1, "lap_start": 1, "lap_end": 6,
             "compound": "MEDIUM", "tyre_age_at_start": 0},
            {"driver_number": 63, "stint_number": 2, "lap_start": 7, "lap_end": 11,
             "compound": "MEDIUM", "tyre_age_at_start": 6},
            {"driver_number": 63, "stint_number": 3, "lap_start": 12, "lap_end": 18,
             "compound": "SOFT", "tyre_age_at_start": 0},
        ]
        raw_pits = [
            {"driver_number": 63, "lap_number": 1},
            {"driver_number": 63, "lap_number": 7},
            {"driver_number": 63, "lap_number": 12},
        ]

        def fake_get(endpoint, **params):
            if endpoint == "stints":
                return raw_stints
            if endpoint == "pit":
                return raw_pits
            return []

        monkeypatch.setattr(live, "_get", fake_get)
        result = get_stints(11421)
        medium = sorted((s["lap_start"], s["lap_end"], s["tyre_age_at_start"])
                         for s in result if s["compound"] == "MEDIUM")
        # Before the fix this came back as TWO age-0 rows (1-7, 8-11) --
        # a phantom second MEDIUM set that was never fitted.
        assert medium == [(1, 11, 0)]
