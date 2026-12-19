"""
Unit tests for build_circuit_guide_extras.py -- the circuit guide's
"favourite"/"year timeline" data builder. No real network calls: _get/
get_race_control/get_weather_summary/evaluate_one are all monkeypatched.
"""
import build_circuit_guide_extras as bld


class TestCircuitKey:
    def test_plain_lowercase(self):
        assert bld._circuit_key("Baku") == "baku"

    def test_alias_resolved(self):
        assert bld._circuit_key("Kuala Lumpur") == "sakhir"

    def test_none_is_empty_string(self):
        assert bld._circuit_key(None) == ""


class TestRedFlagEvents:
    def _msg(self, lap, category, flag=None, message=None, date="2023-01-01T00:00:00+00:00"):
        return {"lap_number": lap, "category": category, "flag": flag,
                "message": message, "date": date}

    def test_red_flag_closed_by_session_started(self, monkeypatch):
        # Real shape verified against 2023 Australian GP (session_key 7787):
        # a Flag/RED row opens, a later SessionStatus/SESSION STARTED closes.
        rc = [
            self._msg(8, "Flag", "RED", "RED FLAG", date="t1"),
            self._msg(8, "SessionStatus", None, "SESSION ABORTED", date="t2"),
            self._msg(9, "SessionStatus", None, "SESSION STARTED", date="t3"),
        ]
        monkeypatch.setattr(bld, "get_race_control", lambda sk: rc)

        events = bld._red_flag_events(123)

        assert events == [{"type": "REDFLAG", "start_lap": 8, "end_lap": 9}]

    def test_unclosed_red_flag_is_a_race_ending_finish(self, monkeypatch):
        # The real final red flag of that same race never got a
        # SESSION STARTED after it -- a genuine red-flag finish. Must stay
        # end_lap=None, not a synthesised guess.
        rc = [self._msg(58, "Flag", "RED", "RED FLAG", date="t1")]
        monkeypatch.setattr(bld, "get_race_control", lambda sk: rc)

        events = bld._red_flag_events(123)

        assert events == [{"type": "REDFLAG", "start_lap": 58, "end_lap": None}]

    def test_multiple_red_flags_in_one_race(self, monkeypatch):
        rc = [
            self._msg(8, "Flag", "RED", "RED FLAG", date="t1"),
            self._msg(9, "SessionStatus", None, "SESSION STARTED", date="t2"),
            self._msg(55, "Flag", "RED", "RED FLAG", date="t3"),
            self._msg(56, "SessionStatus", None, "SESSION STARTED", date="t4"),
        ]
        monkeypatch.setattr(bld, "get_race_control", lambda sk: rc)

        events = bld._red_flag_events(123)

        assert [e["start_lap"] for e in events] == [8, 55]
        assert [e["end_lap"] for e in events] == [9, 56]

    def test_fetch_failure_returns_empty_not_a_crash(self, monkeypatch):
        def _boom(sk):
            raise Exception("network")
        monkeypatch.setattr(bld, "get_race_control", _boom)

        assert bld._red_flag_events(123) == []

    def test_ignores_rows_with_no_lap_number(self, monkeypatch):
        rc = [
            {"lap_number": None, "category": "Flag", "flag": "RED",
             "message": "RED FLAG", "date": "t0"},
            self._msg(10, "Flag", "RED", "RED FLAG", date="t1"),
        ]
        monkeypatch.setattr(bld, "get_race_control", lambda sk: rc)

        events = bld._red_flag_events(123)

        assert events == [{"type": "REDFLAG", "start_lap": 10, "end_lap": None}]


