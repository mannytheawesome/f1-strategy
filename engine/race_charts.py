"""
Race-chart datasets reconstructed from public lap timing — the data behind the
RSS-style briefing graphs:

  race_trace          — each driver's gap to the leader over the whole race (#5)
  median_lap_reference — every driver's raw lap time vs one reference driver's
                         own median clean lap (editorial-redesign phase B,
                         2026-12-17) — the single most load-bearing visual in
                         professional strategy writing (Ruth Buscombe's own
                         term for it), and this project had nothing equivalent
                         before. Deliberately NOT the same thing as race_trace:
                         that's cumulative gap (a track-position question);
                         this is raw per-lap pace (a "who's actually quick
                         right now" question).
  classify_overtakes   — real on-track passes this race, classified by
                         mechanism (restart / tyre-age-offset / pace-gap /
                         DRS-power), not just counted (editorial-redesign
                         phase C, 2026-12-17).
  rejoin_map    — how many cars the leader would rejoin behind if they pit on
                  lap L (the "rejoin trap") (#4a)
  lapping_tax   — the time the leader bleeds in backmarker traffic, per lap (#4b)
  decision_page — the measured deg rates, the pit window, and the compound
                  rules on one panel (#3)

All of this is DERIVED from lap/stint data already fetched for the debrief; none
of it feeds the prediction engine, so it can't move the backtest.
"""

import statistics

DRY = ["SOFT", "MEDIUM", "HARD"]


def _cum_race_time(all_laps: list[dict], total_laps: int) -> dict[int, dict[int, float]]:
    """Cumulative race time per driver per lap, from lap_duration.

    A missing or implausible lap time is filled with the field's median for that
    lap number so a single dropout doesn't break a driver's whole trace. Returns
    {driver_number: {lap_number: cumulative_seconds}}.
    """
    # Field median duration per lap number (for gap-filling).
    per_lap: dict[int, list[float]] = {}
    for l in all_laps:
        t = l.get("lap_duration")
        if t is not None and 30 < t < 300:
            per_lap.setdefault(l["lap_number"], []).append(t)
    lap_median = {ln: statistics.median(v) for ln, v in per_lap.items() if v}
    field_median = statistics.median(lap_median.values()) if lap_median else 90.0

    laps_by_driver: dict[int, dict[int, float]] = {}
    for l in all_laps:
        laps_by_driver.setdefault(l["driver_number"], {})[l["lap_number"]] = l.get("lap_duration")

    out: dict[int, dict[int, float]] = {}
    for num, laps in laps_by_driver.items():
        last = max(laps)
        cum = 0.0
        series: dict[int, float] = {}
        for ln in range(1, last + 1):
            t = laps.get(ln)
            if t is None or not (30 < t < 300):
                t = lap_median.get(ln, field_median)
            cum += t
            series[ln] = round(cum, 3)
        out[num] = series
    return out


def _compound_at(stints: list[dict], lap: int) -> str:
    for s in stints:
        lo = s.get("lap_start") or 1
        hi = s.get("lap_end") or 9999
        if lo <= lap <= hi:
            return (s.get("compound") or "UNKNOWN").upper()
    return "UNKNOWN"


def race_trace(all_laps: list[dict], stints_by_driver: dict[int, list[dict]],
               acronyms: dict[int, str], total_laps: int,
               team_colours: dict[int, str] | None = None) -> dict:
    """Per-driver gap-to-leader (seconds) at the end of each lap. Positive = that
    driver is behind the lap leader on cumulative time. Each point carries the
    driver's compound so the trace can be coloured by stint; each driver carries
    their team colour so the whole field can be drawn, not just the leaders."""
    team_colours = team_colours or {}
    cum = _cum_race_time(all_laps, total_laps)
    # Leader cumulative time at each lap = the minimum among drivers present.
    leader_time: dict[int, float] = {}
    for ln in range(1, total_laps + 1):
        present = [c[ln] for c in cum.values() if ln in c]
        if present:
            leader_time[ln] = min(present)

    drivers = []
    for num, series in cum.items():
        stints = stints_by_driver.get(num, [])
        points = [
            {"lap": ln,
             "gap": round(series[ln] - leader_time[ln], 2),
             "compound": _compound_at(stints, ln)}
            for ln in sorted(series) if ln in leader_time
        ]
        if len(points) < 2:
            continue
        drivers.append({
            "driver_number": num,
            "acronym": acronyms.get(num, str(num)),
            "team_colour": team_colours.get(num),
            "final_gap": points[-1]["gap"],
            "laps_completed": points[-1]["lap"],
            "points": points,
        })
    # Order by who finished ahead (most laps, then smallest final gap).
    drivers.sort(key=lambda d: (-d["laps_completed"], d["final_gap"]))
    return {"total_laps": total_laps, "drivers": drivers}


