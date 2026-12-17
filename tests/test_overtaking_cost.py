"""
Unit tests for _overtaking_cost (engine/prerace.py) and pass_threshold_for
(engine/overtake_delta.py) -- the overtaking pass-rate threshold, now a
real measurement (engine/overtake_calibration.py) instead of the old
purely-analytical derivation from track_position_weight.
"""
import pytest

import engine.overtake_delta as overtake_delta
from engine.prerace import _overtaking_cost
from engine.overtake_delta import (pass_threshold_for, pass_threshold_n_for,
                                   DEFAULT_OVERTAKE_PASS_THRESHOLD_S,
                                   DEFAULT_OVERTAKE_PASS_THRESHOLD_N)


@pytest.fixture(autouse=True)
def _no_live_calibration_by_default(monkeypatch):
    # Every test here is about the bootstrap dict / wiring in isolation --
    # never let a REAL on-disk calibration file (e.g. one left over from
    # actually running calibrate_overtake_delta.py) leak into these.
    monkeypatch.setattr("engine.overtake_calibration.load_calibration", lambda: None)
    yield


class TestPassThresholdFor:
    def test_falls_back_to_bootstrap_when_no_live_calibration(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {"monza": 0.9})
        assert pass_threshold_for("monza") == 0.9

    def test_unknown_circuit_falls_back_to_default(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {})
        assert pass_threshold_for("some-new-circuit") == DEFAULT_OVERTAKE_PASS_THRESHOLD_S

    def test_prefers_live_calibration_over_bootstrap(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {"monza": 0.9})
        monkeypatch.setattr("engine.overtake_calibration.load_calibration",
                            lambda: {"by_circuit": {"monza": 1.3}, "default": 1.1})
        assert pass_threshold_for("monza") == 1.3

    def test_live_calibration_falls_back_to_its_own_default_for_a_missing_circuit(self, monkeypatch):
        monkeypatch.setattr("engine.overtake_calibration.load_calibration",
                            lambda: {"by_circuit": {"baku": 0.8}, "default": 1.05})
        assert pass_threshold_for("some-uncalibrated-circuit") == 1.05

    def test_circuit_name_is_lowercased(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {"monza": 0.9})
        assert pass_threshold_for("Monza") == 0.9


class TestPassThresholdNFor:
    """editorial-redesign phase D (2026-12-17): the real sample-size
    callout for pass_threshold_for's number. Same live-then-bootstrap
    preference, mirrored test-for-test against TestPassThresholdFor above."""

    def test_falls_back_to_bootstrap_when_no_live_calibration(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_N", {"monza": 1701})
        assert pass_threshold_n_for("monza") == 1701

    def test_unknown_circuit_falls_back_to_default(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_N", {})
        assert pass_threshold_n_for("some-new-circuit") == DEFAULT_OVERTAKE_PASS_THRESHOLD_N

    def test_prefers_live_calibrations_own_per_circuit_count(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_N", {"monza": 1701})
        monkeypatch.setattr("engine.overtake_calibration.load_calibration",
                            lambda: {"by_circuit": {"monza": 1.3},
                                    "by_circuit_n": {"monza": 2500},
                                    "default": 1.1, "n_samples": 50000})
        assert pass_threshold_n_for("monza") == 2500

    def test_old_format_live_file_without_by_circuit_n_falls_back_to_pooled_n_samples(self, monkeypatch):
        # Real backward-compat case: a live calibration file persisted
        # before by_circuit_n existed (confirmed against the actual
        # on-disk var/overtake_delta.json during this change) has no
        # by_circuit_n key at all -- must not crash, and must fall back to
        # the live file's own pooled n_samples (describing the SAME
        # threshold that's actually in use), not the unrelated bootstrap n.
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_N", {"monza": 1701})
        monkeypatch.setattr("engine.overtake_calibration.load_calibration",
                            lambda: {"by_circuit": {"monza": 1.3}, "default": 1.1,
                                    "n_races": 85, "n_samples": 36117})
        assert pass_threshold_n_for("monza") == 36117

    def test_circuit_name_is_lowercased(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_N", {"monza": 1701})
        assert pass_threshold_n_for("Monza") == 1701

    def test_bootstrap_dicts_stay_in_lockstep(self):
        # The real (unmocked) module-level dicts -- a circuit added to
        # OVERTAKE_PASS_THRESHOLD_S without a matching entry here would
        # silently fall back to the pooled default n, understating how
        # specific that circuit's own threshold actually is.
        assert set(overtake_delta.OVERTAKE_PASS_THRESHOLD_N) == set(overtake_delta.OVERTAKE_PASS_THRESHOLD_S)


class TestOvertakingCost:
    def test_pass_threshold_comes_from_the_calibrated_lookup(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {"monaco": 2.4})
        result = _overtaking_cost(78, "monaco")
        assert result["pass_threshold_s_per_lap"] == 2.4

    def test_unknown_circuit_falls_back_to_the_pooled_default(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {})
        result = _overtaking_cost(60, "some-new-circuit-not-in-the-table")
        assert result["pass_threshold_s_per_lap"] == DEFAULT_OVERTAKE_PASS_THRESHOLD_S

    def test_difficulty_label_still_reflects_street_vs_normal(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {})
        assert _overtaking_cost(78, "monaco")["difficulty"] == "hard"
        assert _overtaking_cost(53, "monza")["difficulty"] == "moderate"

    def test_result_shape_is_unchanged_for_downstream_consumers(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {})
        result = _overtaking_cost(60, "silverstone")
        assert set(result.keys()) == {
            "track_position_weight", "battle_window_laps", "gap_assumed_s",
            "pass_threshold_s_per_lap", "pass_threshold_n", "difficulty", "note",
        }

    def test_pass_threshold_n_comes_from_the_calibrated_lookup(self, monkeypatch):
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_S", {"monaco": 2.4})
        monkeypatch.setattr(overtake_delta, "OVERTAKE_PASS_THRESHOLD_N", {"monaco": 500})
        result = _overtaking_cost(78, "monaco")
        assert result["pass_threshold_n"] == 500
        assert "n=500" in result["note"]
