"""Tests for engine.race_charts -- currently covers rejoin_map's
decision-relevant verdict line (2026-12-17 editorial-redesign phase A)."""
import engine.race_charts as rc


def _flat_laps(drivers: dict[int, float], total_laps: int) -> list[dict]:
    """{driver_number: lap_duration} run flat for every lap."""
    out = []
    for num, dur in drivers.items():
        for ln in range(1, total_laps + 1):
            out.append({"driver_number": num, "lap_number": ln, "lap_duration": dur})
    return out


class TestRejoinMapVerdict:
    def test_cites_measured_pass_threshold_plural(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_delta.pass_threshold_for",
                            lambda circuit: 1.23)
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
            "a DRS train unless they find 1.23s/lap more pace than the cars ahead.")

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
