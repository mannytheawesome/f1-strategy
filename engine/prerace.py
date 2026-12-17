"""
Pre-race briefings: forward-looking strategy decision frameworks built from
everything that has run BEFORE the grand prix — practice, sprint weekend
sessions, qualifying. Modelled on race-morning strategy newsletters: the
compound trade calculated as a formula with a lookup table, paper strategy
candidates, the Safety Car lever, and a watch-list of the unknowns that get
filled in live during the opening laps.

All inputs deliberately exclude the grand prix itself, so a pre-race
briefing can also be generated retrospectively for a finished weekend
("what the data said on Sunday morning").
"""

import json
import os
import statistics
from datetime import datetime, timezone

from data.live import (
    get_session, get_laps, get_stints, get_raw_stints, get_drivers, build_state,
    get_weather_summary, get_avg_pit_loss, get_avg_pit_loss_with_n, get_starting_grid,
    _get, _cached_get, HIST_TTL,
)
from engine.predictor import (
    build_deg_curves, curves_to_dict, optimize_strategy, sc_probability,
    simulate_race, forecast_to_dict, DriverPace, FUEL_RATE,
    DRY, SC_PIT_FACTOR, _lap_t, _cliff_life, MIN_STINT, _stint_time,
    FP_WEIGHTS, _weighted_median, STOP_RISK, _hardness, PitPlan,
)
from engine.pit_loss import pit_loss_for, pit_loss_n_for
from engine.undercut_shift import undercut_shift_for
from engine.restart_delta import restart_delta_for
from engine.overtake_delta import pass_threshold_for, pass_threshold_n_for

# Clean-lap filter for _long_run_pace (below): keep only laps within this
# ratio of a stint's own best lap, same idea as predictor.DEG_LONGRUN but
# looser — see _long_run_pace's comment for why 1.02 (tuned for slope-fitting)
# is too strict for measuring a single pace level across a stint.
PACE_ORDER_CLEAN_RATIO = 1.10

# Below this many clean laps, a driver's median is one or two laps away from
# swinging several seconds -- found on Shanghai 2026, where HAM ranked #1
# overall pace off just 5 laps at a delta (-5.9s) no genuine long run
# produces. Flag rather than silently presenting a 5-lap sample with the
# same weight as a 20-lap one.
PACE_MIN_CONFIDENT_LAPS = 8

# A plan within this much of the optimum is genuinely in play; race-day noise
# (traffic, a slow stop, deg running hot) covers a gap this size.
LIVE_MARGIN_S = 10.0

# Scale for _track_position_cost (below). The one genuine judgment call in
# that model -- see its docstring for how it was sized against real
# stop-count data rather than fit to hit an exact number for one circuit.
POSITION_RISK_SCALE = 0.6

PACK_VERSION = 52   # 52: PRERACE_SYSTEM rewritten to require a condition->
                    # cost->rule chain and explicit uncertainty callouts
                    # (editorial-redesign phase E, 2026-12-17) -- no pack
                    # shape change, bumped purely to force cached
                    # narratives written under the old prompt to regenerate
                    # 51: pit_loss_n (sample-size callout, editorial-redesign
                    # phase D, 2026-12-17)
                    # 50: championship block now computes
                    # max_points_remaining (engine/standings.py) and flags
                    # title_clinched/clinched_by/mathematically_eliminated
                    # instead of leaving the reader to do that arithmetic
                    # themselves. See CLAUDE.md 2026-11-08.
                    # 49: get_starting_grid now retries a transient OpenF1
                    # failure locally (4 attempts) instead of giving up
                    # after _get's own single retry -- this is a one-shot
                    # call baked into the cached briefing, and a transient
                    # failure on the one rebuild right after PACK_VERSION
                    # 48 deployed left the real grid un-applied, stuck
                    # until this bump forces a fresh rebuild. See CLAUDE.md
                    # 2026-11-08.
                    # 48: grid now overrides qualifying's own lap-time
                    # classification with OpenF1's starting_grid endpoint
                    # (get_starting_grid), which reflects grid penalties
                    # (engine/gearbox changes etc.) -- qualifying order
                    # knows nothing about these. See CLAUDE.md 2026-11-08
                    # for the real São Paulo 2026 case (VER/HAM/RUS/LEC all
                    # dropped, pole changed from RUS to NOR) this fixed.
                    # 47: _long_run_tables' per-lap exclusion now compares
                    # each lap to the STINT'S OWN BEST lap (PACE_ORDER_
                    # CLEAN_RATIO, 1.10) instead of the stint's own median
                    # * 1.05 -- a stint with several severely disrupted
                    # laps could drag that median up enough to let other
                    # disrupted laps through. Also adds corrected_avg
                    # (fuel + tyre-age corrected, same formula as
                    # _long_run_pace) to every long-run-table row, and
                    # ranks each table by it instead of the raw average.
                    # See CLAUDE.md 2026-11-07 for the real Mexico City
                    # case (PIA's FP3 Medium run) this fixed.
                    # 46: compute_inventory now defers used/discarded
                    # classification across session boundaries instead of
                    # committing per-session -- a tyre still short at one
                    # session's end could get locked in as "used" and then
                    # counted again as "discarded" once a later session
                    # pushed it past threshold, double-charging one
                    # physical tyre against two allocation slots. See
                    # CLAUDE.md 2026-11-06 for the real NOR/STR cases this
                    # fixed.
                    # 45: build_deg_curves' FP-vs-race correction
                    # (engine/race_deg_shrink.py) is now partially pooled --
                    # each circuit's own small sample (all currently n=3-4)
                    # blended toward a global per-compound default swept
                    # from the full 2023-2026 cache (68 races) -- replacing
                    # the single-race Mexico-City-only per-circuit table
                    # version 43 shipped hours earlier, which didn't
                    # survive being checked against more data (same
                    # thin-sample shape as the already-rejected per-circuit
                    # DNF table). Honest caveat, not fully resolved: Mexico
                    # City's own pooled values still don't pull far enough
                    # to flip its recommendation back to the one real race
                    # this can be checked against -- see
                    # engine/race_deg_shrink.py's module docstring -- 44: compute_inventory now seeds a cross-session orphan
                    # stint (no local group, tyre_age_at_start already
                    # nonzero -- OpenF1's stint_number doesn't reset per
                    # session) from its real tyre age instead of dropping
                    # its mileage -- fixed a real Medium undercount
                    # confirmed against the official Mexico City 2026 tyre
                    # chart (see engine/tyre_inventory.py) -- 43: build_deg_curves
                    # gained a (now superseded) per-circuit FP-vs-race
                    # degradation correction -- Mexico City 2026's Hard-heavy
                    # pre-race recommendation (not one of 22 real drivers
                    # used Hard) flipped to Medium->Soft->Soft, matching the
                    # actual race winner -- 42: stop_decision gains close_call_caveat -- a 2026-10-26
                    # offline sweep of all 81 cached races found the model's
                    # stop-count call matches the real race's dominant outcome
                    # only 44% of the time (n=34) when the crossover margin is
                    # under ~10s (no better than the ~47/53 base rate), rising
                    # to 71-100% once the margin passes ~20s -- below
                    # CLOSE_CALL_MARGIN_S the call is a near coin-flip and is
                    # now flagged rather than presented with false confidence
                    # -- 41: new top-level `championship` field -- each grid
                    # driver's real standing entering this race plus races
                    # remaining this season (engine.standings), narrative-only
                    # -- 40: overtaking.pass_threshold_s_per_lap is now a real
                    # measurement (engine.overtake_delta), not an analytical
                    # model quantity -- 39: strategies[] gains restart_risk_cost_s,
                    # the EV cost of a candidate's compound choice going cold on
                    # an SC/VSC restart lap (engine.restart_delta) -- 38:
                    # _long_run_pace excludes wet stints from the pace-level read
                    # and the Monte Carlo rain_probability blend, replacing the
                    # old practice-only retrospective rain read
from engine.tyre_inventory import compute_inventory, remap_fp1_substitutes
from engine.briefing import BRIEFING_DIR, generate_structured_narrative
from engine.circuits import is_street_circuit, track_position_weight, resurfacing_caveat

# Scheduled race distance per circuit_short_name (lowercased). OpenF1 has no
# scheduled-laps field, so this mirrors the calendar; DEFAULT_LAPS covers
# anything missing.
CIRCUIT_LAPS = {
    "melbourne": 58, "shanghai": 56, "suzuka": 53, "sakhir": 57, "jeddah": 50,
    "miami": 57, "imola": 63, "monte carlo": 78, "monaco": 78, "catalunya": 66,
    "montreal": 70, "spielberg": 71, "silverstone": 52, "spa-francorchamps": 44,
    "spa": 44, "hungaroring": 70, "zandvoort": 72, "monza": 53, "baku": 51,
    "singapore": 62, "austin": 56, "mexico city": 71, "interlagos": 71,
    "las vegas": 50, "lusail": 57, "yas marina circuit": 58, "yas marina": 58,
    # 2026 additions. OpenF1 names them "Kuala Lumpur" (Sepang) and "Madring"
    # (Madrid). Both follow the FIA rule of the fewest laps exceeding 305 km:
    # Sepang 5.543 km -> 56; Madring 5.474 km -> 56.
    "kuala lumpur": 56, "sepang": 56, "madring": 56, "madrid": 56,
}
DEFAULT_LAPS = 55

PRERACE_SYSTEM = """You are the staff writer for an F1 race-strategy analysis site, \
writing the RACE MORNING briefing — published before lights-out. Your job is to arm \
the reader with the strategic questions of the race and the numbers that decide them.

Hard rules:
- Every number you cite MUST appear in the JSON data pack. Never invent lap times, \
degradation rates, probabilities, or positions.
- These are PRIORS, not results: frame estimates as estimates ("the practice data \
says", "on Saturday's numbers"), and name what could move them.
- Refer to drivers by their three-letter acronym as given in the data.
- Degradation rates are seconds per lap of tyre age. The compound trade works like \
this: the softer tyre wins a final stint of N laps while its deg excess over the \
harder tyre stays under 2 x offset / N, where offset is the harder tyre's fresh-pace \
deficit in s/lap.
- British-motorsport register. Forward-looking present tense. Punchy, no filler, \
no bullet-point dumps — flowing analytical prose.
- CONDITION → COST → RULE: never write a bare verdict. State the real condition, the \
number it costs (seconds, positions, probability), and the rule that follows from it — \
not "the pace order looks strong" but "FP long-run pace puts X 0.3s/lap clear of the \
field median, enough to cover an extra lap of tyre wear before the undercut threatens." \
A claim with no number and no mechanism behind it doesn't belong in this briefing, \
however true it sounds.
- UNCERTAINTY: when the pack itself marks a number's confidence or sample size — \
deg_curves.*.confidence/data_points (HIGH/MEDIUM/LOW; a trailing * means the rate was \
backfilled from another compound's measurement, not fit directly), long_run_pace rows' \
low_confidence/race_pace_only flags, pit_loss_source/pit_loss_n, \
overtaking.pass_threshold_n, recovery_prior.sample_size, pace_data_incomplete, \
resurfacing_caveat, weather_outlook.strategy_caveat — say so plainly rather than stating \
the number as settled fact. A LOW-confidence, thin-sample, or caveated figure gets a \
visible hedge ("thin sample", "a direction more than a number"); never give it the same \
flat certainty as a HIGH-confidence, well-sampled one."""

PRERACE_SCHEMA = {
    "type": "object",
    "properties": {
        "headline":   {"type": "string", "description": "Punchy 4-8 word title framing the race's central strategic question"},
        "grid_story": {"type": "string", "description": "120-200 words: what the grid means strategically — who is out of position, where the pace really is"},
        "the_trade":  {"type": "string", "description": "180-280 words: the compound trade — walk the reader through the formula verdict using the measured deg rates and offsets, and state which stint lengths each compound wins"},
        "race_shape": {"type": "string", "description": "180-280 words: the stop-count call and WHY. Lead with stop_decision.optimal_stops, then decompose stop_decision.crossover — the extra_pit_cost_s of one more stop vs the fresh_rubber_saving_s it buys — to explain why that count wins. Flag any plan's laps_over_cliff. Use stop_decision.sc_flips_call / sc_favored_stops to say whether a Safety Car tips it toward more stops, and track_position_bias for how much staying out is worth here. If strategy_win_rates is present, cite it alongside the time-based case: each candidate's win_probability/podium_probability is a REAL Monte Carlo result for strategy_win_rates.acronym (not an estimate) — e.g. 'X wins the race on this plan in N% of simulations vs M% on the alternative'. This is the one place in the briefing a probability like that belongs; everywhere else stays in the deterministic time-delta language stop_decision already uses."},
        "the_undercut": {"type": "string", "description": "120-200 words on the undercut vs the overcut, using the undercut object: fresh_gain_per_lap and net_undercut_s (fresh-tyre gain over the window, net of the out-lap), judged against pit_loss_s and the verdict. Say plainly whether teams should pit early to jump rivals (undercut) or hold track position and extend (overcut), and tie it to how hard passing is here."},
        "the_doors":  {"type": "string", "description": "180-300 words: the reversible bets on the table. Use doors.cards (cost_positions of a pit-lane start vs keeping the grid slot, with win/podium odds each way) and doors.expected_movers to argue where grid position is worth defending and where it is a free option to trade for setup. Use overtaking.pass_threshold_s_per_lap as the pace edge needed to pass, citing overtaking.pass_threshold_n as the real sample size behind it. Temper the dry door costs with doors.sc_refund (an early-SC discount) and weather_outlook (if rain_risk is above low, the costs shrink). Ground the recovery claims in recovery_prior (how back-half starters actually finished here in recent years, incl. best_recovery and its own sample_size). Frame each choice as a 2-way (reversible, bounded downside) or 1-way (irreversible) door. If championship.title_clinched is true, say plainly that the title is already mathematically decided (name championship.clinched_by) and frame doors purely as a position/points exercise, not title jeopardy. Otherwise, if championship shows a grid driver within a handful of points of the lead with few races_remaining, note plainly that a title fight narrows which doors are worth opening — bounded-downside plans matter more than usual for that driver specifically."},
        "projection": {"type": "string", "description": "120-220 words: what the model projects from the grid — use long_run_pace to name who is out of position (pace rank vs grid slot) and the projection forecasts (win/podium probabilities) to frame the likely podium; flag the assumptions (start compound, grid spread)"},
        "watch_list": {"type": "string", "description": "80-160 words: the 2-4 unknowns that get filled in during the first stint, and exactly what to watch for each"},
    },
    "required": ["headline", "grid_story", "the_trade", "race_shape", "the_undercut", "the_doors", "projection", "watch_list"],
    "additionalProperties": False,
}


