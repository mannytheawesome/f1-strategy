"""
Rebuilds the "predicted vs real stop count" backtest CLAUDE.md referenced
(a one-off "55% -> 61% exact match" figure from commit 77d635d, 2026-08-09,
never persisted as a runnable script -- confirmed by git-log archaeology,
not found anywhere in the tree). Used 2026-12-17 to answer two open
degradation-model structural questions at once:

Q1: does the model's pace-only stop-count preference (no track-position
    cost at all) systematically favour MORE stops than real teams ran --
    a symptom of the quadratic-in-stint-length wear cost overweighting
    stops -- or fewer?

Q2: does the CURRENT flat `_track_position_cost` (engine/prerace.py)
    improve stop-count agreement overall, and does a circuit-specific
    variant (scaled by the circuit's own REAL measured overtake
    pass-threshold, where one exists -- Yas Marina/Monza were flagged as
    possibly over-penalised by the flat street/normal split) do better?

Method: for every cached, non-sprint, dry race (2023-2026), build
degradation curves from PRACTICE data only (pre-race realistic -- the
same basis a real race-morning strategy call would use), run the
unconstrained 1/2/3-stop search, and compare the model's preferred stop
count under three position-cost conditions ("none", "flat" = current
production behaviour, "circuit_specific" = the proposed pass-threshold
scaling) against the real median stop count teams actually ran. Fully
offline except one HIST_TTL-cached weather check per race (dry-race
filter, same convention as stop_count_correlation.py).

RESULT, run 2026-12-17 (50 races scored after exclusions) -- both
findings came back the OPPOSITE of the original hypothesis:

  none              exact=28/50 (56.0%)  bias=-0.16  MAE=0.44
  flat              exact=29/50 (58.0%)  bias=-0.30  MAE=0.42
  circuit_specific  exact=29/50 (58.0%)  bias=-0.30  MAE=0.42   (identical to flat)

Re-run with FULL (FP+race) degradation data for a sanity check -- same
direction, more pronounced:

  none  n=50  exact=30/50 (60.0%)  bias=-0.38  MAE=0.42
  flat  n=50  exact=27/50 (54.0%)  bias=-0.44  MAE=0.48

Q1 answer: REFUTED, reversed. The model's pace-only search is biased
toward predicting FEWER stops than real teams ran (bias consistently
negative), not more -- the quadratic wear-cost term does not overweight
stop count; if anything it underweights it relative to real strategist
behaviour. This held with BOTH practice-only and full-weekend
degradation data, and got WORSE (not better) with more complete data --
ruling out "thin FP data" as the explanation.

Q2 answer: NOT supported by the stop-count ground truth available.
Per-circuit breakdown (run with `--by-circuit`) shows Yas Marina's
PACE-ONLY prediction (1.67 stops avg, n=3 real races 2023-2025) is
already HIGHER than its real average (1.33) -- the opposite direction
the "easier to pass, needs less conservatism" hypothesis predicted. The
current FLAT position cost overshoots the correction the other way
(pulls the prediction down to 1.00, now *under* the real 1.33 by the
same magnitude it was over by by pace alone) rather than landing on it.
The proposed circuit-specific adjustment is a near-null result on top of
that: identical to the flat variant with practice-only degradation data
(zero races flipped to a different predicted stop count), and only
marginally different with full-weekend data (28/50 vs flat's 27/50,
still worse than the "none" baseline's 30/50) -- not a change clean or
large enough to act on. Per-circuit samples are thin (n=1-4 races each)
by the nature of an F1 calendar, the same "too thin to fit, don't force
it" wall this project has hit before (the rejected per-circuit DNF
table, per-circuit FP_WEIGHTS). No code change made for either question.

Bigger, unplanned finding flagged here but SUPERSEDED by a follow-up --
see `track_position_cost_flip_check.py`: this script's own "flat" variant
suggested `_track_position_cost` makes calendar-wide stop-count accuracy
measurably WORSE (exact-match 60%->54%, bias -0.38->-0.44 with full
data). Checking that claim against the REAL, tyre-stock-constrained
`build_prerace_data` pipeline directly (not this script's unconstrained
proxy) across 31 real meetings found the term flips the actual #1
recommendation only 1/31 times, and that one flip is a defensible
near-pace-tie case. CONCLUSION: this script's own unconstrained search
produces more frequent pace-only ties between stop counts than the real,
tyre-constrained pipeline does (confirmed directly for Monaco 2026: this
script finds 2-stop pace-only FASTER by 4.89s, while the real pipeline,
which restricts which compounds a car can still fit, finds 1-stop
clearly ahead) -- so the "measurably worse" reading above was a real
artifact of this script's own missing tyre-stock constraint, not a real
production problem. See `track_position_cost_flip_check.py`'s own
docstring for the full write-up. NO CODE CHANGE to `_track_position_cost`
-- it stays as-is, now with direct (not proxied) real-world validation.
"""
import statistics
import sys
from collections import defaultdict