# A lap this far outside plausible racing pace is a red flag, retirement, or
# data glitch, not a genuine clean or dirty-air lap -- same bound
# _cum_race_time already uses for gap-filling.
_PLAUSIBLE_LAP_BOUNDS = (30, 300)


def median_lap_reference(all_laps: list[dict], stints_by_driver: dict[int, list[dict]],
                         acronyms: dict[int, str], total_laps: int,
                         team_colours: dict[int, str] | None = None) -> dict | None:
    """Every driver's raw lap time plotted against one reference driver's own
    median clean lap: a positive delta (drawn ABOVE the zero baseline) means
    that driver was faster than the reference's typical pace THAT LAP, a
    negative delta (below) means slower.

    The reference driver is the race's own de-facto winner — most laps
    completed, smallest cumulative time among those — the same convention
    CLAUDE.md documents for the strategy generator ("the one who completed
    the most laps", not the lap-1 leader), not a flat field-wide average: a
    single, named, familiar line everyone else reads against, the way
    Buscombe's own reference-lap charts do.

    A pit in/out lap is excluded from EVERY driver's own series (including
    the reference's own median) — one pit-loss spike would otherwise dwarf
    the whole chart's y-scale, the same reasoning `lapping_tax` already
    applies to backmarker detection. SC/VSC laps are deliberately NOT
    excluded: a real neutralisation dip is part of the honest pace picture,
    not noise to hide, the same stance `race_trace` already takes by not
    special-casing pit stops out of its own cumulative trace.

    Returns None if the reference driver has too few clean laps to produce
    a meaningful median (an aborted or red-flag-shortened race)."""
    team_colours = team_colours or {}
    lo, hi = _PLAUSIBLE_LAP_BOUNDS
    laps_by_driver: dict[int, dict[int, dict]] = {}
    for l in all_laps:
        laps_by_driver.setdefault(l["driver_number"], {})[l["lap_number"]] = l

    cum = _cum_race_time(all_laps, total_laps)
    if not cum:
        return None
    laps_done = {num: max(series) for num, series in cum.items() if series}
    if not laps_done:
        return None
    final_time = {num: cum[num][laps_done[num]] for num in laps_done}
    ref_num = min(laps_done, key=lambda num: (-laps_done[num], final_time[num]))

    ref_clean = [l["lap_duration"] for l in laps_by_driver.get(ref_num, {}).values()
                if l.get("lap_duration") and not l.get("is_pit_out_lap")
                and lo < l["lap_duration"] < hi]
    if len(ref_clean) < 5:
        return None
    ref_median = statistics.median(ref_clean)

    drivers = []
    for num, by_lap in laps_by_driver.items():
        stints = stints_by_driver.get(num, [])
        points = []
        for ln in sorted(by_lap):
            lap = by_lap[ln]
            dur = lap.get("lap_duration")
            if dur is None or lap.get("is_pit_out_lap") or not (lo < dur < hi):
                continue
            points.append({"lap": ln, "delta": round(ref_median - dur, 3),
                          "compound": _compound_at(stints, ln)})
        if len(points) < 2:
            continue
        drivers.append({
            "driver_number": num,
            "acronym": acronyms.get(num, str(num)),
            "team_colour": team_colours.get(num),
            "is_reference": num == ref_num,
            "points": points,
        })
    # Non-reference drivers first (most laps first among them), reference
    # last so its line draws on top of the field when rendered in order.
    drivers.sort(key=lambda d: (d["is_reference"], -laps_done.get(d["driver_number"], 0)))

    return {
        "total_laps": total_laps,
        "reference": {"driver_number": ref_num,
                      "acronym": acronyms.get(ref_num, str(ref_num)),
                      "median_lap_s": round(ref_median, 3),
                      "n_clean_laps": len(ref_clean)},
        "drivers": drivers,
    }


