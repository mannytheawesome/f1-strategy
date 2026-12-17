"""
Race briefings: a structured per-race data pack (results, stints, tyre
degradation, SC events, notable stats) plus LLM-written narrative sections.

The narrative is generated once per session by Claude and cached to disk in
./briefings/. The model is instructed to ground every claim in the numbers
present in the data pack — it writes prose, it does not invent data. If no
Anthropic credentials are configured, the briefing still returns the full
data pack with narrative=None so the frontend can degrade gracefully.
"""

import json
import os
import re
import statistics
from datetime import datetime, timezone

from data.live import (
    get_session, get_laps, get_stints, get_drivers, build_state,
    get_sc_laps_from_race_control, get_avg_pit_loss_with_n,
    get_weather_summary, get_quali_times, get_yellow_laps, _get, HIST_TTL_FINAL,
)
from engine.predictor import (
    build_deg_curves, build_pace_model, detect_sc, curves_to_dict, SCEvent,
    FUEL_RATE, SC_PIT_FACTOR, VSC_PIT_FACTOR,
)

# Bumped whenever the data-pack shape changes; cached briefings with an older
# version are rebuilt (and their narrative regenerated) on next request.
PACK_VERSION = 20  # 20: NARRATIVE_SYSTEM rewritten to require a condition->
                   # cost->rule chain and explicit uncertainty callouts
                   # (editorial-redesign phase E, 2026-12-17) -- no pack
                   # shape change, bumped purely to force cached narratives
                   # written under the old prompt to regenerate
                   # 19: pit_loss_n/pit_loss_source sample-size callout
                   # (editorial-redesign phase D, 2026-12-17)
                   # 18: stops_graded gains `explain`; prerace_scorecard gains
                   # baseline_mae/vs_baseline (editorial-redesign phase A)

BRIEFING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "briefings")
os.makedirs(BRIEFING_DIR, exist_ok=True)

NARRATIVE_MODEL = "claude-sonnet-5"

NARRATIVE_SYSTEM = """You are the staff writer for an F1 race-strategy analysis site. \
You write sharp, data-literate briefings in the style of a strategy engineer's debrief: \
concrete numbers, causal reasoning, no hype and no filler.

The output is NOT one long essay — it is a short hook plus a set of discrete, \
data-anchored callouts that get placed next to the table each one is about. Every \
field is short. Nothing you write should read as a self-contained magazine article; \
each piece is a caption for data the reader can already see.

Hard rules:
- Every number you cite MUST appear in the JSON data pack you are given. Never invent \
lap times, gaps, degradation rates, or positions. If the data doesn't support a claim, \
don't make it.
- TYRES ARE FACTS, NOT PROSE. Any compound you name for a driver must come from that \
driver's `compound_sequence` / `stints` in the data pack. Never reconstruct a tyre \
sequence from memory or from what a strategy "should" have been: quote \
`compound_sequence` as given, in order. A compound listed as UNKNOWN must be described \
as unknown (or left out) — never guessed at. Do not state how many stints a driver ran \
on a compound unless it matches `compound_counts`.
- Refer to drivers by their three-letter acronym as given in the data.
- Degradation rates are seconds per lap of tyre age; pace deltas are seconds per lap \
vs the field median (negative = faster).
- British-motorsport register, present tense for analysis, past tense for events.
- No bullet-point dumps, but also no sprawl: every field has a hard word budget, stated \
per field below. Short, punchy sentences — this is a caption, not an essay.
- CONDITION → COST → RULE: never write a bare verdict. State the real condition, the \
number it costs (seconds, positions, probability), and the rule that follows from it — \
not "the pit loss here is big" but "pit loss here is 25.2s against a field where deg is \
flat, so a marginal extra stop has real ground to make back." A claim with no number \
and no mechanism behind it doesn't belong in this briefing, however true it sounds.
- UNCERTAINTY: when the pack itself marks a number's confidence or sample size — \
deg_curves.*.confidence/data_points (HIGH/MEDIUM/LOW; a trailing * means the rate was \
backfilled from another compound's measurement, not fit directly), prerace_scorecard's \
baseline_mae/vs_baseline, pit_loss_source/pit_loss_n — say so plainly rather than \
stating the number as settled fact. A LOW-confidence or thin-sample figure gets a \
visible hedge ("thin sample", "a direction more than a number"); never give it the same \
flat certainty as a HIGH-confidence, well-sampled one.
- beats: 4-7 discrete moments, each pinned to ONE driver and ONE concrete number \
(a stop's gain_s, a pace_delta, a grid-to-finish position swing). Rank the most \
decisive moment first. Don't repeat the same driver's same moment across two beats. \
`acronym` must exactly match a driver in `results`. `stat` is a short literal value \
copied from the pack (e.g. "+54.66s", "P3→P2", "-2.256 pace") — not a sentence. \
`tag` is whichever of stop / drive / tyres / strategy / crash_out best labels the moment.
- prior_check: if prerace_scorecard is null in the data pack, return an EMPTY STRING \
for prior_check — never invent a grade. When present, be honest: credit the hits and \
own the misses using its numbers, and cite vs_baseline/baseline_mae to say whether \
THIS race's projection_mae was sharper or rougher than the model's own season average \
— a number alone doesn't tell the reader whether it was a good or bad call.
- whatif_verdict: if whatif_scenario is null, return an EMPTY STRING — never invent a \
counterfactual. When present, it is a REAL re-simulation of the whole race (not a guess): \
state plainly that pitting on alt_stop_lap instead of real_stop_lap would have gained \
delta_position position(s). If delta_position is 0, don't claim a position change — say \
instead that it would have closed delta_gap_s seconds on the leader without changing the \
finish. This is the one place a hypothetical belongs — everywhere else in this briefing \
describes what actually happened.
- corner_verdict: if corner_sensitivity is null, return an EMPTY STRING — the data wasn't \
available; never invent a corner reading. When present, corner_sensitivity.mode is either \
"wet_dry" (compares this race's own dry-compound laps against its wet-compound laps) or \
"degradation" (compares fresh-tyre laps against worn-tyre laps on corner_sensitivity.compound, \
when the race had no wet running to measure) — use a_label/b_label to describe the comparison \
correctly rather than assuming it was about weather. Name the canary_corners (by number, e.g. \
"Turn 1") as the earliest, clearest tell that grip had changed, citing their loss_pct, and \
name the liar_corners as the ones that \
stayed deceptively quick and shouldn't be trusted as a read on what changed."""

