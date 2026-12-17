"""
Unit tests for data/recalibrator.py's background job wiring. The actual
calibration logic is tested in test_undercut_calibration.py,
test_restart_calibration.py, test_overtake_calibration.py, and
test_lapping_tax_calibration.py -- these just check the loop calls all
four and survives any one failing, no real network/threads. All four
calibrations must always be mocked here: leaving any one real means a
full historical OpenF1 backfill runs inline during the test (confirmed
the hard way -- the restart calibration alone took ~100s for a first,
uncached run, and the lapping-tax one similarly on 2026-12-17 when this
test suite wasn't yet updated for the fourth calibration).
"""
import data.recalibrator as recal


def _mock_all(monkeypatch, calls, *, undercut=None, restart=None, overtake=None,
              lapping_tax=None):
    monkeypatch.setattr("engine.undercut_calibration.run_incremental_calibration",
                        undercut or (lambda: calls.append("undercut")))
    monkeypatch.setattr("engine.restart_calibration.run_incremental_calibration",
                        restart or (lambda: calls.append("restart")))
    monkeypatch.setattr("engine.overtake_calibration.run_incremental_calibration",
                        overtake or (lambda: calls.append("overtake")))
    monkeypatch.setattr("engine.lapping_tax_calibration.run_incremental_calibration",
                        lapping_tax or (lambda: calls.append("lapping_tax")))


class TestRecalibrateOnce:
    def test_calls_all_four_run_incremental_calibrations(self, monkeypatch):
        calls = []
        _mock_all(monkeypatch, calls)
        recal._recalibrate_once()
        assert calls == ["undercut", "restart", "overtake", "lapping_tax"]

    def test_undercut_failure_does_not_block_the_others(self, monkeypatch):
        def boom():
            raise ConnectionError("openf1 down")
        calls = []
        _mock_all(monkeypatch, calls, undercut=boom)
        recal._recalibrate_once()   # must not raise
        assert calls == ["restart", "overtake", "lapping_tax"]

    def test_restart_failure_does_not_block_the_others(self, monkeypatch):
        def boom():
            raise ConnectionError("openf1 down")
        calls = []
        _mock_all(monkeypatch, calls, restart=boom)
        recal._recalibrate_once()   # must not raise
        assert calls == ["undercut", "overtake", "lapping_tax"]

    def test_overtake_failure_does_not_block_the_others(self, monkeypatch):
        def boom():
            raise ConnectionError("openf1 down")
        calls = []
        _mock_all(monkeypatch, calls, overtake=boom)
        recal._recalibrate_once()   # must not raise
        assert calls == ["undercut", "restart", "lapping_tax"]

    def test_lapping_tax_failure_does_not_block_the_others(self, monkeypatch):
        def boom():
            raise ConnectionError("openf1 down")
        calls = []
        _mock_all(monkeypatch, calls, lapping_tax=boom)
        recal._recalibrate_once()   # must not raise
        assert calls == ["undercut", "restart", "overtake"]