# How many laps' worth of tyre-age gap counts as a genuine "fresher rubber"
# advantage, rather than two cars on similar-age tyres. A judgment call, not
# independently fitted -- no real "which mechanism actually decided this
# pass" ground truth exists to fit it against -- but anchored to the same
# scale this codebase already treats as "a different life stage" elsewhere
# (engine.predictor.DEG_LONGRUN's 8-lap minimum for a trusted long run).
TYRE_AGE_OFFSET_LAPS = 8


def classify_overtakes(all_laps: list[dict], stints_by_driver: dict[int, list[dict]],
                       acronyms: dict[int, str], total_laps: int, circuit: str,
                       team_colours: dict[int, str] | None = None) -> dict:
    """Real on-track passes this race, classified by the mechanism that most
    plausibly decided them -- not just counted. Buscombe's own methodology
    (restated in CLAUDE.md's "Editorial bar" entry): classify overtakes by
    DRS/power pass, pace-gap pass, first-lap/restart, or tyre-age-offset,
    rather than a flat tally. This project already measures the two real
    numbers that classification needs (engine.overtake_calibration's
    circuit-specific 50%-pass pace threshold, and engine.predictor's real SC/
    VSC windows) -- this just finally puts them together.

    A pass is detected the same way engine.overtake_calibration measures the
    pass-threshold itself: two cars adjacent in the running order (by
    cumulative race time, the same proxy race_trace/rejoin_map/lapping_tax
    already use rather than fetching live /intervals) who swap order between
    one lap and the next. Only clean ADJACENT swaps are classified — a lap
    where three or more cars reorder at once (a pile-up, a multi-car
    restart scramble) is genuinely ambiguous about who passed whom and is
    skipped rather than guessed at. Lap 1 is also skipped: a grid-to-lap-1
    swap reflects the start itself, not a measurable on-track pass, and this
    method has no earlier running order to compare lap 1 against.

    Priority when more than one condition applies: a restart-window pass is
    classified as `restart` even if the tyre ages also differ, since the
    restart itself is the more specific, more decisive explanation; then
    `tyre_age_offset`; then whichever side of the real measured pass
    threshold the lap's pace delta falls on."""
    from engine.predictor import detect_sc
    from engine.overtake_delta import pass_threshold_for, pass_threshold_n_for

    team_colours = team_colours or {}
    lo, hi = _PLAUSIBLE_LAP_BOUNDS
    threshold = pass_threshold_for(circuit)
    threshold_n = pass_threshold_n_for(circuit)
    sc_events = detect_sc(all_laps)
    restart_laps = {ln for ev in sc_events for ln in range(ev.start_lap, ev.end_lap + 2)}

    laps_by_driver_lap: dict[tuple, dict] = {}
    for l in all_laps:
        if l.get("lap_duration"):
            laps_by_driver_lap[(l["driver_number"], l["lap_number"])] = l

    stint_map: dict[tuple, dict] = {}
    for num, stints in stints_by_driver.items():
        for s in stints:
            start = s.get("lap_start")
            if not start:
                continue
            end = s.get("lap_end") or 9999
            for ln in range(start, end + 1):
                stint_map[(num, ln)] = s

    def tyre_age(num: int, ln: int) -> int | None:
        s = stint_map.get((num, ln))
        if not s or not s.get("lap_start"):
            return None
        return (s.get("tyre_age_at_start") or 0) + (ln - s["lap_start"])

    cum = _cum_race_time(all_laps, total_laps)
    order_by_lap = {ln: sorted((num for num, c in cum.items() if ln in c), key=lambda num: cum[num][ln])
                    for ln in range(1, total_laps + 1)}

    # Field-wide per-lap median, for the same incident/neutralisation-adjacent
    # filter engine.overtake_calibration._close_pair_samples already applies:
    # a car lifting into its own pit entry (an in-lap, not flagged by
    # is_pit_out_lap the way an out-lap is) can run several seconds off pace
    # with no genuine racing battle involved -- a swap on that lap reflects
    # one car's pit stop, not the other car passing it.
    per_lap_durations: dict[int, list[float]] = {}
    for l in all_laps:
        dur = l.get("lap_duration")
        if dur and lo < dur < hi:
            per_lap_durations.setdefault(l["lap_number"], []).append(dur)
    field_median = {ln: statistics.median(durs) for ln, durs in per_lap_durations.items()}

    events = []
    counts = {"restart": 0, "tyre_age_offset": 0, "pace_gap": 0, "drs_power": 0}
    for ln in range(2, total_laps + 1):
        prev_order, cur_order = order_by_lap.get(ln - 1), order_by_lap.get(ln)
        if not prev_order or not cur_order:
            continue
        cur_rank = {num: i for i, num in enumerate(cur_order)}
        for i in range(len(prev_order) - 1):
            ahead, behind = prev_order[i], prev_order[i + 1]
            # Only a clean, unambiguous swap of this exact pair counts --
            # not "behind moved up somewhere", which could mean a third car
            # was also involved.
            if cur_rank.get(behind, 999) != i or cur_rank.get(ahead, 999) != i + 1:
                continue
            la, lb = laps_by_driver_lap.get((ahead, ln)), laps_by_driver_lap.get((behind, ln))
            if not la or not lb:
                continue
            da, db = la["lap_duration"], lb["lap_duration"]
            if not (lo < da < hi) or not (lo < db < hi):
                continue
            med = field_median.get(ln)
            if med and (da > med * 1.1 or db > med * 1.1):
                continue   # one side's lap is incident/pit-adjacent, not a clean pass

            age_a, age_b = tyre_age(ahead, ln), tyre_age(behind, ln)
            age_gap = (age_a - age_b) if (age_a is not None and age_b is not None) else None
            pace_delta = round(da - db, 3)   # positive: the passing car was faster that lap

            if ln in restart_laps or (ln - 1) in restart_laps:
                mechanism = "restart"
            elif age_gap is not None and age_gap >= TYRE_AGE_OFFSET_LAPS:
                mechanism = "tyre_age_offset"
            elif pace_delta >= threshold:
                mechanism = "pace_gap"
            else:
                mechanism = "drs_power"
            counts[mechanism] += 1

            events.append({
                "lap": ln,
                "winner_number": behind, "winner_acronym": acronyms.get(behind, str(behind)),
                "winner_team_colour": team_colours.get(behind),
                "loser_number": ahead, "loser_acronym": acronyms.get(ahead, str(ahead)),
                "loser_team_colour": team_colours.get(ahead),
                "pace_delta_s": pace_delta, "age_gap_laps": age_gap,
                "mechanism": mechanism,
            })

    return {
        "total_laps": total_laps,
        "circuit": circuit,
        "pass_threshold_s_per_lap": round(threshold, 2),
        "pass_threshold_n": threshold_n,
        "counts": counts,
        "events": events,
    }