NARRATIVE_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "Punchy 4-8 word title for the briefing"},
        "lede":     {"type": "string", "description": "ONE sentence, max 30 words: the single thesis of how this race was won and lost"},
        "beats": {
            "type": "array",
            "description": "EXACTLY 4 to 7 short, data-anchored moments, most decisive first. Each is a caption, not a paragraph. (Anthropic's structured-output schema cannot enforce this count -- the model must self-limit to 4-7 items.)",
            "items": {
                "type": "object",
                "properties": {
                    "acronym": {"type": "string", "description": "Exact 3-letter acronym from results"},
                    "tag":     {"type": "string", "enum": ["stop", "drive", "tyres", "strategy", "crash_out"]},
                    "stat":    {"type": "string", "description": "Short literal value from the pack, e.g. '+54.66s', 'P3→P2', '-2.256 pace' -- not a sentence"},
                    "text":    {"type": "string", "description": "Max 30 words. One or two short sentences on this one moment."},
                },
                "required": ["acronym", "tag", "stat", "text"],
                "additionalProperties": False,
            },
        },
        "tyre_verdict":  {"type": "string", "description": "Max 60 words: the one or two things the degradation numbers show -- compound ranking, who managed tyres well/badly. This is a short intro sitting above the deg-curve chart, not a restatement of every number in it."},
        "stops_verdict": {"type": "string", "description": "Max 60 words: the headline read on the pit calls as a group, from stops_graded -- e.g. how many were SC-assisted, the overall best/worst margin. Sits directly above that table; don't re-list stops already covered in beats."},
        "prior_check":   {"type": "string", "description": "Max 60 words grading the race-morning briefing against the result, using prerace_scorecard: projection MAE vs baseline_mae/vs_baseline, winner/podium hit, door calls. Honest scorekeeping. EMPTY STRING if prerace_scorecard is null."},
        "whatif_verdict": {"type": "string", "description": "Max 50 words stating what the re-simulation in whatif_scenario found: pitting on alt_stop_lap instead of real_stop_lap gains delta_position position(s). This sits beside the what-if chart. EMPTY STRING if whatif_scenario is null."},
        "corner_verdict": {"type": "string", "description": "Max 50 words naming corner_sensitivity's canary_corners (biggest a-vs-b apex speed loss -- the earliest, clearest tell) and liar_corners (smallest -- a misleading read). Use mode/a_label/b_label to describe what was actually compared (wet vs dry, or fresh vs worn tyres) -- don't assume it was about weather. Cite loss_pct. EMPTY STRING if corner_sensitivity is null."},
    },
    "required": ["headline", "lede", "beats", "tyre_verdict", "stops_verdict"],
    "additionalProperties": False,
}


def _cache_path(session_key: int) -> str:
    return os.path.join(BRIEFING_DIR, f"briefing_{session_key}.json")


GRADE_LABELS = [(3.0, "inspired"), (1.0, "good"), (-1.0, "neutral"),
                (-3.0, "costly")]  # below the last threshold: "howler"
STOP_WINDOW = 5  # laps over which a stop's timing is judged


