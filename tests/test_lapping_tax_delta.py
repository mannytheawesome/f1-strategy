"""Tests for engine/lapping_tax_delta.py's live/bootstrap fallback
lookup (same pattern as engine/overtake_delta.py)."""
import engine.lapping_tax_delta as delta


class TestTaxPerCarFor:
    def test_uses_live_measured_value_when_present(self, monkeypatch):
        monkeypatch.setattr(delta, "_load_live", lambda: {
            "measured": True, "tax_per_car_s": 0.7, "n_samples": 500, "window_s": 30.0})
        tax, measured, n = delta.tax_per_car_for()
        assert (tax, measured, n) == (0.7, True, 500)
        assert delta.traffic_window_for() == 30.0

    def test_falls_back_to_bootstrap_when_live_reports_unmeasured(self, monkeypatch):
        monkeypatch.setattr(delta, "_load_live",
                            lambda: {"measured": False, "reason": "noisy"})
        tax, measured, n = delta.tax_per_car_for()
        assert measured is False
        assert tax == delta.TAX_PER_CAR_S_BOOTSTRAP
        assert delta.traffic_window_for() == delta.TRAFFIC_WINDOW_S_BOOTSTRAP

    def test_falls_back_to_bootstrap_when_no_live_file(self, monkeypatch):
        monkeypatch.setattr(delta, "_load_live", lambda: None)
        tax, measured, n = delta.tax_per_car_for()
        assert (tax, measured, n) == (delta.TAX_PER_CAR_S_BOOTSTRAP, True,
                                       delta.BOOTSTRAP_N_SAMPLES)
