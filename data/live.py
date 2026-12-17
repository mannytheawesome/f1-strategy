"""
OpenF1 live data client.
Polls the OpenF1 API during a session and builds a live picture of
each driver's stint/tyre state, lap times, sector times, and track position.
"""

import os
import time
import json
import sqlite3
import threading
import requests
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Optional

BASE = "https://api.openf1.org/v1"
TOKEN_URL = "https://api.openf1.org/token"

# OpenF1 live data requires a paid subscription (free tier is historical-only:
# data is unavailable from 30 min before to 30 min after each session).
# Supply OPENF1_USERNAME + OPENF1_PASSWORD in Railway env vars to enable live
# access. We exchange credentials for an OAuth2 bearer token and refresh it
# automatically before it expires. Never log or expose these values.


def _load_dotenv():
    """Populate os.environ from a repo-root .env if present, without adding a
    dependency. Real environment variables always win, so Railway's env vars
    are never overridden. This lets local monitor relaunches pick up creds from
    a gitignored .env instead of relying on whatever shell exported them."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, ".env")
    if not os.path.isfile(path):
        return
    try:
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key, val = key.strip(), val.strip().strip('"').strip("'")
                os.environ.setdefault(key, val)
    except OSError:
        pass


_load_dotenv()

OPENF1_USERNAME = os.environ.get("OPENF1_USERNAME", "")
OPENF1_PASSWORD = os.environ.get("OPENF1_PASSWORD", "")

# Token state — refreshed automatically, guarded by a lock for thread safety
_oauth_token: str = ""
_oauth_expires_at: float = 0.0
_oauth_lock = threading.Lock()

# Diagnostics only — never store credential values here, just outcomes.
_last_token_attempt_at: float = 0.0
_last_token_success: bool = False
_last_token_error: str = ""


def _fetch_oauth_token() -> tuple[str, int]:
    """POST credentials to OpenF1 token endpoint, return (access_token, ttl_seconds)."""
    resp = requests.post(
        TOKEN_URL,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"username": OPENF1_USERNAME, "password": OPENF1_PASSWORD},
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], int(data.get("expires_in", 3600))


def _get_oauth_token() -> str:
    """Return a valid bearer token, refreshing 60s before expiry."""
    global _oauth_token, _oauth_expires_at
    global _last_token_attempt_at, _last_token_success, _last_token_error
    with _oauth_lock:
        if not OPENF1_USERNAME or not OPENF1_PASSWORD:
            _last_token_attempt_at = time.time()
            _last_token_success = False
            _last_token_error = "OPENF1_USERNAME/OPENF1_PASSWORD not set"
            return ""
        if time.time() < _oauth_expires_at - 60 and _oauth_token:
            return _oauth_token
        _last_token_attempt_at = time.time()
        try:
            token, ttl = _fetch_oauth_token()
            _oauth_token = token
            _oauth_expires_at = time.time() + ttl
            _last_token_success = True
            _last_token_error = ""
            return _oauth_token
        except Exception as e:
            _last_token_success = False
            _last_token_error = str(e)[:200]
            print(f"[auth] OAuth token refresh failed: {e}")
            return _oauth_token  # return stale token if we have one


def get_auth_diagnostics() -> dict:
    """Safe-to-expose snapshot of OpenF1 auth state — never returns credential
    or token values, only presence/length/outcome, for remote debugging."""
    _get_oauth_token()  # trigger a fresh attempt if the cached token is stale
    return {
        "openf1_username_set": bool(OPENF1_USERNAME),
        "openf1_username_length": len(OPENF1_USERNAME),
        "openf1_password_set": bool(OPENF1_PASSWORD),
        "openf1_password_length": len(OPENF1_PASSWORD),
        "token_cached": bool(_oauth_token),
        "token_expires_in_s": max(0, round(_oauth_expires_at - time.time())) if _oauth_token else 0,
        "last_attempt_at": (
            datetime.fromtimestamp(_last_token_attempt_at, tz=timezone.utc).isoformat()
            if _last_token_attempt_at else None
        ),
        "last_attempt_success": _last_token_success,
        "last_attempt_error": _last_token_error,
    }


def _auth_headers() -> dict:
    token = _get_oauth_token()
    if token:
        return {"Authorization": f"Bearer {token}"}
    return {}

# ---------------------------------------------------------------------------
# In-memory cache, backed by a persistent disk cache (L2) — avoids
# re-fetching static historical data, and avoids re-fetching it AGAIN after
# every redeploy, which previously wiped this in-memory dict from scratch
# each time. The disk layer only stores entries with ttl >= HIST_TTL (skips
# the frequent 10s live-polling writes, which gain nothing from surviving a
# restart and would just add I/O to the hottest path for no benefit).
# ---------------------------------------------------------------------------

_cache: dict = {}
_cache_lock = threading.Lock()
# OpenF1 sponsor tier allows 60 req/min. Live state needs 5 endpoints
# (laps/stints/drivers/positions/intervals) per refresh + fast interval and
# sector polling on top. TTL=10s keeps the total comfortably under budget.
LIVE_TTL = 10      # seconds — re-fetch live session data frequently
HIST_TTL = 3600    # seconds — historical data never changes
# For data provably tied to a long-since-completed race (post-race debriefs,
# the season schedule/podiums, standings) — NOT a safe default for anything
# reachable while a session could still be live or has *just* ended, since
# OpenF1 can lag briefly finalising the last laps of a session. Only wired
# into call sites that are already filtered to `date_end` well in the past.
HIST_TTL_FINAL = 10 * 365 * 24 * 3600   # ~10 years — "forever" in practice

HTTP_CACHE_DB_PATH = os.environ.get("HTTP_CACHE_DB_PATH", "var/http_cache.db")
_disk_lock = threading.Lock()


def _disk_conn() -> sqlite3.Connection:
    dirname = os.path.dirname(HTTP_CACHE_DB_PATH)
    if dirname:
        os.makedirs(dirname, exist_ok=True)
    conn = sqlite3.connect(HTTP_CACHE_DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS cache (
        key TEXT PRIMARY KEY, data TEXT NOT NULL,
        fetched_at REAL NOT NULL, ttl REAL NOT NULL
    )""")
    return conn


def _disk_get(key: str):
    with _disk_lock:
        conn = _disk_conn()
        try:
            row = conn.execute(
                "SELECT data, fetched_at, ttl FROM cache WHERE key=?", (key,)).fetchone()
        finally:
            conn.close()
    if row is None:
        return None
    data_json, fetched_at, ttl = row
    try:
        return json.loads(data_json), fetched_at, ttl
    except Exception:
        return None


def _disk_set(key: str, data, fetched_at: float, ttl: float):
    try:
        data_json = json.dumps(data)
    except TypeError:
        return   # not JSON-serialisable — memory-only for this entry
    with _disk_lock:
        conn = _disk_conn()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO cache (key, data, fetched_at, ttl) VALUES (?, ?, ?, ?)",
                (key, data_json, fetched_at, ttl))
            conn.commit()
        finally:
            conn.close()


