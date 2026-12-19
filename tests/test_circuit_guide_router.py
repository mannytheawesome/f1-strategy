"""
Unit tests for api/routers/circuits.py's merge of build_circuit_guide_extras.py's
cache file (favourites/timeline) into the /api/circuit_guide response.
"""
import json

import api.routers.circuits as router


class TestLoadExtras:
    def test_missing_file_returns_empty_lists(self, monkeypatch):
        monkeypatch.setattr(router, "EXTRAS_FILE", "/nonexistent/path.json")
        assert router._load_extras("baku") == {"favourites": [], "timeline": []}

    def test_circuit_present_in_cache(self, monkeypatch, tmp_path):
        f = tmp_path / "extras.json"
        f.write_text(json.dumps({"baku": {"favourites": [{"year": 2024}], "timeline": []}}))
        monkeypatch.setattr(router, "EXTRAS_FILE", str(f))

        assert router._load_extras("baku") == {"favourites": [{"year": 2024}], "timeline": []}

    def test_circuit_absent_from_cache_returns_empty_lists(self, monkeypatch, tmp_path):
        f = tmp_path / "extras.json"
        f.write_text(json.dumps({"monza": {"favourites": [], "timeline": []}}))
        monkeypatch.setattr(router, "EXTRAS_FILE", str(f))

        assert router._load_extras("baku") == {"favourites": [], "timeline": []}

    def test_corrupt_cache_file_does_not_crash(self, monkeypatch, tmp_path):
        f = tmp_path / "extras.json"
        f.write_text("not valid json {{{")
        monkeypatch.setattr(router, "EXTRAS_FILE", str(f))

        assert router._load_extras("baku") == {"favourites": [], "timeline": []}


class TestCircuitGuideEndpoint:
    def test_merges_favourites_and_timeline_into_guide(self, monkeypatch):
        monkeypatch.setattr(router, "get_circuit_guide", lambda c: {"corners": []})
        monkeypatch.setattr(router, "pit_loss_for", lambda c: 20.0)
        monkeypatch.setattr(router, "_load_extras", lambda c: {
            "favourites": [{"year": 2026, "hit": True}],
            "timeline": [{"year": 2026, "events": []}],
        })

        result = router.circuit_guide("baku")

        assert result["favourites"] == [{"year": 2026, "hit": True}]
        assert result["timeline"] == [{"year": 2026, "events": []}]
        assert result["corners"] == []
