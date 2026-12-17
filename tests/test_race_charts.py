"""Tests for engine.race_charts -- rejoin_map's decision-relevant verdict
line and the lapping-tax wiring (2026-12-17 editorial-redesign phase A),
plus median_lap_reference (phase B)."""
import pytest

import engine.race_charts as rc


def _flat_laps(drivers: dict[int, float], total_laps: int) -> list[dict]:
    """{driver_number: lap_duration} run flat for every lap."""
    out = []
    for num, dur in drivers.items():
        for ln in range(1, total_laps + 1):
            out.append({"driver_number": num, "lap_number": ln, "lap_duration": dur})
    return out


def _laps(entries: list[tuple]) -> list[dict]:
    """entries: (driver_number, lap_number, lap_duration, is_pit_out_lap)."""
    return [{"driver_number": d, "lap_number": ln, "lap_duration": dur,
            "is_pit_out_lap": pit_out} for d, ln, dur, pit_out in entries]


class TestRejoinMapVerdict:
    def test_cites_measured_pass_threshold_plural(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for",
                            lambda circuit: 1.23)
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_n_for",
                            lambda circuit: 1701)
        # Leader at 90s/lap, two backmarkers slightly slower -- both stay
        # within pit_loss of the leader on cumulative time for every lap,
        # so every lap >= 6 (the opening-laps exclusion) ties at
        # rejoin_behind=2; max() keeps the first (earliest) tie, lap 6.
        laps = _flat_laps({1: 90.0, 2: 91.0, 3: 92.0}, 10)
        result = rc.rejoin_map(laps, pit_loss=22.0, total_laps=10, circuit="testcircuit")

        assert result["worst_lap"] == 6
        assert result["worst_count"] == 2
        assert result["verdict"] == (
            "Boxing on lap 6 rejoins the leader behind 2 cars — enough for "
            "a DRS train unless they find 1.23s/lap more pace than the cars ahead "
            "(n=1701 real matched drivers).")

    def test_singular_car_wording(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for",
                            lambda circuit: 1.00)
        laps = _flat_laps({1: 90.0, 2: 91.0}, 10)
        result = rc.rejoin_map(laps, pit_loss=22.0, total_laps=10, circuit="testcircuit")

        assert result["worst_count"] == 1
        assert "1 car —" in result["verdict"]
        assert "1 cars" not in result["verdict"]

    def test_no_trap_means_no_verdict(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for",
                            lambda circuit: 1.00)
        # pit_loss=0 -- a strictly-slower follower's cumulative time is
        # always > leader + 0, so nobody is ever counted as rejoined.
        laps = _flat_laps({1: 90.0, 2: 91.0}, 10)
        result = rc.rejoin_map(laps, pit_loss=0.0, total_laps=10, circuit="testcircuit")

        assert result["worst_count"] == 0
        assert result["verdict"] is None

    def test_default_circuit_argument_does_not_raise(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for",
                            lambda circuit: 1.14)
        laps = _flat_laps({1: 90.0, 2: 91.0}, 10)
        result = rc.rejoin_map(laps, pit_loss=22.0, total_laps=10)
        assert result["verdict"] is not None


class TestLappingTax:
    def test_wires_the_measured_constant_through(self, monkeypatch):
        monkeypatch.setattr("engine.lapping_tax_delta.tax_per_car_for",
                            lambda: (0.58, True, 4061))
        monkeypatch.setattr("engine.lapping_tax_delta.traffic_window_for",
                            lambda: 25.0)
        laps = _flat_laps({1: 90.0, 2: 91.0, 3: 95.0}, 10)
        result = rc.lapping_tax(laps, total_laps=10)

        assert result["measured"] is True
        assert result["tax_per_car_s"] == 0.58
        assert result["n_samples"] == 4061

    def test_unmeasured_fallback_is_flagged(self, monkeypatch):
        monkeypatch.setattr("engine.lapping_tax_delta.tax_per_car_for",
                            lambda: (0.4, False, 0))
        monkeypatch.setattr("engine.lapping_tax_delta.traffic_window_for",
                            lambda: 25.0)
        laps = _flat_laps({1: 90.0, 2: 91.0}, 10)
        result = rc.lapping_tax(laps, total_laps=10)

        assert result["measured"] is False
        assert result["tax_per_car_s"] == 0.4


