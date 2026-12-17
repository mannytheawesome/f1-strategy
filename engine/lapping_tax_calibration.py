"""
Live, self-updating calibration of the leader's "lapping tax" -- the
per-lapped-car pace cost of running in backmarker traffic.

engine/race_charts.py's lapping_tax() used to ship with two flatly
invented constants (TRAFFIC_WINDOW_S=25.0, TAX_PER_CAR_S=0.4) -- the one
piece of this project's briefing content explicitly NOT measured from
real data, unlike pit loss, undercut shift, the overtake pass-threshold,
and everything else. This module measures it the same way those were
measured.

Same shape as engine/overtake_calibration.py / undercut_calibration.py /
restart_calibration.py: importable (data/recalibrator.py's background
thread calls it), persisted next to the SQLite HTTP cache (survives a
Railway redeploy), incremental (a periodic re-run only ever evaluates a
race not already in the persisted per-race cache).

Method: for every green-flag lap of every cached 2023-2026 race, find
that lap's on-track leader (minimum cumulative race time so far -- the
exact definition engine.race_charts._cum_race_time/lapping_tax() already
uses, reused directly here rather than reimplemented, so the calibration
measures exactly the quantity production computes) and record, for every
other car on track, whether it is a lap down and how far behind the
leader it sits on corrected time. Separately compute the leader's own
fuel-and-age-corrected lap time residual against their own stint's
measured degradation curve (same correction engine.predictor's pace
model already applies) -- whatever that curve doesn't explain. Bucketing
those residuals by how many lapped cars were within a candidate traffic
window swept against WINDOW_CANDIDATES_S, then fitting a robust
(Theil-Sen median-of-slopes) per-car cost across the bucket medians,
gives both TAX_PER_CAR_S and a check on whether TRAFFIC_WINDOW_S=25.0
was ever the right proxy distance in the first place.
"""
import json
import os
import statistics
import time
from itertools import combinations

from data.live import get_laps, get_stints, get_yellow_laps, HIST_TTL, HTTP_CACHE_DB_PATH
from engine.undercut_calibration import _completed_races
from engine.predictor import build_deg_curves, FUEL_RATE
from engine.race_charts import _cum_race_time

_CACHE_DIR = os.path.dirname(HTTP_CACHE_DB_PATH) or "var"
LAPPING_TAX_RACES_CACHE_PATH = os.environ.get(
    "LAPPING_TAX_CALIBRATION_RACES_PATH",
    os.path.join(_CACHE_DIR, "lapping_tax_calibration_races.json"))
LAPPING_TAX_DATA_PATH = os.environ.get(
    "LAPPING_TAX_DATA_PATH", os.path.join(_CACHE_DIR, "lapping_tax.json"))

MAX_RETRIES = 5
RETRY_DELAY_S = 8

YEARS = (2023, 2024, 2025, 2026)

# Candidate traffic-window widths checked against real data -- 25.0 was
# the original invented guess, not assumed correct here.
WINDOW_CANDIDATES_S = (15.0, 20.0, 25.0, 30.0, 35.0)

# "3 or more lapped cars in the window" is bucketed together -- thin tail
# otherwise (a leader rarely clears 3+ backmarkers in one lap).
MAX_BUCKET = 3
MIN_BUCKET_SAMPLES = 20

# A clean racing lap only -- same field-relative sanity filter
# overtake_calibration.py uses to drop incident/neutralisation-adjacent
# laps that would otherwise masquerade as a huge "traffic" cost.
FIELD_MEDIAN_SLACK = 1.1
MIN_FIELD_SAMPLE = 5


def _bucket(n: int) -> int:
    return min(n, MAX_BUCKET)