def _cache_get(key: str, max_age: float | None = None):
    """Freshness is reader-decided: an entry is served only if it is younger
    than BOTH the TTL it was stored with and the caller's max_age. This stops
    a long-TTL writer (e.g. /api/predict fetching race laps with HIST_TTL)
    from pinning hour-old data onto short-TTL readers (/api/live) during a
    live session — the bug that froze the live board mid-race.

    On an in-memory miss, falls through to the disk cache (survives a
    restart/redeploy) before treating it as a genuine miss."""
    with _cache_lock:
        entry = _cache.get(key)
    if entry is None:
        disk = _disk_get(key)
        if disk is None:
            return None
        entry = disk
        with _cache_lock:
            _cache.setdefault(key, entry)
    data, fetched_at, stored_ttl = entry
    limit = stored_ttl if max_age is None else min(stored_ttl, max_age)
    if time.time() - fetched_at > limit:
        if time.time() - fetched_at > stored_ttl:
            with _cache_lock:
                _cache.pop(key, None)
        return None
    return data

def _cache_set(key: str, data, ttl: float):
    fetched_at = time.time()
    with _cache_lock:
        _cache[key] = (data, fetched_at, ttl)
    if ttl >= HIST_TTL:
        _disk_set(key, data, fetched_at, ttl)

def _ttl_for_session(session: dict) -> float:
    """Historical sessions get a long TTL; live sessions get a short one."""
    from dateutil.parser import parse as parse_dt
    end_str = session.get("date_end", "")
    if not end_str:
        return LIVE_TTL
    try:
        end_dt = parse_dt(end_str)
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - end_dt).total_seconds() > 300:
            return HIST_TTL
    except Exception:
        pass
    return LIVE_TTL


# ---------------------------------------------------------------------------
# Data shapes
# ---------------------------------------------------------------------------

@dataclass
class Stint:
    driver_number: int
    stint_number: int
    compound: str
    tyre_age_at_start: int
    lap_start: int
    lap_end: Optional[int] = None

    @property
    def current_tyre_age(self) -> Optional[int]:
        if self.lap_end is None:
            return None
        return self.tyre_age_at_start + (self.lap_end - self.lap_start)


@dataclass
class SectorTimes:
    s1: Optional[float] = None
    s2: Optional[float] = None
    s3: Optional[float] = None


@dataclass
class DriverState:
    driver_number: int
    acronym: str
    team: str
    team_colour: str = "#ffffff"
    position: Optional[int] = None
    grid_position: Optional[int] = None
    current_lap: int = 0
    retired: bool = False
    gap_to_leader: Optional[str] = None   # e.g. "+1 LAP", "12.345", "RETIRED"
    interval: Optional[str] = None
    stints: list = field(default_factory=list)
    lap_times: list = field(default_factory=list)
    lap_sectors: list = field(default_factory=list)
    best_sectors: SectorTimes = field(default_factory=SectorTimes)
    track_x: Optional[float] = None
    track_y: Optional[float] = None

    @property
    def current_stint(self) -> Optional[Stint]:
        return self.stints[-1] if self.stints else None

    @property
    def tyre_age(self) -> Optional[int]:
        s = self.current_stint
        if s is None:
            return None
        return max(0, s.tyre_age_at_start + (self.current_lap - s.lap_start))

    @property
    def last_lap_time(self) -> Optional[float]:
        return self.lap_times[-1][1] if self.lap_times else None

    @property
    def last_sectors(self) -> SectorTimes:
        if not self.lap_sectors:
            return SectorTimes()
        _, s1, s2, s3 = self.lap_sectors[-1]
        return SectorTimes(s1=s1, s2=s2, s3=s3)

    @property
    def positions_delta(self) -> Optional[int]:
        """Positive = gained positions, negative = lost. None if retired."""
        if self.retired or self.grid_position is None or self.position is None:
            return None
        return self.grid_position - self.position


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

# Stale store: last-known-good data with no expiry. Served when OpenF1
# is down/rate-limited so a transient upstream failure never 502s a live page.
_stale: dict = {}


# Endpoints where an OpenF1 404 means "no rows for this filter yet" rather
# than a real error — the first minutes of a live session 404 on these until
# the first data lands, and that must render as an empty board, not a 502.
_EMPTY_ON_404 = {"laps", "stints", "position", "intervals", "location",
                 "race_control", "pit", "weather", "drivers"}


def _get(endpoint: str, **params) -> list:
    last_err = None
    for attempt in range(2):
        try:
            r = requests.get(f"{BASE}/{endpoint}", params=params,
                             headers=_auth_headers(), timeout=30)
            if r.status_code == 404 and endpoint in _EMPTY_ON_404:
                return []
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_err = e
            if attempt == 0:
                time.sleep(1.5)
    raise last_err


_fetch_locks: dict[str, threading.Lock] = {}
_fetch_locks_guard = threading.Lock()


def _lock_for(key: str) -> threading.Lock:
    with _fetch_locks_guard:
        lock = _fetch_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _fetch_locks[key] = lock
        return lock


def _cached_get(cache_key: str, endpoint: str, ttl: float, **params):
    """FastAPI runs these sync route handlers in a thread pool, so several
    requests can genuinely race on the same cold cache key -- e.g. a page
    load fires /api/races, /api/standings, and /api/next_meeting together,
    and right after a redeploy all three can miss the season sessions list
    at once. Without a per-key lock each would independently re-fetch from
    OpenF1 (the sharing _season_sessions/_season_meetings was built for
    would only hold up for requests that happen to land sequentially, not
    genuinely concurrent ones) -- a second thread now blocks on the first
    thread's fetch and re-checks the cache instead of duplicating it."""
    hit = _cache_get(cache_key, max_age=ttl)
    if hit is not None:
        return hit
    with _lock_for(cache_key):
        hit = _cache_get(cache_key, max_age=ttl)
        if hit is not None:
            return hit
        try:
            data = _get(endpoint, **params)
        except Exception:
            with _cache_lock:
                stale = _stale.get(cache_key)
            if stale is not None:
                return stale
            raise
        _cache_set(cache_key, data, ttl)
        with _cache_lock:
            _stale[cache_key] = data
        return data


def get_latest_session() -> dict:
    rows = _cached_get("session:latest", "sessions", 30, session_key="latest")
    return rows[0]


def get_session(session_key: int) -> dict:
    rows = _cached_get(f"session:{session_key}", "sessions", HIST_TTL, session_key=session_key)
    return rows[0]


def get_drivers(session_key: int, ttl: float = HIST_TTL) -> dict[int, dict]:
    rows = _cached_get(f"drivers:{session_key}", "drivers", ttl, session_key=session_key)
    return {r["driver_number"]: r for r in rows}


# Shared by api/routers/briefings.py (races list, standings) and
# engine/standings.py (championship context fed into the pre-race pack) --
# one cached fetch of the season's sessions either way, not a duplicated one
# per caller. 10 min TTL: short enough to pick up a newly-added session
# without every one of these callers independently re-fetching the whole
# season list on every page load (the bug this TTL was originally sized for).
SEASON_SESSIONS_TTL = 600


def get_season_sessions(year: int) -> list[dict]:
    return _cached_get(f"season_sessions:{year}", "sessions", SEASON_SESSIONS_TTL, year=year)


PIT_BOUNDARY_TOLERANCE_LAPS = 2

