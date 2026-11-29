"""
Unit tests for data.live_timing_feed's pure logic -- the deep-merge and
extraction functions that turn F1's raw live-timing message shapes into
the {driver_number: [{"compound","new","total_laps"}, ...]} structure
engine.tyre_inventory consumes. No network: these exercise the parsing
exactly as it will run against real messages, with synthetic ones shaped
like real F1 TimingAppData payloads (confirmed against the darshjoshi/
pitwall project's own field reads).
"""
import json
import os

from datetime import datetime, timedelta, timezone

from data.live_timing_feed import (
    _deep_merge, _session_finished, _plausibly_really_over,
    extract_tyre_flags, load_captured_flags,
)


class TestDeepMerge:
    def test_leaf_value_overwrites(self):
        assert _deep_merge({"a": 1}, {"a": 2}) == {"a": 2}

    def test_nested_dicts_recurse(self):
        base = {"Lines": {"44": {"Position": "1"}}}
        update = {"Lines": {"44": {"Position": "2"}}}
        assert _deep_merge(base, update) == {"Lines": {"44": {"Position": "2"}}}

    def test_keys_only_in_base_are_preserved(self):
        base = {"Lines": {"44": {"Position": "1", "GapToLeader": "0"}}}
        update = {"Lines": {"44": {"Position": "2"}}}
        merged = _deep_merge(base, update)
        assert merged["Lines"]["44"] == {"Position": "2", "GapToLeader": "0"}

    def test_new_driver_added_by_delta(self):
        base = {"Lines": {"44": {"Position": "1"}}}
        update = {"Lines": {"63": {"Position": "2"}}}
        merged = _deep_merge(base, update)
        assert set(merged["Lines"]) == {"44", "63"}

    def test_non_dict_update_replaces_base_entirely(self):
        assert _deep_merge({"a": 1}, "not a dict") == "not a dict"

    def test_none_base_takes_the_update_wholesale(self):
        assert _deep_merge(None, {"a": 1}) == {"a": 1}


class TestExtractTyreFlags:
    def test_reads_genuine_new_flag_not_an_age_guess(self):
        # Real shape: Lines keyed by driver number as a string, each with a
        # Stints list; New is the string "true"/"false" F1's feed actually
        # sends, not a Python bool.
        state = {
            "TimingAppData": {
                "Lines": {
                    "12": {"Stints": [
                        {"Compound": "MEDIUM", "New": "true", "TotalLaps": 6},
                        {"Compound": "SOFT", "New": "true", "TotalLaps": 3},
                        {"Compound": "SOFT", "New": "false", "TotalLaps": 3},
                    ]},
                }
            }
        }
        flags = extract_tyre_flags(state)
        assert flags[12] == [
            {"compound": "MEDIUM", "new": True, "total_laps": 6},
            {"compound": "SOFT", "new": True, "total_laps": 3},
            {"compound": "SOFT", "new": False, "total_laps": 3},
        ]

    def test_stints_as_dict_keyed_by_index_gets_ordered(self):
        # Some delta messages carry Stints as a dict keyed by string index
        # rather than a list -- must still come out in stint order.
        state = {
            "TimingAppData": {
                "Lines": {
                    "1": {"Stints": {
                        "1": {"Compound": "HARD", "New": "false", "TotalLaps": 10},
                        "0": {"Compound": "SOFT", "New": "true", "TotalLaps": 5},
                    }}
                }
            }
        }
        flags = extract_tyre_flags(state)
        assert [s["compound"] for s in flags[1]] == ["SOFT", "HARD"]

    def test_missing_timing_app_data_returns_empty(self):
        assert extract_tyre_flags({}) == {}
        assert extract_tyre_flags({"TimingAppData": {}}) == {}

    def test_driver_with_no_stints_yet_is_skipped(self):
        state = {"TimingAppData": {"Lines": {"1": {"Stints": []}}}}
        assert extract_tyre_flags(state) == {}

    def test_non_numeric_driver_key_is_skipped_not_raised(self):
        state = {"TimingAppData": {"Lines": {"_kf": {"Stints": [
            {"Compound": "SOFT", "New": "true", "TotalLaps": 1}
        ]}}}}
        assert extract_tyre_flags(state) == {}


class TestSessionFinished:
    def test_finalised_status_is_finished(self):
        assert _session_finished({"SessionStatus": {"Status": "Finalised"}})

    def test_started_status_is_not_finished(self):
        assert not _session_finished({"SessionStatus": {"Status": "Started"}})

    def test_no_status_yet_is_not_finished(self):
        assert not _session_finished({})


class TestPlausiblyReallyOver:
    """Real bug found 2026-11-29: Qatar 2026 Qualifying captures came back
    SHORT exactly for drivers who advanced to a later segment (Q2/Q3) --
    every driver eliminated after Q1 got a complete capture. That's
    `_session_finished` firing on F1's own "Finished" status at the end of
    Q1 itself, not the true end of the whole Qualifying session. Gating it
    on the session's real scheduled end time (minus a grace window) stops
    a segment break from being mistaken for the session actually ending."""

    def test_no_session_end_given_preserves_old_behaviour(self):
        assert _plausibly_really_over(None) is True

    def test_well_before_scheduled_end_is_not_really_over(self):
        far_future = datetime.now(timezone.utc) + timedelta(minutes=20)
        assert _plausibly_really_over(far_future) is False

    def test_within_grace_window_of_scheduled_end_is_really_over(self):
        almost_there = datetime.now(timezone.utc) + timedelta(seconds=60)
        assert _plausibly_really_over(almost_there) is True

    def test_past_scheduled_end_is_really_over(self):
        already_past = datetime.now(timezone.utc) - timedelta(minutes=5)
        assert _plausibly_really_over(already_past) is True

    def test_naive_datetime_is_treated_as_utc(self):
        # OpenF1's date_end strings always carry a timezone, but a caller
        # could still hand this a naive datetime -- must not crash.
        naive_far_future = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=20)
        assert _plausibly_really_over(naive_far_future) is False


class TestLoadCapturedFlags:
    def test_missing_file_returns_none(self, tmp_path):
        assert load_captured_flags(99999, cache_dir=str(tmp_path)) is None

    def test_existing_file_loads_with_int_driver_keys(self, tmp_path):
        path = os.path.join(str(tmp_path), "123.json")
        with open(path, "w") as f:
            json.dump({"12": [{"compound": "SOFT", "new": True, "total_laps": 3}]}, f)
        flags = load_captured_flags(123, cache_dir=str(tmp_path))
        assert flags == {12: [{"compound": "SOFT", "new": True, "total_laps": 3}]}