def _leader_lap_records(race_session_key: int) -> list[dict]:
    """Per green-flag lap of this race: the on-track leader's residual
    lap time (fuel+age corrected, minus what their own measured
    degradation curve predicts) plus the raw gap/lapped status of every
    other car present that lap -- so the caller can bucket by any
    candidate traffic-window width without re-fetching or re-fitting
    anything per width."""
    laps = get_laps(race_session_key, HIST_TTL)
    stints = get_stints(race_session_key, HIST_TTL)
    yellow_laps = get_yellow_laps(race_session_key, HIST_TTL)
    if not laps or not stints:
        return []
    curves = build_deg_curves([("RACE", laps, stints)])

    total_laps = max((l["lap_number"] for l in laps if l.get("lap_number")), default=0)
    if not total_laps:
        return []
    cum = _cum_race_time(laps, total_laps)
    if len(cum) < 3:
        return []

    stint_map: dict[tuple, dict] = {}
    for s in stints:
        start = s.get("lap_start")
        if not start:
            continue
        end = s.get("lap_end") or 9999
        for ln in range(start, end + 1):
            stint_map[(s["driver_number"], ln)] = s

    laps_by_driver_lap: dict[tuple, dict] = {}
    for l in laps:
        if l.get("lap_duration"):
            laps_by_driver_lap[(l["driver_number"], l["lap_number"])] = l

    # Same (imprecise, but production-matching) definition lapping_tax()
    # already ships with: a car's "laps done" is the last lap number it
    # ever appears at in its cumulative trace, used flat across the whole
    # race rather than re-evaluated at each point in time. Replicated
    # exactly here -- this calibration must measure what production
    # actually computes, not a corrected version of it.
    laps_done = {num: max(c) for num, c in cum.items() if c}

    out: list[dict] = []
    for ln in range(1, total_laps + 1):
        if ln in yellow_laps:
            continue
        present = {num: c[ln] for num, c in cum.items() if ln in c}
        if len(present) < 3:
            continue
        leader_num = min(present, key=present.get)
        leader_t = present[leader_num]
        leader_lap = laps_by_driver_lap.get((leader_num, ln))
        if not leader_lap or leader_lap.get("is_pit_out_lap"):
            continue
        dur = leader_lap.get("lap_duration")
        if dur is None or not (55 < dur < 200):
            continue

        field_times = [laps_by_driver_lap[(num, ln)]["lap_duration"]
                       for num in present if (num, ln) in laps_by_driver_lap]
        if len(field_times) < MIN_FIELD_SAMPLE:
            continue
        field_median = statistics.median(field_times)
        if dur > field_median * FIELD_MEDIAN_SLACK:
            continue   # incident/neutralisation-adjacent, not a clean lap

        s = stint_map.get((leader_num, ln))
        if not s or not s.get("lap_start"):
            continue
        curve = curves.get(s.get("compound"))
        if not curve:
            continue
        age = (s.get("tyre_age_at_start") or 0) + (ln - s["lap_start"])
        residual = (dur - FUEL_RATE * ln) - curve.lap_time(age)

        gaps = [(t - leader_t, laps_done.get(num, 0) < laps_done.get(leader_num, 0))
               for num, t in present.items() if num != leader_num]
        out.append({"lap": ln, "residual": residual, "gaps": gaps})
    return out


def evaluate_one(r: dict) -> dict | None:
    records = None
    for attempt in range(MAX_RETRIES):
        try:
            records = _leader_lap_records(r["race_session_key"])
            break
        except Exception:
            if attempt == MAX_RETRIES - 1:
                return None
            time.sleep(RETRY_DELAY_S)
    return {"circuit": r["circuit"], "name": r["name"], "year": r["year"],
           "records": records or []}


def _bucket_medians(records: list[dict], window_s: float) -> dict[int, list[float]]:
    buckets: dict[int, list[float]] = {}
    for rec in records:
        n_in_traffic = sum(1 for gap, lapped in rec["gaps"]
                           if lapped and 0 < gap <= window_s)
        buckets.setdefault(_bucket(n_in_traffic), []).append(rec["residual"])
    return buckets


def _fit_tax_per_car(bucket_medians: dict[int, float]) -> float | None:
    """Theil-Sen (median of pairwise slopes) across the bucket medians --
    robust to one noisy bucket the way a single least-squares fit
    wouldn't be, consistent with this project's weighted-median fitting
    conventions elsewhere (e.g. engine.predictor's degradation slopes)."""
    points = sorted(bucket_medians.items())
    if len(points) < 2:
        return None
    slopes = [(m1 - m0) / (b1 - b0) for (b0, m0), (b1, m1) in combinations(points, 2)]
    return statistics.median(slopes) if slopes else None