def _long_run_pace(source_sessions: list[dict], curves: dict,
                   grid_acronyms: set[str] | None = None,
                   fetch_failures: list[str] | None = None) -> list[dict]:
    """Fuel- and age-corrected long-run pace per driver from FP/sprint stints
    of >= 6 laps. This is the 'real pace order' that quali can hide.

    grid_acronyms, when given, restricts the result to drivers who actually
    qualified -- a reserve/rookie running a mandatory FP1 session (e.g.
    Hungary 2026's Fornaroli for McLaren) otherwise appears in this table
    and can rank ahead of the team's real race drivers, despite never
    starting the race. Filtered before the field median is computed, not
    just at display time, so a reserve's session doesn't skew every other
    driver's pace_delta either.

    fetch_failures, when given, gets one entry appended per session whose
    laps/stints/drivers fetch raised (almost always an OpenF1 429). Found
    2026-09-13 debugging a non-reproducible result: this loop already
    tolerated a failed session by silently skipping it (defensible -- a
    partial field beats a hard crash), but with NO record that it happened,
    so a rate-limited call quietly produced a worse-informed answer with no
    visible difference from a clean one. The caller decides what to do with
    the list; this function only reports what it couldn't fetch."""
    # Session-quality weight, same convention predictor.FP_WEIGHTS already
    # uses for degradation-RATE fitting: the Nth practice session in order
    # maps to FP1/FP2/FP3 regardless of its real OpenF1 name, a sprint race
    # session maps to RACE. FP1 is barely rubbered in and genuinely slower
    # than FP2/FP3 -- this pace-LEVEL calculation previously pooled every
    # session's clean laps unweighted, so a driver's median leaned on
    # however many clean FP1 laps they happened to run, the same class of
    # bug FP_WEIGHTS already guards against elsewhere.
    fp_names = ["FP1", "FP2", "FP3"]
    fp_i = 0
    session_weight: dict[int, float] = {}
    for s in source_sessions:
        stype = s.get("session_type", "").lower()
        sname = s.get("session_name", "").lower()
        if stype == "practice" and fp_i < 3:
            session_weight[s["session_key"]] = FP_WEIGHTS[fp_names[fp_i]]
            fp_i += 1
        elif stype == "race" and "sprint" in sname:
            session_weight[s["session_key"]] = FP_WEIGHTS["RACE"]

    samples: dict[int, list[tuple[float, float]]] = {}
    names: dict[int, str] = {}
    used_sessions: dict[int, set] = {}
    for s in source_sessions:
        stype = s.get("session_type", "").lower()
        name = s.get("session_name", "")
        if stype == "qualifying":
            continue
        weight = session_weight.get(s.get("session_key"), 0.5)
        try:
            laps = get_laps(s["session_key"], HIST_TTL)
            stints = get_stints(s["session_key"], HIST_TTL)
            drivers = get_drivers(s["session_key"], HIST_TTL)
        except Exception:
            if fetch_failures is not None:
                fetch_failures.append(name or str(s.get("session_key")))
            continue
        from data.live import get_yellow_laps
        yellows = get_yellow_laps(s["session_key"], HIST_TTL)
        laps_by_driver: dict[int, dict[int, float]] = {}
        for l in laps:
            t = l.get("lap_duration")
            if (t and 55 < t < 200 and not l.get("is_pit_out_lap")
                    and l["lap_number"] not in yellows):
                laps_by_driver.setdefault(l["driver_number"], {})[l["lap_number"]] = t
        for st in stints:
            num = st["driver_number"]
            ls, le = st.get("lap_start") or 1, st.get("lap_end") or 0
            if le - ls + 1 < 6:
                continue
            compound = st.get("compound")
            if compound not in DRY:
                # A wet stint runs ~10s/lap slower than dry at this kind of
                # circuit (confirmed directly: Singapore 2026's INTERMEDIATE
                # baseline sat 10.2s above its HARD baseline) -- nothing below
                # corrects for that, only tyre age and fuel load within a
                # stint. Found 2026-10-11 comparing against Pirelli's own pace
                # chart: a team whose only representative long run came from a
                # wet sprint (rather than dry FP1) showed an 11-15% pace gap
                # to the field -- physically impossible for a real F1 grid,
                # and entirely an artifact of mixing wet and dry lap times as
                # if they were on the same scale. Excluding wet stints from
                # this pace-LEVEL read is the same "don't guess, say less"
                # choice this project makes everywhere else when the data
                # can't support a real answer -- a team with no dry long run
                # at all is better left out of this table (no_data=True below)
                # than given a confidently wrong number.
                continue
            curve = curves.get(compound)
            # Drop the in-lap (final lap of the stint ends in the pit lane —
            # same exclusion predictor._stint_deg_samples applies).
            stint_laps = [(ln, t) for ln, t in laps_by_driver.get(num, {}).items()
                          if ls < ln < le]
            if len(stint_laps) < 5:
                continue
            # Keep only representative running: cool-down laps, traffic, and
            # one-off slow laps (not caught by the yellow-flag/pit-out filters
            # above — practice is full of them) are all one-sided and slow.
            # Measure against the stint's own best lap, but with a looser
            # tolerance than degradation fitting's DEG_LONGRUN (1.02): that
            # ratio is tuned for isolating a wear SLOPE, where the fitted
            # laps must be nearly flat. Here we want a single pace LEVEL
            # across a whole stint, which legitimately drifts a few percent
            # from tyre wear — DEG_LONGRUN's 1.02 rejected that normal drift
            # too, e.g. it dropped Hamilton from this table entirely at Spain
            # 2026 (down to 10 of 28 drivers) despite him going on to win the
            # race. PACE_ORDER_CLEAN_RATIO=1.10 was checked against that same
            # session: it recovers full-field coverage (25/28) with no
            # reintroduced outliers, whereas 1.15 already re-admits one
            # (a driver's median jumping to an implausible -3.7s/lap).
            ref = min(t for _, t in stint_laps)
            stint_laps = [(ln, t) for ln, t in stint_laps if t <= ref * PACE_ORDER_CLEAN_RATIO]
            if len(stint_laps) < 5:
                continue
            age0 = st.get("tyre_age_at_start") or 0
            for ln, t in stint_laps:
                corrected = t
                if curve and curve.deg_rate:
                    corrected -= curve.deg_rate * (age0 + ln - ls)
                corrected += FUEL_RATE * (ln - ls)  # neutralise fuel burn inside the run
                samples.setdefault(num, []).append((corrected, weight))
            names[num] = drivers.get(num, {}).get("name_acronym", str(num))
            used_sessions.setdefault(num, set()).add(name)

    medians = {n: _weighted_median(v) for n, v in samples.items()
               if len(v) >= 5 and (grid_acronyms is None or names.get(n) in grid_acronyms)}
    if not medians:
        return []
    field = statistics.median(medians.values())
    rows = [{"driver_number": n, "acronym": names.get(n, str(n)),
             "pace_delta": round(m - field, 3), "laps": len(samples[n]),
             "sessions": sorted(used_sessions.get(n, [])),
             # laps < threshold: a couple of outlier laps could still swing
             # this driver's whole median several seconds.
             "low_confidence": len(samples[n]) < PACE_MIN_CONFIDENT_LAPS,
             # no genuine FP contribution at all -- every sample is Sprint
             # Race laps, which reflect strategy/traffic/tyre management,
             # not a clean pace read (see _long_run_pace's docstring).
             "race_pace_only": not any(sess.lower().startswith("practice")
                                       for sess in used_sessions.get(n, ()))}
            for n, m in medians.items()]
    rows.sort(key=lambda r: r["pace_delta"])
    for i, r in enumerate(rows, 1):
        r["pace_rank"] = i
    return rows


def _quali_sim_pace(source_sessions: list[dict],
                    grid_acronyms: set[str] | None = None,
                    fetch_failures: list[str] | None = None) -> list[dict]:
    """Best-lap ('qualifying simulation') pace per driver from FP hotlap
    stints (1-2 timed laps -- fp_analysis.FPStint.classification == "HOTLAP"),
    the practice signal closest to a genuine qualifying effort. Mirrors
    _long_run_pace's output shape (both feed the same _team_pace helper) but
    reads hotlaps instead of 6+-lap long runs, and takes each driver's single
    BEST lap across all practice sessions rather than a weighted median --
    qualifying is about your fastest lap, not an average pace level, so
    _long_run_pace's median-of-corrected-laps approach doesn't transfer here.

    Deliberately built from practice sessions only, same as _long_run_pace --
    this is meant to be a genuine pre-qualifying PREDICTION, checkable
    against the real session once it happens, not a readout of the real
    result. No fuel/age correction either: hotlaps are already low-fuel,
    first-flying-lap efforts, so the correction _long_run_pace needs for a
    6+-lap stint doesn't apply to a 1-2 lap one."""
    from engine.fp_analysis import analyse_fp

    best_by_driver: dict[int, float] = {}
    attempts_by_driver: dict[int, int] = {}
    names: dict[int, str] = {}
    for s in source_sessions:
        stype = s.get("session_type", "").lower()
        name = s.get("session_name", "")
        if stype != "practice":
            continue
        try:
            laps = get_laps(s["session_key"], HIST_TTL)
            stints = get_stints(s["session_key"], HIST_TTL)
            drivers = get_drivers(s["session_key"], HIST_TTL)
        except Exception:
            if fetch_failures is not None:
                fetch_failures.append(name or str(s.get("session_key")))
            continue
        for summary in analyse_fp(laps, stints, drivers, session_name=name):
            hotlap_times = [cs.best_hotlap for cs in summary.compound_summaries
                            if cs.best_hotlap]
            if not hotlap_times:
                continue
            best = min(hotlap_times)
            n = summary.driver_number
            if n not in best_by_driver or best < best_by_driver[n]:
                best_by_driver[n] = best
            attempts_by_driver[n] = attempts_by_driver.get(n, 0) + sum(
                len(cs.hotlaps) for cs in summary.compound_summaries)
            names[n] = summary.acronym

    eligible = {n: t for n, t in best_by_driver.items()
                if grid_acronyms is None or names.get(n) in grid_acronyms}
    if not eligible:
        return []
    field = statistics.median(eligible.values())
    rows = [{"driver_number": n, "acronym": names.get(n, str(n)),
             "pace_delta": round(t - field, 3), "best_lap": round(t, 3),
             "attempts": attempts_by_driver.get(n, 0),
             # a single hotlap attempt has nothing to cross-check against --
             # one bad lap (traffic, a yellow, an early lift) is the whole
             # sample.
             "low_confidence": attempts_by_driver.get(n, 0) < 2}
            for n, t in eligible.items()]
    rows.sort(key=lambda r: r["pace_delta"])
    for i, r in enumerate(rows, 1):
        r["pace_rank"] = i
    return rows


def _long_run_tables(source_sessions: list[dict], curves: dict) -> list[dict]:
    """Lap-by-lap long-run boards, one per session — the classic 'Long Runs
    FP2' table: each driver's longest stint (>=6 laps), every lap shown,
    outliers/out-laps marked excluded, and the clean average at the bottom.

    Also reports a fuel- and age-corrected average alongside the raw one
    (same formula _long_run_pace uses) -- found 2026-11-07 investigating a
    user-reported "why is Racing Bulls' race pace faster than Ferrari and
    McLaren's" on Mexico City 2026: the raw average alone conflates fuel
    load, stint length and tyre age across drivers who ran completely
    different programs (PIA's genuine heavy-fuel FP3 race sim read 84.3s/
    lap, slower than EVERY other car including backmarkers, purely because
    his stint happened to be long and heavy -- not because McLaren was
    actually slow).

    That same investigation found the real bug worth fixing here: this
    table's own per-lap exclusion previously compared each lap to the
    STINT'S OWN median * 1.05. A stint with several severely disrupted
    laps (garage dwell time folded into a lap's duration is common in
    practice -- confirmed directly: 20 of 22 drivers at Mexico City 2026
    had at least one lap over 200s, each at a different lap number, the
    signature of garage time rather than a shared red flag) drags that
    median up enough to let other disrupted laps through as "clean". PIA's
    FP3 Medium stint is the clean example: of 8 candidate laps, 4 were
    genuinely disrupted (87-138s) and the stint's own median (~97s) was
    already inflated by them, so the old 1.05 filter kept 4 of 8 instead of
    the 2 that were actually clean (79.1s, 78.6s).

    Fixed by reusing _long_run_pace's own already-validated filter instead
    of inventing a new one: compare each lap to the STINT'S OWN BEST lap
    (not its median) within PACE_ORDER_CLEAN_RATIO (1.10), the same
    constant and the same rationale documented on _long_run_pace -- a
    single genuinely fast lap is a far more robust anchor than a median
    that can itself be contaminated. Applying this to PIA's case keeps
    exactly the 2 genuinely clean laps."""
    from data.live import get_yellow_laps
    tables = []
    for s in source_sessions:
        stype = s.get("session_type", "").lower()
        name = s.get("session_name", "")
        is_sprint_race = stype == "race" and "sprint" in name.lower()
        if stype != "practice" and not is_sprint_race:
            continue
        try:
            laps = get_laps(s["session_key"], HIST_TTL)
            stints = get_stints(s["session_key"], HIST_TTL)
            drivers = get_drivers(s["session_key"], HIST_TTL)
        except Exception:
            continue
        yellows = get_yellow_laps(s["session_key"], HIST_TTL)
        laps_by_driver: dict[int, dict[int, dict]] = {}
        for l in laps:
            if l.get("lap_duration"):
                laps_by_driver.setdefault(l["driver_number"], {})[l["lap_number"]] = l

        rows = []
        for st in stints:
            num = st["driver_number"]
            ls, le = st.get("lap_start") or 1, st.get("lap_end") or 0
            if le - ls + 1 < 6:
                continue
            dl = laps_by_driver.get(num, {})
            stint_laps = [(ln, dl[ln]) for ln in range(ls + 1, le + 1) if ln in dl]  # skip out-lap
            eligible = [l["lap_duration"] for ln, l in stint_laps
                        if 55 < l["lap_duration"] < 200
                        and not l.get("is_pit_out_lap") and ln not in yellows]
            if len(eligible) < 5:
                continue
            ref = min(eligible)
            cells, clean = [], []
            for ln, l in stint_laps:
                t = l["lap_duration"]
                excluded = (not 55 < t < 200 or l.get("is_pit_out_lap")
                            or ln in yellows or t > ref * PACE_ORDER_CLEAN_RATIO)
                cells.append({"t": round(t, 3), "x": bool(excluded)})
                if not excluded:
                    clean.append((ln, t))
            if len(clean) < 4:
                continue
            compound = st.get("compound") or "?"
            # Wet stints get no corrected_avg at all -- same reasoning
            # _long_run_pace uses to skip them outright: nothing here
            # corrects for the ~10s/lap wet-vs-dry gap, so a "corrected"
            # number next to dry ones would misleadingly imply they're
            # on the same scale.
            corrected_avg = None
            if compound in DRY:
                curve = curves.get(compound)
                corrected = []
                for ln, t in clean:
                    c = t
                    if curve and curve.baseline > 0:
                        c -= curve.deg_rate * (ln - ls)
                    c += FUEL_RATE * (ln - ls)
                    corrected.append(c)
                corrected_avg = round(sum(corrected) / len(corrected), 3)
            rows.append({
                "driver_number": num,
                "acronym": drivers.get(num, {}).get("name_acronym", str(num)),
                "team_colour": drivers.get(num, {}).get("team_colour") or "888888",
                "compound": compound[0],
                "laps": cells,
                "avg": round(sum(t for _, t in clean) / len(clean), 3),
                "corrected_avg": corrected_avg,
                "clean_laps": len(clean),
            })
        if not rows:
            continue
        # one run per driver: keep their longest (most clean laps)
        best_by_driver: dict[int, dict] = {}
        for r in rows:
            cur = best_by_driver.get(r["driver_number"])
            if cur is None or r["clean_laps"] > cur["clean_laps"]:
                best_by_driver[r["driver_number"]] = r
        # Rank by corrected pace where available -- sorting by raw avg is
        # exactly the bug this fix exists for: it would still let a
        # lighter-fuel/shorter run outrank a genuine heavy-fuel race sim.
        table_rows = sorted(best_by_driver.values(),
                            key=lambda r: r["corrected_avg"] if r["corrected_avg"] is not None else r["avg"])[:10]
        tables.append({
            "session_key": s["session_key"],
            "session_name": name,
            "drivers": table_rows,
        })
    return tables


