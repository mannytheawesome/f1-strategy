"""
Unit tests for backtest_prerace_projection.py::evaluate_one -- specifically
the `actual_winner_grid` field (added 2026-12-19 for the circuit guide's
"favourite, historically" table, which needs the real winner's grid
position alongside the model's own prediction). No real network calls --
build_prerace_data and the session_result fetch are both monkeypatched.
"""
import backtest_prerace_projection as proj


def _forecast(driver_number, acronym, win_probability, podium_probability):
    return {
        "driver_number": driver_number,
        "acronym": acronym,
        "win_probability": win_probability,
        "podium_probability": podium_probability,
        "predicted_position": 1,
    }


class TestActualWinnerGrid:
    def test_grid_position_pulled_from_pack_grid(self, monkeypatch):
        pack = {
            "projection": {"forecasts": [
                _forecast(1, "VER", 0.6, 0.8),
                _forecast(44, "HAM", 0.3, 0.7),
            ]},
            "grid": [{"acronym": "VER", "position": 3}, {"acronym": "HAM", "position": 1}],
        }
        monkeypatch.setattr(proj, "build_prerace_data", lambda mk: pack)
        # HAM actually won, despite VER being the model's favourite.
        monkeypatch.setattr(proj, "_real_result", lambda rsk: {1: 2, 44: 1})

        result = proj.evaluate_one(meeting_key=123, race_session_key=456)

        assert result["actual_winner_acronym"] == "HAM"
        assert result["actual_winner_grid"] == 1
        assert result["predicted_winner_acronym"] == "VER"
        assert result["winner_hit"] is False

    def test_missing_grid_entry_returns_none_not_a_crash(self, monkeypatch):
        pack = {
            "projection": {"forecasts": [_forecast(1, "VER", 1.0, 1.0)]},
            "grid": [],  # e.g. starting_grid unavailable for this meeting
        }
        monkeypatch.setattr(proj, "build_prerace_data", lambda mk: pack)
        monkeypatch.setattr(proj, "_real_result", lambda rsk: {1: 1})

        result = proj.evaluate_one(meeting_key=123, race_session_key=456)

        assert result["actual_winner_grid"] is None
        assert result["winner_hit"] is True