import os
REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO_ROOT)

from backtest_full import enumerate_weekends, load_weekend  # noqa: E402
from data.live import get_weather_summary  # noqa: E402
from engine.predictor import build_deg_curves, optimize_strategy, DRY  # noqa: E402
from engine.pit_loss import pit_loss_for  # noqa: E402
from engine.prerace import _track_position_cost, POSITION_RISK_SCALE  # noqa: E402
from engine.circuits import track_position_weight  # noqa: E402
from engine.overtake_delta import pass_threshold_for, OVERTAKE_PASS_THRESHOLD_S  # noqa: E402

MIN_LAPS_TO_COUNT = 30
MIN_DRIVERS_FOR_MEDIAN = 5

_REAL_THRESHOLDS = list(OVERTAKE_PASS_THRESHOLD_S.values())
REFERENCE_THRESHOLD = statistics.mean(_REAL_THRESHOLDS)


def real_stop_count(race_stints: list[dict]) -> float | None:
    by_driver = defaultdict(list)
    for s in race_stints:
        by_driver[s["driver_number"]].append(s)
    counts = []
    for num, sts in by_driver.items():
        compounds = {s.get("compound") for s in sts}
        if "INTERMEDIATE" in compounds or "WET" in compounds or "UNKNOWN" in compounds:
            continue
        laps_run = sum((s.get("lap_end") or 0) - (s.get("lap_start") or 0) + 1 for s in sts)
        if laps_run < MIN_LAPS_TO_COUNT:
            continue
        counts.append(len(sts) - 1)
    if len(counts) < MIN_DRIVERS_FOR_MEDIAN:
        return None
    return statistics.median(counts)


def best_time_per_stop_count(curves, field_baseline, pit_loss, total_laps):
    """{stops: fastest achievable total_time, ignoring any position cost}."""
    best = {}
    for stops in (1, 2, 3):
        best_t = None
        for start_c in DRY:
            if start_c not in curves or not curves[start_c].baseline:
                continue
            strat = optimize_strategy(0, total_laps, start_c, 0, 0.0, curves,
                                      field_baseline, pit_loss,
                                      needs_compound_change=True,
                                      force_stops=stops,
                                      forbid_repeat_compound=True)
            if len(strat.pits_remaining) != stops:
                continue
            if best_t is None or strat.total_time_from_now < best_t:
                best_t = strat.total_time_from_now
        if best_t is not None:
            best[stops] = best_t
    return best


def position_cost_variants(stops: int, circuit: str, pit_loss: float) -> dict[str, float]:
    extra_stops = max(0, stops - 1)
    flat = _track_position_cost(stops, circuit, pit_loss)

    key = (circuit or "").lower()
    adj_factor = (pass_threshold_for(circuit) / REFERENCE_THRESHOLD
                 if key in OVERTAKE_PASS_THRESHOLD_S else 1.0)
    circuit_specific = round(extra_stops * track_position_weight(circuit) * adj_factor
                             * pit_loss * POSITION_RISK_SCALE, 1)

    return {"none": 0.0, "flat": flat, "circuit_specific": circuit_specific}


