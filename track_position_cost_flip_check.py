"""
Follow-up to stop_count_agreement.py's flagged concern (2026-12-17):
that script's simplified, UNCONSTRAINED stop-count search suggested
`_track_position_cost` measurably hurts calendar-wide stop-count accuracy.
This script checks the claim against the REAL, authoritative pipeline
(`engine.prerace.build_prerace_data`, with its real tyre-stock
constraints) instead of a proxy -- the direct, decisive test: for a real
race, does zeroing out `_track_position_cost` ever change which strategy
is actually shown as #1?

Method: for a real meeting_key, call `build_prerace_data` twice -- once
normally, once with `engine.prerace._track_position_cost` monkeypatched
to return 0 -- and compare `strategies[0]["stops"]` (the #1-ranked
candidate) between the two runs.

RESULT, run 2026-12-18 against 32 real meetings (street circuits Monaco/
Singapore/Baku/Jeddah/Las Vegas and a normal-circuit sample Sakhir/
Melbourne/Hungaroring/Monza/Suzuka, spanning 2023-2026; Jeddah 2026 was
the one failure even after retries -- an OpenF1 429 that didn't clear,
31 succeeded):

  1/31 flipped the #1 recommendation.

The one flip (Sakhir 2023) is a near-perfect pace tie -- WITH the cost,
the top two candidates are both 1-stops tied at an identical 0.0s pace
delta; WITHOUT it, a 2-stop edges a 1-stop by a hair. This is exactly
the situation `_track_position_cost` was designed for (break a genuine
pace tie toward the more conservative plan, the way a real strategist
would) -- not a case of it overriding a clear pace-only answer.

CONCLUSION, superseding stop_count_agreement.py's flagged concern: in
real production use, `_track_position_cost` is overwhelmingly cosmetic
(it changes the displayed GAP for lower-ranked candidates, demoting
2-stops further down the board) and essentially never changes the
actual #1 recommendation -- the one time it did, it did something
sensible. stop_count_agreement.py's earlier "measurably worse" reading
came from a real methodological gap in that script, not a real
production problem: its unconstrained search (no tyre-stock limits)
produces much closer, more frequent pace-only ties between stop counts
than the real, tyre-constrained pipeline does (confirmed directly for
Monaco 2026: the proxy script found 2-stop pace-only FASTER by 4.89s,
while the real pipeline -- which restricts which compounds a car can
still fit -- found 1-stop clearly ahead), so the proxy's "flips" were
largely artifacts of ties that don't actually exist once tyre stock is
accounted for. NO CODE CHANGE -- `_track_position_cost` stays as-is.
"""
import sys
import time

import os
REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO_ROOT)

import engine.prerace as prerace

# A representative, genuinely diverse real sample: every classic street
# circuit (the term's own original motivation) across all 4 cached
# seasons, plus a normal-circuit sample across the same span.
MEETINGS = [
    (2023, 1210, "Monte Carlo"), (2024, 1236, "Monte Carlo"), (2025, 1261, "Monte Carlo"), (2026, 1286, "Monte Carlo"),
    (2023, 1219, "Singapore"), (2024, 1246, "Singapore"), (2025, 1270, "Singapore"), (2026, 1296, "Singapore"),
    (2023, 1207, "Baku"), (2024, 1245, "Baku"), (2025, 1269, "Baku"), (2026, 1295, "Baku"),
    (2023, 1142, "Jeddah"), (2024, 1230, "Jeddah"), (2025, 1258, "Jeddah"), (2026, 1283, "Jeddah"),
    (2023, 1225, "Las Vegas"), (2024, 1250, "Las Vegas"), (2025, 1274, "Las Vegas"), (2026, 1300, "Las Vegas"),
    (2023, 1141, "Sakhir"), (2024, 1231, "Melbourne"), (2025, 1266, "Hungaroring"), (2026, 1293, "Monza"),
    (2023, 1218, "Monza"), (2024, 1244, "Monza"), (2025, 1268, "Monza"), (2026, 1291, "Hungaroring"),
    (2023, 1220, "Suzuka"), (2024, 1232, "Suzuka"), (2025, 1256, "Suzuka"), (2026, 1281, "Suzuka"),
]


def real_top(meeting_key):
    data = prerace.build_prerace_data(meeting_key)
    return [(s["stops"], round(s.get("time_delta", 0), 1), s.get("track_position_cost_s", 0))
           for s in data["strategies"][:5]]


def main():
    orig = prerace._track_position_cost
    flips, done = 0, 0
    for year, mk, circuit in MEETINGS:
        for attempt in range(4):
            try:
                with_cost = real_top(mk)
                prerace._track_position_cost = lambda stops, circuit, pit_loss: 0.0
                without_cost = real_top(mk)
                prerace._track_position_cost = orig
                break
            except Exception as e:
                prerace._track_position_cost = orig
                if attempt == 3:
                    print(f"  {circuit} {year} (mk={mk}): FAILED after retries: {e}")
                    with_cost = without_cost = None
                else:
                    time.sleep(15)
        if with_cost is None:
            continue
        done += 1
        top_with = with_cost[0][0] if with_cost else None
        top_without = without_cost[0][0] if without_cost else None
        flip = top_with != top_without
        flips += flip
        marker = "  <-- FLIP" if flip else ""
        print(f"  {circuit:14s} {year}  with={top_with} without={top_without}"
             f"  with_seq={with_cost}  without_seq={without_cost}{marker}")

    print()
    print(f"--- {flips}/{done} flipped the #1 recommendation (of {len(MEETINGS)} attempted) ---")


if __name__ == "__main__":
    main()