def _evaluate_window(all_records: list[dict], window_s: float) -> dict | None:
    buckets = _bucket_medians(all_records, window_s)
    trusted = {b: statistics.median(v) for b, v in buckets.items()
              if len(v) >= MIN_BUCKET_SAMPLES}
    if len(trusted) < 2:
        return None
    tax = _fit_tax_per_car(trusted)
    if tax is None:
        return None
    # Monotonicity score: fraction of adjacent trusted-bucket pairs where
    # the median residual doesn't decrease as traffic count rises -- the
    # physical expectation (more backmarkers in the way costs more, or at
    # worst the same, never less). 1.0 = perfectly monotonic.
    ordered = sorted(trusted.items())
    comparisons = list(zip(ordered, ordered[1:]))
    monotonic = sum(1 for (b0, m0), (b1, m1) in comparisons if m1 >= m0 - 1e-9)
    monotonicity = monotonic / len(comparisons) if comparisons else 0.0
    return {"window_s": window_s, "tax_per_car_s": round(tax, 3),
           "bucket_medians": {str(b): round(m, 3) for b, m in trusted.items()},
           "n_buckets_trusted": len(trusted), "monotonicity": round(monotonicity, 2),
           "n_samples": sum(len(v) for v in buckets.values())}


def aggregate(races_cache: dict) -> dict:
    """Sweeps WINDOW_CANDIDATES_S against every cached race's pooled
    records and keeps whichever window width produces the cleanest
    (most monotonic, best-sampled) bucket trend -- not just whichever
    gives the biggest number. Returns `measured: False` (callers fall
    back to the historical estimate-footnote framing) if nothing swept
    clears MIN_BUCKET_SAMPLES on at least two buckets, or if the best
    candidate's own trend isn't actually monotonic -- a real, honest
    negative finding is preferred over a force-fitted number."""
    all_records: list[dict] = []
    for v in races_cache.values():
        if v:
            all_records.extend(v["records"])

    candidates = [r for r in (_evaluate_window(all_records, w) for w in WINDOW_CANDIDATES_S)
                 if r is not None]
    n_races = sum(1 for v in races_cache.values() if v and v["records"])
    if not candidates:
        return {"measured": False, "n_races": n_races, "n_samples": len(all_records),
               "reason": "no window width cleared the minimum bucket sample size"}

    best = max(candidates, key=lambda c: (c["monotonicity"], c["n_samples"]))
    if best["monotonicity"] < 1.0:
        return {"measured": False, "n_races": n_races, "n_samples": len(all_records),
               "reason": "best candidate window wasn't cleanly monotonic",
               "best_candidate": best, "all_candidates": candidates}

    return {"measured": True, "window_s": best["window_s"],
           "tax_per_car_s": best["tax_per_car_s"], "n_races": n_races,
           "n_samples": best["n_samples"], "bucket_medians": best["bucket_medians"],
           "all_candidates": candidates}


def _load_json(path: str) -> dict:
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {}


def _save_json(path: str, data: dict):
    dirname = os.path.dirname(path)
    if dirname:
        os.makedirs(dirname, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=1)


def run_incremental_calibration(years: tuple = YEARS) -> dict:
    """Fetch any completed race not already in the persisted per-race
    cache, evaluate it, and recompute + persist the aggregate. Safe to
    call repeatedly -- races already cached are never re-fetched."""
    races_cache = _load_json(LAPPING_TAX_RACES_CACHE_PATH)
    races = []
    for year in years:
        races.extend(_completed_races(year))

    changed = False
    for r in races:
        key = str(r["meeting_key"])
        if key in races_cache and races_cache[key] is not None:
            continue
        result = evaluate_one(r)
        races_cache[key] = result
        changed = True

    if changed:
        _save_json(LAPPING_TAX_RACES_CACHE_PATH, races_cache)

    agg = aggregate(races_cache)
    _save_json(LAPPING_TAX_DATA_PATH, agg)
    return agg


def load_calibration() -> dict | None:
    """The current self-updating calibration, or None if the background
    job hasn't produced one yet (a fresh deploy, or the volume being
    empty) -- callers fall back to the hardcoded bootstrap default."""
    if not os.path.exists(LAPPING_TAX_DATA_PATH):
        return None
    try:
        with open(LAPPING_TAX_DATA_PATH) as f:
            data = json.load(f)
        if "measured" in data:
            return data
    except Exception:
        pass
    return None