def get_pit_stops(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    """Real pit-lane visits -- OpenF1's own `pit` endpoint, a completely
    separate record from `stints` (timed off the pit-lane loop, not
    inferred from tyre/compound reporting). Used by get_stints to catch a
    real gap found 2026-10-05: on a race with heavy, SC-clustered pit
    activity (the 2026 Bahrain GP), `stints` simply has no row at all for
    some genuine same-compound pit stops -- e.g. the real winner's actual
    laps-33 and laps-43 stops (both confirmed here, and in Pirelli's own
    published pit-stop graphic) are completely absent from his `stints`
    rows, which show one unbroken 46-lap stint from lap 10 to the flag.
    Confirmed on 4 of the race's 20 drivers checked by hand; `stints` alone
    silently under-counts `stops` and renders one artificially long stint
    bar instead of the real 2-3 separate ones for every driver it affects."""
    return _cached_get(f"pit:{session_key}", "pit", ttl, session_key=session_key)


def _merge_stints_without_matching_pit_stop(stints: list[dict], pits: list[dict]) -> list[dict]:
    """The inverse of _split_stints_on_missing_pit_stops: collapse a stint
    boundary that `stints` reports but no real pit-lane visit backs at all.

    Confirmed 2026-10-06 against Pirelli's own pit-stop graphic for the 2026
    Bahrain GP (meeting 1308): this race's formation lap was red-flagged
    ("STARTING PROCEDURE SUSPENDED" -> "SESSION STARTED", ~48 minutes apart,
    both logged at lap 1 in race_control), and teams freely swapped tyres on
    the grid during the stoppage -- no pit lane involved, so none of it
    appears in `pit`. `stints` records each grid-side swap as its own row
    anyway, inflating a driver's real stop count (e.g. a user-reported case,
    HAM: SOFT(1)+MEDIUM(2-31) in `stints`, but no pit-lane visit anywhere
    near lap 2 -- Pirelli and `pit` both show a single continuous 31-lap SOFT
    stint). Checked field-wide: 20 of 22 drivers in this race had at least
    one such phantom boundary; merging them all with this rule brought the
    field's total stop count to exactly 73 -- an exact match for `pit`'s own
    independent total, not just a rough improvement.

    A boundary is real if some real pit lap falls within
    PIT_BOUNDARY_TOLERANCE_LAPS of it; otherwise the two stints either side
    are merged into one, keeping the EARLIER stint's compound and
    tyre_age_at_start (validated against VER, HAM, COL -- each merges down to
    exactly the single compound Pirelli shows for that opening stint).

    Matching is a one-to-one nearest assignment, not "any boundary within
    tolerance": with stints this short (several drivers had three
    sub-3-lap stints back to back before the race proper began), a single
    real pit lap sitting between two raw boundaries could otherwise
    "confirm" both of them and leave a genuine phantom boundary standing.
    LEC's SOFT(1)-INTERMEDIATE(2-3) boundary at lap 1 and its real lap-3 pit
    stop are only 2 laps apart (within tolerance), but that pit lap belongs
    to the lap-3 boundary, not the lap-1 one -- a loose "within tolerance"
    check confirmed both and left the phantom lap-1 split in place; the
    nearest-match assignment (closest pairs claimed first, each pit lap and
    each boundary used at most once) correctly leaves only the lap-1
    boundary unconfirmed and merges it, while keeping LEC's genuine lap-3
    stop (and his real second compound) untouched.

    This only ever merges a boundary nothing confirms; it never relabels a
    compound on a stint whose boundary IS pit-confirmed, so it can't repeat
    the mistake of the earlier (rejected) "trust the first entry" fix -- it
    doesn't guess at compound identity, only at whether a boundary is real."""
    if not pits:
        return stints
    pit_laps_by_driver: dict[int, set[int]] = {}
    for p in pits:
        lap = p.get("lap_number")
        num = p.get("driver_number")
        if lap is not None and num is not None:
            pit_laps_by_driver.setdefault(num, set()).add(lap)

    by_driver: dict[int, list[dict]] = {}
    for s in stints:
        by_driver.setdefault(s.get("driver_number"), []).append(s)

    out: list[dict] = []
    for num, driver_stints in by_driver.items():
        driver_stints = sorted(driver_stints, key=lambda s: s["lap_start"])
        if len(driver_stints) < 2:
            out.extend(driver_stints)
            continue
        real_pit_laps = pit_laps_by_driver.get(num, set())
        boundaries = [s["lap_end"] for s in driver_stints[:-1]]

        candidates = sorted(
            (abs(b - L), bi, L)
            for bi, b in enumerate(boundaries)
            for L in real_pit_laps
            if abs(b - L) <= PIT_BOUNDARY_TOLERANCE_LAPS
        )
        confirmed_boundaries: set[int] = set()
        claimed_pit_laps: set[int] = set()
        for _, bi, L in candidates:
            if bi in confirmed_boundaries or L in claimed_pit_laps:
                continue
            confirmed_boundaries.add(bi)
            claimed_pit_laps.add(L)

        merged = [dict(driver_stints[0])]
        for i, s in enumerate(driver_stints[1:]):
            if i in confirmed_boundaries:
                merged.append(dict(s))
            else:
                merged[-1]["lap_end"] = s["lap_end"]
        out.extend(merged)
    return out


def _confirmed_continuation_lap_starts(rows: list[dict]) -> dict[int, set[int]]:
    """Per driver, the lap_start values where a RAW (pre-merge) stint row's
    own tyre_age_at_start already proves it's the same physical tyre as an
    earlier row -- same compound, same implied fitting lap
    (lap_start - tyre_age_at_start) -- i.e. exactly the evidence
    _merge_stint_fragments' own "sets" pass uses to fold two rows into one
    span. Confirmed 2026-11-29 against real Qatar 2026 data: RUS's FP1 had
    a genuine, OpenF1-confirmed pit-lane visit at lap 7 (47.3s lane time)
    that was a no-tyre-change box stop -- the following row's
    tyre_age_at_start=6 is the data itself saying nothing was swapped. That
    gets correctly merged away by _merge_stint_fragments, but
    _split_stints_on_missing_pit_stops used to see a real pit lap with no
    surviving boundary nearby and "fix" that by re-splitting the merged
    span AND resetting tyre_age_at_start to 0 -- inventing a brand new
    MEDIUM set that was never fitted, straight from data that had already
    proven the opposite. Used to keep that pass from re-deciding a question
    the merge step already answered with harder evidence than "there's an
    unexplained real pit lap nearby"."""
    by_driver: dict[int, list[dict]] = {}
    for s in rows:
        by_driver.setdefault(s.get("driver_number"), []).append(s)
    out: dict[int, set[int]] = {}
    for num, driver_rows in by_driver.items():
        driver_rows = sorted(driver_rows, key=lambda s: s["lap_start"])
        seen_keys: set[tuple] = set()
        confirmed: set[int] = set()
        for s in driver_rows:
            key = (s.get("compound"), s["lap_start"] - (s.get("tyre_age_at_start") or 0))
            if key in seen_keys:
                confirmed.add(s["lap_start"])
            seen_keys.add(key)
        if confirmed:
            out[num] = confirmed
    return out


def _split_stints_on_missing_pit_stops(
        stints: list[dict], pits: list[dict],
        confirmed_continuation_by_driver: dict[int, set[int]] | None = None,
) -> list[dict]:
    """Insert a stint boundary for any real pit-lane visit (get_pit_stops)
    that `stints` has no row boundary for at all -- see get_pit_stops'
    docstring. A real pit lap already reflected as some stint's own
    lap_start-1 (a genuine compound-change row exists) is left untouched;
    only a pit lap that falls strictly inside an existing stint's span
    triggers a split, at that lap, keeping the same compound either side
    (the only reasonable default -- `stints` gave us no compound for
    whatever was actually fitted) and resetting tyre_age_at_start to 0 for
    the new second half, since a real pit visit is strong evidence a
    different physical set went on even when the compound reads the same --
    UNLESS confirmed_continuation_by_driver already proves otherwise for
    that exact lap (see that function's docstring): a real pit lap that
    lands on a boundary the raw data itself already showed was a same-tyre
    continuation is a no-tyre-change box stop, not a missing split."""
    if not pits:
        return stints
    pit_laps_by_driver: dict[int, set[int]] = {}
    for p in pits:
        lap = p.get("lap_number")
        num = p.get("driver_number")
        if lap is not None and num is not None:
            pit_laps_by_driver.setdefault(num, set()).add(lap)

    by_driver: dict[int, list[dict]] = {}
    for s in stints:
        by_driver.setdefault(s.get("driver_number"), []).append(s)

    out: list[dict] = []
    for num, driver_stints in by_driver.items():
        driver_stints = sorted(driver_stints, key=lambda s: s["lap_start"])
        known_boundaries = {s["lap_start"] for s in driver_stints}
        real_pit_laps = pit_laps_by_driver.get(num, set())
        confirmed_laps = (confirmed_continuation_by_driver or {}).get(num, set())

        result = []
        for s in driver_stints:
            # A pit on lap L means the driver is back out on lap L+1 -- that's
            # the boundary to check for, not the pit lap itself. But some of
            # this race's own stint rows land that boundary a lap or two late
            # (found directly: a real, Pirelli-confirmed lap-33 stop already
            # correctly reflected by an existing stint ending at lap 34, one
            # lap later than the naive L+1=34 check expected) -- an exact-
            # match check treated that as still "missing" and inserted a
            # redundant split, fragmenting one real stint into a genuine
            # piece plus a nonsensical 1-lap sliver. A pit lap within
            # PIT_BOUNDARY_TOLERANCE_LAPS of this stint's own start or end is
            # therefore treated as already accounted for by that nearby
            # boundary, not genuinely missing. Likewise a pit lap within
            # tolerance of a CONFIRMED same-tyre continuation lap (see
            # _confirmed_continuation_lap_starts) is a known no-tyre-change
            # box stop, not a missing split either.
            missing = sorted(
                L for L in real_pit_laps
                if s["lap_end"] is not None and s["lap_start"] < L < s["lap_end"]
                and (L + 1) not in known_boundaries
                and abs(L - s["lap_start"]) > PIT_BOUNDARY_TOLERANCE_LAPS
                and abs(s["lap_end"] - L) > PIT_BOUNDARY_TOLERANCE_LAPS
                and not any(abs(L - c) <= PIT_BOUNDARY_TOLERANCE_LAPS for c in confirmed_laps)
            )
            if not missing:
                result.append(s)
                continue
            cursor = s["lap_start"]
            age_at_cursor = s.get("tyre_age_at_start") or 0
            remaining = dict(s)
            for L in missing:
                piece = {**remaining, "lap_start": cursor, "lap_end": L,
                         "tyre_age_at_start": age_at_cursor}
                result.append(piece)
                age_at_cursor = 0   # new physical set after a real pit visit
                cursor = L + 1
            remaining = {**remaining, "lap_start": cursor, "lap_end": s["lap_end"],
                        "tyre_age_at_start": age_at_cursor}
            result.append(remaining)
        out.extend(result)
    return out


# A stint whose `compound` OpenF1 never reported at all (raw value is
# null, not just slow to backfill) and that this project has independently
# verified against Pirelli's own published pit-stop graphic. Keyed by
# (session_key, driver_number, stint_number) so it can only ever fill a
# specific, confirmed-missing value -- never override a compound OpenF1
# DID report (that risk, and why it's not an automatic rule, is the same
# reasoning documented in CLAUDE.md for the suspended-start compound
# mislabeling that was deliberately left unfixed).
KNOWN_COMPOUND_GAPS: dict[tuple[int, int, int], str] = {
    # 2026 Australian GP (meeting 1279, session 11234): 6 drivers' opening
    # stint has compound=null with tyre_age_at_start=2 (a used/scrubbed
    # set, not a live-session backfill gap) -- Pirelli's graphic confirms
    # MEDIUM for every one of them.
    (11234, 10, 1): "MEDIUM",   # GAS
    (11234, 11, 1): "MEDIUM",   # PER
    (11234, 23, 1): "MEDIUM",   # ALB
    (11234, 30, 1): "MEDIUM",   # LAW
    (11234, 31, 1): "MEDIUM",   # OCO
    (11234, 63, 1): "MEDIUM",   # RUS
}


def get_raw_stints(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    """Stint rows, null-sanitised ONLY -- one row per real OpenF1
    stint_number, none of get_stints' fragment-merging/pit-boundary
    heuristics applied. This is the same granularity as F1's own live
    timing feed (data.live_timing_feed) reports its per-stint New/used
    flags at -- confirmed directly against real Qatar 2026 data, where the
    real captured flag list for a session lined up position-for-position
    with this function's output but NOT with get_stints' merged output
    (which folds some of those same raw rows together, silently breaking
    the positional correspondence live_flags_by_session's matching in
    engine.tyre_inventory.compute_inventory depends on). Use this instead
    of get_stints specifically when feeding a session that has real
    captured live flags (data.live_timing_feed.load_captured_flags) into
    compute_inventory -- the live flags already solve the physical-tyre-
    boundary question get_stints' merge heuristics exist to approximate,
    so merging first only risks re-fragmenting or re-aligning something
    the ground truth already settled. Every other caller should keep using
    get_stints, which still runs this same sanitising step first."""
    rows = _cached_get(f"stints:{session_key}", "stints", ttl, session_key=session_key)
    out = []
    for s in rows:
        if s.get("lap_start") is None:
            continue   # a stint with no start lap isn't usable yet
        if s.get("lap_end") is not None and s["lap_end"] < s["lap_start"]:
            continue   # inverted bounds — a corrupt row, not a stint
        if (s.get("tyre_age_at_start") is None or s.get("stint_number") is None
                or s.get("compound") is None):
            gap_key = (session_key, s.get("driver_number"), s.get("stint_number"))
            s = {**s,
                 "tyre_age_at_start": s.get("tyre_age_at_start") or 0,
                 "stint_number": s.get("stint_number") or 0,
                 "compound": s.get("compound") or KNOWN_COMPOUND_GAPS.get(gap_key) or "UNKNOWN"}
        out.append(s)
    return out


def get_stints(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    """Stint rows, sanitised: live sessions emit rows with null fields
    (tyre_age_at_start, lap_start, compound) before OpenF1 backfills them,
    and downstream arithmetic assumes ints. Coerce once here so every
    consumer — engine, briefings, what-if — stays null-safe."""
    out = get_raw_stints(session_key, ttl)
    merged = _merge_stint_fragments(out)
    # From the RAW (pre-merge) rows, not `merged` -- a span that
    # _merge_stint_fragments has already folded together no longer carries
    # the individual lap_start of whatever got absorbed into it, which is
    # exactly the lap _split_stints_on_missing_pit_stops needs to recognise
    # as an already-explained same-tyre continuation (see that function's
    # docstring).
    confirmed = _confirmed_continuation_lap_starts(out)
    try:
        pits = get_pit_stops(session_key, ttl)
    except Exception:
        pits = []
    # Order matters: a real pit stop can be hidden *inside* an over-long raw
    # stint (get_pit_stops' docstring case) -- split those out first, so the
    # phantom-boundary merge below only ever collapses a boundary that truly
    # has no real stop anywhere near it, not one that merely hasn't been
    # revealed yet.
    split = _split_stints_on_missing_pit_stops(merged, pits, confirmed)
    return _merge_stints_without_matching_pit_stop(split, pits)


def _merge_stint_fragments(rows: list[dict]) -> list[dict]:
    """Rejoin stint rows that OpenF1 split mid-set.

    OpenF1 sometimes emits one physical stint as several rows — often 1-lap
    slivers around a restart or a mid-race event, e.g.
        HARD 37-66 (age 0) | HARD 67-67 (age 0) | HARD 68-68 (age 0) | HARD 69-70 (age 32)
    which is one HARD set run from lap 37 to the flag. Left alone these fragments
    invent extra stops and push a driver past the tyre allocation (that example
    read as four *new* HARD sets, when only two are allocated).

    A following row continues the same physical set when it shares the compound
    and its tyre age has kept counting from the previous row's start:
        age_b == age_a + (lap_start_b - lap_start_a)
    A genuine stop onto a fresh set resets the age to 0, so real same-compound
    stops (a second new HARD, say) are preserved untouched.
    """
    by_driver: dict[int, list[dict]] = {}
    for s in rows:
        by_driver.setdefault(s.get("driver_number"), []).append(s)

    merged: list[dict] = []
    for _, stints in by_driver.items():
        stints = sorted(stints, key=lambda s: s["lap_start"])

        # OpenF1 sometimes re-emits one physical stint as several rows that
        # ALL carry the same stint_number -- no pit-lane visit anywhere
        # between them, just a live-data correction republished mid-session.
        # Confirmed directly against real Austin 2026 data: several drivers'
        # qualifying/practice SOFT stint_number 2 or 3 appeared as 2-3
        # separate rows of 3-9 laps each, every one tyre_age_at_start=0 --
        # each inflated that driver's race-morning tyre-availability count
        # by a full extra set (traced against F1.com's own published chart,
        # which didn't show the extra set). The age-arithmetic key below
        # only catches this for short 1-2 lap slivers (the restart case it
        # was built for, see the docstring example); these fragments are
        # longer and slip through untouched. stint_number is OpenF1's own
        # authoritative grouping -- two rows sharing a REAL one (not the
        # sanitizer's 0 fallback for missing data, which several genuinely
        # different stints could share) are the same physical stint by
        # definition, whatever their individual ages/lengths say. Merge
        # those first, unconditionally, before the fallback logic below.
        by_num: dict[int, dict] = {}
        pre_merged: list[dict] = []
        for s in stints:
            sn = s.get("stint_number")
            if not sn:   # 0/None -- no real stint_number to anchor on
                pre_merged.append(s)
                continue
            keep = by_num.get(sn)
            if keep is None:
                by_num[sn] = dict(s)
                pre_merged.append(by_num[sn])
                continue
            ends = [e for e in (keep.get("lap_end"), s.get("lap_end")) if e is not None]
            keep["lap_end"] = max(ends) if ends else None
            if s["lap_start"] < keep["lap_start"]:
                keep["lap_start"] = s["lap_start"]
                keep["tyre_age_at_start"] = s.get("tyre_age_at_start") or 0
        stints = sorted(pre_merged, key=lambda s: s["lap_start"])

        # Rows of one physical set share a compound and an implied fitting lap
        # (lap_start - tyre_age), because the age keeps counting on that set.
        sets: dict[tuple, dict] = {}
        for s in stints:
            key = (s.get("compound"), s["lap_start"] - (s.get("tyre_age_at_start") or 0))
            keep = sets.get(key)
            if keep is None:
                sets[key] = dict(s)
                continue
            ends = [e for e in (keep.get("lap_end"), s.get("lap_end")) if e is not None]
            keep["lap_end"] = max(ends) if ends else None
            if s["lap_start"] < keep["lap_start"]:
                keep["lap_start"] = s["lap_start"]
                keep["tyre_age_at_start"] = s.get("tyre_age_at_start") or 0

        spans = sorted(sets.values(), key=lambda s: s["lap_start"])

        def length(s):
            return (s["lap_end"] - s["lap_start"] + 1) if s.get("lap_end") is not None else 1

        # A driver is on one set at a time, so a span sitting entirely inside
        # another is a duplicate slice, not a stint. (Typically a 1-lap row at
        # the start overlapping the real opening stint.)
        kept = []
        for s in spans:
            s_end = s.get("lap_end")
            contained = any(
                o is not s and o.get("lap_end") is not None and s_end is not None
                and o["lap_start"] <= s["lap_start"] and s_end <= o["lap_end"]
                and length(o) > length(s)
                for o in spans
            )
            if not contained:
                kept.append(s)

        # Slivers whose age is reported as 0 mid-set look like fresh sets, so the
        # age arithmetic above can't rejoin them. But you cannot pit, run a lap or
        # two, and pit again onto the same compound — a very short run touching a
        # same-compound neighbour is a fragment of it.
        out: list[dict] = []
        for s in sorted(kept, key=lambda s: s["lap_start"]):
            prev = out[-1] if out else None
            if (prev and prev.get("compound") == s.get("compound")
                    and prev.get("lap_end") is not None
                    and s["lap_start"] <= prev["lap_end"] + 1
                    and min(length(prev), length(s)) <= 2):
                ends = [e for e in (prev.get("lap_end"), s.get("lap_end")) if e is not None]
                prev["lap_end"] = max(ends) if ends else None
            else:
                out.append(s)
        merged.extend(out)
    return merged


def get_laps(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    return _cached_get(f"laps:{session_key}", "laps", ttl, session_key=session_key)


def get_weather(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    """
    Weather snapshots for the session. Fields include: air_temperature,
    track_temperature, rainfall, humidity, wind_speed, wind_direction, pressure.
    Cached for HIST_TTL on finished sessions; caller should pass LIVE_TTL live.
    """
    return _cached_get(f"weather:{session_key}", "weather", ttl, session_key=session_key)


def get_race_control(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    """
    Official race control messages: SC deployments, VSC, yellow/red flags,
    DRS enabled/disabled, etc. Use flag field: 'SAFETY CAR', 'VIRTUAL SAFETY CAR',
    'RED', 'YELLOW', 'DOUBLE YELLOW', 'CLEAR', 'GREEN', 'CHEQUERED'.
    scope field: 'Track' (whole track) or 'Sector' (localised).
    """
    return _cached_get(f"race_control:{session_key}", "race_control", ttl, session_key=session_key)


def get_pit_data(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    """
    Measured pit stop durations per driver per lap.
    pit_duration: total time from pit entry to exit (includes stationary time).
    lane_duration: time in pit lane (slightly different metric on some circuits).
    """
    return _cached_get(f"pit:{session_key}", "pit", ttl, session_key=session_key)


def get_weather_summary(session_key: int, ttl: float = HIST_TTL) -> dict:
    """
    Aggregate weather stats for the session: min/max/avg track temp, any rainfall.
    Returns a flat dict suitable for including in API responses.
    """
    rows = get_weather(session_key, ttl)
    if not rows:
        return {}
    track_temps = [r["track_temperature"] for r in rows if r.get("track_temperature")]
    air_temps   = [r["air_temperature"]   for r in rows if r.get("air_temperature")]
    rainfalls   = [r["rainfall"]          for r in rows if r.get("rainfall") is not None]
    wind_speeds = [r["wind_speed"]        for r in rows if r.get("wind_speed") is not None]
    return {
        "track_temp_avg": round(sum(track_temps)/len(track_temps), 1) if track_temps else None,
        "track_temp_max": round(max(track_temps), 1) if track_temps else None,
        "track_temp_min": round(min(track_temps), 1) if track_temps else None,
        "air_temp_avg":   round(sum(air_temps)/len(air_temps), 1) if air_temps else None,
        "rainfall":       max(rainfalls) > 0 if rainfalls else False,
        "wind_speed_avg": round(sum(wind_speeds)/len(wind_speeds), 1) if wind_speeds else None,
        "sample_count":   len(rows),
    }


def get_sc_laps_from_race_control(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    """
    Extract SC/VSC events from official race control messages.
    Returns list of {type: 'SC'|'VSC', start_lap, end_lap} dicts,
    which can be passed directly to detect_sc or used alongside it.
    """
    messages = get_race_control(session_key, ttl)
    events = []
    active: dict[str, int | None] = {"SC": None, "VSC": None}

    for msg in sorted(messages, key=lambda m: m.get("date", "")):
        lap  = msg.get("lap_number")
        text = (msg.get("message") or "").upper()
        # OpenF1 reports neutralisations as category="SafetyCar" rows whose state
        # lives in the message text — `flag` and `scope` are null on these rows,
        # so matching on them (as this used to) silently found nothing. Observed
        # wordings: "SAFETY CAR DEPLOYED" / "SAFETY CAR IN THIS LAP",
        # "VSC DEPLOYED" / "VSC ENDING", "VIRTUAL SAFETY CAR DEPLOYED" / "... ENDING".
        if msg.get("category") != "SafetyCar" or not text:
            continue

        # "VIRTUAL SAFETY CAR ..." also contains "SAFETY CAR", so test VSC first.
        kind = "VSC" if ("VIRTUAL" in text or text.startswith("VSC")) else "SC"

        if "DEPLOYED" in text:
            if active[kind] is None:
                active[kind] = lap
        elif "ENDING" in text or "IN THIS LAP" in text:
            if active[kind] is not None and lap:
                events.append({
                    "type":      kind,
                    "start_lap": active[kind],
                    "end_lap":   lap,
                })
                active[kind] = None

    # Close any still-active events (red flag finish etc.)
    for kind, start in active.items():
        if start is not None:
            events.append({"type": kind, "start_lap": start, "end_lap": start + 5})

    return events


def get_yellow_laps(session_key: int, ttl: float = HIST_TTL) -> set[int]:
    """
    Lap numbers run under a TRACK-WIDE yellow or double yellow — those laps
    are slow through no fault of the tyre and should be dropped from pace and
    degradation samples. Local (sector-scope) yellows are left in: a lift
    through one sector barely moves a full lap time, and dropping them would
    throw away too much data.
    """
    try:
        messages = get_race_control(session_key, ttl)
    except Exception:
        return set()
    laps: set[int] = set()
    for m in messages:
        if (m.get("scope") == "Track"
                and m.get("flag") in ("YELLOW", "DOUBLE YELLOW")
                and m.get("lap_number")):
            laps.add(m["lap_number"])
    return laps


def get_avg_pit_loss_with_n(session_key: int, ttl: float = HIST_TTL) -> tuple[float, int, str]:
    """Like get_avg_pit_loss, but also reports the real stop count behind the
    number and which source it came from -- "this_race_measured" (a genuine
    average of this session's own clean stops) or "circuit_measured" (no
    stops yet this session, fell back to the historical per-circuit table,
    see engine.pit_loss). Lets the UI show "measured from n=X real stops"
    instead of a bare number -- editorial-redesign phase D, 2026-12-17."""
    pits = get_pit_data(session_key, ttl)
    durations = [p["pit_duration"] for p in pits
                 if p.get("pit_duration") and 15 < p["pit_duration"] < 35]
    if not durations:
        # No measured stops — fall back to this circuit's measured pit loss
        # rather than a blind 22.0s (the real range is 16.8s-28.3s).
        from engine.pit_loss import pit_loss_for, pit_loss_n_for
        try:
            circuit = get_session(session_key).get("circuit_short_name", "")
        except Exception:
            circuit = ""
        return pit_loss_for(circuit), pit_loss_n_for(circuit), "circuit_measured"
    return (round(sum(durations) / len(durations), 1), len(durations),
           "this_race_measured")


def get_avg_pit_loss(session_key: int, ttl: float = HIST_TTL) -> float:
    """
    Compute the actual average pit stop time for this session from measured data.
    Falls back to 22.0s (our constant) if no pit data available.
    """
    loss, _, _ = get_avg_pit_loss_with_n(session_key, ttl)
    return loss


def get_lap_timestamps(laps_raw: list[dict]) -> dict[int, str]:
    """Map lap_number → date_start for the race leader (driver with most laps or lowest number)."""
    # Build per-driver lap→date map, then pick the driver with the most laps as reference
    by_driver: dict[int, dict[int, str]] = {}
    for lap in laps_raw:
        n = lap["driver_number"]
        ln = lap["lap_number"]
        ds = lap.get("date_start")
        if ds:
            by_driver.setdefault(n, {})[ln] = ds
    if not by_driver:
        return {}
    # pick driver with most laps
    ref = max(by_driver, key=lambda n: len(by_driver[n]))
    return by_driver[ref]


def get_all_positions(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    return _cached_get(f"positions:{session_key}", "position", ttl, session_key=session_key)


def get_all_intervals(session_key: int, ttl: float = HIST_TTL) -> list[dict]:
    try:
        return _cached_get(f"intervals:{session_key}", "intervals", ttl, session_key=session_key)
    except Exception:
        return []  # FP and Sprint Qualifying sessions have no intervals endpoint


def get_latest_intervals(session_key: int, ttl: float = HIST_TTL) -> dict[int, dict]:
    rows = get_all_intervals(session_key, ttl)
    latest: dict[int, dict] = {}
    for r in rows:
        num = r["driver_number"]
        if num not in latest or r["date"] > latest[num]["date"]:
            latest[num] = r
    return latest


def get_latest_locations(session: dict) -> dict[int, dict]:
    """
    Fetch the most recent X/Y location for every driver.
    - Live sessions: single call for all drivers (small payload, ~30s window)
    - Historical sessions: one cached call per driver (date_gt filter is broken
      on the location endpoint, so we fetch all entries and keep the last one)
    """
    try:
        from dateutil.parser import parse as parse_dt
        from datetime import timedelta

        session_key = session["session_key"]
        session_end = session.get("date_end", "")
        now = datetime.now(timezone.utc)

        is_live = True
        if session_end:
            end_dt = parse_dt(session_end)
            if end_dt.tzinfo is None:
                end_dt = end_dt.replace(tzinfo=timezone.utc)
            is_live = (now - end_dt).total_seconds() < 300

        latest: dict[int, dict] = {}

        if is_live:
            # Live: fetch all drivers in one call using a 30s window
            anchor = (now - timedelta(seconds=30)).isoformat()
            rows = _get("location", session_key=session_key, date_gt=anchor)
            for r in rows:
                num = r["driver_number"]
                if num not in latest or r["date"] > latest[num]["date"]:
                    latest[num] = r
        else:
            # Historical: fetch per-driver (date_gt is broken on this endpoint)
            # Cache per-driver so we only do this once per session
            driver_nums = list(get_drivers(session_key, HIST_TTL).keys())
            for num in driver_nums:
                cache_key = f"location:{session_key}:{num}"
                cached = _cache_get(cache_key)
                if cached is not None:
                    latest[num] = cached
                    continue
                try:
                    rows = _get("location", session_key=session_key, driver_number=num)
                    if isinstance(rows, list) and rows:
                        # keep only last non-zero entry
                        nonzero = [r for r in rows if r.get("x") or r.get("y")]
                        best = (nonzero or rows)[-1]
                        _cache_set(cache_key, best, HIST_TTL)
                        latest[num] = best
                except Exception:
                    pass

        return latest
    except Exception:
        return {}


def get_quali_times(meeting_key: int) -> dict[int, float]:
    """
    Best qualifying lap time per driver for the given meeting.
    Returns {} if no qualifying session exists or data is unavailable.
    """
    try:
        all_sessions = _cached_get(f"sessions:meeting:{meeting_key}", "sessions",
                                   HIST_TTL, meeting_key=meeting_key)
        quali = next((s for s in sorted(all_sessions, key=lambda s: s.get("date_start",""))
                      if s.get("session_type","").lower() == "qualifying"), None)
        if not quali:
            return {}
        laps = _cached_get(f"laps:{quali['session_key']}", "laps",
                           HIST_TTL, session_key=quali["session_key"])
        best: dict[int, float] = {}
        for lap in laps:
            t = lap.get("lap_duration")
            n = lap.get("driver_number")
            if t and 55 < t < 200 and n:
                if n not in best or t < best[n]:
                    best[n] = t
        return best
    except Exception:
        return {}


def get_starting_grid(session_key: int) -> dict[int, int]:
    """
    The REAL race starting grid (post grid-penalty), keyed by driver_number.
    OpenF1's `starting_grid` endpoint reports this tagged under the
    qualifying session_key, but `position` already reflects any applied
    grid drop (engine/gearbox penalties etc.) -- unlike the qualifying
    session's own classification, which is pure lap-time order and knows
    nothing about penalties. Returns {} if unavailable (pre-2024 meetings,
    or a weekend where OpenF1 hasn't published it yet).

    This is called exactly once per meeting -- the single call inside
    `build_prerace_data`'s rebuild, whose result then gets baked into
    `get_prerace_briefing`'s own disk cache and won't be retried again
    until `PACK_VERSION` next changes or a new session completes. `_get`'s
    own built-in retry (1 attempt, 1.5s gap) wasn't enough margin for that
    -- confirmed 2026-11-08: a transient failure on the very rebuild
    triggered by this feature's own deploy left the real São Paulo 2026
    grid stuck un-applied in the cached briefing for the rest of the
    pre-race window. Retries locally, independent of `_get`'s shared
    retry, since a few extra seconds on this one-shot call is cheap
    insurance against silently losing the whole feature for a race
    weekend.
    """
    for attempt in range(4):
        try:
            rows = _cached_get(f"starting_grid:{session_key}", "starting_grid",
                                HIST_TTL, session_key=session_key)
            return {r["driver_number"]: r["position"] for r in rows
                    if r.get("driver_number") and r.get("position")}
        except Exception:
            if attempt < 3:
                time.sleep(2.0 * (attempt + 1))
    return {}


def get_track_layout(session_key: int) -> list[dict]:
    """
    Trace the circuit outline from one driver's location telemetry over one
    full lap. Cached for the session (the layout never changes mid-session).
    Returns a downsampled list of {x, y} points, or [] if not enough data yet.
    """
    cache_key = f"track_layout:{session_key}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        laps_raw = get_laps(session_key, HIST_TTL)
        by_driver: dict[int, dict[int, str]] = {}
        for lap in laps_raw:
            n, ln, ds = lap["driver_number"], lap["lap_number"], lap.get("date_start")
            if ds:
                by_driver.setdefault(n, {})[ln] = ds
        if not by_driver:
            return []

        ref = max(by_driver, key=lambda n: len(by_driver[n]))
        lap_dates = by_driver[ref]
        lap_nums = sorted(lap_dates)
        if len(lap_nums) < 3:
            return []  # not enough laps yet to pick a clean reference lap

        idx = min(2, len(lap_nums) - 2)   # skip formation/out-lap, lap 1-2
        lap_n = lap_nums[idx]
        start_ts = lap_dates[lap_n]
        end_ts = lap_dates[lap_nums[idx + 1]]

        # date_gt/date_lt filtering is unreliable on this endpoint for
        # historical sessions, so fetch the full per-driver history and
        # filter locally — only done once per session, then cached.
        rows = _get("location", session_key=session_key, driver_number=ref)
        path = [
            (r["x"], r["y"]) for r in rows
            if r.get("date") and start_ts <= r["date"] < end_ts
            and r.get("x") is not None and r.get("y") is not None
        ]
        if len(path) < 10:
            return []

        if len(path) > 250:
            step = len(path) // 250
            path = path[::step]

        result = [{"x": x, "y": y} for x, y in path]
        _cache_set(cache_key, result, 6 * 3600)
        return result
    except Exception:
        return []


# ---------------------------------------------------------------------------
# State builder
# ---------------------------------------------------------------------------

def build_state(session_key: int, include_locations: bool = True, session: dict = None, max_lap: int = None) -> dict[int, "DriverState"]:
    """Build a full snapshot of all driver states for a given session."""
    if session is None:
        session = get_session(session_key)
    ttl = _ttl_for_session(session)
    session_type = session.get("session_type", "Race").lower()
    is_race_session = session_type in ("race",)  # only full race gets retirement/interval logic
    drivers_raw    = get_drivers(session_key, ttl)
    stints_raw     = get_stints(session_key, ttl)
    laps_raw_all   = get_laps(session_key, ttl)
    positions_raw  = get_all_positions(session_key, ttl)
    intervals_raw  = get_latest_intervals(session_key, ttl)
    locations      = get_latest_locations(session) if include_locations else {}

    # Replay mode: restrict all data to what was known at the end of max_lap
    if max_lap is not None:
        lap_timestamps = get_lap_timestamps(laps_raw_all)
        # find the timestamp when max_lap ended (start of max_lap+1, or last known)
        cutoff_ts = lap_timestamps.get(max_lap + 1) or lap_timestamps.get(max_lap)
        laps_raw = [l for l in laps_raw_all if l["lap_number"] <= max_lap]
        stints_raw = [s for s in stints_raw if s["lap_start"] <= max_lap]
        if cutoff_ts:
            positions_raw = [p for p in positions_raw if p["date"] <= cutoff_ts]
            iv_before = [iv for iv in get_all_intervals(session_key) if iv.get("date", "") <= cutoff_ts]
            intervals_raw = {}
            for iv in iv_before:
                n = iv["driver_number"]
                if n not in intervals_raw or iv["date"] > intervals_raw[n]["date"]:
                    intervals_raw[n] = iv
        locations = {}  # no live locations in replay mode
    else:
        laps_raw = laps_raw_all

    state: dict[int, DriverState] = {}

    for num, d in drivers_raw.items():
        state[num] = DriverState(
            driver_number=num,
            acronym=d.get("name_acronym", str(num)),
            team=d.get("team_name", ""),
            team_colour=d.get("team_colour") or "#ffffff",
        )

    # grid position = first position entry chronologically per driver
    grid: dict[int, dict] = {}
    for p in positions_raw:
        num = p["driver_number"]
        if num not in grid or p["date"] < grid[num]["date"]:
            grid[num] = p

    # current position = latest entry
    current_pos: dict[int, dict] = {}
    for p in positions_raw:
        num = p["driver_number"]
        if num not in current_pos or p["date"] > current_pos[num]["date"]:
            current_pos[num] = p

    for num, ds in state.items():
        ds.grid_position = grid.get(num, {}).get("position")
        ds.position = current_pos.get(num, {}).get("position")

    # stints
    for s in stints_raw:
        num = s["driver_number"]
        if num not in state:
            continue
        # Live-session stint rows arrive with null fields (tyre_age_at_start,
        # lap_start, even compound) before OpenF1 backfills them — .get()
        # defaults don't catch explicit nulls, so coerce with `or`.
        state[num].stints.append(Stint(
            driver_number=num,
            stint_number=s.get("stint_number") or 0,
            compound=s.get("compound") or "UNKNOWN",
            tyre_age_at_start=s.get("tyre_age_at_start") or 0,
            lap_start=s.get("lap_start") or 1,
            lap_end=s.get("lap_end"),
        ))

    # laps — lap times + sector times + personal best sectors
    for lap in laps_raw:
        num = lap["driver_number"]
        if num not in state:
            continue

        duration = lap.get("lap_duration")
        s1 = lap.get("duration_sector_1")
        s2 = lap.get("duration_sector_2")
        s3 = lap.get("duration_sector_3")
        lap_num = lap["lap_number"]

        if duration is not None:
            state[num].lap_times.append((lap_num, duration))
            state[num].current_lap = max(state[num].current_lap, lap_num)

        if any(v is not None for v in [s1, s2, s3]):
            state[num].lap_sectors.append((lap_num, s1, s2, s3))

        # update personal bests
        bs = state[num].best_sectors
        if s1 is not None and (bs.s1 is None or s1 < bs.s1):
            bs.s1 = s1
        if s2 is not None and (bs.s2 is None or s2 < bs.s2):
            bs.s2 = s2
        if s3 is not None and (bs.s3 is None or s3 < bs.s3):
            bs.s3 = s3

    if is_race_session:
        # ── Race-only: intervals, lapped detection, retirement ────────────────
        import re
        leader_lap = max((ds.current_lap for ds in state.values()), default=0)
        for num, iv in intervals_raw.items():
            if num not in state:
                continue
            ds = state[num]
            gap = iv.get("gap_to_leader")
            ivl = iv.get("interval")
            laps_down = leader_lap - ds.current_lap

            if isinstance(gap, str) and "LAP" in gap.upper():
                m = re.search(r'\+?(\d+)\s+LAP', gap.upper())
                claimed_laps = int(m.group(1)) if m else 0
                if laps_down > claimed_laps + 2:
                    ds.retired = True
                    ds.gap_to_leader = "RETIRED"
                    ds.position = None
                else:
                    ds.gap_to_leader = gap
            elif laps_down > 3:
                ds.retired = True
                ds.gap_to_leader = "RETIRED"
                ds.position = None
            elif isinstance(gap, (int, float)):
                ds.gap_to_leader = f"+{gap:.3f}" if gap > 0 else "LEADER"

            if isinstance(ivl, (int, float)) and not ds.retired:
                ds.interval = f"+{ivl:.3f}" if ivl > 0 else "—"

        for ds in state.values():
            if ds.gap_to_leader is None and leader_lap - ds.current_lap > 3:
                ds.retired = True
                ds.gap_to_leader = "RETIRED"
                ds.position = None

        # Formation lap retirement
        for ds in state.values():
            if ds.retired:
                continue
            if ds.current_lap <= 1 and leader_lap > 3:
                for s in ds.stints:
                    if s.lap_end is not None and s.lap_end <= 1 and len(ds.stints) == 1:
                        ds.retired = True
                        ds.gap_to_leader = "RETIRED"
                        ds.position = None
                        break

    else:
        # ── FP / Quali / Sprint Quali: no retirement detection ────────────────
        # Position comes from lap-time ranking; gap = delta to P1 best lap
        all_best: list[tuple[float, int]] = []  # (best_lap_time, driver_number)
        for num, ds in state.items():
            times = [t for _, t in ds.lap_times if t < 300]  # exclude slow laps
            if times:
                all_best.append((min(times), num))
        all_best.sort()

        for rank, (best_time, num) in enumerate(all_best, start=1):
            ds = state[num]
            ds.position = rank
            p1_time = all_best[0][0] if all_best else best_time
            ds.gap_to_leader = "LEADER" if rank == 1 else f"+{best_time - p1_time:.3f}"

    # track locations
    for num, loc in locations.items():
        if num in state:
            state[num].track_x = loc.get("x")
            state[num].track_y = loc.get("y")

    return state


# ---------------------------------------------------------------------------
# Live poller (terminal)
# ---------------------------------------------------------------------------

def poll_live(interval_s: float = 5.0, session_key: Optional[int] = None):
    if session_key is None:
        session = get_latest_session()
        session_key = session["session_key"]
    else:
        session = get_session(session_key)

    print(f"\nLive: {session['country_name']} — {session['session_name']} (key {session_key})")
    print("Press Ctrl-C to stop.\n")

    try:
        while True:
            ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
            state = build_state(session_key, include_locations=False)
            drivers = sorted(
                state.values(),
                key=lambda d: (d.position is None, d.position or 99)
            )

            print(f"\n{'─'*80}")
            print(f"  {ts} UTC")
            print(f"{'─'*80}")
            print(f"  {'POS':<4} {'Δ':<4} {'DRV':<5} {'LAP':<5} {'COMPOUND':<12} "
                  f"{'AGE':<6} {'S1':<8} {'S2':<8} {'S3':<8} LAST LAP")
            print(f"{'─'*80}")

            for d in drivers:
                stint  = d.current_stint
                ls     = d.last_sectors
                delta  = d.positions_delta
                delta_str = (f"+{delta}" if delta > 0 else str(delta)) if delta is not None else "—"
                pos    = str(d.position) if d.position else "—"
                s1_str = f"{ls.s1:.3f}" if ls.s1 else "—"
                s2_str = f"{ls.s2:.3f}" if ls.s2 else "—"
                s3_str = f"{ls.s3:.3f}" if ls.s3 else "—"
                last   = f"{d.last_lap_time:.3f}" if d.last_lap_time else "—"
                print(f"  {pos:<4} {delta_str:<4} {d.acronym:<5} {d.current_lap:<5} "
                      f"{(stint.compound if stint else '—'):<12} "
                      f"{(str(d.tyre_age)+'L') if d.tyre_age is not None else '—':<6} "
                      f"{s1_str:<8} {s2_str:<8} {s3_str:<8} {last}")

            print(f"{'─'*80}")
            time.sleep(interval_s)

    except KeyboardInterrupt:
        print("\nStopped.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="F1 live strategy monitor")
    parser.add_argument("--session", type=int, default=None)
    parser.add_argument("--interval", type=float, default=5.0)
    args = parser.parse_args()
    poll_live(interval_s=args.interval, session_key=args.session)
