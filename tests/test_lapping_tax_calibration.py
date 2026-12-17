"""
Unit tests for engine/lapping_tax_calibration.py -- the live,
self-updating measurement of the leader's "lapping tax" (replacing the
two flatly invented constants engine/race_charts.py::lapping_tax used
to ship with).

No real network calls here -- _completed_races/_leader_lap_records (the
parts that would hit OpenF1) are monkeypatched or exercised purely on
synthetic bucket data throughout; these tests exercise the bucket-
fitting, window-sweep, and incremental-skip logic in isolation.
"""
import json

import pytest

import engine.lapping_tax_calibration as calib


@pytest.fixture(autouse=True)
def _isolated_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(calib, "LAPPING_TAX_RACES_CACHE_PATH", str(tmp_path / "races.json"))
    monkeypatch.setattr(calib, "LAPPING_TAX_DATA_PATH", str(tmp_path / "output.json"))
    yield


class TestBucket:
    def test_caps_at_max_bucket(self):
        assert calib._bucket(0) == 0
        assert calib._bucket(3) == 3
        assert calib._bucket(5) == calib.MAX_BUCKET


class TestFitTaxPerCar:
    def test_perfectly_linear_trend(self):
        medians = {0: -3.0, 1: -2.0, 2: -1.0, 3: 0.0}
        assert calib._fit_tax_per_car(medians) == pytest.approx(1.0)

    def test_needs_at_least_two_points(self):
        assert calib._fit_tax_per_car({0: -1.0}) is None

    def test_robust_to_one_noisy_bucket(self):
        # Buckets 0,1,3 rise cleanly by 1.0/step; bucket 2 is a noisy
        # outlier far below trend -- Theil-Sen's median-of-slopes should
        # still land on the real 1.0 trend, not be dragged by the one
        # bad pairwise slope through bucket 2.
        medians = {0: -3.0, 1: -2.0, 2: -10.0, 3: 0.0}
        assert calib._fit_tax_per_car(medians) == pytest.approx(1.0)


def _records(residuals_by_bucket: dict[int, list[float]], window_s: float = 25.0) -> list[dict]:
    """Records whose `gaps` produce exactly the requested in-traffic
    bucket count under `window_s`, each paired with one residual value."""
    out = []
    for bucket, residuals in residuals_by_bucket.items():
        for r in residuals:
            gaps = [(window_s - 1, True)] * bucket
            out.append({"lap": 1, "residual": r, "gaps": gaps})
    return out


class TestEvaluateWindow:
    def test_clean_monotonic_trend_is_measured(self):
        residuals = {b: [base + i * 0.01 for i in range(25)]
                    for b, base in ((0, -3.0), (1, -2.0), (2, -1.0), (3, 0.0))}
        result = calib._evaluate_window(_records(residuals), window_s=25.0)
        assert result is not None
        assert result["n_buckets_trusted"] == 4
        assert result["monotonicity"] == 1.0
        assert result["tax_per_car_s"] == pytest.approx(1.0, abs=0.05)

    def test_too_few_samples_per_bucket_returns_none(self):
        residuals = {0: [-3.0] * 5, 1: [-2.0] * 5}   # below MIN_BUCKET_SAMPLES
        assert calib._evaluate_window(_records(residuals), window_s=25.0) is None

    def test_non_monotonic_trend_is_still_scored_but_flagged(self):
        residuals = {0: [-1.0] * 25, 1: [-5.0] * 25,   # worse than bucket 0 -- backwards
                    2: [-1.0] * 25, 3: [0.0] * 25}
        result = calib._evaluate_window(_records(residuals), window_s=25.0)
        assert result is not None
        assert result["monotonicity"] < 1.0


class TestAggregate:
    def test_no_candidate_window_clears_the_sample_floor(self):
        races_cache = {"1": {"circuit": "monza", "name": "Italy", "year": 2026,
                             "records": [{"lap": 1, "residual": -1.0, "gaps": []}]}}
        agg = calib.aggregate(races_cache)
        assert agg["measured"] is False
        assert "reason" in agg

    def test_clean_signal_is_measured_true(self):
        records = []
        for bucket, base in ((0, -3.0), (1, -2.0), (2, -1.0), (3, 0.0)):
            for i in range(30):
                records.append({"lap": i, "residual": base + i * 0.001,
                               "gaps": [(24.0, True)] * bucket})
        races_cache = {"1": {"circuit": "monza", "name": "Italy", "year": 2026,
                             "records": records}}
        agg = calib.aggregate(races_cache)
        assert agg["measured"] is True
        assert agg["window_s"] in calib.WINDOW_CANDIDATES_S
        assert agg["tax_per_car_s"] > 0

    def test_best_candidate_not_monotonic_is_reported_honestly(self):
        records = []
        for bucket, base in ((0, -1.0), (1, -5.0), (2, -1.0), (3, 0.0)):
            for i in range(30):
                records.append({"lap": i, "residual": base + i * 0.001,
                               "gaps": [(24.0, True)] * bucket})
        races_cache = {"1": {"circuit": "monza", "name": "Italy", "year": 2026,
                             "records": records}}
        agg = calib.aggregate(races_cache)
        assert agg["measured"] is False
        assert agg["reason"] == "best candidate window wasn't cleanly monotonic"


class TestEvaluateOneRetries:
    def test_persistent_failure_returns_none_without_raising(self, monkeypatch):
        def _boom(key):
            raise RuntimeError("boom")
        monkeypatch.setattr(calib, "_leader_lap_records", _boom)
        monkeypatch.setattr(calib, "RETRY_DELAY_S", 0)
        result = calib.evaluate_one({"race_session_key": 1, "circuit": "monza",
                                     "name": "Italy", "year": 2026})
        assert result is None


class TestRunIncrementalCalibration:
    def test_skips_races_already_in_the_persisted_cache(self, monkeypatch):
        calib._save_json(calib.LAPPING_TAX_RACES_CACHE_PATH,
                         {"42": {"circuit": "monza", "name": "Italy", "year": 2026,
                                "records": []}})
        monkeypatch.setattr(calib, "_completed_races",
                            lambda year: [{"meeting_key": 42, "race_session_key": 999,
                                          "circuit": "monza", "name": "Italy", "year": 2026}])
        calls = []
        monkeypatch.setattr(calib, "evaluate_one", lambda r: calls.append(r) or None)

        calib.run_incremental_calibration(years=(2026,))

        assert calls == []   # already-cached race was never re-evaluated
