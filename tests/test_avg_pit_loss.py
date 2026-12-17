"""
Unit tests for data.live.get_avg_pit_loss / get_avg_pit_loss_with_n --
previously had NO test coverage at all despite being a real, if small,
calculation (filtering raw pit_duration rows to a plausible 15-35s window
and averaging). Added alongside the editorial-redesign phase D sample-size
sweep (2026-12-17), which split this into a richer (value, n, source)
function and needed its own correctness guarantees, not just the new
fields' presence.
"""
import data.live as live


class TestGetAvgPitLossWithN:
    def test_real_measured_stops_are_averaged_with_their_own_count(self, monkeypatch):
        pits = [{"pit_duration": 20.0}, {"pit_duration": 22.0}, {"pit_duration": 24.0}]
        monkeypatch.setattr(live, "get_pit_data", lambda session_key, ttl: pits)

        loss, n, source = live.get_avg_pit_loss_with_n(1, 10)

        assert loss == 22.0
        assert n == 3
        assert source == "this_race_measured"

    def test_implausible_durations_are_excluded_from_the_average(self, monkeypatch):
        # 5.0 (too short, a data glitch) and 60.0 (too long, likely a
        # red-flag/VSC-affected stop) must both be dropped -- same 15-35s
        # plausibility window the function has always used.
        pits = [{"pit_duration": 20.0}, {"pit_duration": 5.0}, {"pit_duration": 60.0},
               {"pit_duration": 24.0}]
        monkeypatch.setattr(live, "get_pit_data", lambda session_key, ttl: pits)

        loss, n, source = live.get_avg_pit_loss_with_n(1, 10)

        assert n == 2
        assert loss == 22.0

    def test_a_null_pit_duration_row_is_excluded_not_treated_as_zero(self, monkeypatch):
        pits = [{"pit_duration": 20.0}, {"pit_duration": None}, {"driver_number": 1}]
        monkeypatch.setattr(live, "get_pit_data", lambda session_key, ttl: pits)

        loss, n, source = live.get_avg_pit_loss_with_n(1, 10)

        assert n == 1
        assert loss == 20.0

    def test_no_measured_stops_falls_back_to_the_circuit_table(self, monkeypatch):
        monkeypatch.setattr(live, "get_pit_data", lambda session_key, ttl: [])
        monkeypatch.setattr(live, "get_session", lambda session_key: {"circuit_short_name": "Monaco"})

        loss, n, source = live.get_avg_pit_loss_with_n(1, 10)

        assert loss == 18.1   # engine.pit_loss's real measured Monaco figure
        assert n == 102
        assert source == "circuit_measured"

    def test_session_lookup_failure_in_the_fallback_path_does_not_raise(self, monkeypatch):
        monkeypatch.setattr(live, "get_pit_data", lambda session_key, ttl: [])
        def boom(session_key):
            raise ConnectionError("openf1 down")
        monkeypatch.setattr(live, "get_session", boom)

        loss, n, source = live.get_avg_pit_loss_with_n(1, 10)

        from engine.pit_loss import DEFAULT_PIT_LOSS, DEFAULT_PIT_LOSS_N
        assert loss == DEFAULT_PIT_LOSS
        assert n == DEFAULT_PIT_LOSS_N
        assert source == "circuit_measured"


class TestGetAvgPitLossBareWrapper:
    """get_avg_pit_loss must keep returning a bare float for its many
    existing callers (engine/whatif.py, api/routers/strategy.py, etc.) --
    it should be a thin wrapper around get_avg_pit_loss_with_n, not a
    second, independently-maintained implementation."""

    def test_matches_the_richer_functions_first_element(self, monkeypatch):
        pits = [{"pit_duration": 20.0}, {"pit_duration": 22.0}]
        monkeypatch.setattr(live, "get_pit_data", lambda session_key, ttl: pits)

        assert live.get_avg_pit_loss(1, 10) == 21.0

    def test_returns_a_bare_float_not_a_tuple(self, monkeypatch):
        monkeypatch.setattr(live, "get_pit_data", lambda session_key, ttl: [])
        monkeypatch.setattr(live, "get_session", lambda session_key: {"circuit_short_name": ""})

        result = live.get_avg_pit_loss(1, 10)

        assert isinstance(result, float)