class TestMedianLapReference:
    def test_reference_is_most_laps_then_best_time(self):
        entries = []
        for ln in range(1, 11):
            entries.append((1, ln, 90.0, False))
            entries.append((2, ln, 91.0, False))
        laps = _laps(entries)
        stints = {1: [{"compound": "SOFT", "lap_start": 1, "lap_end": 10}],
                 2: [{"compound": "SOFT", "lap_start": 1, "lap_end": 10}]}

        result = rc.median_lap_reference(laps, stints, {1: "VER", 2: "HAM"}, 10)

        assert result["reference"]["driver_number"] == 1
        assert result["reference"]["median_lap_s"] == 90.0
        assert result["reference"]["n_clean_laps"] == 10

        d1 = next(d for d in result["drivers"] if d["driver_number"] == 1)
        d2 = next(d for d in result["drivers"] if d["driver_number"] == 2)
        assert d1["is_reference"] is True
        assert d2["is_reference"] is False
        assert all(p["delta"] == pytest.approx(-1.0) for p in d2["points"])
        # Reference driver sorted last, so its line draws on top.
        assert result["drivers"][-1]["driver_number"] == 1

    def test_pit_out_laps_excluded_from_series_and_reference_median(self):
        entries = [(1, ln, 150.0 if ln == 5 else 90.0, ln == 5) for ln in range(1, 11)]
        laps = _laps(entries)
        stints = {1: [{"compound": "SOFT", "lap_start": 1, "lap_end": 10}]}

        result = rc.median_lap_reference(laps, stints, {1: "VER"}, 10)

        assert result is not None
        assert result["reference"]["median_lap_s"] == 90.0
        assert result["reference"]["n_clean_laps"] == 9
        d1 = result["drivers"][0]
        assert all(p["lap"] != 5 for p in d1["points"])

    def test_too_few_reference_clean_laps_returns_none(self):
        laps = _laps([(1, 1, 90.0, False), (1, 2, 90.0, False)])
        stints = {1: [{"compound": "SOFT", "lap_start": 1, "lap_end": 2}]}

        result = rc.median_lap_reference(laps, stints, {1: "VER"}, 2)

        assert result is None

    def test_a_single_fast_lap_gives_a_positive_delta_even_for_a_slower_driver(self):
        # Driver 1 stays the reference (slightly lower race total overall),
        # but driver 2 has one genuinely fast lap (5) mixed in with
        # otherwise-slower laps -- that one lap should read as faster than
        # the reference's median, independent of the rest of their race.
        entries = [(1, ln, 90.0, False) for ln in range(1, 11)]         # total 900
        entries += [(2, ln, 80.0 if ln == 5 else 92.0, False) for ln in range(1, 11)]  # total 908
        laps = _laps(entries)
        stints = {1: [{"compound": "SOFT", "lap_start": 1, "lap_end": 10}],
                 2: [{"compound": "SOFT", "lap_start": 1, "lap_end": 10}]}

        result = rc.median_lap_reference(laps, stints, {1: "VER", 2: "HAM"}, 10)

        assert result["reference"]["driver_number"] == 1
        d2 = next(d for d in result["drivers"] if d["driver_number"] == 2)
        fast_point = next(p for p in d2["points"] if p["lap"] == 5)
        slow_point = next(p for p in d2["points"] if p["lap"] == 6)
        assert fast_point["delta"] == pytest.approx(10.0)
        assert slow_point["delta"] == pytest.approx(-2.0)


def _swap_laps(total_laps: int = 10) -> list[dict]:
    """Two drivers whose cumulative-time order cleanly crosses at lap 8:
    driver 1 leads from lap 1, driver 2 (0.3s/lap faster from lap 2 on)
    closes a 2.0s gap and goes ahead exactly on lap 8."""
    entries = [(1, 1, 89.0, False), (2, 1, 91.0, False)]
    for ln in range(2, total_laps + 1):
        entries.append((1, ln, 90.0, False))
        entries.append((2, ln, 89.7, False))
    return _laps(entries)