def rejoin_map(all_laps: list[dict], pit_loss: float, total_laps: int,
               circuit: str = "", pit_loss_n: int | None = None) -> dict:
    """The "rejoin trap": if the lap leader pits on lap L and loses `pit_loss`
    seconds, how many cars do they rejoin behind? A car is jumped when its
    cumulative time at lap L sits inside (leader_time, leader_time + pit_loss).
    High counts mark the laps where a stop drops you into a DRS train."""
    cum = _cum_race_time(all_laps, total_laps)
    points = []
    for ln in range(1, total_laps + 1):
        times = sorted(c[ln] for c in cum.values() if ln in c)
        if len(times) < 2:
            continue
        leader = times[0]
        rejoin_behind = sum(1 for t in times[1:] if t <= leader + pit_loss)
        points.append({"lap": ln, "rejoin_behind": rejoin_behind})
    # Ignore the opening laps for the headline — the field is bunched at the
    # start, so a "rejoin behind everyone" there isn't a real strategic trap.
    trap_candidates = [p for p in points if p["lap"] >= 6] or points
    worst = max(trap_candidates, key=lambda p: p["rejoin_behind"], default=None)
    worst_lap = worst["lap"] if worst else None
    worst_count = worst["rejoin_behind"] if worst else 0

    # Decision-relevant line, not just a chart: what a rejoin into traffic
    # actually costs, grounded in the real measured pass-threshold for this
    # circuit (engine.overtake_delta — fit from adjacent close-pair passing
    # data, not a guess) rather than a vague "DRS train" caption with no number.
    verdict = None
    if worst_lap and worst_count > 0:
        from engine.overtake_delta import pass_threshold_for, pass_threshold_n_for
        threshold = pass_threshold_for(circuit)
        threshold_n = pass_threshold_n_for(circuit)
        car_word = "car" if worst_count == 1 else "cars"
        verdict = (f"Boxing on lap {worst_lap} rejoins the leader behind "
                  f"{worst_count} {car_word} — enough for a DRS train unless "
                  f"they find {threshold:.2f}s/lap more pace than the cars ahead "
                  f"(n={threshold_n} real matched drivers).")

    return {
        "total_laps": total_laps,
        "pit_loss": round(pit_loss, 2),
        "pit_loss_n": pit_loss_n,
        "points": points,
        "worst_lap": worst_lap,
        "worst_count": worst_count,
        "verdict": verdict,
    }