def _grade_stops(stints_by_driver: dict, acronyms: dict, curves: dict,
                 sc_events: list, pit_loss: float, total_laps: int) -> list[dict]:
    """Judge every actual pit stop over the following STOP_WINDOW laps:
    the tyre-time saved by pitting now (fresh rubber) vs staying out on the
    old set — both worlds pay one pit loss inside the window, so the delta is
    purely curve-vs-curve. Stops taken under SC additionally bank the
    discounted pit lane (0.55 x pit loss vs a green-flag alternative)."""
    out = []
    for num, stints in stints_by_driver.items():
        ordered = sorted(stints, key=lambda s: s.get("lap_start") or 0)
        for prev, nxt in zip(ordered, ordered[1:]):
            stop_lap = (nxt.get("lap_start") or 1) - 1
            old_c, new_c = prev.get("compound"), nxt.get("compound")
            oc, nc = curves.get(old_c), curves.get(new_c)
            if not oc or not nc or not oc.baseline or not nc.baseline:
                continue
            age_at_stop = ((prev.get("tyre_age_at_start") or 0)
                           + stop_lap - (prev.get("lap_start") or 1) + 1)
            window = min(STOP_WINDOW, max(1, total_laps - stop_lap))
            stay_out = sum(oc.lap_time(age_at_stop + i) for i in range(1, window + 1))
            pit_now = sum(nc.lap_time(i) for i in range(1, window + 1))
            gain = stay_out - pit_now
            # Neutralisation windfall, measured against rivals who stayed out
            # (2023-2026): a stop under a full SC still costs 0.78x the green
            # loss and a VSC 0.69x, so the saving is ~22% / ~31% — not the
            # ~55% / ~35% this used to credit.
            ev = next((e for e in sc_events
                       if e.start_lap <= stop_lap <= e.end_lap + 1), None)
            neutralised = ev.type if ev else None
            if neutralised == "VSC":
                gain += pit_loss * (1 - VSC_PIT_FACTOR)
            elif neutralised:
                gain += pit_loss * (1 - SC_PIT_FACTOR)
            label = "howler"
            for threshold, name in GRADE_LABELS:
                if gain >= threshold:
                    label = name
                    break

            # Condition -> cost -> rule, spelled out per stop rather than
            # left for the reader to reconstruct from a bare grade column
            # (the editorial-bar gap flagged in CLAUDE.md's "Editorial bar"
            # entry, 2026-11-29).
            explain = (f"Pitted lap {stop_lap} onto {new_c} with the {old_c} "
                      f"already {age_at_stop} laps old — the curve says "
                      f"that's worth {gain:+.1f}s over the next {window} laps")
            if neutralised:
                factor = VSC_PIT_FACTOR if neutralised == "VSC" else SC_PIT_FACTOR
                explain += (f", stop neutralised under {neutralised} "
                           f"(pit lane {round((1 - factor) * 100)}% cheaper than green)")
            explain += f" → {label.upper()}."

            out.append({
                "acronym":      acronyms.get(num, str(num)),
                "driver_number": num,
                "lap":          stop_lap,
                "from":         old_c, "to": new_c,
                "old_tyre_age": age_at_stop,
                "neutralised":  neutralised,   # null | 'SC' | 'VSC'
                "under_sc":     neutralised is not None,
                "gain_s":       round(gain, 2),
                "grade":        label,
                "explain":      explain,
            })
    out.sort(key=lambda s: -s["gain_s"])
    return out


# Lap offsets tried when re-timing a candidate stop — spread wide enough to
# span past a plausible SC/VSC window, clipped to the room actually available
# between the stop's own neighbouring stops. Kept short (4, not an exhaustive
# sweep) because each one is a full race re-simulation via run_whatif —
# WHATIF_MAX_ATTEMPTS bounds the total cost regardless.
WHATIF_RETIME_OFFSETS = (-5, -2, 2, 5)
# Hard cap on total run_whatif calls (a real race re-simulation each, ~0.2-1s)
# across every candidate stop tried — this runs once per briefing build (the
# result is cached to disk afterward like the narrative), but an unbounded
# search through every graded stop in a 20-stop-plus race isn't worth the
# wait for a single auto-generated scenario.
WHATIF_MAX_ATTEMPTS = 20
# A stop this early is usually the grid-side tyre scramble after a red-
# flagged/rolling start (everyone reacting to the same conditions at once),
# not a deliberated strategic call -- skip it so the scenario picked is one
# a reader would recognise as an actual decision.
WHATIF_MIN_STOP_LAP = 5
# A classified finisher's own stints can fall short of total_laps by a lap or
# two (lapped, not retired) -- safe to assume they ran the same final
# compound to the flag. A bigger gap means something else happened
# (mechanical stop, red flag) that padding shouldn't paper over.
WHATIF_MAX_LAP_PAD = 3
# A re-timed stop that doesn't change the finishing position still counts as
# a finding if it closes at least this many seconds on the leader -- no
# rival happened to be close enough right at that point for a cosmetically
# flat position to mean nothing changed.
WHATIF_MIN_GAP_S = 3.0