class TestClassifyOvertakes:
    def test_small_pace_delta_below_threshold_is_drs_power(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for", lambda c: 1.0)
        laps = _swap_laps()
        result = rc.classify_overtakes(laps, {}, {1: "VER", 2: "HAM"}, 10, "testcircuit")

        assert result["counts"]["drs_power"] == 1
        assert result["counts"]["pace_gap"] == 0
        ev = result["events"][0]
        assert ev["lap"] == 8
        assert ev["winner_acronym"] == "HAM"   # driver 2 is the one who passed
        assert ev["loser_acronym"] == "VER"
        assert ev["mechanism"] == "drs_power"
        assert ev["pace_delta_s"] == pytest.approx(0.3)

    def test_pace_delta_above_threshold_is_pace_gap(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for", lambda c: 0.1)
        laps = _swap_laps()
        result = rc.classify_overtakes(laps, {}, {1: "VER", 2: "HAM"}, 10, "testcircuit")

        assert result["counts"]["pace_gap"] == 1
        assert result["events"][0]["mechanism"] == "pace_gap"

    def test_restart_window_takes_priority_over_everything_else(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for", lambda c: 1.0)
        from engine.predictor import SCEvent
        monkeypatch.setattr("engine.predictor.detect_sc",
                            lambda laps: [SCEvent(start_lap=7, end_lap=7, type="VSC")])
        # A big tyre-age gap too -- restart must still win the classification.
        stints = {1: [{"compound": "HARD", "lap_start": 1, "tyre_age_at_start": 5, "lap_end": 10}],
                 2: [{"compound": "SOFT", "lap_start": 7, "tyre_age_at_start": 0, "lap_end": 10}]}
        laps = _swap_laps()
        result = rc.classify_overtakes(laps, stints, {1: "VER", 2: "HAM"}, 10, "testcircuit")

        assert result["counts"]["restart"] == 1
        assert result["events"][0]["mechanism"] == "restart"

    def test_large_tyre_age_gap_is_tyre_age_offset(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for", lambda c: 1.0)
        # Driver 1 (overtaken) on a 12-lap-old tyre; driver 2 (passer) just
        # pitted (1 lap old) -- an 11-lap gap, over TYRE_AGE_OFFSET_LAPS.
        stints = {1: [{"compound": "HARD", "lap_start": 1, "tyre_age_at_start": 5, "lap_end": 10}],
                 2: [{"compound": "SOFT", "lap_start": 7, "tyre_age_at_start": 0, "lap_end": 10}]}
        laps = _swap_laps()
        result = rc.classify_overtakes(laps, stints, {1: "VER", 2: "HAM"}, 10, "testcircuit")

        assert result["counts"]["tyre_age_offset"] == 1
        ev = result["events"][0]
        assert ev["mechanism"] == "tyre_age_offset"
        assert ev["age_gap_laps"] == 11

    def test_ambiguous_three_car_reorder_is_skipped_not_guessed(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for", lambda c: 1.0)
        # Lap 1 establishes order [1,2,3]; lap 2 reorders all three at once
        # ([3,1,2]) -- no single adjacent pair cleanly swapped, so nothing
        # should be classified for this lap.
        entries = [(1, 1, 90.0, False), (2, 1, 95.0, False), (3, 1, 100.0, False),
                  (1, 2, 90.0, False), (2, 2, 90.0, False), (3, 2, 35.0, False)]
        laps = _laps(entries)
        result = rc.classify_overtakes(laps, {}, {1: "A", 2: "B", 3: "C"}, 2, "testcircuit")

        assert result["events"] == []
        assert sum(result["counts"].values()) == 0

    def test_a_pit_in_lap_spike_is_not_counted_as_a_pace_battle(self, monkeypatch):
        # Real bug caught against live Abu Dhabi 2026 data: one side's lap
        # being an incident/pit-entry-adjacent outlier (not flagged by
        # is_pit_out_lap, which only marks the OUT lap) produced an absurd
        # ~18s/lap "pace gap" pass. Reuses _swap_laps' exact cumulative
        # construction (a genuine order swap at lap 8) but overrides driver
        # 1's lap 8 with a ~108s outlier -- two extra drivers at normal pace
        # keep the field median that lap close to 90s, so the swap should
        # be dropped as incident-adjacent rather than classified at all.
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for", lambda c: 1.0)
        entries = [(1, 1, 89.0, False), (2, 1, 91.0, False),
                  (3, 1, 90.5, False), (4, 1, 90.2, False)]
        for ln in range(2, 11):
            entries.append((1, ln, 108.0 if ln == 8 else 90.0, False))
            entries.append((2, ln, 89.7, False))
            entries.append((3, ln, 90.5, False))
            entries.append((4, ln, 90.2, False))
        laps = _laps(entries)

        result = rc.classify_overtakes(laps, {}, {1: "A", 2: "B", 3: "C", 4: "D"},
                                       10, "testcircuit")

        assert all(e["lap"] != 8 or {e["loser_number"], e["winner_number"]} != {1, 2}
                   for e in result["events"])
