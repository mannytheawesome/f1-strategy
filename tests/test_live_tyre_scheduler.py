"""
Unit tests for data.live_tyre_scheduler's pure session-window logic --
_live_session_now, which decides whether any session in a season's
calendar is "live" right now. No network, no threads, no asyncio: this is
the one piece of the scheduler that's deterministic given a fixed clock,
so it's tested directly rather than through the background loop.
"""
import threading
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import data.live_tyre_scheduler as scheduler
from data.live_tyre_scheduler import _live_session_now, STARTUP_GRACE_S


def _session(key, start: datetime, end: datetime):
    return {"session_key": key, "date_start": start.isoformat(),
            "date_end": end.isoformat()}


class TestLiveSessionNow:
    def test_session_currently_between_start_and_end_is_live(self):
        now = datetime(2026, 11, 1, 13, 0, tzinfo=timezone.utc)
        sessions = [_session(1, now - timedelta(minutes=30), now + timedelta(minutes=30))]
        with patch("data.live_tyre_scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = now
            result = _live_session_now(sessions)
        assert result is not None
        assert result["session_key"] == 1

    def test_session_in_the_past_is_not_live(self):
        now = datetime(2026, 11, 1, 13, 0, tzinfo=timezone.utc)
        sessions = [_session(1, now - timedelta(hours=5), now - timedelta(hours=3))]
        with patch("data.live_tyre_scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = now
            assert _live_session_now(sessions) is None

    def test_session_in_the_future_beyond_grace_is_not_live(self):
        now = datetime(2026, 11, 1, 13, 0, tzinfo=timezone.utc)
        sessions = [_session(1, now + timedelta(hours=2), now + timedelta(hours=3))]
        with patch("data.live_tyre_scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = now
            assert _live_session_now(sessions) is None

    def test_session_starting_within_the_startup_grace_window_is_live(self):
        now = datetime(2026, 11, 1, 13, 0, tzinfo=timezone.utc)
        sessions = [_session(1, now + timedelta(seconds=STARTUP_GRACE_S - 10),
                             now + timedelta(hours=1))]
        with patch("data.live_tyre_scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = now
            assert _live_session_now(sessions) is not None

    def test_missing_date_fields_are_skipped_not_raised(self):
        sessions = [{"session_key": 1}, {"session_key": 2, "date_start": "bad"}]
        assert _live_session_now(sessions) is None

    def test_naive_datetimes_are_treated_as_utc(self):
        # OpenF1 sometimes returns timestamps with no explicit offset --
        # must still compare correctly against an aware "now".
        now = datetime(2026, 11, 1, 13, 0, tzinfo=timezone.utc)
        sessions = [{
            "session_key": 1,
            "date_start": (now - timedelta(minutes=10)).replace(tzinfo=None).isoformat(),
            "date_end": (now + timedelta(minutes=10)).replace(tzinfo=None).isoformat(),
        }]
        with patch("data.live_tyre_scheduler.datetime") as mock_dt:
            mock_dt.now.return_value = now
            assert _live_session_now(sessions) is not None

    def test_empty_calendar_is_not_live(self):
        assert _live_session_now([]) is None


class TestTickPassesRealSessionEndThrough:
    """Real bug found 2026-11-29: capture_session had no way to tell a
    Qualifying segment break (Q1/Q2 ending) from the whole session really
    being over, because it never knew the session's actual scheduled end
    time. _tick already has that real `date_end` on hand (it's how it
    decided the session is live in the first place) -- it must pass it
    through to _run_capture/capture_session, not just the session_key."""

    def teardown_method(self):
        with scheduler._lock:
            scheduler._capturing.clear()

    def test_run_capture_called_with_parsed_session_end(self):
        now = datetime(2026, 11, 1, 13, 0, tzinfo=timezone.utc)
        end = now + timedelta(minutes=30)
        sessions = [{"session_key": 42,
                     "date_start": (now - timedelta(minutes=10)).isoformat(),
                     "date_end": end.isoformat()}]
        captured_args = {}

        def fake_thread_start(self):
            captured_args["args"] = self._args

        with patch("data.live_tyre_scheduler.datetime") as mock_dt, \
             patch("data.live.get_season_sessions", return_value=sessions), \
             patch.object(threading.Thread, "start", fake_thread_start):
            mock_dt.now.return_value = now
            scheduler._tick()

        assert captured_args["args"][0] == 42
        session_end_arg = captured_args["args"][1]
        assert session_end_arg == end

    def test_missing_date_end_passes_none_through(self):
        now = datetime(2026, 11, 1, 13, 0, tzinfo=timezone.utc)
        sessions = [{"session_key": 43,
                     "date_start": (now - timedelta(minutes=10)).isoformat(),
                     "date_end": (now + timedelta(minutes=30)).isoformat()}]
        # Simulate a live session dict missing date_end entirely (defensive case).
        live_session_no_end = {"session_key": 43}
        captured_args = {}

        def fake_thread_start(self):
            captured_args["args"] = self._args

        with patch("data.live_tyre_scheduler._live_session_now", return_value=live_session_no_end), \
             patch("data.live.get_season_sessions", return_value=sessions), \
             patch.object(threading.Thread, "start", fake_thread_start):
            scheduler._tick()

        assert captured_args["args"][0] == 43
        assert captured_args["args"][1] is None