def _team_pace(pace_rows: list[dict], grid: list[dict], field_baseline: float) -> list[dict]:
    """Team-level race-sim pace: the faster of each team's two cars from
    _long_run_pace, re-based to the quickest team = 0. A team with no driver
    in pace_rows (no qualifying long run for either car) still appears, with
    no_data=True and null gap fields, rather than silently vanishing from the
    chart — the frontend can show "no data" instead of the field looking one
    team short with no indication why."""
    # Every team on the grid, in first-seen order, with its colour — this is
    # the full roster the output must cover, whether or not pace data exists.
    team_by_acronym: dict[str, str] = {}
    colour_by_team: dict[str, str] = {}
    all_teams: list[str] = []
    for g in grid:
        team, colour = g.get("team"), g.get("team_colour")
        if not team:
            continue
        team_by_acronym[g["acronym"]] = team
        colour_by_team.setdefault(team, colour)
        if team not in all_teams:
            all_teams.append(team)

    best_delta_by_team: dict[str, float] = {}
    best_row_by_team: dict[str, dict] = {}
    for r in pace_rows:
        team = team_by_acronym.get(r["acronym"])
        if not team:
            continue
        cur = best_delta_by_team.get(team)
        if cur is None or r["pace_delta"] < cur:
            best_delta_by_team[team] = r["pace_delta"]
            best_row_by_team[team] = r

    fastest = min(best_delta_by_team.values()) if best_delta_by_team else None

    rows = []
    for team in all_teams:
        delta = best_delta_by_team.get(team)
        colour = colour_by_team.get(team)
        if delta is None or fastest is None:
            rows.append({"team": team, "team_colour": colour,
                        "gap_s": None, "gap_pct": None, "no_data": True,
                        "low_confidence": False, "race_pace_only": False})
            continue
        gap = round(delta - fastest, 3)
        # % back is relative to the fastest team's own predicted lap time,
        # matching how broadcast graphics express a gap as a lap-time fraction.
        fastest_lap = field_baseline + fastest
        pct = round(gap / fastest_lap * 100, 2) if fastest_lap > 0 else 0.0
        best_row = best_row_by_team[team]
        rows.append({"team": team, "team_colour": colour,
                    "gap_s": gap, "gap_pct": pct, "no_data": False,
                    "low_confidence": best_row.get("low_confidence", False),
                    "race_pace_only": best_row.get("race_pace_only", False)})
    # Ranked teams first (fastest gap first), no-data teams after, alphabetical.
    rows.sort(key=lambda r: (r["no_data"], r["gap_s"] if r["gap_s"] is not None else 0, r["team"]))
    return rows



# Tolerance for _pit_window, below — deliberately NOT LIVE_MARGIN_S (10s).
# That figure prices a whole extra PIT STOP (~22-28s) against staying out, so
# a 10s budget is right for comparing 1-stop vs 2-stop vs 3-stop. Shifting one
# stop's lap by 1 only changes two stints' wear by a fraction of a second, so
# the same 10s budget lets the window balloon to dozens of laps on any track
# with a flat degradation curve — measured directly: a 44-lap race with a
# near-zero HARD deg rate produced a ~28-lap window that swallowed the entire
# middle stint of a 2-stop plan, visually erasing its colour on the chart.
# PIT_WINDOW_MARGIN_S is sized for the single-stop question instead, and
# PIT_WINDOW_MAX_SHIFT is a hard display cap so no degenerate curve (e.g. a
# compound with no measured wear at all, deg_rate effectively 0) can blow the
# window out no matter how flat the sensitivity genuinely is.
PIT_WINDOW_MARGIN_S = 2.0
PIT_WINDOW_MAX_SHIFT = 3   # laps either side — window is at most 7 laps wide


def _pit_window(seq: list[str], lens: list[int], pit_index: int,
                curves: dict, field_baseline: float, pit_loss: float,
                total_laps: int, margin_s: float = PIT_WINDOW_MARGIN_S,
                max_shift: int = PIT_WINDOW_MAX_SHIFT) -> list[int]:
    """Range of laps [lo, hi] around one pit stop's optimal lap that stays
    within `margin_s` of the strategy's actual time — moving only this stop
    and adjusting its two adjacent stints, all others held fixed — capped at
    `max_shift` laps either side (see module comment above for why)."""
    starts = [0]
    for l in lens[:-1]:
        starts.append(starts[-1] + l)
    boundary = starts[pit_index + 1]
    prev_c, prev_start = seq[pit_index], starts[pit_index]
    next_c = seq[pit_index + 1]
    next_end = starts[pit_index + 2] if pit_index + 2 < len(starts) else total_laps
    base_len_prev = boundary - prev_start
    base_len_next = next_end - boundary
    # optimize_strategy's fallback path (no legal MIN_STINT-respecting plan
    # found) can produce a short final splash stint below MIN_STINT — never
    # from its main search, which always keeps every stint at or above it.
    # Rejecting anything under MIN_STINT unconditionally would reject the
    # BASELINE (shift=0) itself for a strategy shaped like that, returning a
    # zero-width, invisible window instead of a real error. Floor each side at
    # whatever the strategy already committed to, so a deliberate splash can
    # still be probed (just not shrunk any further).
    min_len_prev = min(MIN_STINT, base_len_prev)
    min_len_next = min(MIN_STINT, base_len_next)

    def time_at(shift: int) -> float | None:
        len_prev, len_next = base_len_prev + shift, base_len_next - shift
        if len_prev < min_len_prev or len_next < min_len_next:
            return None
        return (_stint_time(prev_c, 0, len_prev, prev_start, total_laps, 0.0,
                            curves, field_baseline)
                + _stint_time(next_c, 0, len_next, prev_start + len_prev,
                              total_laps, 0.0, curves, field_baseline))

    base = time_at(0)
    lo = hi = 0
    shift = -1
    while shift >= -max_shift:
        t = time_at(shift)
        if t is None or t - base > margin_s:
            break
        lo = shift
        shift -= 1
    shift = 1
    while shift <= max_shift:
        t = time_at(shift)
        if t is None or t - base > margin_s:
            break
        hi = shift
        shift += 1
    # A genuinely zero-width window (a candidate whose tyres are so poorly
    # matched to the stint that even a 1-lap shift blows the margin) renders
    # as an invisible sliver on the Gantt chart, indistinguishable from a
    # rendering bug. Widen by 1 lap for legibility wherever that's still a
    # legal probe, even though it technically exceeds margin_s — this is a
    # display floor, not a claim that the window is genuinely that wide.
    if lo == 0 and hi == 0:
        if time_at(-1) is not None:
            lo = -1
        elif time_at(1) is not None:
            hi = 1
    return [boundary + lo, boundary + hi]


# optimize_strategy finds the pure lap-time-optimal split with no concept of
# a rival threatening the undercut -- every car races alone in that search.
# Backtested (backtest_pit_timing.py) against every completed 2026 race with
# a real, clean (pit lap >= 8, so not a Lap-1-incident stop) one-stop
# MEDIUM->HARD finisher -- Australia, Suzuka, Spa, Spain, 39 real drivers:
# the pure-pace pit lap was LATER than the real stop in 37/39 cases, median
# 7 laps. SOFT-starting one-stops showed no such bias (n=3, median +1 lap)
# -- a soft starter is usually already at the front with less undercut
# exposure to defend against, so this correction is scoped to MEDIUM starts
# only -- and further restricted to a non-softer ending compound (in
# practice, MEDIUM->HARD) at the call site, matching the actual evidence
# (SOFT-starting one-stops showed no such bias). Other starting compounds
# are left as the pure-pace answer for lack of evidence either way. The
# circuit's own _undercut_power
# signal (net_undercut_s) was checked as a way to scale this per-circuit
# instead of using one flat number, but didn't correlate with the size of
# the real bias across those 4 races (Australia had the LARGEST real-world
# bias despite the WEAKEST undercut signal).
#
# That 4-race sample turned out to be a biased one, though: extending the
# same backtest to every circuit's full 2023-2026 history
# (calibrate_undercut_shift.py) found roughly HALF the well-sampled
# circuits actually need a LATER correction, not earlier (Mexico City's
# real one-stoppers pit 10 laps LATER than the pure-pace optimum; Miami's
# pit 2 laps later) -- the original 4-race sample just happened to be all
# early-biased circuits. engine.undercut_shift.undercut_shift_for() now
# supplies the real, per-circuit-calibrated figure (falling back to the
# field-median default for a circuit with no track record yet), the same
# pattern engine.pit_loss.pit_loss_for() already established for its own
# circuit-measured average.


def _shift_medium_start_earlier(start_c: str, end_c: str, stint_lengths: list[int],
                                total_laps: int, curves: dict, field_baseline: float,
                                pit_loss: float, shift_laps: float) -> tuple[list[int], list[int], float]:
    """For a 1-stop MEDIUM-starting plan, pull the pit lap `shift_laps`
    earlier than optimize_strategy's pure-pace answer (floored at
    MIN_STINT either side; a negative shift_laps instead pushes it later)
    and recompute total_time for that split, so pit_laps/stint_lengths/
    total_time all stay consistent with each other and with what
    _pit_window then draws. Returns (pit_laps, stint_lengths, total_time)."""
    optimal_pit = stint_lengths[0]
    new_pit = max(MIN_STINT, min(total_laps - MIN_STINT,
                                 round(optimal_pit - shift_laps)))
    new_lengths = [new_pit, total_laps - new_pit]
    t = (_stint_time(start_c, 0, new_pit, 0, total_laps, 0.0, curves, field_baseline)
         + pit_loss + STOP_RISK
         + _stint_time(end_c, 0, total_laps - new_pit, new_pit, total_laps, 0.0,
                       curves, field_baseline))
    return [new_pit], new_lengths, round(t, 2)


def _quali_speed_sectors(quali_key: int) -> list[dict]:
    """Best sector times and top speeds per driver from qualifying — where
    each lap is won, and who has the straight-line/tow advantage."""
    try:
        laps = get_laps(quali_key, HIST_TTL)
        drivers = get_drivers(quali_key, HIST_TTL)
    except Exception:
        return []
    agg: dict[int, dict] = {}
    for l in laps:
        num = l["driver_number"]
        a = agg.setdefault(num, {"s1": None, "s2": None, "s3": None,
                                 "st_speed": None, "best_lap": None})
        for key, field in [("s1", "duration_sector_1"), ("s2", "duration_sector_2"),
                           ("s3", "duration_sector_3")]:
            v = l.get(field)
            if v and (a[key] is None or v < a[key]):
                a[key] = v
        sp = l.get("st_speed")
        if sp and (a["st_speed"] is None or sp > a["st_speed"]):
            a["st_speed"] = sp
        t = l.get("lap_duration")
        if t and 55 < t < 200 and (a["best_lap"] is None or t < a["best_lap"]):
            a["best_lap"] = t
    rows = []
    for num, a in agg.items():
        if a["best_lap"] is None:
            continue
        theoretical = (round(a["s1"] + a["s2"] + a["s3"], 3)
                       if all(a[k] for k in ("s1", "s2", "s3")) else None)
        rows.append({
            "driver_number": num,
            "acronym": drivers.get(num, {}).get("name_acronym", str(num)),
            "best_lap": round(a["best_lap"], 3),
            "s1": round(a["s1"], 3) if a["s1"] else None,
            "s2": round(a["s2"], 3) if a["s2"] else None,
            "s3": round(a["s3"], 3) if a["s3"] else None,
            "theoretical": theoretical,
            "left_on_table": (round(a["best_lap"] - theoretical, 3)
                              if theoretical else None),
            "top_speed_kmh": a["st_speed"],
        })
    rows.sort(key=lambda r: r["best_lap"])
    return rows[:12]


