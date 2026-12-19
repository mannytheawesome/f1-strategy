"""
Build cache/circuit_guide_extras.json: per-circuit real data for the circuit
guide's "the favourite" (historical pre-race win-odds vs actual winner) and
"year timeline" (SC/VSC/red flag windows + wind) sections --
frontend/circuits.html. Reuses already-validated project code rather than
re-deriving any of it:
  - backtest_prerace_projection.evaluate_one for the favourite row (predicted
    vs actual winner, win %, grid position).
  - engine.restart_calibration._restart_events for real SC/VSC windows (does
    NOT synthesise an end_lap for an event that never formally closes --
    see that module's own docstring).
  - a new _red_flag_events() here, verified against real race control data
    (2023 Australian GP, session_key 7787, 4 real "RED FLAG" messages)
    before being written: a `category=="Flag", flag=="RED"` row marks the
    start, the next `category=="SessionStatus", message=="SESSION STARTED"`
    row marks the restart. An event with no such row after it (a genuine
    red-flag finish) is left with end_lap=None, not guessed.

Wind is a single session-wide average (get_weather_summary's own
wind_speed_avg) -- OpenF1 has no per-lap weather, so this is deliberately
NOT a per-timeline-segment reading (see the plan this was built from).

Run: python3 build_circuit_guide_extras.py [circuit_key ...]
No circuit_key args = every circuit in engine.circuit_guide.CIRCUITS.
Results cached to cache/circuit_guide_extras.json; re-run by hand after
each race weekend completes (same refresh model as
backtest_prerace_projection.py -- no scheduler, resumable per circuit).
"""
import datetime
import json
import os
import sys
import time

sys.path.insert(0, ".")
from data.live import HIST_TTL_FINAL, _cached_get, get_race_control, get_weather_summary
from engine.circuit_guide import ALIASES, CIRCUITS
from engine.prerace import CIRCUIT_LAPS, DEFAULT_LAPS
from engine.restart_calibration import _restart_events
from backtest_prerace_projection import evaluate_one

OUT_FILE = "cache/circuit_guide_extras.json"
YEARS = [2023, 2024, 2025, 2026]


def _circuit_key(circuit_short_name: str) -> str:
    key = (circuit_short_name or "").lower()
    return ALIASES.get(key, key)


def _completed_meetings_by_circuit() -> dict:
    """{circuit_key: [{"year", "meeting_key", "race_session_key"}, ...]},
    real grand prix weekends only, race session already finished, sorted
    oldest -> newest."""
    now = datetime.datetime.now(datetime.timezone.utc)
    out: dict = {}
    for year in YEARS:
        try:
            # Past seasons' meeting lists never change -- cached ~forever
            # (same reasoning as engine/briefing.py's race_list, see
            # CLAUDE.md's HIST_TTL_FINAL note) so re-running this script
            # doesn't re-burn the same OpenF1 rate-limit budget every time.
            meetings = _cached_get(f"cg_extras_meetings:{year}", "meetings",
                                   HIST_TTL_FINAL, year=year)
        except Exception as e:
            print(f"  meetings fetch failed for {year}: {e}")
            continue
        for m in meetings:
            if "grand prix" not in (m.get("meeting_name") or "").lower():
                continue
            if m.get("is_cancelled"):
                # A cancelled meeting's own "Race" session can still carry a
                # real, past date_end (the schedule existed before it was
                # called off) -- without this check it passes every filter
                # below despite no session ever actually running, producing
                # a phantom year with empty/garbage grid+forecasts data.
                # Confirmed real: meeting 1283 (Jeddah, Saudi Arabian GP
                # 2026) and meeting 1282 (Sakhir, Bahrain GP 2026) are both
                # cancelled-but-dated this way.
                continue
            key = _circuit_key(m.get("circuit_short_name"))
            if key not in CIRCUITS:
                continue
            try:
                sessions = _cached_get(f"cg_extras_sessions:{m['meeting_key']}",
                                       "sessions", HIST_TTL_FINAL,
                                       meeting_key=m["meeting_key"])
            except Exception:
                continue
            race = next((s for s in sessions if s.get("session_type") == "Race"), None)
            if not race or not race.get("date_end"):
                continue
            end = datetime.datetime.fromisoformat(race["date_end"].replace("Z", "+00:00"))
            if end >= now:
                continue
            out.setdefault(key, []).append({
                "year": year,
                "meeting_key": m["meeting_key"],
                "race_session_key": race["session_key"],
            })
    for key in out:
        out[key].sort(key=lambda r: r["year"])
    return out