def lapping_tax(all_laps: list[dict], total_laps: int) -> dict:
    """The leader's "lapping tax": as the leader catches backmarkers, count the
    lapped cars running within the traffic window of the leader each lap and
    price the pace lost. `TAX_PER_CAR_S`/`TRAFFIC_WINDOW_S` are now a real,
    measured snapshot (engine.lapping_tax_calibration/lapping_tax_delta) —
    fit from residuals against each leader's own degradation curve across
    2023-2026, not a guess — but still a statistical average, not a bespoke
    read of this specific race; `measured=False` signals the rare case where
    neither the live calibration nor the bootstrap snapshot found a clean
    signal, and callers should fall back to the old proxy framing."""
    from engine.lapping_tax_delta import tax_per_car_for, traffic_window_for
    TAX_PER_CAR_S, measured, n_samples = tax_per_car_for()
    TRAFFIC_WINDOW_S = traffic_window_for()
    cum = _cum_race_time(all_laps, total_laps)

    points = []
    running_tax = 0.0
    for ln in range(1, total_laps + 1):
        present = {num: c[ln] for num, c in cum.items() if ln in c}
        if len(present) < 2:
            continue
        leader_num = min(present, key=present.get)
        leader_t = present[leader_num]
        # Cars a full lap or more down that this lap have completed fewer laps
        # but sit just ahead of the leader on the road (within the window).
        laps_done = {num: max(c) for num, c in cum.items()}
        in_traffic = 0
        for num, t in present.items():
            if num == leader_num:
                continue
            behind_on_laps = laps_done[leader_num] - (ln)  # not used directly
            # "About to be lapped": car has completed fewer laps overall and is
            # within the traffic window ahead on corrected time.
            if laps_done[num] < laps_done[leader_num] and 0 < t - leader_t <= TRAFFIC_WINDOW_S:
                in_traffic += 1
        running_tax += in_traffic * TAX_PER_CAR_S
        points.append({"lap": ln, "cars_in_traffic": in_traffic,
                       "cumulative_tax_s": round(running_tax, 1)})
    return {
        "total_laps": total_laps,
        "measured": measured,
        "tax_per_car_s": TAX_PER_CAR_S,
        "n_samples": n_samples,
        "total_tax_s": round(running_tax, 1),
        "points": points,
    }


def decision_page(curves: dict, pit_loss: float, total_laps: int,
                  field_baseline: float, window: dict | None = None,
                  pit_loss_n: int | None = None) -> dict:
    """The 'whole decision on one page': measured degradation per compound, the
    pit window, and the F1 compound rules — assembled from data that already
    exists. `curves` is a dict of compound -> object with .deg_rate/.baseline."""
    compounds = []
    for c in DRY:
        cur = curves.get(c)
        deg = getattr(cur, "deg_rate", None) if cur else None
        base = getattr(cur, "baseline", None) if cur else None
        compounds.append({
            "compound": c,
            "deg_rate": round(deg, 4) if deg else None,
            "baseline": round(base, 3) if base else None,
            "measured": bool(deg),
        })
    measured = [x for x in compounds if x["deg_rate"]]
    softest = min(measured, key=lambda x: x["deg_rate"]) if measured else None
    pit_loss_rule = ("A stop costs about %.0fs on track (n=%d real stops)." % (pit_loss, pit_loss_n)
                     if pit_loss_n else "A stop costs about %.0fs on track." % pit_loss)
    return {
        "total_laps": total_laps,
        "pit_loss": round(pit_loss, 2),
        "pit_loss_n": pit_loss_n,
        "field_baseline": round(field_baseline, 3),
        "compounds": compounds,
        "window": window,   # {"earliest": lap, "latest": lap} or None
        "rules": [
            "Must use at least two different dry compounds.",
            pit_loss_rule,
            ("Lowest measured deg: %s at %.3f s/lap." %
             (softest["compound"], softest["deg_rate"])) if softest else
            "Degradation not yet measurable from the data.",
        ],
    }