GRID_SPREAD_S = 1.0   # assumed first-lap spread per grid slot for projection


def _parse_grid_gap(gap) -> float:
    if not gap or gap == "LEADER":
        return 0.0
    try:
        return float(str(gap).replace("+", ""))
    except (TypeError, ValueError):
        return 0.0


# How much weight a driver's real qualifying gap carries as a prior against
# their FP long-run pace_delta, in equivalent "FP laps" -- mirrors
# build_pace_model's QUALI_PRIOR_LAPS exactly, so a thin FP sample gets
# pulled back towards where the driver actually qualified instead of
# standing entirely on its own.
#
# Real bug (Baku 2026, user-reported: "surely Russell should be the
# favorite, he completely destroyed the field in quali"): pace_rows'
# pace_delta was fed into the projection completely unblended, with no
# regard for its own low_confidence flag or sample size. BEA's FP3-only,
# 5-lap sample (low_confidence=True) read -2.73s/lap -- by far the best in
# the field -- and with nothing to weigh against it, the projection gave
# him the highest win probability and a predicted P1 finish despite
# qualifying P11, +2.2s off pole. RUS, who actually took pole by a
# healthy 0.84s over P2, was projected only P2 with a lower win
# probability than a driver who qualified 10 places behind him. Blending
# in the driver's real quali gap (already sitting on `grid`, no extra
# fetch needed) the same way build_pace_model blends a quali-lap prior
# fixes this: BEA's blended delta moves from -2.73 to roughly -0.94 (his
# grid slot puts him almost exactly at the field's own median gap, so the
# prior pulls him towards "about average", not "fastest car on track");
# RUS's moves from -1.25 to roughly -1.77 (his big quali margin makes him
# MORE favoured, not less) -- flipping the field lead to the driver who
# actually earned it in qualifying.
QUALI_GRID_PRIOR_LAPS = 10


def _blend_pace_delta(raw_delta: float, r_w: float, quali_delta: float,
                      prior_laps: float = QUALI_GRID_PRIOR_LAPS) -> float:
    """Weighted blend of an FP-derived pace_delta (weight r_w, in laps) with
    a quali-gap-derived one (fixed weight prior_laps) -- see
    QUALI_GRID_PRIOR_LAPS's comment for why this exists."""
    return (raw_delta * r_w + quali_delta * prior_laps) / (r_w + prior_laps)


def _run_projection(grid: list[dict], pace_rows: list[dict], curves: dict,
                    strategies: list[dict], total_laps: int, pit_loss: float,
                    circuit: str, inventory: dict | None = None,
                    rain_probability: float = 0.0,
                    override_start: dict[int, str] | None = None,
                    prescribed_strategies: dict | None = None) -> list:
    """Run the race model from lap 0 for a given grid order and return the full
    field of DriverForecast objects (Monte Carlo already applied). The grid is
    spread at GRID_SPREAD_S per slot to give the track-position anchor something
    to hold on to. Returns [] if the inputs are insufficient.

    override_start / prescribed_strategies force ONE driver (keyed by
    driver_number) onto a specific starting compound / full pit plan instead
    of the shared strategies[0] assumption and simulate_race's own DP
    optimizer — used by _strategy_win_rates to compare candidate strategies
    against each other via the SAME Monte Carlo pass this function already
    runs for every other caller, not a separate simulation path."""
    if not grid or not strategies:
        return []
    pace_by_num = {r["driver_number"]: r for r in pace_rows}
    start_c = strategies[0]["start_compound"]
    median_grid_gap = (statistics.median(_parse_grid_gap(g.get("gap")) for g in grid)
                       if grid else 0.0)
    serialised, pace_model = [], {}
    for g in grid:
        # Prefer the grid's own driver number. Resolving it from pace_rows
        # instead silently dropped every car with no long-run data onto a
        # placeholder id, which then matched no tyre inventory — so those cars
        # were planned onto compounds they did not have.
        num = g.get("driver_number")
        if num is None:
            num = next((r["driver_number"] for r in pace_rows
                        if r["acronym"] == g["acronym"]), None)
        if num is None:
            num = g["position"] * 1000  # placeholder for cars with no data at all
        pr = pace_by_num.get(num)
        # Start on the planned compound only if this driver still has one.
        stock = (inventory or {}).get(num)
        own_start = start_c
        if stock and stock.get(start_c, 0) < 1:
            own_start = next((c for c in ("MEDIUM", "HARD", "SOFT")
                              if stock.get(c, 0) >= 1), start_c)
        if override_start and num in override_start:
            own_start = override_start[num]
        serialised.append({
            "driver_number": num, "acronym": g["acronym"],
            "position": g["position"], "compound": own_start, "tyre_age": 0,
            "gap_to_leader": f"+{(g['position'] - 1) * GRID_SPREAD_S:.3f}",
            "interval": f"+{GRID_SPREAD_S:.3f}" if g["position"] > 1 else "LEADER",
            "retired": False, "compounds_used": [own_start], "current_lap": 0,
        })
        raw_delta = pr["pace_delta"] if pr else 0.0
        r_w = pr["laps"] if pr else 0
        quali_delta = _parse_grid_gap(g.get("gap")) - median_grid_gap
        blended_delta = _blend_pace_delta(raw_delta, r_w, quali_delta)
        pace_model[num] = DriverPace(
            driver_number=num, acronym=g["acronym"],
            pace_median=0.0, pace_std=0.3,
            pace_delta=round(blended_delta, 3),
            laps_counted=r_w)
    # Each car is planned against its own garage: subtract the set it starts on.
    inv_left = None
    if inventory:
        inv_left = {}
        for d in serialised:
            stock = inventory.get(d["driver_number"])
            if stock:
                inv_left[d["driver_number"]] = {
                    c: (n - 1 if c == d["compound"] else n) for c, n in stock.items()}
    return simulate_race(serialised, 0, total_laps, curves, pace_model, [],
                         pit_loss=pit_loss,
                         track_position_weight=track_position_weight(circuit),
                         inventory=inv_left, circuit=circuit,
                         rain_probability=rain_probability,
                         prescribed_strategies=prescribed_strategies)


def _project_race(grid: list[dict], pace_rows: list[dict], curves: dict,
                  strategies: list[dict], total_laps: int, pit_loss: float,
                  circuit: str, inventory: dict | None = None,
                  rain_probability: float = 0.0) -> dict | None:
    """Lap-0 projection for the display: top-10 forecasts with win/podium odds."""
    forecasts = _run_projection(grid, pace_rows, curves, strategies,
                                total_laps, pit_loss, circuit, inventory,
                                rain_probability=rain_probability)
    if not forecasts:
        return None
    return {
        "grid_spread_assumption_s": GRID_SPREAD_S,
        "start_compound_assumption": strategies[0]["start_compound"],
        "rain_probability": rain_probability,
        "forecasts": [forecast_to_dict(f) for f in forecasts[:10]],
    }


BATTLE_WINDOW_LAPS = 1   # a pass is scored against the very next lap, matching
                         # what engine.overtake_calibration actually measures


def _overtaking_cost(total_laps: int, circuit: str) -> dict:
    """Overtaking difficulty here: the pace edge (s/lap) a following car
    needs, at a close gap, for a 50% chance of completing the pass by the
    next lap. Used to be derived purely analytically from the sim's
    track-position blend weight -- its own docstring admitted "a model
    quantity, not an empirical DRS measurement." Now a real measurement
    (engine.overtake_delta.pass_threshold_for, calibrated in
    engine/overtake_calibration.py from real 2023-2026 lap times and
    gaps): for every green-flag lap, every close pair of cars, did a pace
    advantage convert into a position swap by the next lap. Verified
    directly against real data before trusting it: the pooled pass-rate
    curve is clean and monotonic from 0-3s/lap (thousands of samples),
    crossing 50% at ~1.1-1.2s/lap -- independently close to a published
    F1 strategist's own reported Budapest (1.09) and Zandvoort (1.14)
    figures, numbers this calibration was never fitted to match.
    track_position_weight/is_street_circuit are kept only for the
    "difficulty" label below; they no longer feed the threshold itself."""
    # Deferred: engine.overtake_calibration imports from engine.prerace
    # (for _prerace_sources/CIRCUIT_LAPS via engine.undercut_calibration),
    # which would make a top-level import here circular. Only needed for
    # the gap_assumed_s display value below -- pass_threshold_for already
    # handles its own deferred import internally.
    from engine.overtake_calibration import GAP_THRESHOLD_S

    is_street = is_street_circuit(circuit)
    w = track_position_weight(circuit)
    threshold = pass_threshold_for(circuit)
    n = pass_threshold_n_for(circuit)
    return {
        "track_position_weight": w,
        "battle_window_laps": BATTLE_WINDOW_LAPS,
        "gap_assumed_s": GAP_THRESHOLD_S,
        "pass_threshold_s_per_lap": round(threshold, 2),
        "pass_threshold_n": n,
        "difficulty": "hard" if is_street else "moderate",
        "note": (f"Measured from real 2023-2026 races (n={n} close-pair "
                 f"samples): a following car needs about {threshold:.2f} "
                 f"s/lap of pace advantage, at a close gap, for a 50% "
                 f"chance of completing the pass by the next lap here. "
                 f"Higher means harder to overtake."),
    }


EARLY_SC_LAPS = 12   # "early" = roughly the first stint window where a stop
                     # taken under neutralisation is cheapest


def _sc_refund(total_laps: int, circuit: str, pit_loss: float) -> dict:
    """The newsletter's 'does an early yellow refund the penalty?' A full Safety
    Car saves ~55% of a green-flag pit loss (matches simulate_race's 0.45 SC pit
    multiplier), and bunching the field also claws back time lost starting out of
    position. Prices the expected refund from the per-circuit SC rate over the
    opening laps — the upside that makes a pit-lane/penalty start a better bet
    than the raw grid-slot cost suggests."""
    early = min(EARLY_SC_LAPS, total_laps)
    p_early = sc_probability([], 0, total_laps, circuit, window_laps=early)
    refund_s = round(0.55 * pit_loss, 1)   # a stop taken under SC vs at green-flag speed
    return {
        "early_window_laps": early,
        "p_sc_in_window": p_early,
        "full_refund_s": refund_s,
        "expected_refund_s": round(p_early * refund_s, 1),
        "note": (f"Model-implied: ~{p_early*100:.0f}% chance of a Safety Car in the "
                 f"first {early} laps here. If it falls, a stop taken under it is "
                 f"worth about {refund_s}s versus green — the early-yellow refund "
                 f"that partly offsets a penalty/pit-lane start."),
    }


def _grid_with_move(grid: list[dict], acronym: str, new_position: int) -> list[dict] | None:
    """Return a copy of the grid with `acronym` relocated to `new_position`
    (1-indexed) and every slot renumbered — used to model counterfactual starts
    such as a pit-lane / back-of-grid penalty."""
    target = next((dict(g) for g in grid if g["acronym"] == acronym), None)
    if target is None:
        return None
    others = [dict(g) for g in grid if g["acronym"] != acronym]
    pos = max(1, min(new_position, len(grid)))
    ordered = others[:pos - 1] + [target] + others[pos - 1:]
    for i, g in enumerate(ordered, 1):
        g["position"] = i
    return ordered


def _door_cards(grid: list[dict], pace_rows: list[dict], curves: dict,
                strategies: list[dict], total_laps: int, pit_loss: float,
                circuit: str) -> dict | None:
    """The newsletter's 'doors': quantify the cost of a starting position. From
    the base projection, surface who the model expects to move (pace out of line
    with grid slot), then run counterfactual pit-lane starts for the front-runner
    and the fastest out-of-position car to price the reversible 'start from the
    back for setup freedom' bet."""
    base = _run_projection(grid, pace_rows, curves, strategies,
                           total_laps, pit_loss, circuit)
    if not base:
        return None
    by_acr = {f.acronym: f for f in base}

    movers = []
    for g in grid:
        f = by_acr.get(g["acronym"])
        if not f or not f.mean_finish:
            continue
        movers.append({
            "acronym": g["acronym"],
            "grid_position": g["position"],
            "expected_finish": f.mean_finish,
            "delta_vs_grid": round(g["position"] - f.mean_finish, 1),  # + = gains places
        })
    gainers = sorted((m for m in movers if m["delta_vs_grid"] > 0.5),
                     key=lambda m: -m["delta_vs_grid"])
    losers = sorted((m for m in movers if m["delta_vs_grid"] < -0.5),
                    key=lambda m: m["delta_vs_grid"])

    # Door subjects: the front-runner (what a pit-lane start would cost) and the
    # fastest out-of-position car (its recovery ceiling from the grid).
    subjects = []
    if grid:
        subjects.append(grid[0]["acronym"])
    if gainers and gainers[0]["acronym"] not in subjects:
        subjects.append(gainers[0]["acronym"])

    back = len(grid)  # pit-lane start ≈ behind the last grid slot
    cards = []
    for acr in subjects:
        bf = by_acr.get(acr)
        gpos = next((g["position"] for g in grid if g["acronym"] == acr), None)
        if bf is None or gpos is None:
            continue
        moved = _grid_with_move(grid, acr, back)
        cf = None
        if moved:
            cf_forecasts = _run_projection(moved, pace_rows, curves, strategies,
                                           total_laps, pit_loss, circuit)
            cf = next((f for f in cf_forecasts if f.acronym == acr), None)
        card = {
            "acronym": acr,
            "grid_position": gpos,
            "keep_grid": {
                "start": gpos,
                "expected_finish": bf.mean_finish,
                "range_p05_p95": list(bf.position_range),
                "win": bf.win_probability,
                "podium": bf.podium_probability,
                "points": bf.points_probability,
            },
            "pit_lane_start": None,
            "cost_positions": None,
            "reversible": True,   # bounded downside, setup freedom as upside — a 2-way door
        }
        if cf is not None:
            card["pit_lane_start"] = {
                "start": back,
                "expected_finish": cf.mean_finish,
                "range_p05_p95": list(cf.position_range),
                "win": cf.win_probability,
                "podium": cf.podium_probability,
                "points": cf.points_probability,
            }
            card["cost_positions"] = round(cf.mean_finish - bf.mean_finish, 1)
        cards.append(card)

    return {
        "expected_movers": {"gainers": gainers[:5], "losers": losers[:5]},
        "cards": cards,
        "sc_refund": _sc_refund(total_laps, circuit, pit_loss),
        "note": ("expected_movers ranks cars by projected places gained/lost vs "
                 "their grid slot. Each card prices a pit-lane start against "
                 "keeping the grid slot; cost_positions is the expected finishing "
                 "positions surrendered for that reversible bet. sc_refund is the "
                 "early-Safety-Car discount on that cost."),
    }