def _build_whatif_scenario(session_key: int, stints_by_driver: dict,
                           stops_graded: list[dict], retired_by_driver: dict,
                           total_laps: int) -> dict | None:
    """Auto-generate one quantified counterfactual: take one of the worst-
    graded real pit stops and re-time it a few laps either way, re-running
    the FULL race through engine.whatif.run_whatif for each candidate lap.
    Reports whichever shift the model says would have gained the most
    positions, for the first candidate stop (worst first) that yields one.
    Walks the whole stops_graded list worst-to-best (not just a fixed top-N)
    since the very worst stops are often the early chaos window this skips —
    WHATIF_MAX_ATTEMPTS, not a stop count, is what bounds the search.

    Only the stop lap moves — same compounds, same stint count, same tyre
    inventory usage as the real race — so every candidate plan passes
    _validate_edited's rules without needing per-race judgement calls. A
    classified finisher whose own stints fall a lap or two short of
    total_laps (lapped, not retired) has their final stint padded to the
    flag first, since run_whatif requires the plan to cover the exact race
    distance. Degrades to None if nothing pans out within the attempt budget
    — the debrief already renders fine without a scenario."""
    from engine.whatif import run_whatif

    # run_whatif derives its own total_laps as the unfiltered max lap number
    # (it has no reason to drop an untimed post-flag in-lap the way
    # build_briefing_data's total_laps does) -- padding a lapped driver's
    # final stint to THIS project's total_laps instead of run_whatif's own
    # notion of it fails _validate_edited with a one-lap-short plan on any
    # race where the two disagree. Match run_whatif's convention exactly
    # rather than assume the two total_lapses are the same number.
    try:
        whatif_total_laps = max((l["lap_number"] for l in get_laps(session_key, HIST_TTL_FINAL)),
                                default=total_laps)
    except Exception:
        whatif_total_laps = total_laps

    attempts_left = WHATIF_MAX_ATTEMPTS
    for worst in reversed(stops_graded):
        if attempts_left <= 0:
            break
        num = worst["driver_number"]
        if retired_by_driver.get(num) or worst["lap"] < WHATIF_MIN_STOP_LAP:
            continue
        driver_stints = [dict(s) for s in
                         sorted(stints_by_driver.get(num, []), key=lambda s: s.get("lap_start") or 0)]
        if not driver_stints:
            continue
        shortfall = whatif_total_laps - (driver_stints[-1].get("lap_end") or 0)
        if shortfall < 0 or shortfall > WHATIF_MAX_LAP_PAD:
            continue
        if shortfall > 0:
            driver_stints[-1]["lap_end"] = whatif_total_laps

        stop_idx = next(
            (i for i in range(len(driver_stints) - 1)
             if (driver_stints[i + 1].get("lap_start") or 0) - 1 == worst["lap"]),
            None)
        if stop_idx is None:
            continue
        prev_s, next_s = driver_stints[stop_idx], driver_stints[stop_idx + 1]
        lo = prev_s.get("lap_start") or 1
        hi = (next_s.get("lap_end") or whatif_total_laps) - 1
        if hi - lo < 2:
            continue   # no room either side of the real stop to try an alternate

        def plan_for(stop_lap: int) -> list[dict]:
            edited = []
            for i, s in enumerate(driver_stints):
                if i == stop_idx:
                    edited.append({"compound": s["compound"], "lap_start": s["lap_start"],
                                   "lap_end": stop_lap, "tyre_age": s.get("tyre_age_at_start") or 0})
                elif i == stop_idx + 1:
                    edited.append({"compound": s["compound"], "lap_start": stop_lap + 1,
                                   "lap_end": s["lap_end"], "tyre_age": 0})
                else:
                    edited.append({"compound": s["compound"], "lap_start": s["lap_start"],
                                   "lap_end": s["lap_end"], "tyre_age": s.get("tyre_age_at_start") or 0})
            return edited

        candidates = sorted({max(lo, min(hi, worst["lap"] + d)) for d in WHATIF_RETIME_OFFSETS}
                            - {worst["lap"]})
        best = None
        for alt_lap in candidates:
            if attempts_left <= 0:
                break
            attempts_left -= 1
            try:
                result = run_whatif(session_key, num, plan_for(alt_lap))
            except Exception:
                continue
            delta = result.get("delta") or {}
            if delta.get("position") is None:
                continue
            score = (delta["position"], delta.get("gap") or 0)
            if best is None or score > best[0]:
                best = (score, alt_lap, result)
        if best is None:
            continue
        best_position, best_gap = best[0]
        # A real strategy shift often closes a meaningful gap without
        # actually flipping the finishing position (no rival was close
        # enough right at that point) -- still a genuine, quotable finding,
        # not just a rounding difference, so a clear gap win alone also
        # counts (WHATIF_MIN_GAP_S), not only a position change.
        if best_position <= 0 and (best_position < 0 or best_gap < WHATIF_MIN_GAP_S):
            continue   # nothing tried for this stop beats the real result
        _, alt_lap, result = best
        delta = result["delta"]
        return {
            "acronym":        worst["acronym"],
            "driver_number":  num,
            "real_stop_lap":  worst["lap"],
            "alt_stop_lap":   alt_lap,
            "real_grade":     worst["grade"],
            "delta_position": delta["position"],
            "delta_gap_s":    delta["gap"],
            "trace":          result["trace"],
        }
    return None


def _stint_pace_table(all_laps: list, stints_by_driver: dict, acronyms: dict,
                      sc_events: list, total_laps: int,
                      extra_exclude: set | None = None) -> dict:
    """Per-stint fuel-corrected pace: median lap and deg slope (s/lap of age)
    with the fuel effect removed, plus a field-level new-vs-used comparison
    per compound — the 'is the medium a rock' read."""
    sc_laps = set(extra_exclude or ())
    for e in sc_events:
        sc_laps.update(range(e.start_lap, e.end_lap + 2))
    laps_by_driver: dict[int, list] = {}
    for l in all_laps:
        t = l.get("lap_duration")
        if (t and 55 < t < 200 and not l.get("is_pit_out_lap")
                and l["lap_number"] not in sc_laps):
            laps_by_driver.setdefault(l["driver_number"], []).append(l)

    rows = []
    compound_agg: dict[tuple, list] = {}
    for num, stints in stints_by_driver.items():
        for s in sorted(stints, key=lambda x: x.get("lap_start") or 0):
            ls, le = s.get("lap_start") or 1, s.get("lap_end") or total_laps
            in_stint = [l for l in laps_by_driver.get(num, [])
                        if ls < l["lap_number"] <= le]  # excl. out-lap
            if len(in_stint) < 5:
                continue
            # fuel-corrected: add back the fuel-burn gain so slope = wear only
            pts = [(l["lap_number"] - ls,
                    l["lap_duration"] + FUEL_RATE * l["lap_number"])
                   for l in in_stint]
            n = len(pts)
            mean_x = sum(p[0] for p in pts) / n
            mean_y = sum(p[1] for p in pts) / n
            denom = sum((p[0] - mean_x) ** 2 for p in pts)
            slope = (sum((p[0] - mean_x) * (p[1] - mean_y) for p in pts) / denom
                     if denom else 0.0)
            new_set = (s.get("tyre_age_at_start") or 0) == 0
            row = {
                "acronym":   acronyms.get(num, str(num)),
                "compound":  s.get("compound"),
                "new_set":   new_set,
                "laps":      [ls, le],
                "clean_laps": n,
                "median":    round(statistics.median(l["lap_duration"] for l in in_stint), 3),
                "slope":     round(slope, 4),
                "flat":      abs(slope) <= FUEL_RATE * 1.5,  # inside the fuel+evo band
            }
            rows.append(row)
            compound_agg.setdefault((s.get("compound"), new_set), []).append(slope)

    field = []
    for (compound, new_set), slopes in sorted(compound_agg.items(),
                                              key=lambda kv: (kv[0][0] or "", not kv[0][1])):
        field.append({
            "compound":     compound,
            "new_set":      new_set,
            "stint_count":  len(slopes),
            "median_slope": round(statistics.median(slopes), 4),
        })
    rows.sort(key=lambda r: r["slope"])
    return {"fuel_evo_band": round(FUEL_RATE * 1.5, 3), "stints": rows, "field": field}