def _red_flag_events(race_session_key: int) -> list[dict]:
    try:
        rc = get_race_control(race_session_key)
    except Exception as e:
        print(f"    race_control fetch failed: {e}")
        return []
    rc = [m for m in rc if m.get("lap_number")]
    rc.sort(key=lambda m: m["date"])
    events: list[dict] = []
    open_event = None
    for m in rc:
        if m.get("category") == "Flag" and m.get("flag") == "RED":
            if open_event is None:
                open_event = {"type": "REDFLAG", "start_lap": m["lap_number"], "end_lap": None}
                events.append(open_event)
        elif (open_event is not None and m.get("category") == "SessionStatus"
              and m.get("message") == "SESSION STARTED"):
            open_event["end_lap"] = m["lap_number"]
            open_event = None
    return events


def _wind_for(race_session_key: int):
    try:
        return get_weather_summary(race_session_key).get("wind_speed_avg")
    except Exception:
        return None


def _build_favourite_row(meeting: dict) -> dict | None:
    result = evaluate_one(meeting["meeting_key"], meeting["race_session_key"])
    if not result:
        return None
    return {
        "year": meeting["year"],
        "predicted_acronym": result["predicted_winner_acronym"],
        "predicted_win_pct": result["predicted_winner_win_pct"],
        "actual_acronym": result["actual_winner_acronym"],
        "actual_grid": result["actual_winner_grid"],
        "hit": result["winner_hit"],
    }


def _build_timeline_row(circuit_key: str, meeting: dict) -> dict:
    try:
        sc_vsc = _restart_events(meeting["race_session_key"])
    except Exception as e:
        print(f"    SC/VSC parse failed: {e}")
        sc_vsc = []
    events = ([{"type": e["type"], "start_lap": e["start_lap"], "end_lap": e["end_lap"]}
               for e in sc_vsc]
              + _red_flag_events(meeting["race_session_key"]))
    events.sort(key=lambda e: e["start_lap"])
    return {
        "year": meeting["year"],
        "total_laps": CIRCUIT_LAPS.get(circuit_key, DEFAULT_LAPS),
        "events": events,
        "wind_speed_avg": _wind_for(meeting["race_session_key"]),
    }


def build_circuit(key: str, meetings: list[dict]) -> dict:
    # Each meeting's favourite row alone (build_prerace_data) makes many real
    # OpenF1 calls -- a short pause between meetings keeps this comfortably
    # under the ~30 req/min limit instead of relying purely on evaluate_one's
    # own internal retries.
    favourites, timeline = [], []
    for i, m in enumerate(meetings):
        if i > 0:
            time.sleep(8)
        print(f"  {key} {m['year']} (meeting {m['meeting_key']})...")
        row = _build_favourite_row(m)
        if row:
            favourites.append(row)
        timeline.append(_build_timeline_row(key, m))
    return {"favourites": favourites, "timeline": timeline}


def main():
    requested = sys.argv[1:] or list(CIRCUITS.keys())
    by_circuit = _completed_meetings_by_circuit()

    cache = {}
    if os.path.exists(OUT_FILE):
        with open(OUT_FILE) as f:
            cache = json.load(f)

    for key in requested:
        meetings = by_circuit.get(key, [])
        if not meetings:
            print(f"{key}: no completed real grand prix weekends found, skipping")
            continue
        print(f"{key}: {len(meetings)} real race weekend(s)")
        cache[key] = build_circuit(key, meetings)
        os.makedirs("cache", exist_ok=True)
        with open(OUT_FILE, "w") as f:
            json.dump(cache, f, indent=1)

    print(f"done -- wrote {OUT_FILE}")


if __name__ == "__main__":
    main()