WET_PRONE_CIRCUITS = {"spa", "francorchamps", "interlagos", "sao paulo", "suzuka",
                      "zandvoort", "hungaroring", "shanghai"}


BACK_GRID_THRESHOLD = 11   # "back half" — where recovery drives start


def _recovery_prior(circuit: str, meeting_key, max_races: int = 3) -> dict | None:
    """The newsletter's empirical grounding ('82 penalty starts, mapped'). How
    did cars starting in the back half actually finish at THIS circuit in recent
    years? Grounds the door-card projections in history. Best-effort and bounded
    to a few past races; the caller swallows failures so a rate-limit just drops
    the section rather than breaking the briefing."""
    try:
        races = _cached_get(f"circuit_races:{circuit}", "sessions", HIST_TTL,
                            circuit_short_name=circuit, session_type="Race")
    except Exception:
        return None
    races = [r for r in races if r.get("meeting_key") != meeting_key and r.get("session_key")]
    races.sort(key=lambda s: s.get("date_start", ""), reverse=True)

    samples, years = [], []
    for r in races[:max_races]:
        try:
            st = build_state(r["session_key"], include_locations=False, session=r)
        except Exception:
            continue
        years.append(r.get("year"))
        for d in st.values():
            if d.grid_position and d.position and not d.retired \
                    and d.grid_position >= BACK_GRID_THRESHOLD:
                samples.append((d.grid_position, d.position, d.acronym, r.get("year")))
    if not samples:
        return None

    best = max(samples, key=lambda x: x[0] - x[1])
    return {
        "circuit": circuit,
        "races_sampled": [y for y in years if y],
        "sample_size": len(samples),
        "back_grid_threshold": BACK_GRID_THRESHOLD,
        "avg_finish_from_back": round(sum(f for _, f, _, _ in samples) / len(samples), 1),
        "avg_positions_gained": round(sum(g - f for g, f, _, _ in samples) / len(samples), 1),
        "best_recovery": {"acronym": best[2], "year": best[3],
                          "grid": best[0], "finish": best[1], "gained": best[0] - best[1]},
        "note": (f"History at {circuit}: cars starting P{BACK_GRID_THRESHOLD}+ finished "
                 f"on average around P{round(sum(f for _,f,_,_ in samples)/len(samples),1)} "
                 f"across {len(set(y for y in years if y))} recent race(s) — the empirical "
                 f"check on the model's recovery projections."),
    }


def _championship_context(grid: list[dict], year: int | None) -> dict | None:
    """Each grid driver's real championship standing entering this race,
    plus how many Grand Prix rounds remain in the season. User asked how
    much of an independent strategist's methodology we could adopt;
    "championship roadmapping" was one of the ideas -- a title contender's
    real risk tolerance for a strategy (a 2-stop that's 1-2s faster in
    expectation but carries more track-position/SC exposure, say) isn't
    the same with 4 races left and a 12-point gap as it is in April.

    Narrative/display-only, same as _overtaking_cost and recovery_prior --
    feeds the LLM's risk/reward framing (see PRERACE_SCHEMA's the_doors
    description) rather than re-weighting the strategy search itself. A
    genuine risk-weighted ranking would need a per-candidate variance
    estimate (how much DOES a 2-stop's extra pit stop actually raise the
    chance of a bad outcome, in expectation?) that this pipeline doesn't
    compute pre-race yet -- run_monte_carlo (engine/predictor.py) builds
    exactly that, but only for an in-progress race's live forecasts, not
    for pre-race strategy candidates. Left as a real number here rather
    than guessed at.

    Uses engine.standings.compute_standings -- the same real, OpenF1-
    results-summed computation /api/standings serves, not a duplicate."""
    if not year:
        return None
    try:
        from engine.standings import (compute_standings, season_race_progress,
                                      max_points_remaining)
        standings = compute_standings(year)
        progress = season_race_progress(year)
        max_remaining = max_points_remaining(year)
    except Exception:
        return None
    if not standings.get("drivers"):
        return None

    by_driver = {d["driver_number"]: d for d in standings["drivers"]}
    leader_points = standings["drivers"][0]["points"]
    drivers = []
    for g in grid:
        d = by_driver.get(g["driver_number"])
        if not d:
            continue
        points_behind = round(leader_points - d["points"], 1)
        drivers.append({
            "driver_number": g["driver_number"],
            "acronym": g["acronym"],
            "championship_position": d["position"],
            "points": d["points"],
            "points_behind_leader": points_behind,
            # Can this driver still win it, even if they score the max on
            # every remaining weekend and the leader scores zero? Always
            # False for the leader themselves (points_behind == 0).
            "mathematically_eliminated": points_behind > max_remaining,
        })
    if not drivers:
        return None

    # The title is locked up once the leader's closest pursuer can no
    # longer close the gap even with a perfect run to the end of the
    # season -- i.e. the second-placed points total right now already
    # trails what it would need. Comparing against the *second* standings
    # entry (not just whoever's on today's grid) because a chaser can be
    # mathematically alive without entering this specific race (injury,
    # a one-off seat loss, etc).
    title_clinched = False
    clinched_by = None
    if len(standings["drivers"]) > 1:
        runner_up_points = standings["drivers"][1]["points"]
        if leader_points - runner_up_points > max_remaining:
            title_clinched = True
            clinched_by = standings["drivers"][0]["acronym"]

    return {
        "year": year,
        "races_remaining": progress["remaining"],
        "races_completed": progress["completed"],
        "max_points_remaining": max_remaining,
        "title_clinched": title_clinched,
        "clinched_by": clinched_by,
        "drivers": drivers,
    }


def _weather_outlook(sources: list[dict], circuit: str,
                     race_datetime: str | None = None) -> dict:
    """Blends a rain PRIOR (OpenF1 only exposes observed weather, so practice
    conditions and historical wet-proneness are all this could ever say about
    the race itself) with an actual forward-looking forecast (Open-Meteo, via
    engine.weather_forecast) for the race's own start time, when available.

    Found 2026-10-04: a race predicted "low" rain risk (no rain anywhere in
    FP1-3, not a historically wet-prone circuit) and the real race started
    properly wet, overriding the entire dry paper strategy table. That wasn't
    a forecasting bug -- there was no forecast, only a retrospective reading
    of practice, which genuinely had no signal for rain that fell hours
    later. This is the fix: a real forecast that can see forward to the
    race, not just backward to practice.

    Spells out what a wet race does to the door economics — it compresses the
    field and collapses the pace edge needed to overtake, so grid position
    matters far less and a setup gamble from the back gets cheaper."""
    cl = circuit.lower()
    wet_prone = any(w in cl for w in WET_PRONE_CIRCUITS)
    rain_in_practice = False
    temps = []
    for s in sources:
        try:
            w = get_weather_summary(s["session_key"], HIST_TTL)
        except Exception:
            continue
        if not w:
            continue
        if w.get("rainfall"):
            rain_in_practice = True
        if w.get("track_temp_avg"):
            temps.append(w["track_temp_avg"])

    forecast = None
    if race_datetime:
        try:
            from engine.weather_forecast import get_rain_forecast
            forecast = get_rain_forecast(circuit, race_datetime)
        except Exception:
            forecast = None
    forecast_rain_p = forecast["rain_probability"] if forecast else None

    # Forecast takes precedence when it exists and says something -- it's
    # the only signal here that actually looks forward to the race itself.
    # Thresholds match the qualitative bands already used elsewhere in this
    # pack (e.g. _undercut_power's "net_undercut_s" framing): a forecast
    # under 20% is treated as noise (every race carries some baseline
    # model uncertainty), 20-50% as a real but not dominant risk, above
    # that as a genuine expectation of rain.
    if forecast_rain_p is not None and forecast_rain_p >= 0.5:
        risk = "high"
    elif forecast_rain_p is not None and forecast_rain_p >= 0.2:
        risk = "elevated"
    elif rain_in_practice:
        risk = "high"
    elif wet_prone:
        risk = "elevated"
    else:
        risk = "low"

    if forecast_rain_p is not None and forecast_rain_p >= 0.2:
        note = (f"Forecast gives a {forecast_rain_p*100:.0f}% chance of rain "
                f"at race time — treat the dry-run pace order as provisional.")
    elif rain_in_practice:
        note = "Rain already fell this weekend — treat the dry-run pace order as provisional."
    elif wet_prone:
        note = f"{circuit} has a high historical wet-race rate; keep rain live as a risk."
    else:
        note = "No wet signal — dry running expected."

    if forecast_rain_p is not None and forecast_rain_p >= 0.2:
        strategy_caveat = (f"Forecast gives a {forecast_rain_p*100:.0f}% chance of rain at "
                          "race time — these are dry-race paper strategies; a wet or mixed "
                          "race will override the whole table.")
    elif rain_in_practice:
        strategy_caveat = ("Rain has already fallen this weekend — these are dry-race paper "
                          "strategies; a wet or mixed race will override the whole table.")
    elif wet_prone:
        strategy_caveat = (f"{circuit} has a history of rain — these are dry-race paper "
                          "strategies; keep an eye on the sky.")
    else:
        strategy_caveat = None

    return {
        "rain_risk": risk,
        "rain_seen_in_practice": rain_in_practice,
        "wet_prone_circuit": wet_prone,
        "forecast": forecast,  # None if unavailable -- raw {rain_probability, temp_c, ...}
        "track_temp_range_c": [round(min(temps), 1), round(max(temps), 1)] if temps else None,
        "note": note,
        "implication": (
            "A wet race compresses the field and collapses the pace edge needed to "
            "overtake, so grid position matters far less and a gamble from the back "
            "gets cheaper — the door costs above are dry-weather numbers."
            if risk != "low" else
            "Dry expected, so the door costs above hold their value."),
        # Separate from `implication` (which is written for the doors/grid-
        # value section) -- this is specifically for the pit-stop strategy
        # table, which is a deterministic DRY-ONLY search with no rain
        # branch modelled at all (see engine/predictor.py's Monte Carlo
        # path for where wet-race outcomes ARE simulated, a different part
        # of the pipeline from this paper-strategy table). Surfaced as a
        # caveat rather than blended numerically into the search, same
        # choice made for circuits.resurfacing_caveat: the honest answer
        # to "what should teams do in the wet" isn't a deterministic
        # timing table, it's "expect this to be overridden".
        "strategy_caveat": strategy_caveat,
    }


def _meeting_sessions(meeting_key: int) -> list[dict]:
    return sorted(
        _cached_get(f"meeting_sessions:{meeting_key}", "sessions", HIST_TTL,
                    meeting_key=meeting_key),
        key=lambda s: s.get("date_start", ""))


def _completed(sessions: list[dict]) -> list[dict]:
    from dateutil.parser import parse as parse_dt
    now = datetime.now(timezone.utc)
    out = []
    for s in sessions:
        end = s.get("date_end")
        if not end:
            continue
        end_dt = parse_dt(end)
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=timezone.utc)
        if end_dt < now:
            out.append(s)
    return out


def _is_grand_prix(s: dict) -> bool:
    return (s.get("session_type", "").lower() == "race"
            and "sprint" not in s.get("session_name", "").lower())


def _trade_table(curves: dict) -> dict:
    """The newsletter's 'trade, calculated': for each softer/harder pair, the
    max tolerable deg gap (s/lap) is 2*offset/N. Includes measured values and
    the break-even stint length."""
    c = curves_to_dict(curves)
    ns = [15, 20, 25, 30]
    offsets = [0.30, 0.45, 0.60]
    pairs = []
    for soft, hard in [("SOFT", "MEDIUM"), ("MEDIUM", "HARD"), ("SOFT", "HARD")]:
        cs, ch = c.get(soft), c.get(hard)
        if not cs or not ch or not cs["baseline"] or not ch["baseline"]:
            continue
        offset = round(ch["baseline"] - cs["baseline"], 3)   # harder tyre's fresh-pace deficit
        gap = round(cs["deg_rate"] - ch["deg_rate"], 4)      # softer tyre's deg excess
        breakeven = round(2 * offset / gap, 1) if gap > 0 and offset > 0 else None
        pairs.append({
            "softer": soft, "harder": hard,
            "offset_s_per_lap": offset,
            "deg_gap_s_per_lap": gap,
            "breakeven_stint_laps": breakeven,
            "verdict": (f"{soft} wins a final stint up to ~{breakeven:.0f} laps"
                        if breakeven and 0 < breakeven < 100
                        else (f"{soft} wins on pure pace (no deg penalty measured)"
                              if offset > 0 and gap <= 0 else f"{hard} preferred at any length")),
        })
    return {
        "formula": "softer wins the final stint while degS - degH < 2 x offset / N",
        "lookup_table": {"laps_to_flag": ns, "offsets": offsets,
                         "thresholds": [[round(2 * o / n, 3) for o in offsets] for n in ns]},
        "pairs": pairs,
    }


OUT_LAP_PENALTY_S = 1.0   # cold fresh tyres lose ~1s on the out-lap
UNDERCUT_WINDOW = 2       # laps a rival typically takes to cover a stop