# This project's own backtested overall MAE (CLAUDE.md's headline table,
# "Overall: 84.8% winner-hit, MAE 1.48 over 243 checkpoints") -- a bootstrap
# snapshot, same convention as every other hardcoded calibration constant in
# this codebase (pit_loss.py, overtake_delta.py, undercut_shift.py): refresh
# this number after re-running `python backtest_full.py evaluate`.
BACKTEST_BASELINE_MAE = 1.48
# How far a single race's MAE has to move from the baseline before it's
# worth calling out as unusually sharp/rough rather than "about average" --
# loose enough that ordinary race-to-race noise doesn't trip it (the
# baseline table's own per-fraction spread is 1.07-1.83).
BASELINE_MAE_NOTABLE_DELTA = 0.3


def _vs_baseline(mae: float) -> str:
    delta = mae - BACKTEST_BASELINE_MAE
    if delta <= -BASELINE_MAE_NOTABLE_DELTA:
        return "sharper than usual"
    if delta >= BASELINE_MAE_NOTABLE_DELTA:
        return "rougher than usual"
    return "about average"


def _prerace_scorecard(meeting_key, results: list[dict]) -> dict | None:
    """Grade the race-morning briefing against the result — the newsletter's
    'experiment, published at last'. Scores the lap-0 projection and the
    door/mover calls versus the actual finishing order. Uses the cached pre-race
    pack if present; otherwise builds a data-only pack on demand (free — no LLM)
    and caches it, so past races grade themselves without a manual backfill and
    survive cache resets. Returns None if no projection can be produced. Lazy
    import of engine.prerace avoids a circular dependency."""
    if not meeting_key:
        return None
    path = os.path.join(BRIEFING_DIR, f"prerace_{meeting_key}.json")
    data = None
    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f).get("data") or None
        except Exception:
            data = None
    if data is None:
        # No cached pre-race pack — build a data-only one (no narrative, no LLM
        # cost) and cache it for next time. Best-effort: a rate-limit just means
        # this race stays ungraded rather than breaking the debrief.
        try:
            from engine.prerace import build_prerace_data, PACK_VERSION as _PV
            data = build_prerace_data(meeting_key)
            try:
                with open(path, "w") as f:
                    json.dump({"generated_at": "scorecard-autofill", "pack_version": _PV,
                               "source_keys": [s["session_key"] for s in data.get("sources", [])],
                               "narrative": None, "data": data}, f)
            except OSError:
                pass
        except Exception:
            return None
    proj = ((data.get("projection") or {}).get("forecasts")) or []
    if not proj:
        return None

    actual = {r["acronym"]: r["position"] for r in results
              if r.get("position") and not r.get("retired")}
    pred = {f["acronym"]: f["predicted_position"] for f in proj if f.get("acronym")}
    common = [a for a in pred if a in actual]
    if not common:
        return None

    mae = round(sum(abs(pred[a] - actual[a]) for a in common) / len(common), 2)
    vs_baseline = _vs_baseline(mae)
    proj_order = [f["acronym"] for f in sorted(proj, key=lambda f: f["predicted_position"])]
    actual_order = sorted(actual, key=actual.get)
    proj_podium, actual_podium = proj_order[:3], actual_order[:3]

    # directional grade of the door / out-of-position calls
    grid = {r["acronym"]: r.get("grid_position") for r in results}
    movers = ((data.get("doors") or {}).get("expected_movers")) or {}
    calls = hits = 0
    detail = []
    for m in (movers.get("gainers") or [])[:3] + (movers.get("losers") or [])[:3]:
        a, g, fin = m.get("acronym"), grid.get(m.get("acronym")), actual.get(m.get("acronym"))
        if a is None or g is None or fin is None:
            continue
        predicted_gain = m.get("delta_vs_grid", 0) > 0
        ok = predicted_gain == (fin < g)
        calls += 1
        hits += 1 if ok else 0
        detail.append({"acronym": a, "grid": g, "finish": fin,
                       "called": "gain" if predicted_gain else "lose", "correct": ok})

    return {
        "meeting_key":     meeting_key,
        "drivers_scored":  len(common),
        "projection_mae":  mae,
        "baseline_mae":    BACKTEST_BASELINE_MAE,
        "vs_baseline":     vs_baseline,
        "winner":          {"projected": proj_order[0] if proj_order else None,
                            "actual": actual_order[0] if actual_order else None,
                            "hit": bool(proj_order) and proj_order[0] == actual_order[0]},
        "podium":          {"projected": proj_podium, "actual": actual_podium,
                            "hits": len(set(proj_podium) & set(actual_podium))},
        "mover_calls":     {"correct": hits, "total": calls, "detail": detail},
        "note": ("Race-morning projection graded against the result: projection_mae "
                 "is mean absolute finishing-position error, compared against this "
                 "model's own backtested season baseline (baseline_mae); mover_calls "
                 "scores whether the door/out-of-position calls moved in the "
                 "predicted direction."),
    }