class TestCompletedMeetingsByCircuit:
    def test_filters_to_known_circuits_real_grand_prix_and_finished_races(self, monkeypatch):
        monkeypatch.setattr(bld, "CIRCUITS", {"baku": {}})

        def fake_cached_get(cache_key, endpoint, ttl, **kwargs):
            if endpoint == "meetings":
                if kwargs.get("year") != 2023:
                    return []
                return [
                    {"meeting_name": "Azerbaijan Grand Prix", "circuit_short_name": "Baku",
                     "meeting_key": 1},
                    {"meeting_name": "Pre-Season Testing", "circuit_short_name": "Baku",
                     "meeting_key": 2},
                    {"meeting_name": "Italian Grand Prix", "circuit_short_name": "Monza",
                     "meeting_key": 3},
                ]
            if endpoint == "sessions":
                return [{"session_type": "Race", "session_key": 999,
                         "date_end": "2020-01-01T00:00:00+00:00"}]
            raise AssertionError(f"unexpected endpoint {endpoint}")

        monkeypatch.setattr(bld, "_cached_get", fake_cached_get)
        monkeypatch.setattr(bld, "YEARS", [2023])

        out = bld._completed_meetings_by_circuit()

        assert list(out.keys()) == ["baku"]
        assert out["baku"] == [{"year": 2023, "meeting_key": 1, "race_session_key": 999}]

    def test_cancelled_meeting_is_excluded_even_with_a_real_past_date(self, monkeypatch):
        # Confirmed real: meeting 1283 (Jeddah, Saudi Arabian GP 2026) is
        # is_cancelled=True but still carries a genuine past race date_end --
        # without this filter it passes every other check and produces a
        # phantom year with no real grid/forecast data behind it.
        monkeypatch.setattr(bld, "CIRCUITS", {"jeddah": {}})

        def fake_cached_get(cache_key, endpoint, ttl, **kwargs):
            if endpoint == "meetings":
                return [{"meeting_name": "Saudi Arabian Grand Prix",
                         "circuit_short_name": "Jeddah", "meeting_key": 1283,
                         "is_cancelled": True}]
            if endpoint == "sessions":
                return [{"session_type": "Race", "session_key": 999,
                         "date_end": "2020-01-01T00:00:00+00:00"}]
            raise AssertionError

        monkeypatch.setattr(bld, "_cached_get", fake_cached_get)
        monkeypatch.setattr(bld, "YEARS", [2026])

        assert bld._completed_meetings_by_circuit() == {}

    def test_race_not_yet_finished_is_excluded(self, monkeypatch):
        monkeypatch.setattr(bld, "CIRCUITS", {"baku": {}})

        def fake_cached_get(cache_key, endpoint, ttl, **kwargs):
            if endpoint == "meetings":
                return [{"meeting_name": "Azerbaijan Grand Prix",
                         "circuit_short_name": "Baku", "meeting_key": 1}]
            if endpoint == "sessions":
                return [{"session_type": "Race", "session_key": 999,
                         "date_end": "2099-01-01T00:00:00+00:00"}]
            raise AssertionError

        monkeypatch.setattr(bld, "_cached_get", fake_cached_get)
        monkeypatch.setattr(bld, "YEARS", [2023])

        assert bld._completed_meetings_by_circuit() == {}


class TestBuildTimelineRow:
    def test_merges_and_sorts_sc_vsc_and_red_flag_events_by_start_lap(self, monkeypatch):
        monkeypatch.setattr(bld, "_restart_events", lambda rsk: [
            {"type": "VSC", "start_lap": 40, "end_lap": 41},
            {"type": "SC", "start_lap": 2, "end_lap": 4},
        ])
        monkeypatch.setattr(bld, "_red_flag_events", lambda rsk: [
            {"type": "REDFLAG", "start_lap": 20, "end_lap": None},
        ])
        monkeypatch.setattr(bld, "_wind_for", lambda rsk: 1.4)
        monkeypatch.setattr(bld, "CIRCUIT_LAPS", {"baku": 51})

        row = bld._build_timeline_row("baku", {"year": 2026, "race_session_key": 1})

        assert row["total_laps"] == 51
        assert row["wind_speed_avg"] == 1.4
        assert [e["start_lap"] for e in row["events"]] == [2, 20, 40]

    def test_unknown_circuit_falls_back_to_default_laps(self, monkeypatch):
        monkeypatch.setattr(bld, "_restart_events", lambda rsk: [])
        monkeypatch.setattr(bld, "_red_flag_events", lambda rsk: [])
        monkeypatch.setattr(bld, "_wind_for", lambda rsk: None)
        monkeypatch.setattr(bld, "CIRCUIT_LAPS", {})
        monkeypatch.setattr(bld, "DEFAULT_LAPS", 55)

        row = bld._build_timeline_row("some-new-circuit", {"year": 2026, "race_session_key": 1})

        assert row["total_laps"] == 55


class TestBuildFavouriteRow:
    def test_surfaces_evaluate_one_fields(self, monkeypatch):
        monkeypatch.setattr(bld, "evaluate_one", lambda mk, rsk: {
            "predicted_winner_acronym": "VER",
            "predicted_winner_win_pct": 55.0,
            "actual_winner_acronym": "HAM",
            "actual_winner_grid": 3,
            "winner_hit": False,
        })

        row = bld._build_favourite_row({"year": 2024, "meeting_key": 1, "race_session_key": 2})

        assert row == {
            "year": 2024, "predicted_acronym": "VER", "predicted_win_pct": 55.0,
            "actual_acronym": "HAM", "actual_grid": 3, "hit": False,
        }

    def test_none_result_is_skipped_not_a_crash(self, monkeypatch):
        monkeypatch.setattr(bld, "evaluate_one", lambda mk, rsk: None)

        assert bld._build_favourite_row({"year": 2024, "meeting_key": 1,
                                         "race_session_key": 2}) is None