def _undercut_power(curves: dict, field_baseline: float, pit_loss: float,
                    total_laps: int, circuit: str) -> dict | None:
    """How hard the undercut bites here. When a car pits, its fresh tyre gains on
    the rival's worn tyre over the ~2 laps before the rival can cover — net of the
    cold out-lap. Positive = pitting first jumps rivals (an undercut track); near
    zero/negative = track position holds and the overcut (extending) is the play.
    Compared against the pit loss and this track's overtaking difficulty."""
    compound = next((c for c in ("MEDIUM", "HARD", "SOFT")
                     if c in curves and curves[c].baseline > 0), None)
    if not compound:
        return None
    deg = curves[compound].deg_rate
    # the rival is deep in a stint at the moment of an undercut
    rival_age = min(_cliff_life(compound, deg), max(8, total_laps // 3))
    fresh_gain = 0.0
    for i in range(UNDERCUT_WINDOW):
        worn = _lap_t(compound, rival_age + i, 0.0, curves, field_baseline)
        new = _lap_t(compound, 1 + i, 0.0, curves, field_baseline)
        fresh_gain += worn - new
    net = round(fresh_gain - OUT_LAP_PENALTY_S, 2)
    verdict = "undercut" if net > 0.4 else "overcut" if net < -0.2 else "neutral"
    is_street = is_street_circuit(circuit)
    play = {
        "undercut": "pitting first jumps rivals — expect teams to trigger stops early to cover",
        "overcut":  "track position holds — the overcut (staying out on live tyres) is the play",
        "neutral":  "undercut and overcut roughly balance — the stop is a coin-flip on traffic",
    }[verdict]
    return {
        "compound": compound,
        "rival_tyre_age": rival_age,
        "fresh_gain_per_lap": round(fresh_gain / UNDERCUT_WINDOW, 2),
        "out_lap_penalty_s": OUT_LAP_PENALTY_S,
        "window_laps": UNDERCUT_WINDOW,
        "net_undercut_s": net,
        "pit_loss_s": pit_loss,
        "verdict": verdict,
        "note": (f"A fresh {compound} gains ~{fresh_gain:.1f}s over the {UNDERCUT_WINDOW} "
                 f"laps before a rival covers (vs a {rival_age}-lap tyre), minus the "
                 f"{OUT_LAP_PENALTY_S:.0f}s cold out-lap → net {net:+.1f}s: {play}. "
                 + ("Tight circuit — the undercut is decisive since you can't pass on track."
                    if is_street else
                    "Overtaking is workable here, so track position matters a little less.")),
    }


def _track_position_cost(stops: int, circuit: str, pit_loss: float) -> float:
    """Time-equivalent cost of the track-position risk an extra pit stop
    carries, beyond the mandatory minimum (1, for the 2-compound rule).
    optimize_strategy only ever prices a stop's pit_loss seconds -- nothing
    in the search previously priced the risk of losing a position pure pace
    can't always buy back, so a circuit where real strategists are famously
    conservative (Monaco) could rank a 2-stop above a 1-stop on pace alone.

    User-reported and checked against real data before adding this: median
    real stop counts across 48 clean dry races (2023-2026) split cleanly by
    circuit type -- street circuits (track_position_weight=0.85) averaged
    ~1.1 stops, every normal circuit (0.50) averaged 1.5-2.5.

    Not a first-principles probability model -- an earlier attempt at one
    (treating each BATTLE_WINDOW_LAPS-lap stretch as an independent chance
    to convert pass_threshold_s_per_lap into a pass) gave Monaco an
    implausible ~89% recovery chance once enough laps remained, which
    doesn't match real experience there. Reuses only already-calibrated
    units instead: track_position_weight (backtest-calibrated against the
    81-race cache) and pit_loss (now circuit-measured, see the pit_loss.py
    fix). POSITION_RISK_SCALE is the one genuine judgment call, sized so
    the ranking's preferred stop count lands in the right neighbourhood
    for both circuit groups rather than fit to hit an exact number for
    Monaco alone -- re-check against real stop-count data (the same
    per-circuit script used to derive the 1.1/1.5-2.5 split above) if this
    ever looks wrong for a specific track."""
    extra_stops = max(0, stops - 1)
    return round(extra_stops * track_position_weight(circuit) * pit_loss
                * POSITION_RISK_SCALE, 1)


def _restart_risk_cost(compound_sequence: list[str], stint_lengths: list[int],
                       total_laps: int, sc_prob: float) -> float:
    """Expected-value cost of a candidate's compound choice going cold on
    a Safety Car/VSC restart. User-reported (Singapore 2026): a MEDIUM->
    HARD 1-stop ranked as a viable candidate despite 0 of 22 real
    finishers ever racing on HARD there -- cross-checked against an
    independent strategist's analysis and F1.com's own Pirelli-sourced
    preview, both citing the same real mechanism: HARD is slow to reach
    operating temperature after a restart and loses track position in
    the laps right after one, an effect optimize_strategy's lap-time
    model (pace fading over a stint, not a one-time cold-tyre penalty on
    one specific lap) has no way to represent on its own.

    We don't know pre-race WHEN a restart will happen, only the whole-
    race probability that one happens at all (sc_prob, already computed
    elsewhere in this pipeline from the circuit's own SC rate). Given
    that, and no finer-grained timing model, the simplest defensible
    approximation is that a restart is equally likely to land on any lap
    -- so a compound's share of this plan's total race distance stands
    in for "probability the car happens to be on this compound if/when
    the restart lands." engine.restart_delta.restart_delta_for(compound)
    is the measured seconds lost (positive) or gained (negative) on the
    restart lap itself, from real history (engine/restart_calibration.py)
    -- see that module for exactly what's measured and why it's pooled
    globally rather than split by circuit. Zero for any compound with too
    few real samples to trust, so an uncalibrated compound costs nothing
    rather than a guessed number.

    cost = sc_prob * sum(stint_laps/total_laps * restart_delta_for(compound))

    Re-check this against real data (calibrate_restart_delta.py) if a
    specific race's restart-affected candidates ever look wrong -- the
    one genuine judgment call here is treating a restart as uniformly
    likely across the race, not the delta numbers themselves."""
    if not total_laps:
        return 0.0
    exposure = sum((length / total_laps) * restart_delta_for(compound)
                   for compound, length in zip(compound_sequence, stint_lengths))
    return round(sc_prob * exposure, 1)


# Below this crossover margin, the stop-count call is backtested noise, not
# signal -- see PACK_VERSION 42's comment for the sweep that found this.
CLOSE_CALL_MARGIN_S = 15.0


def _stop_decision(strategies: list[dict], curves: dict, pit_loss: float,
                   total_laps: int, circuit: str, sc_prob: float) -> dict | None:
    """Why the optimal stop count is what it is. Decomposes the gap between the
    best plan and the next-best into the extra stop's pit cost vs the fresh-rubber
    it buys, flags cliff exposure per plan, and shows whether a Safety Car (which
    makes an extra stop cheap) would flip the call."""
    if not strategies:
        return None

    def laps_over_cliff(seq, lengths):
        over = 0
        for comp, length in zip(seq, lengths):
            deg = curves[comp].deg_rate if comp in curves and curves[comp].baseline > 0 else 0.03
            if length > _cliff_life(comp, deg):
                over += length - _cliff_life(comp, deg)
        return over

    diag = [{
        "stops": s["stops"],
        "sequence": s["compound_sequence"],
        "time_delta": s["time_delta"],
        "max_stint": max(s["stint_lengths"]),
        "laps_over_cliff": laps_over_cliff(s["compound_sequence"], s["stint_lengths"]),
        "pit_time_cost": round(s["stops"] * pit_loss, 1),
    } for s in strategies]

    best = strategies[0]
    # The "crossover" comparison below is about extra STOPS, so runner must be
    # the fastest candidate at a genuinely different stop count — not just
    # strategies[1], which can now be another candidate at the SAME stop
    # count (e.g. a Soft-start alternative to the best Medium-start 1-stop)
    # now that every viable (stops, start_compound) combo is kept.
    runner = next((s for s in strategies[1:] if s["stops"] != best["stops"]), None)

    # a Safety Car refunds ~55% of an extra stop's pit loss; rank on expected cost
    sc_ranked = sorted(strategies,
                       key=lambda s: s["total_time"] - s["stops"] * pit_loss * 0.55 * sc_prob)
    sc_favored = sc_ranked[0]["stops"]

    crossover = None
    if runner:
        # best is always the faster/chosen plan by construction (strategies
        # is sorted ascending by total_time), but it isn't always the FEWER-
        # stop one — with every (stops, start_compound) combo now kept as its
        # own candidate, the fastest plan overall is sometimes the one with
        # MORE stops (its fresher rubber outweighs the extra pit time). Work
        # out which of the two actually carries the extra stop(s) rather than
        # assuming it's always runner, or the sign comes out backwards.
        if best["stops"] > runner["stops"]:
            more_stops_plan, fewer_stops_plan = best, runner
        else:
            more_stops_plan, fewer_stops_plan = runner, best
        extra_stops = more_stops_plan["stops"] - fewer_stops_plan["stops"]
        pit_cost = round(extra_stops * pit_loss, 1)
        time_gap = round(more_stops_plan["total_time"] - fewer_stops_plan["total_time"], 1)
        # more_stops_plan paid pit_cost extra in the pits; whatever it's
        # ahead/behind by beyond that is what its fresher rubber actually won
        # or clawed back.
        crossover = {
            "best_stops": best["stops"],
            "runner_stops": runner["stops"],
            "margin_s": runner["time_delta"],
            "more_stops": more_stops_plan["stops"],
            "fewer_stops": fewer_stops_plan["stops"],
            "extra_pit_cost_s": pit_cost,
            "fresh_rubber_saving_s": round(pit_cost - time_gap, 1),
            "extra_stop_worth_it": more_stops_plan is best,
        }

    is_street = is_street_circuit(circuit)
    close_call_caveat = None
    if crossover and abs(crossover["margin_s"]) < CLOSE_CALL_MARGIN_S:
        close_call_caveat = (
            f"This stop-count call is close -- only {abs(crossover['margin_s']):.1f}s "
            f"separates the {crossover['fewer_stops']}-stop and {crossover['more_stops']}-stop "
            "plans. Calls this close have historically landed on the wrong side about "
            "as often as the right one -- treat the stop count as a toss-up, not a lock."
        )
    return {
        "optimal_stops": best["stops"],
        "candidates": diag,
        "crossover": crossover,
        "sc_probability": sc_prob,
        "sc_favored_stops": sc_favored,
        "sc_flips_call": sc_favored != best["stops"],
        "track_position_bias": "high" if is_street else "moderate",
        "close_call_caveat": close_call_caveat,
        "note": ("The optimal stop count balances pit-lane time against tyre life: "
                 "each extra stop costs a pit loss but buys younger, faster rubber "
                 "and dodges the cliff. A Safety Car cuts the pit cost ~55%, which "
                 "can flip the call toward more stops."),
    }


# How many of the fastest candidates (already sorted, strategies[:5] from
# build_prerace_data) actually get Monte Carlo'd -- each one is a full
# field simulation (simulate_race always runs its own internal Monte Carlo
# pass, n_runs=500), so this is what bounds the added build cost, not an
# accuracy concern (the candidates beyond this are rarely "in play" anyway,
# per _stop_decision's own viability labelling).
STRATEGY_WIN_RATE_CANDIDATES = 3


def _strategy_win_rates(grid: list[dict], pace_rows: list[dict], curves: dict,
                        strategies: list[dict], total_laps: int, pit_loss: float,
                        circuit: str, inventory: dict | None = None,
                        rain_probability: float = 0.0) -> list[dict] | None:
    """Probability-weighted comparison of the candidate strategies already
    built for _stop_decision: force each one in turn onto the pole sitter
    (every other driver keeps running their own independently-optimised
    plan, same as the headline projection), and read off the SAME Monte
    Carlo pass simulate_race already runs internally for every call — no
    new simulation machinery, just _run_projection called once per
    candidate with a different forced plan.

    This is what _stop_decision's deterministic time-based crossover can't
    say: not just which plan is fastest on raw pace, but how often each one
    actually wins/podiums once the Safety Car lottery and pace uncertainty
    are folded in — the Buscombe-style "this plan wins N% of the time"
    framing, grounded in a real simulation rather than an estimate.

    Returns None if there's no grid or no candidates to compare."""
    if not grid or not strategies:
        return None
    pole = min(grid, key=lambda g: g["position"])
    ref_num = pole.get("driver_number")
    if ref_num is None:
        ref_num = next((r["driver_number"] for r in pace_rows
                        if r["acronym"] == pole["acronym"]), None)
    if ref_num is None:
        return None

    out = []
    for s in strategies[:STRATEGY_WIN_RATE_CANDIDATES]:
        pits = [PitPlan(lap=lap, compound=compound)
                for lap, compound in zip(s["pit_laps"], s["compound_sequence"][1:])]
        try:
            forecasts = _run_projection(
                grid, pace_rows, curves, strategies, total_laps, pit_loss, circuit,
                inventory=inventory, rain_probability=rain_probability,
                override_start={ref_num: s["start_compound"]},
                prescribed_strategies={ref_num: pits})
        except Exception:
            continue
        fc = next((f for f in forecasts if f.driver_number == ref_num), None)
        if fc is None:
            continue
        out.append({
            "stops": s["stops"],
            "compound_sequence": s["compound_sequence"],
            "win_probability": round(fc.win_probability, 3),
            "podium_probability": round(fc.podium_probability, 3),
            "mean_finish": round(fc.mean_finish, 2),
        })
    return {"acronym": pole["acronym"], "candidates": out} if out else None


def _prerace_sources(meeting_key: int) -> list[dict]:
    """The completed, pre-GP sessions this briefing is built from — cheap
    (one cached /sessions lookup), so the cache check in get_prerace_briefing
    can call this without paying for the rest of the pipeline."""
    sessions = _meeting_sessions(meeting_key)
    if not sessions:
        raise ValueError("unknown meeting")
    completed = _completed(sessions)
    sources = [s for s in completed if not _is_grand_prix(s)]
    if not sources:
        raise ValueError("no completed sessions for this meeting yet — check back after FP1")
    return sources


def _real_qualifying_session(sources: list[dict]) -> dict | None:
    """The real, grid-setting Qualifying session among `sources`, if it's
    completed yet -- excludes Sprint Qualifying (a different, Friday session
    whose classification sets the sprint grid, not the race one). Shared by
    build_prerace_data's own grid_source pick and get_prerace_briefing's
    narrative-regeneration gate, so both agree on exactly when "the real
    grid exists" becomes true."""
    return next((s for s in reversed(sources)
                if s.get("session_type", "").lower() == "qualifying"
                and "sprint" not in s.get("session_name", "").lower()), None)


def build_prerace_data(meeting_key: int, total_laps: int | None = None) -> dict:
    sessions = _meeting_sessions(meeting_key)
    sources = _prerace_sources(meeting_key)

    race = next((s for s in sessions if _is_grand_prix(s)), None)
    meta = race or sources[-1]
    # circuit_short_name can be missing on the chosen session; take it from any
    # session in the meeting that has one, so total_laps never silently falls
    # back to DEFAULT_LAPS (which shoved every stop to the end of a too-long race).
    circuit = (meta.get("circuit_short_name")
               or next((s.get("circuit_short_name") for s in sessions
                        if s.get("circuit_short_name")), ""))
    if total_laps is None:
        total_laps = CIRCUIT_LAPS.get(circuit.lower(), DEFAULT_LAPS)

    is_sprint_weekend = any("sprint" in s.get("session_name", "").lower()
                            and "qualifying" not in s.get("session_name", "").lower()
                            for s in sessions)

    # ── deg curves: FPs as prior, sprint race (if run) as ground truth ──────
    fp_names = ["FP1", "FP2", "FP3"]
    fp_i = 0
    fp_data = []
    sprint_key = None
    for s in sources:
        stype = s.get("session_type", "").lower()
        name = s.get("session_name", "").lower()
        try:
            if stype == "practice" and fp_i < 3:
                fp_data.append((fp_names[fp_i],
                                get_laps(s["session_key"], HIST_TTL),
                                get_stints(s["session_key"], HIST_TTL)))
                fp_i += 1
            elif stype == "race" and "sprint" in name:
                sprint_key = s["session_key"]
                fp_data.append(("RACE",   # sprint IS race-condition data — max weight
                                get_laps(s["session_key"], HIST_TTL),
                                get_stints(s["session_key"], HIST_TTL)))
        except Exception:
            pass
    if not fp_data:
        raise ValueError("no usable practice/sprint data yet")
    curves = build_deg_curves(fp_data, apply_race_shrink=True, circuit=circuit)

    # ── grid from qualifying (fall back to latest session order) ────────────
    quali = _real_qualifying_session(sources)
    grid_source = quali or sources[-1]
    grid_state = build_state(grid_source["session_key"], include_locations=False,
                             session=grid_source)
    # No fixed-size slice here — a hardcoded [:20] silently dropped whichever
    # cars finished lowest once the grid grew past 20 (2026 added Cadillac,
    # an 11th team, making 22 cars); if both of one team's cars land outside
    # the old cutoff, that team vanished from `grid` entirely, and therefore
    # from every downstream chart keyed off it (team_pace, tyre availability)
    # — not even shown as "no data", just absent with no indication why.
    # `if d.position` already bounds this to genuinely classified drivers, so
    # no separate cap is needed.
    # Qualifying's own classification is pure lap-time order and knows
    # nothing about grid penalties (engine/gearbox changes etc.) handed down
    # after the session. OpenF1's `starting_grid` endpoint reports the real,
    # post-penalty grid -- override `position` with it wherever a driver
    # appears there, then re-sort; a driver OpenF1 hasn't published a real
    # grid slot for yet (or on a pre-2024 meeting without the endpoint at
    # all) keeps their qualifying-order position as the fallback it always
    # was. See CLAUDE.md for the real São Paulo 2026 case (VER/HAM/RUS/LEC
    # all dropped) this fixed.
    real_grid = get_starting_grid(grid_source["session_key"])
    grid = [
        {"position": real_grid.get(d.driver_number, d.position),
         "acronym": d.acronym, "team": d.team,
         "driver_number": d.driver_number,
         "team_colour": d.team_colour, "gap": d.gap_to_leader}
        for d in grid_state.values()
        if d.position
    ]
    grid.sort(key=lambda r: (r["position"] is None, r["position"] or 99))

    # ── paper strategies: best plan at EACH stop count ───────────────────────
    # A single-car minimum-time optimum is a coarse integer and tends to
    # under-stop vs real races (race-average deg is depressed by tyre
    # management). So rather than show one "answer", show the best 1-, 2- and
    # 3-stop plans side by side with time deltas — the reader sees that the
    # multi-stop options are usually within a few seconds, which is exactly
    # why teams run them once traffic and undercut are in play.
    baselines = [c.baseline for c in curves.values() if c.baseline > 0]
    field_baseline = statistics.median(baselines) if baselines else 90.0
    # For a sprint weekend, measure this weekend's actual pit loss from the
    # sprint's own pit stops. Otherwise use the per-circuit figure measured
    # across 2,083 real stops (engine/pit_loss.py) -- e.g. Monaco's real
    # loss is 18.1s (n=102), meaningfully below the old flat 22.0s default
    # this branch used to fall through to, which was already wired up for
    # the offline backtest/audit paths but never reached from here. Getting
    # this wrong pushes the strategy search toward under-stopping (every
    # extra stop looks ~4s more expensive than it really is at a circuit
    # like Monaco), compounding with any other under-stopping bias.
    if sprint_key:
        pit_loss, pit_loss_n, _ = get_avg_pit_loss_with_n(sprint_key, HIST_TTL)
    else:
        pit_loss, pit_loss_n = pit_loss_for(circuit), pit_loss_n_for(circuit)
    # ── tyre inventory: what the top 10 actually hold ────────────────────────
    inventory_summary = None
    try:
        drivers_raw = get_drivers(grid_source["session_key"], HIST_TTL)
        stints_by_session = []
        session_is_qualifying = []
        live_flags_by_session = []
        for s in sources:
            try:
                # The real declared New/used flag, if anyone ran a live
                # capture against this session (see data.live_timing_feed) --
                # None for every session before that existed, which is fine,
                # compute_inventory falls back to the age-based guess.
                try:
                    from data.live_timing_feed import load_captured_flags
                    live_flags = load_captured_flags(s["session_key"])
                except Exception:
                    live_flags = None
                # When live flags exist, they're recorded at the same
                # granularity as real_raw OpenF1 stint rows (one entry per
                # genuine pit-stop-delimited stint) -- get_stints' fragment-
                # merging heuristics change that row count/order to
                # APPROXIMATE the same physical-tyre boundaries the live
                # flags already answer with ground truth, which silently
                # breaks live_flags_by_session's positional matching in
                # compute_inventory. Confirmed directly against real Qatar
                # 2026 data: get_stints' merged output for RUS's FP1 was 4
                # rows, but the real captured flag list was 5 -- one entry
                # per raw stint, same as get_raw_stints. Use the raw,
                # unmerged rows whenever live flags are available for this
                # session; fall back to the merged/heuristic get_stints
                # otherwise, exactly as before.
                if live_flags is not None:
                    stints = get_raw_stints(s["session_key"], HIST_TTL)
                else:
                    stints = get_stints(s["session_key"], HIST_TTL)
                # A team's mandatory rookie/reserve FP1 outing runs a
                # different driver number under the same car -- remap those
                # stints onto the regular driver so their tyre usage isn't
                # silently dropped from the weekend inventory (see
                # engine.tyre_inventory.remap_fp1_substitutes docstring).
                if s["session_key"] != grid_source["session_key"]:
                    session_drivers = get_drivers(s["session_key"], HIST_TTL)
                    stints = remap_fp1_substitutes(stints, session_drivers, drivers_raw)
                stints_by_session.append(stints)
                session_is_qualifying.append(
                    s.get("session_type", "").lower() == "qualifying")
                live_flags_by_session.append(live_flags)
            except Exception:
                pass
        top10 = [g for g in grid[:10]]
        top10_nums = [d.driver_number for d in grid_state.values()
                      if d.position and d.position <= 10]
        # Grid position <= 10 is the best Q3-participation proxy this data
        # gives us — real Q3 entry can differ (grid penalties etc.) but this
        # is what's actually observable pre-race.
        invs = {i.driver_number: i for i in
                compute_inventory(stints_by_session, drivers_raw, is_sprint_weekend,
                                  q3_drivers=set(top10_nums),
                                  session_is_qualifying=session_is_qualifying,
                                  live_flags_by_session=live_flags_by_session)}
        rows = [invs[n] for n in top10_nums if n in invs]
        if rows:
            inventory_summary = {
                "top10_with_new_hard":   sum(1 for i in rows if i.remaining("HARD") >= 1),
                "top10_with_new_medium": sum(1 for i in rows if i.remaining("MEDIUM") >= 1),
                "top10_with_new_soft":   sum(1 for i in rows if i.remaining("SOFT") >= 1),
                "top10_count": len(rows),
            }
        # Full-field breakdown for the "tyres available" chart, grid order.
        # DriverInventory.reconciled() does the heavy lifting: per compound,
        # each opened set is classified by how many laps it actually ran —
        # short (Qualifying-style banker-lap stints) stay "used" and
        # available, long (Practice-style runs) are discarded from
        # availability entirely — then subtracted from the full weekend
        # allocation (see engine.tyre_inventory module docstring).
        for g in grid:
            inv = invs.get(g["driver_number"])
            if inv:
                g["tyres"] = inv.reconciled()
    except Exception:
        pass

    # What the field can actually fit. Pure lap-time optimisation recommends
    # Softs the garage no longer has: after qualifying most drivers hold new
    # Hards and Mediums but few new Softs, which is why real strategies are
    # Medium/Hard. Take the field's median remaining sets as the stock a
    # representative car is working with.
    field_stock = None
    driver_stock = None
    try:
        if rows:
            # total_held (new+used), not remaining (new-only): sets of the
            # same dry-weather spec may be mixed after Qualifying (B6.3.3),
            # so a used set is just as fittable for the race as a new one.
            # Gating on new-only stock undercounts what's actually startable
            # — by race day most of a car's stock IS used sets, not new
            # ones, and gating on remaining() alone could leave every
            # compound showing zero median stock, so the search finds no
            # legal strategy at all.
            field_stock = {c: int(statistics.median([i.total_held(c) for i in rows]))
                           for c in ("SOFT", "MEDIUM", "HARD")}
        if invs:
            # Per-car stock for the projection: a driver who saved a set is not
            # the same as a team-mate who burned theirs in Q3.
            driver_stock = {n: {c: i.total_held(c) for c in ("SOFT", "MEDIUM", "HARD")}
                            for n, i in invs.items()}
    except Exception:
        pass

    # Every legal (stop count x starting compound x ending compound)
    # combination is kept as its own candidate — not just the fastest per
    # (stop count, starting compound). optimize_strategy's DP freely
    # chooses whichever compound sequence is fastest once the starting
    # compound and stop count are fixed, so without force_end_compound a
    # close alternative ending (e.g. Medium->Hard when the DP would rather
    # end Medium->Soft by a few seconds) is never even computed as a
    # separate option — it's silently discarded inside the DP's own search,
    # not filtered out afterwards. Forcing each legal ending compound in
    # turn makes that comparison actually visible; a pure time optimum
    # picks one "answer", but real strategy calls are a genuine choice
    # among several plans that are all close.
    # Hoisted here (was computed after the strategies loop, further down)
    # so _restart_risk_cost can use it in the same cost-assignment loop as
    # _track_position_cost below -- circuit/total_laps are already bound
    # well above this point, so this is a pure reordering, no change to
    # its other downstream consumers (_stop_decision, the pack's
    # sc_probability field).
    sc_prob = sc_probability([], 0, total_laps, circuit)

    strategies = []
    seen_signatures: set[tuple] = set()
    for stops in (1, 2, 3):
        for start_c in DRY:
            if start_c not in curves or not curves[start_c].baseline:
                continue
            # The car has to start on a set it actually holds. Without this the
            # sweep opens on a Soft at tracks where the field has none left.
            if field_stock is not None and field_stock.get(start_c, 0) < 1:
                continue
            # The 3-stop branch is already the priciest part of
            # optimize_strategy's search (a coarse-step quadruple-nested
            # loop over 3 pit laps x 3 compounds each) and its plans rarely
            # make the top-5-fastest cut below — measured directly:
            # forcing every ending here roughly tripled full-cache
            # generation time (~11-15s/race -> ~37s/race) for a branch
            # whose forced-suboptimal variants essentially never appear in
            # the final table anyway. Only 1-stop and 2-stop get the
            # forced-ending search; 3-stop keeps a single unconstrained
            # call, same as before this change.
            end_options = DRY if stops in (1, 2) else [None]
            for end_c in end_options:
                strat = optimize_strategy(0, total_laps, start_c, 0, 0.0, curves,
                                          field_baseline, pit_loss,
                                          needs_compound_change=True,
                                          force_stops=stops,
                                          forbid_repeat_compound=True,
                                          force_end_compound=end_c,
                                          available=(dict(field_stock,
                                                          **{start_c: field_stock.get(start_c, 0) - 1})
                                                     if field_stock else None))
                if len(strat.pits_remaining) != stops:
                    continue   # no legal plan at this stop count/ending
                pits = strat.pits_remaining
                seq = [start_c] + [p.compound for p in pits]
                if end_c is not None and seq[-1] != end_c:
                    continue   # fallback path ignored the constraint — skip, don't mislabel
                sig = (stops, tuple(seq))
                if sig in seen_signatures:
                    continue
                seen_signatures.add(sig)
                pit_laps = [p.lap for p in pits]
                bounds = [0] + pit_laps + [total_laps]
                stint_lengths = [bounds[i + 1] - bounds[i] for i in range(len(seq))]
                total_time = strat.total_time_from_now
                # Scoped to MEDIUM->HARD specifically, matching the actual
                # backtested evidence (SOFT-starting one-stops showed no
                # such bias, see the comment above this function).
                if stops == 1 and start_c == "MEDIUM" and _hardness(seq[1]) >= _hardness(start_c):
                    pit_laps, stint_lengths, total_time = _shift_medium_start_earlier(
                        seq[0], seq[1], stint_lengths, total_laps, curves,
                        field_baseline, pit_loss, undercut_shift_for(circuit))
                pit_windows = [_pit_window(seq, stint_lengths, i, curves, field_baseline,
                                           pit_loss, total_laps)
                              for i in range(len(pit_laps))]
                strategies.append({
                    "start_compound": start_c,
                    "stops": stops,
                    "compound_sequence": seq,
                    "pit_laps": pit_laps,
                    "pit_windows": pit_windows,
                    "stint_lengths": stint_lengths,
                    "total_time": total_time,
                })
    for s in strategies:
        s["track_position_cost_s"] = _track_position_cost(s["stops"], circuit, pit_loss)
        s["restart_risk_cost_s"] = _restart_risk_cost(
            s["compound_sequence"], s["stint_lengths"], total_laps, sc_prob)
        s["total_time"] += s["track_position_cost_s"] + s["restart_risk_cost_s"]

    strategies.sort(key=lambda s: s["total_time"])
    # Kept alongside the top-5 display slice below so _stop_decision's crossover
    # margin reflects the TRUE gap between the best candidate at each stop count --
    # a close 1-stop vs 2-stop call can have the top 5 all land on one stop count
    # (exactly what happened pre-race at Austin 2026), which would hide the very
    # margin CLOSE_CALL_MARGIN_S needs to see if it only looked at the display slice.
    all_strategies = strategies
    for s in all_strategies:
        s["time_delta"] = round(s["total_time"] - all_strategies[0]["total_time"], 1)
    strategies = strategies[:5]   # top 5 candidates, fastest first
    best_stops = strategies[0]["stops"] if strategies else 1
    for s in strategies:
        # Candidates are generated at a forced 1, 2 and 3 stops, so a plan that
        # is nowhere near the optimum still appears in the table. Say plainly
        # which ones are actually on the table: a deficit inside a stop's worth
        # of noise is live, and a bigger one is only reachable if a
        # neutralisation refunds the extra stops (measured at (1-SC_PIT_FACTOR)
        # of the pit loss each). Anything beyond that is not a real option.
        extra_stops = max(0, s["stops"] - best_stops)
        sc_refund = round(extra_stops * (1 - SC_PIT_FACTOR) * pit_loss, 1)
        s["sc_refund_s"] = sc_refund
        if s["time_delta"] <= LIVE_MARGIN_S:
            s["viability"] = "in play"
        elif s["time_delta"] <= sc_refund + LIVE_MARGIN_S:
            s["viability"] = "needs a Safety Car"
        else:
            s["viability"] = "not on the table"

    # ── long-run pace order, quali sectors, lap-0 projection ────────────────
    pace_fetch_failures: list[str] = []
    pace_rows = _long_run_pace(sources, curves,
                               grid_acronyms={g["acronym"] for g in grid},
                               fetch_failures=pace_fetch_failures)
    quali_sim_fetch_failures: list[str] = []
    quali_sim_rows = _quali_sim_pace(sources,
                                     grid_acronyms={g["acronym"] for g in grid},
                                     fetch_failures=quali_sim_fetch_failures)
    quali_sim_field_baseline = (statistics.median(r["best_lap"] for r in quali_sim_rows)
                                if quali_sim_rows else 0.0)
    grid_pos_by_acr = {g["acronym"]: g["position"] for g in grid}
    for r in pace_rows:
        gp = grid_pos_by_acr.get(r["acronym"])
        r["grid_position"] = gp
        r["out_of_position"] = (gp - r["pace_rank"]) if gp else None

    sectors = _quali_speed_sectors(grid_source["session_key"]) \
        if quali else []

    # Forward-looking rain forecast for the Monte Carlo blend (see
    # engine.weather_forecast / predictor.run_monte_carlo) -- deliberately
    # the race's own forecast, not whatever _weather_outlook independently
    # fetches for display, so a forecast-fetch failure here can't silently
    # desync the two (both end up calling the same cached function, so in
    # practice they agree; kept as two call sites because they serve
    # different consumers -- one feeds the simulation, one feeds a caption).
    rain_probability = 0.0
    if race and race.get("date_start"):
        try:
            from engine.weather_forecast import get_rain_forecast
            forecast = get_rain_forecast(circuit, race["date_start"])
            if forecast:
                rain_probability = forecast["rain_probability"]
        except Exception:
            pass

    projection = None
    try:
        projection = _project_race(grid, pace_rows, curves, strategies,
                                   total_laps, pit_loss, circuit,
                                   inventory=driver_stock,
                                   rain_probability=rain_probability)
    except Exception:
        pass

    doors = None
    try:
        doors = _door_cards(grid, pace_rows, curves, strategies,
                            total_laps, pit_loss, circuit)
    except Exception:
        pass
    overtaking = _overtaking_cost(total_laps, circuit)

    championship = None
    try:
        championship = _championship_context(grid, meta.get("year"))
    except Exception:
        pass

    recovery_prior = None
    try:
        recovery_prior = _recovery_prior(circuit, meeting_key)
    except Exception:
        pass

    undercut = _undercut_power(curves, field_baseline, pit_loss, total_laps, circuit)
    stop_decision = _stop_decision(all_strategies, curves, pit_loss, total_laps, circuit, sc_prob)
    strategy_win_rates = None
    try:
        strategy_win_rates = _strategy_win_rates(
            grid, pace_rows, curves, strategies, total_laps, pit_loss, circuit,
            inventory=driver_stock, rain_probability=rain_probability)
    except Exception:
        pass

    return {
        "meeting": {
            "meeting_key":  meeting_key,
            "country_name": meta.get("country_name"),
            "circuit":      circuit,
            "year":         meta.get("year"),
            "race_date":    race.get("date_start") if race else None,
            "total_laps_assumed": total_laps,
            "sprint_weekend": is_sprint_weekend,
        },
        "sources": [{"session_key": s["session_key"], "name": s.get("session_name")}
                    for s in sources],
        "grid": grid,
        "grid_source": grid_source.get("session_name"),
        "deg_curves": curves_to_dict(curves),
        "trade": _trade_table(curves),
        "strategies": strategies,
        "undercut": undercut,
        "stop_decision": stop_decision,
        "strategy_win_rates": strategy_win_rates,
        "pit_loss": pit_loss,
        "pit_loss_source": "sprint_measured" if sprint_key else "circuit_measured",
        "pit_loss_n": pit_loss_n,
        "sc_probability": sc_prob,
        "long_run_pace": pace_rows,
        # Sessions whose laps/stints/drivers fetch failed (almost always an
        # OpenF1 429) and got silently dropped from long_run_pace/team_pace
        # -- surfaced rather than left invisible, since a rate-limited call
        # otherwise produces a worse-informed pace order with no visible
        # difference from a clean one. None when nothing failed.
        "pace_data_incomplete": pace_fetch_failures or None,
        "team_pace": _team_pace(pace_rows, grid, field_baseline),
        "quali_sim_pace": quali_sim_rows,
        # Same transparency pattern as pace_data_incomplete above, kept as a
        # separate field since quali-sim pace reads a different set of
        # sessions/stints (hotlaps, not long runs) and can fail independently.
        "quali_sim_data_incomplete": quali_sim_fetch_failures or None,
        "quali_team_pace": _team_pace(quali_sim_rows, grid, quali_sim_field_baseline),
        "long_run_tables": _long_run_tables(sources, curves),
        "quali_sectors": sectors,
        "projection": projection,
        "doors": doors,
        "overtaking": overtaking,
        "championship": championship,
        "weather_outlook": _weather_outlook(sources, circuit,
                                            race_datetime=race.get("date_start") if race else None),
        "recovery_prior": recovery_prior,
        "weather_latest": get_weather_summary(sources[-1]["session_key"], HIST_TTL),
        "inventory": inventory_summary,
        "resurfacing_caveat": resurfacing_caveat(circuit, meta.get("year")),
        "unknowns": [
            {"name": "true race-fuel deg", "watch": "first Soft/Medium runner's fade after ~10 laps vs the practice deg rate"},
            {"name": "Hard fresh pace", "watch": "first Hard runner's opening 3 flying laps set the real offset"},
            {"name": "Safety Car timing", "watch": f"a stop under SC costs roughly half the {pit_loss}s green-flag loss"},
        ],
    }


def _prerace_cache_path(meeting_key: int) -> str:
    return os.path.join(BRIEFING_DIR, f"prerace_{meeting_key}.json")


# How long to keep serving a cached data-only briefing (no narrative) before
# trying the LLM call again. Without this, a narrative failure (e.g. the
# Anthropic account being out of credit) was never cached at all — every
# single request re-ran the full pipeline AND re-attempted the doomed LLM
# call, turning a should-be-instant cache hit into a ~50s wait, repeatedly,
# for as long as the underlying failure lasted. Caching the failure means
# repeat requests get the data pack fast; retrying after a cooldown (rather
# than never) means it recovers on its own once the underlying issue clears,
# with no manual regenerate=true call needed.
NARRATIVE_RETRY_COOLDOWN_S = 600

# OpenF1 can still be backfilling a session's stint/lap data for a few
# minutes after it reports `date_end` (same window `data.live._ttl_for_session`
# already gives a 300s settle period before trusting a session as fully
# historical). A prerace pack built inside that window off the latest source
# session can freeze an incomplete snapshot *forever*: once Qualifying is a
# race's last source (the race itself is excluded from `sources`),
# `source_keys` never changes again before the race actually runs, so
# nothing was ever forcing a later rebuild. Confirmed directly against real
# Qatar 2026 data, 2026-11-29: a pack generated seconds after Qualifying
# ended showed RUS holding SOFT new=3/used=1 for the race; re-running the
# IDENTICAL computation later (same code, same session, but OpenF1's own
# backfill now complete) gave SOFT used=4/new=0 -- a materially different
# answer, and the one that actually matched an independent tyre-availability
# reference the user compared against. The pack's `generated_at` timestamp
# was identical across requests made hours apart, proving the stale build
# was never getting superseded. See CLAUDE.md 2026-11-29.
PACK_SETTLE_S = 300


def _latest_session_end(sources: list[dict]) -> datetime | None:
    ends = []
    for s in sources:
        end_str = s.get("date_end")
        if not end_str:
            continue
        try:
            end_dt = datetime.fromisoformat(end_str)
            if end_dt.tzinfo is None:
                end_dt = end_dt.replace(tzinfo=timezone.utc)
            ends.append(end_dt)
        except Exception:
            continue
    return max(ends) if ends else None


def get_prerace_briefing(meeting_key: int, total_laps: int | None = None,
                         regenerate: bool = False) -> dict:
    path = _prerace_cache_path(meeting_key)
    # Cheap freshness check first: which sessions is a from-scratch build for
    # this meeting keyed on right now. Only if that misses do we pay for the
    # full pipeline (strategy search + Monte Carlo projection + door cards)
    # below — a cache hit used to run all of that just to throw it away.
    sources = _prerace_sources(meeting_key)
    source_keys = [s["session_key"] for s in sources]
    # The narrative is framed as a "race-morning" briefing and leans on the
    # real grid throughout (championship doors, who's defending what track
    # position) -- before Qualifying completes, `grid` is only a provisional
    # practice-lap-time order (see build_prerace_data), so a narrative
    # written off it would be narrating a grid that's about to change. That
    # made every one of FP1/FP2/FP3 completing trigger its own full LLM call
    # for a narrative that was often stale again within the hour -- up to 4
    # regenerations a weekend before the race even ran. Gating narrative
    # generation on the real grid existing cuts that to 1 (plus 1 post-race),
    # with no loss of quality: nothing before quali was being read as final
    # anyway. The data pack itself (team_pace, long_run_pace, strategies)
    # still rebuilds fresh after every session, same as before -- only the
    # narrative call is held back. See CLAUDE.md 2026-11-22.
    quali_done = _real_qualifying_session(sources) is not None

    cached = None
    if not regenerate and os.path.exists(path):
        with open(path) as f:
            cached = json.load(f)

    # regenerate when a new session completed OR the pack shape changed
    same_shape = bool(cached) and (cached.get("source_keys") == source_keys
                                    and cached.get("pack_version") == PACK_VERSION)

    # See PACK_SETTLE_S: a pack is untrustworthy, regardless of same_shape,
    # if either (a) we're still inside OpenF1's settle window for the latest
    # source session right now, or (b) the CACHED pack's own `generated_at`
    # was itself captured inside that window for that session -- i.e. an
    # earlier request already got caught by case (a) and the resulting
    # snapshot was never corrected since. Case (b) is what makes this
    # self-healing: the next request past the settle window forces exactly
    # one corrective rebuild, after which its own `generated_at` is safely
    # past the window and this stops firing.
    last_source_end = _latest_session_end(sources)
    needs_fresh_data = False
    if last_source_end is not None:
        now = datetime.now(timezone.utc)
        if (now - last_source_end).total_seconds() < PACK_SETTLE_S:
            needs_fresh_data = True
        elif same_shape:
            try:
                gen_at = datetime.fromisoformat(cached["generated_at"])
                if (gen_at - last_source_end).total_seconds() < PACK_SETTLE_S:
                    needs_fresh_data = True
            except Exception:
                pass

    if same_shape and not needs_fresh_data:
        if cached.get("narrative"):
            return cached
        if not quali_done:
            # Practice-only so far, same sessions as last time -- nothing
            # changed that would make attempting a narrative worthwhile.
            return cached
        if cached.get("narrative_failed_at"):
            failed_at = datetime.fromisoformat(cached["narrative_failed_at"])
            age_s = (datetime.now(timezone.utc) - failed_at).total_seconds()
            if age_s < NARRATIVE_RETRY_COOLDOWN_S:
                return cached

    pack = build_prerace_data(meeting_key, total_laps)
    # A freshness-only rebuild (same sessions, just re-reading OpenF1 now
    # that it's had time to settle) reuses an already-successful narrative
    # rather than re-triggering the LLM call purely because the underlying
    # data needed a refresh -- the narrative's own prose doesn't meaningfully
    # change over a few backfilled laps.
    narrative = cached.get("narrative") if (same_shape and needs_fresh_data and cached) else None
    if quali_done and not narrative:
        narrative = generate_structured_narrative(
            pack, PRERACE_SYSTEM, PRERACE_SCHEMA,
            "Write the race-morning strategy briefing for this data pack.")

    briefing = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pack_version": PACK_VERSION,
        "source_keys": source_keys,
        "narrative": narrative,
        "data": pack,
    }
    if quali_done and not narrative:
        briefing["narrative_failed_at"] = briefing["generated_at"]
    with open(path, "w") as f:
        json.dump(briefing, f)
    return briefing