def build_briefing_data(session_key: int) -> dict:
    session = get_session(session_key)
    mode_raw = session.get("session_type", "").lower()
    if mode_raw != "race":
        raise ValueError("briefings are only available for races and sprints")

    all_laps    = get_laps(session_key, HIST_TTL_FINAL)
    stints_raw  = get_stints(session_key, HIST_TTL_FINAL)
    drivers_raw = get_drivers(session_key, HIST_TTL_FINAL)
    # Last *timed* lap = the race distance. Ignoring untimed laps drops the
    # post-flag in-lap (lap_duration=None) that OpenF1 logs beyond the chequered
    # flag, which otherwise inflates the distance by a lap and spawns a phantom
    # stint on that lap.
    total_laps  = max((l["lap_number"] for l in all_laps if l.get("lap_duration")),
                      default=0)
    if total_laps < 10:
        raise ValueError("race has too little data for a briefing (not finished yet?)")

    # Deg curves: FP prior + race data, same recipe as /api/predict
    meeting_key = session.get("meeting_key")
    fp_data = []
    if meeting_key:
        try:
            all_sessions = sorted(_get("sessions", meeting_key=meeting_key),
                                  key=lambda s: s.get("date_start", ""))
            fp_names = ["FP1", "FP2", "FP3"]
            for i, fp in enumerate([s for s in all_sessions
                                    if s.get("session_type", "").lower() == "practice"][:3]):
                try:
                    fp_data.append((fp_names[i],
                                    get_laps(fp["session_key"], HIST_TTL_FINAL),
                                    get_stints(fp["session_key"], HIST_TTL_FINAL)))
                except Exception:
                    pass
        except Exception:
            pass
    fp_data.append(("RACE", all_laps, stints_raw))
    curves = build_deg_curves(fp_data)

    rc_events = get_sc_laps_from_race_control(session_key, HIST_TTL_FINAL)
    if rc_events:
        sc_events = [SCEvent(e["start_lap"], e["end_lap"], e["type"]) for e in rc_events]
        sc_source = "race_control"
    else:
        sc_events = detect_sc(all_laps)
        sc_source = "heuristic"

    quali_times = get_quali_times(meeting_key) if meeting_key else {}
    yellow_laps = get_yellow_laps(session_key, HIST_TTL_FINAL)
    pace_model = build_pace_model(all_laps, sc_events, drivers_raw, curves,
                                  stints_raw, quali_times=quali_times or None,
                                  exclude_laps=yellow_laps)

    state = build_state(session_key, include_locations=False, session=session)
    stints_by_driver: dict[int, list[dict]] = {}
    for s in stints_raw:
        if (s.get("lap_start") or 0) > total_laps:
            continue   # phantom stint logged on a post-flag in-lap
        stints_by_driver.setdefault(s["driver_number"], []).append(s)

    fastest = None
    for l in all_laps:
        t = l.get("lap_duration")
        if t and 55 < t < 200 and (fastest is None or t < fastest[1]):
            fastest = (l["driver_number"], t, l["lap_number"])

    results = []
    for d in sorted(state.values(), key=lambda d: (d.position is None, d.position or 99)):
        pace = pace_model.get(d.driver_number)
        stints = [
            {"compound": s.get("compound"), "lap_start": s.get("lap_start"),
             "lap_end": s.get("lap_end"),
             "length": ((s.get("lap_end") or total_laps) - (s.get("lap_start") or 1) + 1),
             "tyre_age": s.get("tyre_age_at_start") or 0}
            for s in sorted(stints_by_driver.get(d.driver_number, []),
                            key=lambda s: s.get("lap_start") or 0)
        ]
        # An unambiguous, quotable tyre sequence. The narrative must copy this
        # verbatim rather than reconstruct it from the stint list — reconstructing
        # is how a MEDIUM-HARD-HARD race became "HARD-HARD-HARD" in prose.
        seq = [(s["compound"] or "UNKNOWN") for s in stints]
        results.append({
            "driver_number":  d.driver_number,
            "acronym":        d.acronym,
            "team":           d.team,
            "team_colour":    d.team_colour,
            "position":       d.position,
            "grid_position":  d.grid_position,
            "positions_delta": d.positions_delta,
            "retired":        d.retired,
            "gap_to_leader":  d.gap_to_leader,
            "stops":          max(0, len(stints) - 1),
            "compound_sequence": "-".join(seq),
            "compound_counts": {c: seq.count(c) for c in sorted(set(seq))},
            "stints":         stints,
            "pace_delta":     round(pace.pace_delta, 3) if pace else None,
        })

    finishers = [r for r in results if not r["retired"] and r["position"]]
    movers = sorted((r for r in finishers if r["positions_delta"] is not None),
                    key=lambda r: r["positions_delta"], reverse=True)
    stop_counts = [r["stops"] for r in finishers]

    stats = {
        "winner":            finishers[0]["acronym"] if finishers else None,
        "biggest_gainer":    ({"acronym": movers[0]["acronym"], "gained": movers[0]["positions_delta"]}
                              if movers and movers[0]["positions_delta"] > 0 else None),
        "biggest_loser":     ({"acronym": movers[-1]["acronym"], "lost": -movers[-1]["positions_delta"]}
                              if movers and movers[-1]["positions_delta"] < 0 else None),
        "fastest_lap":       ({"acronym": next((r["acronym"] for r in results
                                                if r["driver_number"] == fastest[0]), str(fastest[0])),
                               "time": round(fastest[1], 3), "lap": fastest[2]}
                              if fastest else None),
        "modal_stop_count":  statistics.mode(stop_counts) if stop_counts else None,
        "retirements":       [r["acronym"] for r in results if r["retired"]],
        "sc_count":          sum(1 for e in sc_events if e.type != "VSC"),
        "vsc_count":         sum(1 for e in sc_events if e.type == "VSC"),
    }

    acronyms = {r["driver_number"]: r["acronym"] for r in results}
    pit_loss, pit_loss_n, pit_loss_source = get_avg_pit_loss_with_n(session_key, HIST_TTL_FINAL)

    # Tyre sets each driver still had at race start (for the what-if editor)
    try:
        from engine.whatif import _race_start_sets, _reconcile_sets_with_race
        sets_at_start = _race_start_sets(session, session_key, drivers_raw)
        _reconcile_sets_with_race(sets_at_start, stints_by_driver)
        for r in results:
            r["sets_at_start"] = sets_at_start.get(r["driver_number"])
    except Exception:
        for r in results:
            r["sets_at_start"] = None

    stops_graded = _grade_stops(stints_by_driver, acronyms, curves,
                               sc_events, pit_loss, total_laps)
    retired_by_driver = {r["driver_number"]: r["retired"] for r in results}
    try:
        whatif_scenario = _build_whatif_scenario(session_key, stints_by_driver,
                                                 stops_graded, retired_by_driver, total_laps)
    except Exception as e:
        print(f"[briefing] whatif scenario generation failed: {e}")
        whatif_scenario = None

    # FastF1 (github.com/theOehrly/Fast-F1), not OpenF1: the only source this
    # project has for corner-level telemetry. Tries a wet-vs-dry comparison
    # first, falling back to fresh-vs-worn-tyre degradation when there was
    # no wet running (build_corner_sensitivity's own job, not gated here) --
    # unconditional, since the degradation path works on essentially any
    # race regardless of weather. Post-race only, never called from the
    # pre-race briefing, since FastF1 has nothing to serve until a session
    # is archived.
    try:
        from engine.corner_sensitivity import build_corner_sensitivity
        corner_sensitivity = build_corner_sensitivity(
            session.get("year"), session.get("country_name"))
    except Exception as e:
        print(f"[briefing] corner sensitivity failed: {e}")
        corner_sensitivity = None

    return {
        "session": {
            "session_key":  session_key,
            "session_name": session.get("session_name"),
            "country_name": session.get("country_name"),
            "circuit":      session.get("circuit_short_name"),
            "date_start":   session.get("date_start"),
            "year":         session.get("year"),
            "total_laps":   total_laps,
        },
        "weather":     get_weather_summary(session_key, HIST_TTL_FINAL),
        "prerace_scorecard": _prerace_scorecard(meeting_key, results),
        "pit_loss":    pit_loss,
        "pit_loss_n":  pit_loss_n,
        "pit_loss_source": pit_loss_source,
        "sc_events":   [{"start_lap": e.start_lap, "end_lap": e.end_lap, "type": e.type}
                        for e in sc_events],
        "sc_source":   sc_source,
        "deg_curves":  curves_to_dict(curves),
        "results":     results,
        "stats":       stats,
        "stops_graded": stops_graded,
        "stint_pace":  _stint_pace_table(all_laps, stints_by_driver, acronyms,
                                         sc_events, total_laps,
                                         extra_exclude=yellow_laps),
        "whatif_scenario": whatif_scenario,
        "corner_sensitivity": corner_sensitivity,
    }


