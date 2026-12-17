"""Tests for engine.briefing's editorial-redesign phase A additions
(2026-12-17): _grade_stops's per-stop `explain` string and
_prerace_scorecard's baseline-comparison fields."""
import engine.briefing as briefing
from engine.predictor import DegCurve, SCEvent, SC_PIT_FACTOR


def _curve(compound, deg_rate, baseline):
    return DegCurve(compound=compound, deg_rate=deg_rate, baseline=baseline,
                    data_points=20, confidence="HIGH", sessions=["RACE"])


CURVES = {"SOFT": _curve("SOFT", 0.10, 90.0), "MEDIUM": _curve("MEDIUM", 0.05, 91.0)}

STINTS_BY_DRIVER = {
    44: [
        {"driver_number": 44, "compound": "SOFT", "lap_start": 1,
         "tyre_age_at_start": 0},
        {"driver_number": 44, "compound": "MEDIUM", "lap_start": 21,
         "tyre_age_at_start": 0},
    ],
}


class TestGradeStopsExplain:
    def test_explain_states_condition_cost_and_rule(self):
        out = briefing._grade_stops(STINTS_BY_DRIVER, {44: "HAM"}, CURVES,
                                    sc_events=[], pit_loss=22.0, total_laps=50)
        assert len(out) == 1
        stop = out[0]
        assert stop["lap"] == 20
        explain = stop["explain"]
        assert "Pitted lap 20 onto MEDIUM" in explain
        assert "SOFT already 20 laps old" in explain
        assert f"{stop['gain_s']:+.1f}s over the next 5 laps" in explain
        assert f"→ {stop['grade'].upper()}." in explain
        # No neutralisation clause when the stop wasn't under SC/VSC.
        assert "neutralised" not in explain.lower()

    def test_explain_names_the_sc_discount_when_neutralised(self):
        sc_events = [SCEvent(start_lap=18, end_lap=20, type="SC")]
        out = briefing._grade_stops(STINTS_BY_DRIVER, {44: "HAM"}, CURVES,
                                    sc_events=sc_events, pit_loss=22.0, total_laps=50)
        stop = out[0]
        assert stop["neutralised"] == "SC"
        pct = round((1 - SC_PIT_FACTOR) * 100)
        assert f"stop neutralised under SC (pit lane {pct}% cheaper than green)" in stop["explain"]


class TestVsBaseline:
    def test_sharper_than_usual_below_threshold(self):
        assert briefing._vs_baseline(briefing.BACKTEST_BASELINE_MAE - 0.5) == "sharper than usual"

    def test_rougher_than_usual_above_threshold(self):
        assert briefing._vs_baseline(briefing.BACKTEST_BASELINE_MAE + 0.5) == "rougher than usual"

    def test_about_average_within_band(self):
        assert briefing._vs_baseline(briefing.BACKTEST_BASELINE_MAE + 0.1) == "about average"
        assert briefing._vs_baseline(briefing.BACKTEST_BASELINE_MAE - 0.1) == "about average"


class TestPreraceScorecardBaseline:
    def test_scorecard_carries_baseline_fields(self, monkeypatch, tmp_path):
        monkeypatch.setattr(briefing, "BRIEFING_DIR", str(tmp_path))

        fake_pack = {
            "sources": [{"session_key": 1}],
            "projection": {"forecasts": [
                {"acronym": "VER", "predicted_position": 1},
                {"acronym": "HAM", "predicted_position": 2},
            ]},
            "doors": {"expected_movers": {"gainers": [], "losers": []}},
        }
        monkeypatch.setattr("engine.prerace.build_prerace_data", lambda mk: fake_pack)
        monkeypatch.setattr("engine.prerace.PACK_VERSION", 1)

        results = [
            {"acronym": "VER", "position": 1, "grid_position": 1, "retired": False},
            {"acronym": "HAM", "position": 2, "grid_position": 2, "retired": False},
        ]
        sc = briefing._prerace_scorecard(meeting_key=999, results=results)

        assert sc is not None
        assert sc["baseline_mae"] == briefing.BACKTEST_BASELINE_MAE
        assert sc["vs_baseline"] == briefing._vs_baseline(sc["projection_mae"])