def _score(deg_source: str, by_circuit: bool):
    weekends = enumerate_weekends()
    results = {"none": [], "flat": [], "circuit_specific": []}
    skipped_cache = skipped_sprint = skipped_wet = skipped_nodata = 0

    for w in weekends:
        if len(w["fp_keys"]) < 2:   # practical sprint-weekend proxy
            skipped_sprint += 1
            continue
        data = load_weekend(w, cache_only=True)
        if data is None:
            skipped_cache += 1
            continue
        circuit = w["circuit"]
        try:
            weather = get_weather_summary(w["race_key"], 999999)
        except Exception:
            weather = {}
        if weather.get("rainfall"):
            skipped_wet += 1
            continue

        real_stops = real_stop_count(data["race_stints"])
        if real_stops is None:
            skipped_nodata += 1
            continue
        total_laps = max((l["lap_number"] for l in data["race_laps"]), default=0)
        if total_laps < 10:
            skipped_nodata += 1
            continue

        fp_data = (list(data["fp_data"]) + [("RACE", data["race_laps"], data["race_stints"])]
                  if deg_source == "full" else data["fp_data"])
        curves = build_deg_curves(fp_data)
        baselines = [c.baseline for c in curves.values() if c.baseline > 0]
        if not baselines:
            skipped_nodata += 1
            continue
        field_baseline = statistics.median(baselines)
        pit_loss = pit_loss_for(circuit)

        best = best_time_per_stop_count(curves, field_baseline, pit_loss, total_laps)
        if not best:
            skipped_nodata += 1
            continue

        for variant in ("none", "flat", "circuit_specific"):
            adjusted = {stops: t + position_cost_variants(stops, circuit, pit_loss)[variant]
                       for stops, t in best.items()}
            predicted = min(adjusted, key=adjusted.get)
            results[variant].append({"circuit": circuit, "year": w["year"],
                                     "predicted": predicted, "real": real_stops})

    n = len(results["none"])
    print(f"deg_source={deg_source}  {len(weekends)} weekends enumerated")
    print(f"skipped: sprint-like={skipped_sprint} no-cache={skipped_cache} "
         f"wet={skipped_wet} no-deg-data={skipped_nodata}")
    print(f"{n} races scored")
    print()
    for variant in ("none", "flat", "circuit_specific"):
        rows = results[variant]
        exact = sum(1 for r in rows if r["predicted"] == round(r["real"]))
        bias = statistics.mean(r["predicted"] - r["real"] for r in rows)
        mae = statistics.mean(abs(r["predicted"] - r["real"]) for r in rows)
        print(f"{variant:18s} exact_match={exact}/{n} ({100*exact/n:.1f}%)  "
             f"bias={bias:+.3f}  MAE={mae:.3f}")

    if by_circuit:
        print()
        print("=== Per-circuit breakdown (flat variant) -- predicted vs real ===")
        rows_by_circuit = defaultdict(list)
        for r in results["flat"]:
            rows_by_circuit[r["circuit"]].append(r)
        for circuit, rows in sorted(rows_by_circuit.items()):
            pred_mean = statistics.mean(r["predicted"] for r in rows)
            real_mean = statistics.mean(r["real"] for r in rows)
            print(f"  {circuit:28s} n={len(rows):2d}  predicted_avg={pred_mean:.2f}  "
                 f"real_avg={real_mean:.2f}  delta={pred_mean-real_mean:+.2f}")


if __name__ == "__main__":
    by_circuit = "--by-circuit" in sys.argv
    deg_source = "full" if "--full" in sys.argv else "fp_only"
    _score(deg_source, by_circuit)