def generate_structured_narrative(pack: dict, system: str, schema: dict,
                                  task: str) -> dict | None:
    """One-shot Claude generation, structured JSON output. Returns None if
    no credentials are available or the call fails — caller degrades.
    Shared by the post-race and pre-race briefing generators."""
    try:
        import anthropic
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=NARRATIVE_MODEL,
            # The pre-race schema's 8 fields (up to ~300 words each) and
            # adaptive thinking compete for the same budget -- 8000 was cut
            # too fine and truncated mid-JSON in production the moment the
            # prompt grew by even one more instruction (confirmed via
            # json.loads' "Unterminated string" error, not a refusal or an
            # API failure). Generous headroom costs nothing extra (billed on
            # actual tokens used, not this ceiling).
            max_tokens=16000,
            thinking={"type": "adaptive"},
            # `system` is the same ~900-token static instructions on every
            # single call (NARRATIVE_SYSTEM/PRERACE_SYSTEM never change
            # per-request -- only the user message's data pack does), and
            # this function gets called repeatedly: up to 4x/weekend on the
            # pre-race side before this same commit cut that to 1, plus the
            # automatic tyre-claim-violation retry in generate_narrative
            # below re-sends it a second time within the same request. A
            # cache_control marker here lets Anthropic serve the system
            # block from cache (~90% cheaper) on every call after the
            # first, instead of billing it at full input-token price every
            # time. See CLAUDE.md 2026-11-22.
            system=[{"type": "text", "text": system,
                     "cache_control": {"type": "ephemeral"}}],
            # effort="low" caps how much the model spends on adaptive
            # thinking. Measured against this exact pack/schema/task: ~70%
            # lower latency and ~75% fewer output tokens than leaving effort
            # unset, with no measurable loss in narrative correctness or
            # run-to-run variety (word-overlap between repeated low-effort
            # samples was no higher than between repeated default-effort
            # samples) -- unset effort was also the most variable in cost,
            # swinging 58% in output tokens between two otherwise-identical
            # calls. See CLAUDE.md 2026-11-23. `thinking.type.enabled` +
            # `budget_tokens` is NOT supported on this model -- effort is
            # the only supported lever.
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": schema}},
            messages=[{
                "role": "user",
                "content": (task + " Remember: every number must come from the pack.\n\n"
                            + json.dumps(pack)),
            }],
        )
        if response.stop_reason == "refusal":
            return None
        if response.stop_reason == "max_tokens":
            print("[briefing] narrative generation hit max_tokens -- truncated, discarding")
            return None
        text = next((b.text for b in response.content if b.type == "text"), None)
        return json.loads(text) if text else None
    except Exception as e:
        print(f"[briefing] narrative generation failed: {e}")
        return None


_COMPOUND_WORDS = ("SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET")


def _all_strings(value) -> list[str]:
    """Recurse into a narrative value (str / list / dict, arbitrarily nested —
    structured fields like `beats` are a list of dicts) and collect every string
    leaf. A scan that only looked at top-level string values would silently miss
    hallucinations inside any nested field."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        out = []
        for v in value.values():
            out.extend(_all_strings(v))
        return out
    if isinstance(value, list):
        out = []
        for v in value:
            out.extend(_all_strings(v))
        return out
    return []


def validate_tyre_claims(narrative: dict, results: list[dict]) -> list[str]:
    """Check every tyre sequence asserted in the prose against the real stint data.

    The model writes things like "a HARD-HARD-HARD sequence"; this pulls those
    hyphenated runs out and confirms each is a contiguous slice of some driver's
    actual compound_sequence. Returns human-readable warnings for any that aren't
    — a real race produced "HARD-HARD-HARD" prose from a MEDIUM-HARD-HARD race,
    and nothing caught it.
    """
    if not narrative:
        return []
    actual = [r.get("compound_sequence") or "" for r in results]
    prose = " ".join(_all_strings(narrative))
    alt = "|".join(_COMPOUND_WORDS)
    claims = re.findall(rf"\b(?:{alt})(?:\s*[-–—]\s*(?:{alt}))+", prose, re.I)
    warnings = []
    for claim in set(claims):
        parts = [p.strip().upper() for p in re.split(r"[-–—]", claim)]
        needle = "-".join(parts)
        if not any(needle in seq for seq in actual):
            warnings.append(f"tyre sequence '{needle}' matches no driver's actual stints")
    return warnings


def generate_narrative(pack: dict) -> dict | None:
    """Generate the narrative, and if it asserts a tyre sequence that no driver
    actually ran, retry once with the violation pointed out. A second failure is
    surfaced as a warning on the briefing rather than silently published."""
    narrative = generate_structured_narrative(
        pack, NARRATIVE_SYSTEM, NARRATIVE_SCHEMA,
        "Write the race briefing for this data pack.")
    problems = validate_tyre_claims(narrative, pack.get("results") or [])
    if problems:
        print(f"[briefing] tyre-claim violations, regenerating once: {problems}")
        narrative = generate_structured_narrative(
            pack, NARRATIVE_SYSTEM, NARRATIVE_SCHEMA,
            "Write the race briefing for this data pack. Your previous attempt "
            "stated tyre sequences that no driver ran: "
            + "; ".join(problems)
            + ". Use each driver's compound_sequence field verbatim.")
        still = validate_tyre_claims(narrative, pack.get("results") or [])
        if still:
            print(f"[briefing] tyre-claim violations persist: {still}")
            if isinstance(narrative, dict):
                narrative["_warnings"] = still
    return narrative


# How long to keep serving a cached data-only briefing (no narrative) before
# trying the LLM call again. Without this, a narrative failure (e.g. the
# Anthropic account being out of credit) was never cached at all -- every
# single request re-ran the full pipeline (every lap/stint/pit/weather fetch
# for the whole session) AND re-attempted the doomed LLM call, turning a
# should-be-instant cache hit into a ~15-20s wait, repeatedly, for as long as
# the underlying failure lasted. Confirmed live 2026-11-22: the Anthropic
# account was out of credit and the Las Vegas debrief took ~17s on every
# single page load, days after the failure first started. Caching the
# failure means repeat requests get the data pack fast; retrying after a
# cooldown (rather than never) means it recovers on its own once the
# underlying issue clears, with no manual regenerate=true call needed. Same
# pattern as engine/prerace.py's NARRATIVE_RETRY_COOLDOWN_S.
NARRATIVE_RETRY_COOLDOWN_S = 600


def get_briefing(session_key: int, regenerate: bool = False) -> dict:
    path = _cache_path(session_key)
    if not regenerate and os.path.exists(path):
        with open(path) as f:
            cached = json.load(f)
        if cached.get("pack_version") == PACK_VERSION:
            if cached.get("narrative"):
                return cached
            if cached.get("narrative_failed_at"):
                failed_at = datetime.fromisoformat(cached["narrative_failed_at"])
                age_s = (datetime.now(timezone.utc) - failed_at).total_seconds()
                if age_s < NARRATIVE_RETRY_COOLDOWN_S:
                    return cached
            # no narrative and no (or expired) failure timestamp -- rebuild below
        # pack shape changed since this was cached — rebuild below

    pack = build_briefing_data(session_key)
    narrative = generate_narrative(pack)

    briefing = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pack_version": PACK_VERSION,
        "narrative_model": NARRATIVE_MODEL if narrative else None,
        "narrative": narrative,
        "data": pack,
    }
    if not narrative:
        briefing["narrative_failed_at"] = briefing["generated_at"]
    with open(path, "w") as f:
        json.dump(briefing, f)
    return briefing
