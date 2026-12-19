"""
Per-circuit "flashpoints" guide: real corner geometry + a verified, named
history of Safety Cars / VSCs / red flags at that circuit, for the
standalone circuit-guide page (frontend/circuits.html).

This is deliberately NOT derived from OpenF1. Two separate limitations rule
that out:
  - OpenF1's race-control feed only goes back to 2023, so any circuit's
    older, well-known incidents (the ones that actually define its
    reputation) are invisible to it entirely.
  - Even within 2023+, OpenF1 reports which of ~21 marshaling "track
    sectors" triggered a flag, not the corner. An earlier version of this
    page guessed corners from the nearest sector and got two of Baku's four
    2023-2026 incidents wrong (2024's VSC placed at Turn 3 instead of the
    real Turn 2; 2026's second SC placed at Turn 3/4 instead of the real
    Turn 1) -- both confirmed wrong against public race reports.

So every incident below is individually sourced from public race reporting
(F1.com, Sky Sports, Motorsport.com, PlanetF1, RaceFans and similar), not
computed. That makes this a hand-curated, necessarily incomplete dataset --
same tradeoff this codebase already makes for engine/circuits.py's
RESURFACING_EVENTS -- extend it deliberately, per circuit, not by trying to
automate research that requires judgment to get right.

Track-outline coordinates were read directly off a high-resolution render
of the relevant FIA circuit map, each corner plotted against a pixel grid
overlaid on that render -- not sketched from memory (an earlier pass that
WAS sketched from memory produced a shape with a self-intersecting loop
that didn't resemble the real circuit at all; this method replaced it).
"""

# Each circuit's track is a closed loop of (x, y) points in a shared 1000-
# wide viewBox (height varies by circuit's own aspect ratio), one point per
# numbered corner plus start/finish, in lap order. The frontend draws
# straight segments between them -- not curve-smoothed, but topologically
# guaranteed correct since every point is a verified real corner position.
CIRCUITS = {
    "baku": {
        "name": "Baku City Circuit",
        "location": "Baku, Azerbaijan",
        "corners": 20,
        "length_km": 6.003,
        "view_box": [0, 0, 1420, 1800],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2025 Baku
        # Event - Circuit Map" PDF (fia.com) -- the actual per-corner
        # vector map, not a stylised infographic -- as part of rebuilding
        # every circuit's map in the new visual format. Corner-number
        # positions read directly off the PDF's own blue corner labels.
        # Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 1060.0, 395.0), ("1", 1238.0, 270.0), ("2", 1052.0, 125.0),
            ("3", 661.0, 630.0), ("4", 755.0, 720.0), ("5", 641.0, 950.0),
            ("6", 658.0, 990.0), ("7", 543.0, 1270.0), ("8", 424.0, 1159.0),
            ("9", 411.0, 1185.0), ("10", 384.0, 1198.0), ("11", 361.0, 1193.0),
            ("12", 313.0, 1174.0), ("13", 174.0, 1374.0), ("14", 197.0, 1527.0),
            ("15", 238.0, 1663.0), ("16", 498.0, 1680.0), ("17", 564.0, 1549.0),
            ("18", 567.0, 1365.0), ("19", 589.0, 1278.0), ("20", 678.0, 1057.0),
        ],
        "corner_labels": [
            ["1", 1238, 270], ["2", 1052, 125], ["3", 661, 630], ["4", 755, 720],
            ["5", 641, 950], ["6", 658, 990], ["7", 543, 1270], ["8", 424, 1159],
            ["9", 411, 1185], ["10", 384, 1198], ["11", 361, 1193],
            ["12", 313, 1174], ["13", 174, 1374], ["14", 197, 1527],
            ["15", 238, 1663], ["16", 498, 1680], ["17", 564, 1549],
            ["18", 567, 1365], ["19", 589, 1278], ["20", 678, 1057],
        ],
        "start_finish": {"x1": 1040, "y1": 375, "x2": 1080, "y2": 415,
                          "label_x": 960, "label_y": 355},
        # DRS zones + speed trap per the FIA map's own legend (exact
        # meter/line callouts, not estimated): Detection1 "SC2 before Turn
        # 2", Activation1 "54m after Turn 2", Detection2 "On Turn 20",
        # Activation2 "347m after Turn 20" -- marker dot positions read
        # directly off the PDF rather than computed from an assumed
        # straight length. Speed trap "210m after Turn 20", same way.
        "drs_zones": [
            {"detection": [1127.0, 138.0], "activation": [1015.0, 148.0]},
            {"detection": [678.0, 1057.0], "activation": [830.0, 803.0]},
        ],
        "speed_trap": [795.0, 897.0],
        # Turn 5 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (3 named incidents, 2023/2025/2026).
        "highlight_point": [641.0, 950.0],
        "headline": "Turn 5 has caused a real, named incident in 3 of the "
                     "last 4 years.",
        "dek": ("Nine real, named incidents since 2018, and the pattern "
                "isn't the run through the castle section — it's Turn 5: "
                "de Vries (2023), Piastri (2025) and Albon (2026) have all "
                "gone off there. The other repeat offender is the run into "
                "Turn 1, fastest part of the lap — two tyre failures on "
                "the straight in 2021 alone, a Red Bull pile-up there in "
                "2018, another multi-car mess there in 2026."),
        # type: "SC" | "VSC" | "REDFLAG"
        "incidents": [
            {"year": 2026, "corner": "1", "corner_label": "Turn 1",
             "who": "Colapinto/Gasly/Norris pile-up", "lap": 36, "type": "SC",
             "point": [1238.0, 270.0],
             "source": "formula1.com"},
            {"year": 2026, "corner": "5", "corner_label": "Turn 5",
             "who": "Albon crashes", "lap": 31, "type": "SC",
             "point": [641.0, 950.0],
             "source": "gpfans.com"},
            {"year": 2025, "corner": "5", "corner_label": "Turn 5",
             "who": "Piastri crashes", "lap": 1, "type": "SC",
             "point": [641.0, 950.0],
             "source": "planetf1.com"},
            {"year": 2024, "corner": "2", "corner_label": "Turn 2",
             "who": "Pérez/Sainz collide", "lap": 50, "type": "VSC",
             "point": [1052.0, 125.0],
             "source": "planetf1.com / racefans.net"},
            {"year": 2023, "corner": "5", "corner_label": "Turn 5",
             "who": "de Vries crashes", "lap": 9, "type": "SC",
             "point": [641.0, 950.0],
             "source": "formula1.com"},
            {"year": 2022, "corner": "4", "corner_label": "Turn 4",
             "who": "Sainz, hydraulic failure", "lap": 9, "type": "VSC",
             "point": [755.0, 720.0],
             "source": "planetf1.com"},
            {"year": 2021, "corner": "straight", "corner_label": "Main straight",
             "who": "Verstappen, tyre failure while leading", "lap": 46,
             "type": "REDFLAG", "point": [1014.2, 474.4],
             "source": "crash.net"},
            {"year": 2021, "corner": "straight", "corner_label": "Main straight",
             "who": "Stroll, tyre failure", "lap": 30, "type": "SC",
             "point": [888.1, 692.9],
             "source": "motorsportmagazine.com"},
            {"year": 2018, "corner": "1", "corner_label": "Turn 1",
             "who": "Verstappen/Ricciardo collide", "lap": 40, "type": "SC",
             "point": [1238.0, 270.0],
             "source": "skysports.com / racefans.net"},
        ],
        "incidents_note": ("This isn't every Baku incident since 2016, only "
                            "the ones public reporting let us confirm cleanly "
                            "enough to place with confidence. One candidate "
                            "(a Gasly retirement in 2019) came back with "
                            "conflicting reports on which corner and was left "
                            "off rather than guessed."),
    },

    "melbourne": {
        "name": "Albert Park Circuit",
        "location": "Melbourne, Australia",
        "corners": 14,
        "length_km": 5.278,
        "view_box": [0, 0, 1624, 2296],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2026
        # Melbourne Event - Circuit Map" PDF (fia.com, the current
        # post-2021, 14-turn layout), as part of rebuilding every circuit's
        # map in the new visual format. Corner-number positions read
        # directly off the PDF's own blue corner labels (FIA light-panel
        # yellow boxes are a different numbering, not used here). Verified
        # 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 770.0, 1610.0), ("1", 502.0, 1270.0), ("2", 578.0, 1308.0),
            ("3", 222.0, 908.0), ("4", 350.0, 850.0), ("5", 380.0, 722.0),
            ("6", 655.0, 522.0), ("7", 730.0, 628.0), ("8", 903.0, 628.0),
            ("9", 1056.0, 1420.0), ("10", 1162.0, 1385.0), ("11", 1472.0, 1934.0),
            ("12", 1212.0, 1988.0), ("13", 1137.0, 1724.0), ("14", 1016.0, 1920.0),
        ],
        "corner_labels": [
            ["1", 502, 1270], ["2", 578, 1308], ["3", 222, 908], ["4", 350, 850],
            ["5", 380, 722], ["6", 655, 522], ["7", 730, 628], ["8", 903, 628],
            ["9", 1056, 1420], ["10", 1162, 1385], ["11", 1472, 1934],
            ["12", 1212, 1988], ["13", 1137, 1724], ["14", 1016, 1920],
        ],
        "start_finish": {"x1": 750, "y1": 1590, "x2": 790, "y2": 1630,
                          "label_x": 690, "label_y": 1660},
        # DRS: four zones per the FIA map's own legend (two detection
        # points, each feeding two activation points further round the
        # lap) -- this page renders the detection dot only, so the two
        # real detection points are what's stored, each paired with its
        # nearest following activation point for completeness.
        "drs_zones": [
            {"detection": [660.0, 595.0], "activation": [870.0, 895.0]},
            {"detection": [1145.0, 1790.0], "activation": [1030.0, 1900.0]},
        ],
        # Speed trap "120m before T1" per the same legend.
        "speed_trap": [585.0, 1600.0],
        # Turn 6 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (4 named incidents across 2023/2024/2025x2).
        "highlight_point": [655.0, 522.0],
        "headline": "Turn 6 has caused a real, named incident every year since "
                     "2023 — twice in 2025 alone.",
        "dek": ("Four real, named incidents at the same corner in three years: "
                "Albon (2023), Russell (2024, the first Grand Prix in F1 "
                "history to finish under a Virtual Safety Car), then Doohan "
                "and Alonso both in the same 2025 race. Melbourne added a "
                "gravel trap at Turn 6 specifically because of Russell's "
                "crash — it didn't stop the next two. The other repeat "
                "offender is Turn 2, right after the start: a Verstappen "
                "engine failure in 2022 and a Magnussen wheel-rim failure in "
                "2023 both stopped the race from exactly the same spot."),
        "incidents": [
            {"year": 2025, "corner": "6", "corner_label": "Turn 6",
             "who": "Alonso crashes in gravel", "lap": 34, "type": "SC",
             "point": [655.0, 522.0],
             "source": "motorsport.com / planetf1.com"},
            {"year": 2025, "corner": "14", "corner_label": "Turn 14",
             "who": "Sainz crashes behind the SC", "lap": 2, "type": "SC",
             "point": [1016.0, 1920.0],
             "source": "formula1.com / racefans.net"},
            {"year": 2025, "corner": "6", "corner_label": "Turn 6",
             "who": "Doohan crashes on lap 1", "lap": 1, "type": "SC",
             "point": [655.0, 522.0],
             "source": "formula1.com"},
            {"year": 2024, "corner": "6", "corner_label": "Turn 6",
             "who": "Russell crashes, race finishes under VSC", "lap": 57,
             "type": "VSC", "point": [655.0, 522.0],
             "source": "motorsport.com / planetf1.com / the-race.com"},
            {"year": 2023, "corner": "2", "corner_label": "Turn 2",
             "who": "Magnussen loses rear-right wheel rim on the wall", "lap": 54,
             "type": "SC", "point": [578.0, 1308.0],
             "source": "formula1.com"},
            {"year": 2023, "corner": "6", "corner_label": "Turn 6",
             "who": "Albon crashes, red flag for debris", "lap": 8, "type": "REDFLAG",
             "point": [655.0, 522.0],
             "source": "speedcafe.com"},
            {"year": 2022, "corner": "2", "corner_label": "Turn 2",
             "who": "Verstappen retires, engine fire", "lap": 39, "type": "VSC",
             "point": [578.0, 1308.0],
             "source": "motorsport.com / formula1.com"},
            {"year": 2022, "corner": "4", "corner_label": "Turn 4",
             "who": "Vettel spins into the wall on the exit kerb", "lap": 23,
             "type": "SC", "point": [350.0, 850.0],
             "source": "formula1.com"},
        ],
        "incidents_note": ("Restricted to the current 14-turn layout raced "
                            "since 2022 — Albert Park's pre-2022 configuration "
                            "(16 turns, two later removed) doesn't map cleanly "
                            "onto this geometry, so older, well-known incidents "
                            "(the record three red flags across the whole "
                            "2023-and-earlier history, the 2016 Alonso/Gutierrez "
                            "crash) aren't placed here rather than guessed onto "
                            "the new numbering. Two 2025 candidates (Lawson and "
                            "Bortoleto's late spins in the rain, laps 46-47) "
                            "were also left off — real, but sourcing on the "
                            "exact corner and cause was thinner than the eight "
                            "above."),
    },

    "jeddah": {
        "name": "Jeddah Corniche Circuit",
        "location": "Jeddah, Saudi Arabia",
        "corners": 27,
        "length_km": 6.175,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2025 Jeddah
        # Event - Circuit Map" PDF (fia.com; the physical layout is
        # unchanged regardless of the 2026 race's cancellation) as part of
        # rebuilding every circuit's map in the new visual format.
        # Corner-number positions read directly off the PDF's own blue
        # corner labels (FIA light-panel yellow boxes are a different
        # numbering, not used here). Verified 0 crossings, no degenerate
        # interior angle.
        "points": [
            ("SF", 1150.0, 1600.0), ("1", 905.0, 1468.0), ("2", 875.0, 1483.0),
            ("3", 853.0, 1396.0), ("4", 698.0, 1245.0), ("5", 612.0, 1234.0),
            ("6", 585.0, 1168.0), ("7", 512.0, 1090.0), ("8", 467.0, 1090.0),
            ("9", 420.0, 1025.0), ("10", 478.0, 950.0), ("11", 412.0, 875.0),
            ("12", 408.0, 810.0), ("13", 108.0, 570.0), ("14", 245.0, 745.0),
            ("15", 288.0, 868.0), ("16", 315.0, 940.0), ("17", 283.0, 1012.0),
            ("18", 398.0, 1150.0), ("19", 513.0, 1227.0), ("20", 618.0, 1335.0),
            ("21", 712.0, 1407.0), ("22", 868.0, 1550.0), ("23", 912.0, 1563.0),
            ("24", 962.0, 1615.0), ("25", 965.0, 1798.0), ("26", 1228.0, 1965.0),
            ("27", 1508.0, 1965.0),
        ],
        "corner_labels": [
            ["1", 905, 1468], ["2", 875, 1483], ["3", 853, 1396], ["4", 698, 1245],
            ["5", 612, 1234], ["6", 585, 1168], ["7", 512, 1090], ["8", 467, 1090],
            ["9", 420, 1025], ["10", 478, 950], ["11", 412, 875], ["12", 408, 810],
            ["13", 108, 570], ["14", 245, 745], ["15", 288, 868], ["16", 315, 940],
            ["17", 283, 1012], ["18", 398, 1150], ["19", 513, 1227], ["20", 618, 1335],
            ["21", 712, 1407], ["22", 868, 1550], ["23", 912, 1563], ["24", 962, 1615],
            ["25", 965, 1798], ["26", 1228, 1965], ["27", 1508, 1965],
        ],
        "start_finish": {"x1": 1130, "y1": 1580, "x2": 1170, "y2": 1620,
                          "label_x": 1070, "label_y": 1550},
        # DRS: three zones per the FIA map's own legend, detection/
        # activation points read directly off the PDF's own marked dots
        # (not computed from an assumed straight length). Speed trap
        # "200m before Turn 27", same way.
        "drs_zones": [
            {"detection": [220.0, 1052.0], "activation": [575.0, 1205.0]},
            {"detection": [835.0, 1492.0], "activation": [960.0, 1730.0]},
            {"detection": [1470.0, 1880.0], "activation": [1385.0, 1790.0]},
        ],
        "speed_trap": [1328.0, 1995.0],
        # Turn 22 is drawn as a highlighted ring -- the repeat flashpoint
        # (Schumacher 2021, Stroll 2024, both spinning into the Turn 23 wall).
        "highlight_point": [868.0, 1550.0],
        "headline": "Turn 22 has bitten a car in 2 of Jeddah's 5 races run so "
                     "far — both times spinning straight into the Turn 23 wall.",
        "dek": ("Every single Jeddah race held since its 2021 debut has needed "
                "a Safety Car or red flag — 5 for 5 (the scheduled 2026 race "
                "was cancelled outright, not run). The clearest repeat is Turn "
                "22: Schumacher's red-flag-triggering crash in 2021 and "
                "Stroll's Safety Car shunt in 2024 are almost the same "
                "accident three years apart, both losing the car at Turn 22 "
                "and hitting the Turn 23 barrier. 2021 alone needed two "
                "separate red flags — the second from a Turn 3 pileup that "
                "eliminated four cars in one moment on the restart."),
        "incidents": [
            {"year": 2025, "corner": "4", "corner_label": "Turn 4",
             "who": "Gasly/Tsunoda collide, Gasly out on the spot", "lap": 1,
             "type": "SC", "point": [698.0, 1245.0],
             "source": "autosport.com / formula1.com"},
            {"year": 2024, "corner": "22", "corner_label": "Turn 22",
             "who": "Stroll crashes, into the Turn 23 wall", "lap": 6,
             "type": "SC", "point": [868.0, 1550.0],
             "source": "formula1.com / gpfans.com"},
            {"year": 2023, "corner": "13", "corner_label": "Turn 13",
             "who": "Stroll stops with an engine issue", "lap": 18,
             "type": "SC", "point": [108.0, 570.0],
             "source": "formula1.com / sportskeeda.com"},
            {"year": 2022, "corner": "27", "corner_label": "Turn 27",
             "who": "Latifi crashes", "lap": 17, "type": "SC",
             "point": [1508.0, 1965.0],
             "source": "lightsoutblog.com / gpblog.com"},
            {"year": 2021, "corner": "22", "corner_label": "Turn 22",
             "who": "Schumacher crashes, into the Turn 23 wall", "lap": 10,
             "type": "REDFLAG", "point": [868.0, 1550.0],
             "source": "formula1.com / planetf1.com"},
            {"year": 2021, "corner": "3", "corner_label": "Turn 3",
             "who": "Perez/Leclerc contact triggers Russell/Mazepin crash",
             "lap": 15, "type": "REDFLAG", "point": [853.0, 1396.0],
             "source": "racefans.net / formula1.com"},
        ],
        "incidents_note": ("This isn't every Jeddah caution since 2021 — a "
                            "couple of 2021's own Virtual Safety Cars (loose "
                            "front wing debris, then a piece of Vettel's "
                            "bodywork on track) came back with no source "
                            "specific enough to name a corner, and were left "
                            "off rather than guessed. The scheduled 2026 Saudi "
                            "Arabian Grand Prix was cancelled outright (an F1 "
                            "announcement tied to the 2026 Iran war), so "
                            "there's a genuine one-year gap in this record, "
                            "not a missing data point."),
    },

    "sakhir": {
        "name": "Bahrain International Circuit",
        "location": "Sakhir, Bahrain",
        "corners": 15,
        "length_km": 5.412,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2025 Sakhir
        # Event - Circuit Map v4" PDF (fia.com; the standard Grand Prix
        # layout, not the Outer/Endurance configs) as part of rebuilding
        # every circuit's map in the new visual format. Corner-number
        # positions read directly off the PDF's own blue corner labels.
        # Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 290.0, 1270.0), ("1", 430.0, 545.0), ("2", 525.0, 615.0),
            ("3", 665.0, 580.0), ("4", 1310.0, 790.0), ("5", 1120.0, 900.0),
            ("6", 990.0, 1110.0), ("7", 870.0, 1090.0), ("8", 640.0, 1265.0),
            ("9", 720.0, 845.0), ("10", 655.0, 750.0), ("11", 580.0, 1610.0),
            ("12", 1000.0, 1340.0), ("13", 1160.0, 1565.0), ("14", 270.0, 2040.0),
            ("15", 255.0, 1945.0),
        ],
        "corner_labels": [
            ["1", 430, 545], ["2", 525, 615], ["3", 665, 580], ["4", 1310, 790],
            ["5", 1120, 900], ["6", 990, 1110], ["7", 870, 1090], ["8", 640, 1265],
            ["9", 720, 845], ["10", 655, 750], ["11", 580, 1610],
            ["12", 1000, 1340], ["13", 1160, 1565], ["14", 270, 2040],
            ["15", 255, 1945],
        ],
        "start_finish": {"x1": 270, "y1": 1250, "x2": 310, "y2": 1290,
                          "label_x": 330, "label_y": 1310},
        # DRS: three zones per the FIA map's own legend (v4: Activation3
        # relabelled 250m after T15, from 170m in earlier versions -- "the
        # activation point itself did not move," per the FIA's own note),
        # marker positions read directly off the PDF. Speed trap "158m
        # before Turn 1", same way.
        "drs_zones": [
            {"detection": [420.0, 598.0], "activation": [705.0, 618.0]},
            {"detection": [720.0, 890.0], "activation": [625.0, 820.0]},
            {"detection": [430.0, 1945.0], "activation": [275.0, 1500.0]},
        ],
        "speed_trap": [400.0, 730.0],
        # Turn 1 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (3 named Safety Cars across 3 different eras).
        "highlight_point": [430.0, 545.0],
        "headline": "Turn 1 has triggered a real, named Safety Car in "
                     "three separate eras — 2014, 2022 and 2025.",
        "dek": ("Eight real, named incidents since 2007, and the clearest "
                "repeat is Turn 1 — the tight right-hander off the pit "
                "straight has brought out the Safety Car in three "
                "different eras: Maldonado's pit-exit collision with "
                "Gutiérrez (2014), Gasly's electrical fire (2022) and the "
                "Tsunoda/Sainz contact (2025). The single wildest race is "
                "still 2020: Grosjean's fireball red flag at Turn 3, "
                "Stroll flipped by Kvyat at Turn 8 on the restart, and "
                "Pérez's late engine fire at Turn 10 — three separate "
                "safety interruptions in one Grand Prix."),
        "incidents": [
            {"year": 2025, "corner": "1", "corner_label": "Turn 1",
             "who": "Tsunoda/Sainz collide", "lap": 32, "type": "SC",
             "point": [430.0, 545.0],
             "source": "formula1.com / racefans.net"},
            {"year": 2023, "corner": "13", "corner_label": "Turn 13",
             "who": "Leclerc, engine failure", "lap": 41, "type": "VSC",
             "point": [1160.0, 1565.0],
             "source": "formula1.com"},
            {"year": 2022, "corner": "1", "corner_label": "Turn 1",
             "who": "Gasly, electrical fire", "lap": 46, "type": "SC",
             "point": [430.0, 545.0],
             "source": "planetf1.com / gpfans.com"},
            {"year": 2020, "corner": "10", "corner_label": "Turn 10",
             "who": "Pérez, engine fire while leading", "lap": 54,
             "type": "SC", "point": [655.0, 750.0],
             "source": "formula1.com"},
            {"year": 2020, "corner": "8", "corner_label": "Turn 8",
             "who": "Stroll flipped by Kvyat", "lap": 3, "type": "SC",
             "point": [640.0, 1265.0],
             "source": "formula1.com / motorsportmagazine.com"},
            {"year": 2020, "corner": "3", "corner_label": "Turn 3",
             "who": "Grosjean crashes, fireball", "lap": 1,
             "type": "REDFLAG", "point": [665.0, 580.0],
             "source": "formula1.com / espn.com"},
            {"year": 2014, "corner": "1", "corner_label": "Turn 1",
             "who": "Maldonado flips into Gutiérrez", "lap": 41,
             "type": "SC", "point": [430.0, 545.0],
             "source": "formula1.com / crash.net"},
            {"year": 2007, "corner": "4", "corner_label": "Turn 4",
             "who": "Sutil/Button/Speed collide", "lap": 1, "type": "SC",
             "point": [1310.0, 790.0],
             "source": "autosport.com"},
        ],
        "incidents_note": ("This isn't every Bahrain incident since 2007, "
                            "only the ones public reporting let us confirm "
                            "cleanly enough to place at a specific corner. "
                            "Left off rather than guessed: Sainz and "
                            "Stroll's 2017 collision happened at the pit "
                            "lane exit, not a numbered corner; Hülkenberg's "
                            "and Ricciardo's separate 2019 retirements and "
                            "Mazepin's 2021 lap-1 retirement were reported "
                            "only as 'trackside' with no corner named; "
                            "Ricciardo's 2018 VSC had no corner given "
                            "either. The 2020 Sakhir Grand Prix "
                            "(Leclerc/Verstappen/Pérez pile-up, Aitken's "
                            "crash) ran on Bahrain's separate, shorter "
                            "Outer Circuit layout, not the Grand Prix "
                            "layout mapped here, so it's excluded rather "
                            "than mixed in."),
    },

    "suzuka": {
        "name": "Suzuka Circuit",
        "location": "Suzuka, Japan",
        "corners": 18,
        "length_km": 5.807,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024
        # Japanese Grand Prix - Event Notes - Circuit Map" PDF (fia.com;
        # layout unchanged since) as part of rebuilding every circuit's
        # map in the new visual format. Corner-number positions read
        # directly off the PDF's own blue corner labels. Suzuka is a
        # genuine figure-8 -- the track crosses itself once via a real
        # overpass (segment 9->10 crosses 14->15) -- that single crossing
        # is a real track feature, not a data bug, and the new points
        # preserve it exactly (verified via check_circuit_geometry.py,
        # same documented exception as before).
        "points": [
            ("SF", 1290.0, 1540.0), ("1", 1280.0, 1970.0), ("2", 1145.0, 2040.0),
            ("3", 1120.0, 1870.0), ("4", 1065.0, 1740.0), ("5", 1095.0, 1625.0),
            ("6", 1070.0, 1540.0), ("7", 1095.0, 1360.0), ("8", 800.0, 1310.0),
            ("9", 710.0, 1240.0), ("10", 855.0, 1050.0), ("11", 905.0, 965.0),
            ("12", 725.0, 965.0), ("13", 560.0, 590.0), ("14", 480.0, 500.0),
            ("15", 805.0, 1210.0), ("16", 1125.0, 1225.0), ("17", 1125.0, 1275.0),
            ("18", 1240.0, 1290.0),
        ],
        "corner_labels": [
            ["1", 1280, 1970], ["2", 1145, 2040], ["3", 1120, 1870],
            ["4", 1065, 1740], ["5", 1095, 1625], ["6", 1070, 1540],
            ["7", 1095, 1360], ["8", 800, 1310], ["9", 710, 1240],
            ["10", 855, 1050], ["11", 905, 965], ["12", 725, 965],
            ["13", 560, 590], ["14", 480, 500], ["15", 805, 1210],
            ["16", 1125, 1225], ["17", 1125, 1275], ["18", 1240, 1290],
        ],
        "start_finish": {"x1": 1270, "y1": 1520, "x2": 1310, "y2": 1560,
                          "label_x": 1200, "label_y": 1500},
        # DRS: one zone per the FIA map's own legend ("Detection 40m after
        # Turn 15", "Activation 100m before control line"), marker
        # positions read directly off the PDF. Speed trap "70m after Turn
        # 15", same way.
        "drs_zones": [
            {"detection": [850.0, 1160.0], "activation": [1250.0, 1355.0]},
        ],
        "speed_trap": [860.0, 1195.0],
        # Turn 1 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (3 named Safety Cars, 2010/2012/2023).
        "highlight_point": [1280.0, 1970.0],
        "headline": "Turn 1 has triggered a real, named Safety Car in 3 "
                     "separate years.",
        "dek": ("Nine real, named incidents since 2005, and the clearest "
                "repeat offender is Turn 1 — the tight uphill right-hander "
                "right after the long pit straight, where first-lap chaos "
                "has brought out the Safety Car in 2010 (Massa/Liuzzi), 2012 "
                "(Alonso/Räikkönen) and 2023 (Pérez/Hamilton). The rest of "
                "the lap has its own scars: Ricciardo and Albon's 2024 "
                "opening-lap red flag came at Turn 3 in the Esses, and "
                "Bianchi's catastrophic 2014 crash into a recovery vehicle "
                "— the crash that led directly to the Virtual Safety Car "
                "being invented — happened at Turn 7, the Dunlop Curve."),
        "incidents": [
            {"year": 2023, "corner": "1", "corner_label": "Turn 1",
             "who": "Pérez/Hamilton collide (Sargeant/Bottas also tangle)",
             "lap": 1, "type": "SC", "point": [1280.0, 1970.0],
             "source": "espn.com"},
            {"year": 2012, "corner": "1", "corner_label": "Turn 1",
             "who": "Alonso spins after contact with Räikkönen", "lap": 1,
             "type": "SC", "point": [1280.0, 1970.0],
             "source": "crash.net"},
            {"year": 2010, "corner": "1", "corner_label": "Turn 1",
             "who": "Massa/Liuzzi collide", "lap": 1, "type": "SC",
             "point": [1280.0, 1970.0],
             "source": "autosport.com"},
            {"year": 2024, "corner": "3", "corner_label": "Turn 3",
             "who": "Ricciardo/Albon collide entering the Esses", "lap": 1,
             "type": "REDFLAG", "point": [1120.0, 1870.0],
             "source": "planetf1.com"},
            {"year": 2014, "corner": "7", "corner_label": "Turn 7 (Dunlop Curve)",
             "who": "Bianchi crashes into recovery vehicle (recovering Sutil's car)",
             "lap": 43, "type": "REDFLAG", "point": [1095.0, 1360.0],
             "source": "motorsport.com"},
            {"year": 2023, "corner": "11", "corner_label": "Turn 11 (Hairpin)",
             "who": "Pérez/Magnussen collide", "lap": 12, "type": "VSC",
             "point": [905.0, 965.0],
             "source": "racefans.net"},
            {"year": 2022, "corner": "12", "corner_label": "Turn 12",
             "who": "Sainz crashes in heavy rain", "lap": 1, "type": "REDFLAG",
             "point": [725.0, 965.0],
             "source": "formula1.com"},
            {"year": 2009, "corner": "15", "corner_label": "Turn 15 (130R)",
             "who": "Alguersuari crashes", "lap": 44, "type": "SC",
             "point": [805.0, 1210.0],
             "source": "racefans.net"},
            {"year": 2005, "corner": "18", "corner_label": "Turn 18 (final corner)",
             "who": "Montoya crashes exiting the final corner", "lap": 2,
             "type": "SC", "point": [1240.0, 1290.0],
             "source": "planetf1.com"},
        ],
        "incidents_note": ("This isn't every Suzuka incident on record, only "
                            "the ones public reporting let us pin to a specific "
                            "numbered corner. Several were left off rather than "
                            "guessed: 2018's Leclerc/Magnussen Safety Car was "
                            "real and well documented, but every source places "
                            "the contact and resulting debris on the start/finish "
                            "straight itself, not a numbered corner, so it "
                            "doesn't fit this corner-keyed list; 1994's Herbert "
                            "spin (the first Safety Car in F1 history) and 2011's "
                            "debris call were both reported with two different, "
                            "conflicting locations depending on the source."),
    },

    "shanghai": {
        "name": "Shanghai International Circuit",
        "location": "Shanghai, China",
        "corners": 16,
        "length_km": 5.451,
        "view_box": [0, 0, 1654, 2000],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024 Chinese
        # Grand Prix - Event Notes - Circuit Map" PDF (fia.com) as part of
        # rebuilding every circuit's map in the new visual format.
        # Corner-number positions read directly off the PDF's own blue
        # corner labels -- carefully distinguished from the separate
        # yellow FIA-light-panel numbering, which shares some digits (a
        # yellow "16" sits on the back straight, nowhere near the real
        # blue Turn 16 near the pit-lane merge; conflating the two was
        # exactly the earlier bug class flagged in this file's own prior
        # history). Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 875.0, 1545.0), ("1", 265.0, 1600.0), ("2", 290.0, 1465.0),
            ("3", 360.0, 1585.0), ("4", 440.0, 1405.0), ("5", 220.0, 1240.0),
            ("6", 125.0, 892.0), ("7", 485.0, 1230.0), ("8", 710.0, 1088.0),
            ("9", 848.0, 1170.0), ("10", 897.0, 1103.0), ("11", 660.0, 691.0),
            ("12", 605.0, 675.0), ("13", 603.0, 512.0), ("14", 1475.0, 1745.0),
            ("15", 1370.0, 1710.0), ("16", 1205.0, 1465.0),
        ],
        "corner_labels": [
            ["1", 265, 1600], ["2", 290, 1465], ["3", 360, 1585], ["4", 440, 1405],
            ["5", 220, 1240], ["6", 125, 892], ["7", 485, 1230], ["8", 710, 1088],
            ["9", 848, 1170], ["10", 897, 1103], ["11", 660, 691], ["12", 605, 675],
            ["13", 603, 512], ["14", 1475, 1745], ["15", 1370, 1710], ["16", 1205, 1465],
        ],
        "start_finish": {"x1": 860, "y1": 1525, "x2": 900, "y2": 1565,
                          "label_x": 800, "label_y": 1500},
        # DRS: two zones per the FIA map's own legend ("Detection1 on Turn
        # 12", "Activation1 450m after Turn 13", "Detection2 35m before
        # Turn 16", "Activation2 98m after Turn 16"), marker positions read
        # directly off the PDF. Speed trap "240m before Turn 14", same way.
        "drs_zones": [
            {"detection": [605.0, 675.0], "activation": [1028.0, 1012.0]},
            {"detection": [1222.0, 1450.0], "activation": [1088.0, 1453.0]},
        ],
        "speed_trap": [1347.0, 1480.0],
        # Turn 6 is drawn as a highlighted ring -- the repeat flashpoint
        # (three named incidents across three different eras: 2010/2019/2024).
        "highlight_point": [125.0, 892.0],
        "headline": "Turn 6 has triggered a Safety Car or VSC in three "
                     "different decades — 2010, 2019 and 2024.",
        "dek": ("Nine real, named incidents since 2005, and the pattern is "
                "Turn 6 — the tightening, blind-entry hairpin at the top of "
                "the esses has swallowed cars across three different eras of "
                "this race: a lap-1 pile-up in 2010 (Liuzzi spins into "
                "Kobayashi and Buemi), Norris's McLaren launched into Kvyat's "
                "Toro Rosso there in 2019, and Magnussen clipping Tsunoda out "
                "of a Safety Car restart in 2024. The other repeat offender is "
                "Turn 10 — Montoya's infamous loose-drain-cover retirement in "
                "2005, then Stroll spearing into Pérez there on the opening "
                "lap of 2017."),
        "incidents": [
            {"year": 2026, "corner": "1", "corner_label": "Turn 1",
             "who": "Stroll spins, car stranded", "lap": 10, "type": "SC",
             "point": [265.0, 1600.0],
             "source": "racingnews365.com / coffeecornermotorsport.com"},
            {"year": 2024, "corner": "6", "corner_label": "Turn 6",
             "who": "Magnussen collides with Tsunoda", "lap": 27, "type": "SC",
             "point": [125.0, 892.0],
             "source": "formula1.com / motorsport.com"},
            {"year": 2024, "corner": "11", "corner_label": "Turn 11",
             "who": "Bottas retires, power unit", "lap": 22, "type": "VSC",
             "point": [660.0, 691.0],
             "source": "racefans.net"},
            {"year": 2019, "corner": "6", "corner_label": "Turn 6",
             "who": "Kvyat/Sainz/Norris collide", "lap": 1, "type": "VSC",
             "point": [125.0, 892.0],
             "source": "motorsportmagazine.com"},
            {"year": 2018, "corner": "14", "corner_label": "Turn 14",
             "who": "Gasly/Hartley (Toro Rosso teammates) collide", "lap": 30,
             "type": "SC", "point": [1475.0, 1745.0],
             "source": "motorsport.com / espn.com"},
            {"year": 2017, "corner": "10", "corner_label": "Turn 10",
             "who": "Stroll/Pérez collide", "lap": 1, "type": "VSC",
             "point": [897.0, 1103.0],
             "source": "racefans.net"},
            {"year": 2010, "corner": "6", "corner_label": "Turn 6",
             "who": "Liuzzi spins into Kobayashi and Buemi", "lap": 1,
             "type": "SC", "point": [125.0, 892.0],
             "source": "en.wikipedia.org / thecheckeredflag.co.uk"},
            {"year": 2005, "corner": "13", "corner_label": "Turn 13",
             "who": "Karthikeyan crashes heavily", "lap": 29, "type": "SC",
             "point": [603.0, 512.0],
             "source": "crash.net / grandprix.com"},
            {"year": 2005, "corner": "10", "corner_label": "Turn 10",
             "who": "Montoya hits loose drain cover, retires", "lap": 18,
             "type": "SC", "point": [897.0, 1103.0],
             "source": "grandprix.com"},
        ],
        "incidents_note": ("This isn't every Chinese GP incident since 2004, "
                            "only the ones public reporting let us confirm "
                            "cleanly enough to place with confidence. Sebastian "
                            "Buemi's spectacular double-front-wheel-loss crash "
                            "at Turn 14 remains one of Shanghai's most-replayed "
                            "moments, but it happened in first practice, not "
                            "the race, so it's left off this list. Likewise, "
                            "Nico Hulkenberg's 2026 retirement-triggered "
                            "Safety Car was in the Sprint, not the Grand Prix. "
                            "The 2025 Chinese Grand Prix ran its full race "
                            "distance without a Safety Car, VSC or red flag at "
                            "all. The two 2005 incidents' driver/corner/cause "
                            "are each corroborated by 2+ independent sources; "
                            "their exact lap numbers rest on one dedicated "
                            "source (a Safety Car history site) that a second "
                            "outlet couldn't independently confirm."),
    },

    "catalunya": {
        "name": "Circuit de Barcelona-Catalunya",
        "location": "Montmeló, Spain",
        "corners": 14,
        "length_km": 4.657,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Geometry is the CURRENT layout only (raced 2023 onward, post the
        # reconfiguration that removed the old final chicane before the pit
        # straight, turning the last corner into a fast sweeper -- 14
        # numbered corners, down from 16). Re-derived 2026-12-18 directly
        # off the official FIA "2026 Barcelona Event - Circuit Map" PDF
        # (fia.com; 4.657km centreline, matching this entry exactly) as
        # part of rebuilding every circuit's map in the new visual format.
        # Corner-number positions read directly off the PDF's own blue
        # corner labels, distinguished from the separate yellow FIA-light-
        # panel numbering. Verified 0 crossings, no degenerate interior
        # angle.
        "points": [
            ("SF", 1125.0, 1095.0), ("1", 615.0, 1948.0), ("2", 490.0, 1848.0),
            ("3", 165.0, 1962.0), ("4", 380.0, 1353.0), ("5", 380.0, 1770.0),
            ("6", 655.0, 1730.0), ("7", 790.0, 1490.0), ("8", 630.0, 1450.0),
            ("9", 545.0, 1185.0), ("10", 1180.0, 765.0), ("11", 1040.0, 745.0),
            ("12", 865.0, 755.0), ("13", 1055.0, 470.0), ("14", 1355.0, 730.0),
        ],
        "corner_labels": [
            ["1", 615, 1948], ["2", 490, 1848], ["3", 165, 1962], ["4", 380, 1353],
            ["5", 380, 1770], ["6", 655, 1730], ["7", 790, 1490], ["8", 630, 1450],
            ["9", 545, 1185], ["10", 1180, 765], ["11", 1040, 745], ["12", 865, 755],
            ["13", 1055, 470], ["14", 1355, 730],
        ],
        "start_finish": {"x1": 1105, "y1": 1075, "x2": 1145, "y2": 1115,
                          "label_x": 1165, "label_y": 1120},
        # DRS: two zones per the FIA map's own legend ("Detection1 85m
        # after T8", "Detection2 entry T14", "Activation1 40m after T9",
        # "Activation2 45m after T14"), marker positions read directly off
        # the PDF. Speed trap "220m before Turn 1", same way.
        "drs_zones": [
            {"detection": [590.0, 1340.0], "activation": [680.0, 1105.0]},
            {"detection": [1355.0, 730.0], "activation": [1285.0, 845.0]},
        ],
        "speed_trap": [750.0, 1660.0],
        # Turn 10 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (2 named Safety Cars, 2021 and 2025, both mechanical
        # failures into the same gravel trap).
        "highlight_point": [1180.0, 765.0],
        "headline": "Turn 10 has ended a Grand Prix early twice in the last "
                     "five years — both times the same failure, a car "
                     "stranded in the gravel trap on the run out of the back "
                     "straight.",
        "dek": ("Six real, named incidents since 2016, and the closest thing "
                "to a repeat is Turn 10: Tsunoda's engine failure triggered "
                "the Safety Car there in 2021, and Antonelli's retirement did "
                "the same in 2025 — four years and one full circuit "
                "reconfiguration apart, same corner, same result. Barcelona-"
                "Catalunya is otherwise one of the calendar's quietest circuits "
                "for cautions — which makes 2026's Barcelona-Catalunya Grand "
                "Prix (the Spanish GP itself moved to Madrid's new Madring "
                "circuit that year) stand out: it alone needed two separate "
                "Virtual Safety Cars, one for Alonso's home-race retirement at "
                "Turn 9 and another for Leclerc's late hydraulic failure at "
                "Turn 2."),
        "incidents": [
            {"year": 2026, "corner": "9", "corner_label": "Turn 9",
             "who": "Alonso retires, battery/technical failure", "lap": 41,
             "type": "VSC", "point": [545.0, 1185.0],
             "source": "formula1.com / honda.racing"},
            {"year": 2026, "corner": "2", "corner_label": "Turn 2",
             "who": "Leclerc retires, hydraulic/power-steering failure",
             "lap": 63, "type": "VSC", "point": [490.0, 1848.0],
             "source": "formula1.com / racingnews365.com / crash.net"},
            {"year": 2025, "corner": "10", "corner_label": "Turn 10",
             "who": "Antonelli retires, mechanical failure", "lap": 55,
             "type": "SC", "point": [1180.0, 765.0],
             "source": "en.wikipedia.org / formula1.com"},
            {"year": 2021, "corner": "10", "corner_label": "Turn 10",
             "who": "Tsunoda retires, engine failure", "lap": 8, "type": "SC",
             "point": [1180.0, 765.0],
             "source": "lightsoutblog.com"},
            {"year": 2017, "corner": "1", "corner_label": "Turn 1",
             "who": "Vandoorne/Massa collide", "lap": 34, "type": "VSC",
             "point": [615.0, 1948.0],
             "source": "lightsoutblog.com"},
            {"year": 2016, "corner": "3", "corner_label": "Turn 3",
             "who": "Rosberg/Hamilton collide (Mercedes teammates, lap 1)",
             "lap": 1, "type": "SC", "point": [165.0, 1962.0],
             "source": "lightsoutblog.com / skysports.com"},
        ],
        "incidents_note": ("The 2023 and 2024 Spanish Grands Prix both ran "
                            "their full distance with no Safety Car, VSC or "
                            "red flag at all -- a genuine gap, not a missing "
                            "data point. Left off rather than guessed: "
                            "Verstappen's deliberate lap-64 collision with "
                            "Russell in 2025 was real and heavily reported, "
                            "but it happened under green-flag racing after an "
                            "earlier Safety Car had already been withdrawn and "
                            "didn't itself trigger a new caution, so it doesn't "
                            "fit this SC/VSC/red-flag-keyed list. A 2008 "
                            "Sutil/Vettel Safety Car is real but sources split "
                            "on whether it was Turn 3 or Turn 4, so it's "
                            "excluded rather than guessed. Norris/Stroll's "
                            "2019 Safety Car and a multi-car 2009 pile-up both "
                            "happened at the old final chicane before the pit "
                            "straight — removed in the 2023 "
                            "reconfiguration — so neither maps onto the "
                            "current layout and both are excluded, the same "
                            "convention Melbourne's entry uses for its own "
                            "pre-reconfiguration incidents."),
    },

    "spielberg": {
        "name": "Red Bull Ring",
        "location": "Spielberg, Austria",
        "corners": 10,
        "length_km": 4.318,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2026
        # Spielberg Event - Circuit Map - Updated" PDF (fia.com; the
        # modern 10-corner layout raced since 2016) as part of rebuilding
        # every circuit's map in the new visual format. Corner-number
        # positions read directly off the PDF's own blue corner labels --
        # this map's yellow boxes are a separate "FIA Light Panel"
        # sequence that looks similar to the blue corner numbers at a
        # glance. Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 1145.0, 1575.0), ("1", 680.0, 1765.0), ("2", 400.0, 1148.0),
            ("3", 160.0, 933.0), ("4", 1060.0, 1005.0), ("5", 880.0, 1160.0),
            ("6", 580.0, 1175.0), ("7", 710.0, 1378.0), ("8", 805.0, 1273.0),
            ("9", 1428.0, 1283.0), ("10", 1518.0, 1503.0),
        ],
        "corner_labels": [
            ["1", 680, 1765], ["2", 400, 1148], ["3", 160, 933], ["4", 1060, 1005],
            ["5", 880, 1160], ["6", 580, 1175], ["7", 710, 1378], ["8", 805, 1273],
            ["9", 1428, 1283], ["10", 1518, 1503],
        ],
        "start_finish": {"x1": 1125, "y1": 1555, "x2": 1165, "y2": 1595,
                          "label_x": 1185, "label_y": 1610},
        # DRS: three zones per the FIA map's own legend ("Detection1 50m
        # before T1", "Detection2 40m before T3", "Detection3 120m before
        # T10"), marker positions read directly off the PDF. Speed trap
        # "170m before Turn 4", same way.
        "drs_zones": [
            {"detection": [800.0, 1800.0], "activation": [648.0, 1620.0]},
            {"detection": [195.0, 1028.0], "activation": [275.0, 925.0]},
            {"detection": [1443.0, 1378.0], "activation": [1375.0, 1548.0]},
        ],
        "speed_trap": [805.0, 1040.0],
        # Turn 3 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (6 named incidents across 5 of the last 7 races here).
        "highlight_point": [160.0, 933.0],
        "headline": "Turn 3 has triggered a Safety Car or VSC in 5 of the 7 "
                     "Austrian Grands Prix run since the circuit's 2020 "
                     "return — twice in the same race in 2020 alone.",
        "dek": ("Nine real, named incidents since 2000, and the pattern is "
                "overwhelmingly Turn 3 — the tight right-hander that opens "
                "the circuit's climb has brought out a Safety Car or VSC in "
                "five of the seven races run here since 2020: Leclerc "
                "collecting Vettel there on lap 1 of the 2020 Styrian GP, "
                "Magnussen (lap 26) and Russell (lap 51) both stopped there "
                "in the very same 2020 Austrian GP, Ocon sandwiched entering "
                "it on lap 1 in 2021, Verstappen and Norris colliding there "
                "fighting for the lead in 2024, and Antonelli taking "
                "Verstappen out there on the opening lap of 2025. The "
                "circuit's short lap means most of these are first-lap "
                "incidents rather than mechanical failures — the "
                "exceptions are Vettel's 2016 tyre explosion on the start "
                "straight and Sainz's 2022 engine fire at Turn 4."),
        "incidents": [
            {"year": 2025, "corner": "3", "corner_label": "Turn 3",
             "who": "Antonelli crashes into Verstappen", "lap": 1, "type": "SC",
             "point": [160.0, 933.0],
             "source": "autosport.com / planetf1.com"},
            {"year": 2024, "corner": "3", "corner_label": "Turn 3",
             "who": "Verstappen and Norris collide fighting for the lead",
             "lap": 64, "type": "VSC", "point": [160.0, 933.0],
             "source": "autosport.com / gpfans.com"},
            {"year": 2022, "corner": "4", "corner_label": "Turn 4",
             "who": "Sainz retires, engine fire", "lap": 57, "type": "VSC",
             "point": [1060.0, 1005.0],
             "source": "motorsport.com"},
            {"year": 2021, "corner": "3-4", "corner_label": "Turns 3/4",
             "who": "Ocon retires, sandwiched between Giovinazzi and Schumacher",
             "lap": 1, "type": "SC", "point": [610.0, 969.0],
             "source": "formula1.com"},
            {"year": 2020, "corner": "3", "corner_label": "Turn 3",
             "who": "Leclerc spins into teammate Vettel (Styrian GP)", "lap": 1,
             "type": "SC", "point": [160.0, 933.0],
             "source": "formula1.com"},
            {"year": 2020, "corner": "3", "corner_label": "Turn 3",
             "who": "Magnussen, brake failure", "lap": 26, "type": "SC",
             "point": [160.0, 933.0],
             "source": "lightsoutblog.com"},
            {"year": 2020, "corner": "3", "corner_label": "Turn 3",
             "who": "Russell, fuel pressure loss (Grosjean also retires same lap)",
             "lap": 51, "type": "SC", "point": [160.0, 933.0],
             "source": "motorsport.com"},
            {"year": 2016, "corner": "straight", "corner_label": "Start/finish straight",
             "who": "Vettel, tyre explosion while leading", "lap": 27,
             "type": "SC", "point": [1238.0, 1557.0],
             "source": "skysports.com / autoblog.com"},
            {"year": 2000, "corner": "1", "corner_label": "Turn 1",
             "who": "Zonta punts Schumacher out at the first corner", "lap": 1,
             "type": "SC", "point": [680.0, 1765.0],
             "source": "racefans.net / f1.fandom.com"},
        ],
        "incidents_note": ("This isn't every Austrian GP incident since 2000, "
                            "only the ones public reporting let us confirm "
                            "cleanly enough to place at a specific corner. Left "
                            "off rather than guessed: 2002's Heidfeld/Sato "
                            "crash is real and well documented, but the most "
                            "detailed account places it spanning Turn 2 and "
                            "Turn 3, conflicting with a flatter 'Turn 3' from a "
                            "second source; 2023's Tsunoda/Ocon lap-1 Safety "
                            "Car had contact reported at the exit of Turn 1 but "
                            "the gravel excursion that actually brought out the "
                            "Safety Car at Turn 4 — two different corners "
                            "depending on which part of the incident you'd "
                            "plot; 2023's Hulkenberg (lap 14) and 2018's Bottas "
                            "(lap 14) Virtual Safety Cars were both reported "
                            "only as mechanical retirements with no corner "
                            "named."),
    },

    "montreal": {
        "name": "Circuit Gilles Villeneuve",
        "location": "Montreal, Canada",
        "corners": 14,
        "length_km": 4.361,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2026
        # Montreal Event - Circuit Map" PDF (fia.com), current 14-turn
        # layout only (the 1996-2001 configuration had 13 turns with
        # different numbering through the middle of the lap -- see
        # incidents_note), as part of rebuilding every circuit's map in
        # the new visual format. Corner-number positions read directly off
        # the PDF's own blue corner labels. Verified 0 crossings, no
        # degenerate interior angle.
        "points": [
            ("SF", 1200.0, 1750.0), ("1", 1225.0, 1790.0), ("2", 1290.0, 1895.0),
            ("3", 1020.0, 1880.0), ("4", 995.0, 1770.0), ("5", 790.0, 1655.0),
            ("6", 750.0, 1550.0), ("7", 595.0, 1465.0), ("8", 500.0, 1025.0),
            ("9", 590.0, 1015.0), ("10", 415.0, 495.0), ("11", 515.0, 545.0),
            ("12", 740.0, 815.0), ("13", 1040.0, 1345.0), ("14", 955.0, 1370.0),
        ],
        "corner_labels": [
            ["1", 1225, 1790], ["2", 1290, 1895], ["3", 1020, 1880], ["4", 995, 1770],
            ["5", 790, 1655], ["6", 750, 1550], ["7", 595, 1465], ["8", 500, 1025],
            ["9", 590, 1015], ["10", 415, 495], ["11", 515, 545], ["12", 740, 815],
            ["13", 1040, 1345], ["14", 955, 1370],
        ],
        "start_finish": {"x1": 1180, "y1": 1730, "x2": 1220, "y2": 1770,
                          "label_x": 1240, "label_y": 1720},
        # DRS: four zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "250m before Turn 13",
        # same way.
        "drs_zones": [
            {"detection": [770.0, 1650.0], "activation": [595.0, 1335.0]},
            {"detection": [600.0, 950.0], "activation": [500.0, 905.0]},
            {"detection": [460.0, 515.0], "activation": [700.0, 790.0]},
            {"detection": [1000.0, 1385.0], "activation": [1060.0, 1420.0]},
        ],
        "speed_trap": [905.0, 1210.0],
        # Turn 14 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (4 named incidents: 1999 x2, 2005, 2007), the wall that
        # gave the corner its "Wall of Champions" nickname in the first place.
        "highlight_point": [955.0, 1370.0],
        "headline": "The Wall of Champions has caused a real, named Safety "
                     "Car in 4 separate years — twice in the very 1999 "
                     "race that gave it its name.",
        "dek": ("Twelve real, named Safety Cars since 1999, and the clearest "
                "repeat is the final-chicane wall itself: Ricardo Zonta and "
                "Jacques Villeneuve both hit it in the same 1999 race that "
                "coined \"Wall of Champions,\" and Jenson Button (2005) and "
                "Vitantonio Liuzzi (2007) each added their own. The next-"
                "clearest pattern is Turn 2, the tight right-hander onto the "
                "pit straight — Nick Heidfeld was launched into the barrier "
                "there by Kamui Kobayashi in 2011's rain-hit, six-Safety-Car "
                "\"longest race in F1 history,\" and Yuki Tsunoda speared "
                "into the same wall exiting the pits in 2022. Turn 4 has its "
                "own quieter repeat too: Adrian Sutil's gearbox fire there "
                "in 2007, then Jules Bianchi launched into the wall by "
                "teammate Max Chilton on the opening lap of 2014."),
        "incidents": [
            {"year": 2023, "corner": "9", "corner_label": "Turn 9",
             "who": "Russell crashes on exit, running wide", "lap": 12,
             "type": "SC", "point": [590.0, 1015.0],
             "source": "formula1.com / racingnews365.com"},
            {"year": 2022, "corner": "2", "corner_label": "Turn 2",
             "who": "Tsunoda crashes exiting the pits", "lap": 49,
             "type": "SC", "point": [1290.0, 1895.0],
             "source": "racefans.net / formula1.com"},
            {"year": 2014, "corner": "1", "corner_label": "Turn 1",
             "who": "Massa/Perez collide on the final lap", "lap": 70,
             "type": "SC", "point": [1225.0, 1790.0],
             "source": "skysports.com / sportskeeda.com"},
            {"year": 2014, "corner": "4", "corner_label": "Turn 4",
             "who": "Bianchi launched into the wall by teammate Chilton",
             "lap": 1, "type": "SC", "point": [995.0, 1770.0],
             "source": "racefans.net"},
            {"year": 2011, "corner": "2", "corner_label": "Turn 2",
             "who": "Heidfeld launched into the wall by Kobayashi", "lap": 56,
             "type": "SC", "point": [1290.0, 1895.0],
             "source": "racefans.net"},
            {"year": 2008, "corner": "3", "corner_label": "Turn 3",
             "who": "Sutil, gearbox failure and fire", "lap": 17,
             "type": "SC", "point": [1020.0, 1880.0],
             "source": "racefans.net / gpfans.com"},
            {"year": 2007, "corner": "10", "corner_label": "Turn 10 (hairpin)",
             "who": "Kubica launched into the wall after contact with Fisichella",
             "lap": 27, "type": "SC", "point": [415.0, 495.0],
             "source": "motorsport.com / racingnews365.com"},
            {"year": 2007, "corner": "14", "corner_label": "Turn 14 (Wall of Champions)",
             "who": "Liuzzi crashes", "lap": 56, "type": "SC",
             "point": [955.0, 1370.0],
             "source": "lightsoutblog.com"},
            {"year": 2007, "corner": "4", "corner_label": "Turn 4",
             "who": "Sutil crashes into the wall", "lap": 23, "type": "SC",
             "point": [995.0, 1770.0],
             "source": "grandprix.com / lightsoutblog.com"},
            {"year": 2005, "corner": "14", "corner_label": "Turn 14 (Wall of Champions)",
             "who": "Button crashes", "lap": 47, "type": "SC",
             "point": [955.0, 1370.0],
             "source": "formula1.com / lightsoutblog.com"},
            {"year": 1999, "corner": "14", "corner_label": "Turn 14 (Wall of Champions)",
             "who": "Villeneuve crashes, understeers into the wall", "lap": 37,
             "type": "SC", "point": [955.0, 1370.0],
             "source": "lightsoutblog.com / motorsportmagazine.com"},
            {"year": 1999, "corner": "14", "corner_label": "Turn 14 (Wall of Champions)",
             "who": "Zonta crashes, the incident that named the wall", "lap": 4,
             "type": "SC", "point": [955.0, 1370.0],
             "source": "lightsoutblog.com / motorsportmagazine.com"},
        ],
        "incidents_note": ("This isn't every Montreal incident since 1999, "
                            "only the ones public reporting let us confirm "
                            "cleanly enough to place at a specific corner. "
                            "Montreal's own 2001 Wall of Champions incident "
                            "(Barrichello) came back with a corner given as "
                            "Turn 4 in one detailed race report but credited "
                            "to the Wall of Champions itself with no lap in "
                            "another, and was left off rather than guessed. "
                            "Kevin Magnussen's 2019 Wall of Champions crash "
                            "and Max Verstappen/Alex Albon's 2024 versions "
                            "were real but happened in Qualifying and Free "
                            "Practice respectively, not the race. Sergio "
                            "Pérez's 2022 retirement (lap 8, VSC) had no "
                            "corner given in any source. The dramatic 2026 "
                            "race (Antonelli's win, a late Norris/Piastri "
                            "collision, Russell's retirement, two more VSCs) "
                            "is excluded entirely — neither F1.com's own "
                            "report nor follow-up coverage names a specific "
                            "corner for any of its incidents. Corner numbers "
                            "before Montreal's 2002 layout change (13 turns, "
                            "not 14, with different numbering through the "
                            "middle of the lap) aren't used here except for "
                            "the Wall of Champions itself, a fixed physical "
                            "feature whose position on track hasn't moved "
                            "regardless of how the corners around it were "
                            "renumbered."),
    },

    "miami": {
        "name": "Miami International Autodrome",
        "location": "Miami Gardens, Florida",
        "corners": 19,
        "length_km": 5.412,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2026 Miami
        # Event - Circuit Map" PDF (fia.com) as part of rebuilding every
        # circuit's map in the new visual format. Corner-number positions
        # read directly off the PDF's own blue corner labels (distinct
        # from the yellow FIA-light-panel numbering, which shares some
        # digits -- the same conflation this file's own prior history
        # flags as a past bug class elsewhere). Verified 0 crossings, no
        # degenerate interior angle.
        "points": [
            ("SF", 635.0, 1210.0), ("1", 1065.0, 1137.0), ("2", 1035.0, 1255.0),
            ("3", 1083.0, 1283.0), ("4", 515.0, 1497.0), ("5", 437.0, 1598.0),
            ("6", 325.0, 1500.0), ("7", 177.0, 1696.0), ("8", 260.0, 1899.0),
            ("9", 440.0, 1675.0), ("10", 710.0, 1619.0), ("11", 1152.0, 1431.0),
            ("12", 1298.0, 891.0), ("13", 1460.0, 883.0), ("14", 1428.0, 735.0),
            ("15", 1395.0, 712.0), ("16", 1375.0, 591.0), ("17", 1072.0, 815.0),
            ("18", 555.0, 1035.0), ("19", 198.0, 1225.0),
        ],
        "corner_labels": [
            ["1", 1065, 1137], ["2", 1035, 1255], ["3", 1083, 1283], ["4", 515, 1497],
            ["5", 437, 1598], ["6", 325, 1500], ["7", 177, 1696], ["8", 260, 1899],
            ["9", 440, 1675], ["10", 710, 1619], ["11", 1152, 1431], ["12", 1298, 891],
            ["13", 1460, 883], ["14", 1428, 735], ["15", 1395, 712], ["16", 1375, 591],
            ["17", 1072, 815], ["18", 555, 1035], ["19", 198, 1225],
        ],
        "start_finish": {"x1": 615, "y1": 1190, "x2": 655, "y2": 1230,
                          "label_x": 675, "label_y": 1180},
        # DRS: three zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "150m before Turn 17",
        # same way.
        "drs_zones": [
            {"detection": [385.0, 1790.0], "activation": [595.0, 1715.0]},
            {"detection": [1340.0, 650.0], "activation": [1010.0, 795.0]},
            {"detection": [200.0, 1300.0], "activation": [480.0, 1185.0]},
        ],
        "speed_trap": [300.0, 1175.0],
        # Turn 14 is drawn as a highlighted ring on the page -- the only
        # corner with a verified incident in two different years (2024, 2026).
        "highlight_point": [1428.0, 735.0],
        "headline": "Turn 14 has caused a real, named Safety Car or VSC in "
                     "two of Miami's five runnings so far — 2024 and 2026.",
        "dek": ("Eight real, named incidents since Miami's 2022 debut, and "
                "the clearest repeat is Turn 14, the marina-area chicane: "
                "Verstappen clattered a loose bollard there under VSC in "
                "2024, then Isack Hadjar crashed into the wall there under "
                "Safety Car in 2026. 2026 was the wildest race by far — "
                "Hadjar's Turn 14 shunt was followed moments later by Liam "
                "Lawson's gearbox failing under braking for Turn 17, pitching "
                "Pierre Gasly's Alpine into a barrel roll — two separate "
                "crashes, one Safety Car period. Turn 1 has bitten early "
                "too: Jack Doohan and Lawson collided there on the opening "
                "lap of 2025."),
        "incidents": [
            {"year": 2026, "corner": "14", "corner_label": "Turn 14",
             "who": "Hadjar crashes into the chicane wall", "lap": 5,
             "type": "SC", "point": [1428.0, 735.0],
             "source": "formula1.com / gpfans.com"},
            {"year": 2026, "corner": "17", "corner_label": "Turn 17 (hairpin)",
             "who": "Gasly flipped after Lawson's gearbox fails under braking",
             "lap": 6, "type": "SC", "point": [1072.0, 815.0],
             "source": "formula1.com / motorsport.com"},
            {"year": 2025, "corner": "16", "corner_label": "Turn 16",
             "who": "Bortoleto stops, power unit failure", "lap": 33,
             "type": "VSC", "point": [1375.0, 591.0],
             "source": "lightsoutblog.com / en.wikipedia.org"},
            {"year": 2025, "corner": "4", "corner_label": "Turn 4",
             "who": "Bearman retires, engine failure", "lap": 28,
             "type": "VSC", "point": [515.0, 1497.0],
             "source": "lightsoutblog.com / en.wikipedia.org"},
            {"year": 2025, "corner": "12", "corner_label": "Turn 12",
             "who": "Alonso spins into the barrier after Lawson contact",
             "lap": 14, "type": "SC", "point": [1298.0, 891.0],
             "source": "en.wikipedia.org"},
            {"year": 2025, "corner": "1", "corner_label": "Turn 1",
             "who": "Doohan and Lawson collide, Doohan retires", "lap": 1,
             "type": "VSC", "point": [1065.0, 1137.0],
             "source": "en.wikipedia.org"},
            {"year": 2024, "corner": "3", "corner_label": "Turn 3",
             "who": "Magnussen and Sargeant collide, Sargeant into the wall",
             "lap": 29, "type": "SC", "point": [1083.0, 1283.0],
             "source": "espn.com / formula1.com"},
            {"year": 2024, "corner": "14", "corner_label": "Turn 14",
             "who": "Verstappen strikes a loose bollard in the chicane",
             "lap": 21, "type": "VSC", "point": [1428.0, 735.0],
             "source": "racefans.net / gpfans.com"},
            {"year": 2022, "corner": "8", "corner_label": "Turn 8",
             "who": "Norris and Gasly collide", "lap": 41, "type": "SC",
             "point": [260.0, 1899.0],
             "source": "formula1.com / crash.net"},
        ],
        "incidents_note": ("This isn't every Miami incident since 2022, only "
                            "the ones public reporting let us confirm cleanly "
                            "enough to place at a specific corner. 2023's race "
                            "ran completely clean — no Safety Car, VSC, or "
                            "red flag at all, confirmed independently by two "
                            "sources, not a missing data point. Left off "
                            "rather than guessed: 2025's late Hamilton/Sainz "
                            "contact at Turn 17 and 2026's opening-lap "
                            "Verstappen/Leclerc (Turn 1) and Hamilton/"
                            "Colapinto (Turn 11) incidents all triggered no "
                            "Safety Car or VSC, so they don't belong on this "
                            "list even though they're real, named moments. "
                            "The exact lap of 2024's Verstappen bollard VSC "
                            "varies across sources (19-23 all appear); 21 is "
                            "the most consistently cited and is used here."),
    },

    "monte carlo": {
        "name": "Circuit de Monaco",
        "location": "Monte Carlo, Monaco",
        "corners": 19,
        "length_km": 3.337,
        "view_box": [0, 0, 1000, 523],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 from a real, labelled reference image
        # (oversteer48.com's "Monaco circuit map with corner names" and its
        # matching DRS-zone map, same site/scale, cross-checked: corner 1
        # lands at the identical pixel position in both) as part of
        # rebuilding every circuit's map in that same visual format.
        # Corner-badge centroids extracted programmatically (HSV colour-
        # cluster centroid of each cyan badge), not eyeballed -- objective,
        # sub-pixel-consistent positions rather than a hand estimate.
        # Numbering matches Formula1.com's own named-corner list (Sainte
        # Devote=1 ... Antony Noghes=19). Verified 0 crossings, no
        # degenerate interior angle.
        "points": [
            ("SF", 210.0, 200.0), ("1", 375.9, 101.0), ("2", 571.9, 263.1),
            ("3", 638.9, 315.1), ("4", 709.9, 277.1), ("5", 814.9, 275.0),
            ("6", 811.9, 347.9), ("7", 865.9, 286.3), ("8", 905.0, 332.0),
            ("9", 711.0, 413.2), ("10", 506.5, 303.6), ("11", 473.8, 293.6),
            ("12", 363.6, 172.8), ("13", 307.6, 197.7), ("14", 299.9, 226.7),
            ("15", 218.8, 259.6), ("16", 207.5, 296.7), ("17", 183.7, 347.0),
            ("18", 172.5, 406.4), ("19", 104.5, 349.0),
        ],
        "corner_labels": [
            ["1", 376, 101], ["2", 572, 263], ["3", 639, 315], ["4", 710, 277],
            ["5", 815, 275], ["6", 812, 348], ["7", 866, 286], ["8", 905, 332],
            ["9", 711, 413], ["10", 507, 304], ["11", 474, 294], ["12", 364, 173],
            ["13", 308, 198], ["14", 300, 227], ["15", 219, 260], ["16", 208, 297],
            ["17", 184, 347], ["18", 173, 406], ["19", 105, 349],
        ],
        "start_finish": {"x1": 200, "y1": 189, "x2": 220, "y2": 211,
                          "label_x": 150, "label_y": 183},
        # DRS zone (single zone, shared by the start/finish straight,
        # Sainte Devote to Antony Noghes) per oversteer48.com's dedicated
        # DRS-zone map -- detection/activation marker centroids extracted
        # the same programmatic way as the corner badges above. The site
        # notes DRS itself ends after 2025 (replaced by "Straight Mode" in
        # 2026, with no such zone announced for Monaco) -- kept under DRS
        # terminology throughout this page to match the reference image's
        # own labelling rather than chase that rule-name change.
        "drs_zones": [
            {"detection": [177.0, 311.0], "activation": [141.0, 324.0]},
        ],
        # Speed trap per the same site: "inside the tunnel 188 metres
        # before Turn 10" -- placed along the 9->10 approach, closer to 10.
        "speed_trap": [598.0, 358.0],
        # Turn 13 (swimming pool entry) is drawn as a highlighted ring --
        # the repeat flashpoint (4 named incidents across 4 decades).
        "highlight_point": [307.6, 197.7],
        "headline": "The swimming pool section has claimed a car in four "
                     "different decades — 2003, 2008, 2011 and 2022.",
        "dek": ("Fourteen real, named incidents since 2003, and the clearest "
                "repeat is the swimming pool chicane: Frentzen (2003), "
                "Rosberg (2008), a three-car pile-up for Sutil/Alguersuari/"
                "Petrov (2011) and Mick Schumacher's car-splitting shunt "
                "(2022) have all ended there. La Rascasse has its own "
                "pattern too — Trulli mounting Chandhok's car in 2010, "
                "then Sauber team-mates Nasr and Ericsson colliding in 2016. "
                "And 2026 alone needed two separate stoppages at the very "
                "last corner, Anthony Noghes: Stroll's Safety Car crash, "
                "then Leclerc crashing into the barrier at the restart, "
                "forcing a red flag for a crumbling track surface."),
        "incidents": [
            {"year": 2026, "corner": "19", "corner_label": "Turn 19 (Antony Noghes)",
             "who": "Leclerc crashes on the SC restart, brake failure", "lap": 66,
             "type": "REDFLAG", "point": [104.5, 349.0],
             "source": "formula1.com / crash.net / gpfans.com"},
            {"year": 2026, "corner": "19", "corner_label": "Turn 19 (Antony Noghes)",
             "who": "Stroll crashes, engine-braking issue", "lap": 60, "type": "SC",
             "point": [104.5, 349.0],
             "source": "formula1.com / motorsport.com / skysports.com"},
            {"year": 2025, "corner": "8", "corner_label": "Turn 8 (Portier)",
             "who": "Bortoleto crashes after Antonelli battle", "lap": 1,
             "type": "VSC", "point": [905.0, 332.0],
             "source": "racefans.net / gpfans.com / crash.net"},
            {"year": 2024, "corner": "3", "corner_label": "Turn 3 (Massenet)",
             "who": "Pérez/Magnussen collide, Hülkenberg collected", "lap": 1,
             "type": "REDFLAG", "point": [638.9, 315.1],
             "source": "autosport.com / motorsport.com / racefans.net"},
            {"year": 2022, "corner": "15", "corner_label": "Turn 15 (Swimming Pool)",
             "who": "Schumacher crashes, car splits in half", "lap": 26,
             "type": "REDFLAG", "point": [218.8, 259.6],
             "source": "planetf1.com / espn.com / autosport.com"},
            {"year": 2018, "corner": "10", "corner_label": "Turn 10 (Nouvelle Chicane)",
             "who": "Leclerc's brakes fail, hits Hartley", "lap": 73, "type": "VSC",
             "point": [506.5, 303.6],
             "source": "racefans.net / espn.com"},
            {"year": 2016, "corner": "18", "corner_label": "Turn 18 (La Rascasse)",
             "who": "Nasr/Ericsson (Sauber team-mates) collide", "lap": 49,
             "type": "VSC", "point": [172.5, 406.4],
             "source": "espn.com / motorsport.com"},
            {"year": 2016, "corner": "3", "corner_label": "Turn 3 (Massenet)",
             "who": "Verstappen crashes", "lap": 35, "type": "VSC",
             "point": [638.9, 315.1],
             "source": "lightsoutblog.com / espn.com"},
            {"year": 2015, "corner": "1", "corner_label": "Turn 1 (Sainte Devote)",
             "who": "Verstappen hits Grosjean — first-ever F1 VSC", "lap": 64,
             "type": "VSC", "point": [375.9, 101.0],
             "source": "racefans.net / lightsoutblog.com"},
            {"year": 2013, "corner": "1", "corner_label": "Turn 1 (Sainte Devote)",
             "who": "Massa crashes, suspension failure", "lap": 30, "type": "SC",
             "point": [375.9, 101.0],
             "source": "cnn.com / autocarindia.com"},
            {"year": 2011, "corner": "13", "corner_label": "Turn 13 (Swimming Pool)",
             "who": "Sutil/Alguersuari/Petrov crash", "lap": 69, "type": "REDFLAG",
             "point": [307.6, 197.7],
             "source": "racefans.net / grandprix.com"},
            {"year": 2010, "corner": "18", "corner_label": "Turn 18 (La Rascasse)",
             "who": "Trulli mounts Chandhok's car", "lap": 75, "type": "SC",
             "point": [172.5, 406.4],
             "source": "autosport.com / crash.net"},
            {"year": 2008, "corner": "13", "corner_label": "Turn 13 (Swimming Pool)",
             "who": "Rosberg crashes hard entering the pool", "lap": 60,
             "type": "SC", "point": [307.6, 197.7],
             "source": "racefans.net / rte.ie / motorsportmagazine.com"},
            {"year": 2003, "corner": "14", "corner_label": "Turn 14 (Swimming Pool)",
             "who": "Frentzen crashes — Monaco's first-ever Safety Car", "lap": 2,
             "type": "SC", "point": [299.9, 226.7],
             "source": "grandprix.com / lightsoutblog.com"},
        ],
        "incidents_note": ("This isn't every Monaco incident since 2003, only "
                            "the ones public reporting let us confirm cleanly "
                            "enough to place at a specific corner. Left off "
                            "rather than guessed: the 2004 Schumacher/Montoya "
                            "tunnel collision happened UNDER an already-running "
                            "Safety Car (deployed for an earlier incident) "
                            "rather than triggering one itself; 2017's "
                            "Button/Wehrlein clash was reported only as "
                            "'before the tunnel,' not clearly Portier or the "
                            "tunnel itself; Leclerc's 2021 swimming-pool crash "
                            "was real and well documented but happened in "
                            "qualifying, not the race. Ayrton Senna's famous "
                            "1988 retirement at Portier isn't included for a "
                            "different reason — it predates the Safety Car's "
                            "1993 introduction to F1 entirely, so there was no "
                            "SC/VSC/red flag to record."),
    },

    "zandvoort": {
        "name": "Circuit Zandvoort",
        "location": "Zandvoort, Netherlands",
        "corners": 14,
        "length_km": 4.259,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024 Dutch
        # Grand Prix - Event Notes - Circuit Map" PDF (fia.com), gridded
        # and verified against actual track-fill pixels (not the separate
        # yellow "FIA light panel" numbering, which shares some digits
        # with the blue corner numbers but is a different sequence), as
        # part of rebuilding every circuit's map in the new visual format.
        # Turns 3 and 13/14 are genuinely banked in real life
        # (Hugenholtzbocht, Arie Luyendijkbocht) -- approximated as tight
        # loops in this 2D plan view. Verified 0 crossings, no degenerate
        # interior angle.
        "points": [
            ("SF", 230.0, 1210.0), ("1", 540.0, 805.0), ("2", 500.0, 1165.0),
            ("3", 390.0, 1320.0), ("4", 655.0, 1350.0), ("5", 900.0, 1265.0),
            ("6", 1128.0, 1245.0), ("7", 1467.0, 1322.0), ("8", 1305.0, 1678.0),
            ("9", 1083.0, 1595.0), ("10", 1275.0, 1425.0), ("11", 575.0, 1460.0),
            ("12", 495.0, 1490.0), ("13", 443.0, 1856.0), ("14", 200.0, 1780.0),
        ],
        "corner_labels": [
            ["1", 540, 805], ["2", 500, 1165], ["3", 390, 1320], ["4", 655, 1350],
            ["5", 900, 1265], ["6", 1128, 1245], ["7", 1467, 1322], ["8", 1305, 1678],
            ["9", 1083, 1595], ["10", 1275, 1425], ["11", 575, 1460], ["12", 495, 1490],
            ["13", 443, 1856], ["14", 200, 1780],
        ],
        "start_finish": {"x1": 212, "y1": 1192, "x2": 250, "y2": 1230,
                          "label_x": 268, "label_y": 1238},
        # DRS: two zones per the FIA map's own legend ("Detection1 at
        # entry to T10", "Detection2 20m after T12"), marker positions
        # read directly off the PDF. Speed trap "95m before Turn 1", same
        # way.
        "drs_zones": [
            {"detection": [1330.0, 1460.0], "activation": [1195.0, 1355.0]},
            {"detection": [445.0, 1545.0], "activation": [360.0, 1830.0]},
        ],
        "speed_trap": [415.0, 920.0],
        # Turn 3 (the banked Hugenholtzbocht) is drawn as a highlighted ring
        # -- the repeat flashpoint (2 separate Safety Cars in 2025 alone).
        "highlight_point": [390.0, 1320.0],
        "headline": "Turn 3 — the banked Hugenholtzbocht — triggered two "
                     "separate Safety Cars in the same 2025 race alone.",
        "dek": ("Eight real, named incidents since Zandvoort's 2021 return, "
                "and the clearest repeat is Turn 3: Hamilton crashed there to "
                "bring out the Safety Car on lap 22 of 2025's race, and that "
                "same afternoon Antonelli tagged Leclerc into the wall at the "
                "identical corner on lap 53. The other repeat is Turn 1, off "
                "the pit straight: Bottas's engine failure stopped there in "
                "2022, and Zhou's rain crash there in 2023 escalated into the "
                "circuit's only red flag inside a Grand Prix. 2021 and 2024 "
                "both ran their full distance with no Safety Car, VSC or red "
                "flag at all."),
        "incidents": [
            {"year": 2026, "corner": "14", "corner_label": "Turn 14 (Arie Luyendijkbocht)",
             "who": "Verstappen crashes on the opening lap, wet patch on the banking",
             "lap": 1, "type": "REDFLAG", "point": [200.0, 1780.0],
             "source": "formula1.com / motorsport.com / en.wikipedia.org"},
            {"year": 2026, "corner": "5", "corner_label": "Turn 5",
             "who": "Sainz/Albon (Williams teammates) collide, debris", "lap": 70,
             "type": "VSC", "point": [900.0, 1265.0],
             "source": "en.wikipedia.org"},
            {"year": 2025, "corner": "8", "corner_label": "Turn 8 (Mastersbocht)",
             "who": "Norris retires, car emitting smoke", "lap": 65, "type": "SC",
             "point": [1305.0, 1678.0],
             "source": "en.wikipedia.org"},
            {"year": 2025, "corner": "3", "corner_label": "Turn 3 (Hugenholtzbocht)",
             "who": "Leclerc crashes after contact from Antonelli", "lap": 53,
             "type": "SC", "point": [390.0, 1320.0],
             "source": "racingnews365.com / motorsport.com"},
            {"year": 2025, "corner": "3", "corner_label": "Turn 3 (Hugenholtzbocht)",
             "who": "Hamilton crashes heavily", "lap": 22, "type": "SC",
             "point": [390.0, 1320.0],
             "source": "en.wikipedia.org"},
            {"year": 2023, "corner": "1", "corner_label": "Turn 1 (Tarzanbocht)",
             "who": "Zhou aquaplanes into the barrier in heavy rain", "lap": 64,
             "type": "REDFLAG", "point": [540.0, 805.0],
             "source": "motorsport.com / racefans.net"},
            {"year": 2023, "corner": "9", "corner_label": "Turn 9",
             "who": "Sargeant crashes, loses hydraulic/steering assist", "lap": 17,
             "type": "SC", "point": [1060.0, 1395.0],
             "source": "racingnews365.com / gpfans.com"},
            {"year": 2022, "corner": "1", "corner_label": "Turn 1 (Tarzanbocht)",
             "who": "Bottas retires, engine failure approaching the corner",
             "lap": 55, "type": "SC", "point": [540.0, 805.0],
             "source": "en.wikipedia.org / lightsoutblog.com"},
        ],
        "incidents_note": ("This is every Dutch GP Safety Car/VSC/red flag "
                            "since Zandvoort's 2021 return that public "
                            "reporting let us confirm to a specific corner -- "
                            "2021 and 2024 both ran clean, full-distance races "
                            "with no caution at all, a genuine gap rather than "
                            "a missing data point. Left off rather than "
                            "guessed: Tsunoda's 2022 VSC-triggering retirement "
                            "(lap 47) -- sources describe an earlier stop at "
                            "the exit of Turn 4 but don't name where his "
                            "final, VSC-triggering stop happened; Ocon's 2026 "
                            "VSC-triggering retirement (lap 55) -- no source "
                            "names a corner; and a lap-31 2025 VSC for track "
                            "debris, where one account ties it to a Sainz/"
                            "Lawson clash but another separately places that "
                            "contact at Turn 1 on lap 7 with no caution "
                            "attached — conflicting enough to leave out "
                            "rather than guess."),
    },

    "hungaroring": {
        "name": "Hungaroring",
        "location": "Mogyoród, Hungary",
        "corners": 14,
        "length_km": 4.381,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2025
        # Budapest Event - Circuit Map" PDF (fia.com) as part of
        # rebuilding every circuit's map in the new visual format.
        # Corner-number positions read directly off the PDF's own blue
        # corner labels (distinct from the yellow FIA-light-panel
        # numbering and the orange marshal-post "M#" labels, which share
        # some digits). 1A and 12A are the map's own sub-labelled kinks
        # within the Turn 1 and Turn 12/13 complexes, included as extra
        # polyline points but not counted in the corners total (14,
        # matching the map's own numbering). Verified 0 crossings, no
        # degenerate interior angle.
        "points": [
            ("SF", 760.0, 1830.0), ("1", 275.0, 1290.0), ("1A", 365.0, 1290.0),
            ("2", 770.0, 1500.0), ("3", 745.0, 1270.0), ("4", 965.0, 815.0),
            ("5", 1000.0, 540.0), ("6", 1270.0, 765.0), ("7", 1225.0, 805.0),
            ("8", 1280.0, 955.0), ("9", 1430.0, 1020.0), ("10", 1355.0, 1245.0),
            ("11", 1420.0, 1455.0), ("12", 1200.0, 1680.0), ("12A", 1050.0, 1660.0),
            ("13", 900.0, 1655.0), ("14", 1020.0, 1850.0),
        ],
        "corner_labels": [
            ["1", 275, 1290], ["1A", 365, 1290], ["2", 770, 1500], ["3", 745, 1270],
            ["4", 965, 815], ["5", 1000, 540], ["6", 1270, 765], ["7", 1225, 805],
            ["8", 1280, 955], ["9", 1430, 1020], ["10", 1355, 1245], ["11", 1420, 1455],
            ["12", 1200, 1680], ["12A", 1050, 1660], ["13", 900, 1655], ["14", 1020, 1850],
        ],
        "start_finish": {"x1": 740, "y1": 1810, "x2": 780, "y2": 1850,
                          "label_x": 800, "label_y": 1790},
        # DRS: a single detection point per the FIA map's own legend
        # ("Detection 5m before T14"), feeding two activation points
        # further round the lap ("Activation1 40m after T14",
        # "Activation2 6m after T1") -- this page renders the detection
        # dot only, so only the one real detection point is stored.
        # Marker position read directly off the PDF.
        "drs_zones": [
            {"detection": [1120.0, 1660.0], "activation": [950.0, 1930.0]},
        ],
        "speed_trap": [550.0, 1595.0],
        # Turn 2 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (2 named incidents in back-to-back years, 2017/2018,
        # both involving Verstappen).
        "highlight_point": [770.0, 1500.0],
        "headline": "Turn 2 has caused a real, named Safety Car or VSC in "
                     "back-to-back years — 2017 and 2018.",
        "dek": ("Five real, named incidents since 2014, and the tightest "
                "repeat is Turn 2: Daniel Ricciardo was eliminated there "
                "after contact with team-mate Max Verstappen in 2017, then "
                "Verstappen's own engine let go accelerating out of the "
                "same corner a year later. Turn 1 has its own pattern "
                "across a longer span — Nico Hülkenberg's front wing "
                "failure pitched him into the Turn 1 barrier in 2015, and "
                "Valtteri Bottas triggered a five-car pile-up and red flag "
                "there in 2021."),
        "incidents": [
            {"year": 2021, "corner": "1", "corner_label": "Turn 1",
             "who": "Bottas triggers a multi-car pile-up (Norris, "
                    "Verstappen, Pérez, Stroll, Leclerc all collected)",
             "lap": 1, "type": "REDFLAG", "point": [275.0, 1290.0],
             "source": "racefans.net / en.wikipedia.org"},
            {"year": 2018, "corner": "2", "corner_label": "Turn 2",
             "who": "Verstappen retires, MGU-K failure accelerating out of "
                    "Turn 2", "lap": 6, "type": "VSC", "point": [770.0, 1500.0],
             "source": "motorsportmagazine.com"},
            {"year": 2017, "corner": "2", "corner_label": "Turn 2",
             "who": "Ricciardo eliminated after contact with team-mate "
                    "Verstappen", "lap": 2, "type": "SC",
             "point": [770.0, 1500.0],
             "source": "en.wikipedia.org / motorsport.com"},
            {"year": 2015, "corner": "1", "corner_label": "Turn 1",
             "who": "Hülkenberg's front wing fails, crashes into the "
                    "tyre barrier", "lap": 42, "type": "SC",
             "point": [275.0, 1290.0],
             "source": "autosport.com"},
            {"year": 2014, "corner": "14", "corner_label": "Turn 14 (final corner)",
             "who": "Pérez crashes into the pit wall exiting the final corner",
             "lap": 22, "type": "SC", "point": [1020.0, 1850.0],
             "source": "racefans.net / bleacherreport.com"},
        ],
        "incidents_note": ("This isn't every Hungarian GP incident since "
                            "2006, only the ones public reporting let us "
                            "confirm cleanly enough to place at a specific "
                            "corner. Several real, well-documented cautions "
                            "were left off rather than guessed: Räikkönen's "
                            "2006 collision with Liuzzi (Safety Car, no "
                            "corner given by any source), 2010's Liuzzi "
                            "front-wing-debris Safety Car, 2018's separate "
                            "lap-51 Vandoorne VSC, and 2022's two VSCs "
                            "(lap-1 contact debris, Bottas's late power-unit "
                            "retirement) all came back with no corner "
                            "specific enough to plot. 2026's Piastri VSC "
                            "(gearbox failure) is a genuine, recent example "
                            "excluded for a real reason, not an oversight: "
                            "one account places it 'between turns one and "
                            "two' while another says 'exit of Turn 3' — a "
                            "real conflict on the exact corner. 2023, 2024, "
                            "2025, 2020, 2019, 2016 and 2013 each ran their "
                            "full race distance with no Safety Car, VSC or "
                            "red flag at all, not missing data points. "
                            "Tsunoda's much-covered 2024 Turn 5 shunt "
                            "happened in qualifying, not the race, so it "
                            "doesn't belong on this list either."),
    },

    "monza": {
        "name": "Autodromo Nazionale Monza",
        "location": "Monza, Italy",
        "corners": 11,
        "length_km": 5.793,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2025 Monza
        # Event - Circuit Map" PDF (fia.com) as part of rebuilding every
        # circuit's map in the new visual format. Corner-number positions
        # read directly off the PDF's own blue corner labels, not label
        # text or the map's separate "FIA LIGHT PANEL" numbering (a
        # similarly-numbered but distinct sequence on the same map).
        # Monza is a fast, chicane-based lap, not a crossover layout --
        # verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 330.0, 1700.0), ("1", 425.0, 1070.0), ("2", 485.0, 1078.0),
            ("3", 497.0, 680.0), ("4", 968.0, 645.0), ("5", 990.0, 560.0),
            ("6", 1280.0, 518.0), ("7", 1335.0, 795.0), ("8", 662.0, 1238.0),
            ("9", 670.0, 1313.0), ("10", 645.0, 1368.0), ("11", 455.0, 1965.0),
        ],
        "corner_labels": [
            ["1", 425, 1070], ["2", 485, 1078], ["3", 497, 680], ["4", 968, 645],
            ["5", 990, 560], ["6", 1280, 518], ["7", 1335, 795], ["8", 662, 1238],
            ["9", 670, 1313], ["10", 645, 1368], ["11", 455, 1965],
        ],
        "start_finish": {"x1": 315, "y1": 1680, "x2": 345, "y2": 1720,
                          "label_x": 355, "label_y": 1730},
        # DRS: two zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "212m before Turn 1",
        # same way.
        "drs_zones": [
            {"detection": [1295.0, 668.0], "activation": [1195.0, 820.0]},
            {"detection": [305.0, 1945.0], "activation": [165.0, 1640.0]},
        ],
        "speed_trap": [410.0, 1220.0],
        # Turn 1 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (3 named incidents, 2011/2018/2019).
        "highlight_point": [425.0, 1070.0],
        "headline": "Turn 1 has triggered a real, named Safety Car or VSC "
                     "in three separate years — 2011, 2018 and 2019.",
        "dek": ("Ten real, named incidents since 2000, and the clearest "
                "repeat is Turn 1, the Variante del Rettifilo — the "
                "heaviest braking zone on the lap, arriving straight off the "
                "fastest part of the track, has swallowed cars converging on "
                "it at the start in 2011 (Liuzzi collects Rosberg and Petrov "
                "after contact with Kovalainen), 2018 (Hartley pincered by "
                "Vandoorne and Ericsson) and 2019 (Kvyat's engine fails "
                "right there, late in the race). The Parabolica has an "
                "eerier repeat: Charles Leclerc has caused both of Monza's "
                "only two red flags this century — 2020 and 2026, both "
                "losing the rear exiting the final corner. The Variante "
                "della Roggia bookends two very different eras too: the "
                "marshal-fatality Safety Car of 2000 and Giovinazzi's spin "
                "there in 2021."),
        "incidents": [
            {"year": 2026, "corner": "11", "corner_label": "Turn 11 (Parabolica)",
             "who": "Leclerc crashes exiting the corner after contact with Hamilton",
             "lap": 2, "type": "REDFLAG", "point": [455.0, 1965.0],
             "source": "formula1.com / the-race.com / racefans.net"},
            {"year": 2022, "corner": "6-7", "corner_label": "Turns 6/7 (between the Lesmos)",
             "who": "Ricciardo stops trackside, mechanical failure; race finishes under SC",
             "lap": 48, "type": "SC", "point": [1307.5, 656.5],
             "source": "racefans.net / autosport.com"},
            {"year": 2021, "corner": "2", "corner_label": "Turn 2 (Rettifilo chicane)",
             "who": "Verstappen lands on Hamilton after collision", "lap": 26,
             "type": "SC", "point": [485.0, 1078.0],
             "source": "motorsportmagazine.com / racefans.net / espn.com"},
            {"year": 2021, "corner": "4-5", "corner_label": "Turns 4/5 (Variante della Roggia)",
             "who": "Giovinazzi runs across the chicane after a failed pass, clips Sainz",
             "lap": 1, "type": "VSC", "point": [979.0, 602.5],
             "source": "motorsport.com"},
            {"year": 2020, "corner": "11", "corner_label": "Turn 11 (Parabolica)",
             "who": "Leclerc crashes, Monza's first red flag since 1995", "lap": 23,
             "type": "REDFLAG", "point": [455.0, 1965.0],
             "source": "en.wikipedia.org / racefans.net"},
            {"year": 2019, "corner": "1", "corner_label": "Turn 1",
             "who": "Kvyat stops, engine failure", "lap": 31, "type": "VSC",
             "point": [425.0, 1070.0],
             "source": "lightsoutblog.com"},
            {"year": 2018, "corner": "1", "corner_label": "Turn 1",
             "who": "Hartley pincered by Vandoorne and Ericsson", "lap": 1,
             "type": "SC", "point": [425.0, 1070.0],
             "source": "motorsportmagazine.com / talkmotorsport.co.nz"},
            {"year": 2011, "corner": "1", "corner_label": "Turn 1",
             "who": "Liuzzi collects Rosberg and Petrov after contact with Kovalainen",
             "lap": 1, "type": "SC", "point": [425.0, 1070.0],
             "source": "racefans.net / formula1.com / crash.net"},
            {"year": 2007, "corner": "3", "corner_label": "Turn 3 (Curva Grande)",
             "who": "Coulthard crashes, car failure", "lap": 2, "type": "SC",
             "point": [497.0, 680.0],
             "source": "racefans.net"},
            {"year": 2000, "corner": "4-5", "corner_label": "Turns 4/5 (Variante della Roggia)",
             "who": "Frentzen/Trulli/Coulthard/Barrichello incident — marshal "
                    "Paolo Gislimberti fatally struck by a flying wheel",
             "lap": 1, "type": "SC", "point": [979.0, 602.5],
             "source": "grandprix.com / en.wikipedia.org / racefans.net"},
        ],
        "incidents_note": ("This isn't every Monza incident since 2000, only "
                            "the ones public reporting let us confirm cleanly "
                            "enough to place at a specific corner. Left off "
                            "rather than guessed: 2019's Sainz VSC (stopped at "
                            "pit exit, not a numbered corner) and 2020's "
                            "Magnussen SC (stopped near pit entry); 2022's "
                            "Vettel VSC (lap 12) was never reported against a "
                            "specific corner. The 2026 Hamilton/Leclerc contact "
                            "at Turn 2 was real and heavily covered but "
                            "triggered no SC/VSC/red flag (stewards took no "
                            "action), so it doesn't belong on this list. 2025's "
                            "Italian Grand Prix ran its full distance with no "
                            "Safety Car, VSC or red flag at all, confirmed "
                            "across multiple race reports, not a missing data "
                            "point. Corners before 1972 (when the two "
                            "chicanes were added to slow the circuit down) "
                            "aren't used here at all — 1978's Ronnie Peterson "
                            "fatality and 1961's disaster both predate the "
                            "Safety Car's own introduction to F1 in 1973."),
    },

    "spa-francorchamps": {
        "name": "Circuit de Spa-Francorchamps",
        "location": "Stavelot, Belgium",
        "corners": 19,
        "length_km": 7.004,
        "view_box": [0, 0, 1654, 2200],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024 Spa
        # Francorchamps Event - Circuit Map" PDF (fia.com), read corner-by-
        # corner off the actual track-edge pixels, as part of rebuilding
        # every circuit's map in the new visual format. The map's blue
        # "CORNER NUMBER" labels (1-19) were carefully kept separate from
        # its yellow "FIA LIGHT PANEL" boxes (01-21) -- a visually similar
        # but unrelated numbering on the same map; several tight clusters
        # (10/11, 18/19) were individually re-cropped and re-verified after
        # an initial pass misplaced two other circuits' own tight clusters
        # this same session. Corner-to-name mapping (La Source, Eau Rouge/
        # Raidillon, Les Combes, Pouhon, Fagnes, Blanchimont, Bus Stop,
        # etc.) cross-checked against formula1.com's own named-corner list
        # and matches the pixel-read topology. Verified 0 crossings, no
        # degenerate interior angle.
        "points": [
            ("SF", 715.0, 800.0), ("1", 582.0, 500.0), ("2", 998.0, 852.0),
            ("3", 1100.0, 878.0), ("4", 1072.0, 965.0), ("5", 1468.0, 1790.0),
            ("6", 1360.0, 1820.0), ("7", 1388.0, 1933.0), ("8", 1145.0, 2115.0),
            ("9", 1235.0, 1947.0), ("10", 1182.0, 1545.0), ("11", 997.0, 1598.0),
            ("12", 865.0, 1898.0), ("13", 725.0, 1830.0), ("14", 590.0, 2010.0),
            ("15", 465.0, 1925.0), ("16", 785.0, 1510.0), ("17", 855.0, 1330.0),
            ("18", 750.0, 910.0), ("19", 870.0, 913.0),
        ],
        "corner_labels": [
            ["1", 582, 500], ["2", 998, 852], ["3", 1100, 878], ["4", 1072, 965],
            ["5", 1468, 1790], ["6", 1360, 1820], ["7", 1388, 1933], ["8", 1145, 2115],
            ["9", 1235, 1947], ["10", 1182, 1545], ["11", 997, 1598], ["12", 865, 1898],
            ["13", 725, 1830], ["14", 590, 2010], ["15", 465, 1925], ["16", 785, 1510],
            ["17", 855, 1330], ["18", 750, 910], ["19", 870, 913],
        ],
        "start_finish": {"x1": 695, "y1": 780, "x2": 735, "y2": 820,
                          "label_x": 755, "label_y": 770},
        # DRS: two zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "30m after Turn 4", same
        # way.
        "drs_zones": [
            {"detection": [870.0, 690.0], "activation": [1245.0, 1195.0]},
            {"detection": [795.0, 1070.0], "activation": [825.0, 878.0]},
        ],
        "speed_trap": [1090.0, 1000.0],
        # Turn 1 (La Source) is drawn as a highlighted ring on the page --
        # the repeat flashpoint (5 named incidents across 4 different
        # years, including twice in the very same 1998 race).
        "highlight_point": [582.0, 500.0],
        "headline": "Turn 1 (La Source) has caused a Safety Car or Red "
                     "Flag in 4 separate years — including twice in the "
                     "very same 1998 race.",
        "dek": ("Twenty real, named incidents across Spa's long history, and "
                "the clearest repeat is Turn 1 — the tight hairpin right "
                "after the start/finish straight has triggered chaos in "
                "1998 (a 13-car red-flag pileup on the first start, then a "
                "Hakkinen/Herbert Safety Car on the second), 2012 (Grosjean "
                "launched over Alonso), 2018 (Hülkenberg into Alonso, who "
                "flew over Leclerc's halo) and 2019 (Räikkönen/"
                "Verstappen). Les Combes has its own repeat pattern across "
                "an even wider spread of eras — 2009, 2011, 2016 and 2026 "
                "all saw a Safety Car or VSC start there. And Spa's length "
                "and weather have twice cancelled a race outright: 2021's "
                "near-total washout (the entire race classified from barely "
                "more than one lap behind the Safety Car) and 2025's "
                "rain-delayed start, both red-flagged before real racing "
                "could begin."),
        "incidents": [
            {"year": 2026, "corner": "5", "corner_label": "Turn 5 (Les Combes)",
             "who": "Hamilton understeers into Russell, who spins into the gravel",
             "lap": 1, "type": "SC", "point": [1468.0, 1790.0],
             "source": "formula1.com / grandprix247.com"},
            {"year": 2025, "corner": "straight", "corner_label": "Start/finish straight",
             "who": "Red-flagged on the formation lap for torrential rain; "
                    "race delayed ~80 minutes, restarted behind the Safety Car",
             "lap": 0, "type": "REDFLAG", "point": [715.0, 800.0],
             "source": "crash.net / planetf1.com / racefans.net"},
            {"year": 2022, "corner": "6", "corner_label": "Turn 6 (Les Combes)",
             "who": "Latifi runs wide exiting Les Combes and collects Bottas; "
                    "Hamilton also stranded", "lap": 2, "type": "SC",
             "point": [1360.0, 1820.0],
             "source": "en.wikipedia.org"},
            {"year": 2021, "corner": "straight", "corner_label": "Start/finish straight",
             "who": "Race red-flagged for rain after 2 laps behind the Safety "
                    "Car and never restarted — classified from lap 1, half points",
             "lap": 3, "type": "REDFLAG", "point": [715.0, 800.0],
             "source": "en.wikipedia.org / formula1.com"},
            {"year": 2020, "corner": "14", "corner_label": "Turn 14 (Campus)",
             "who": "Giovinazzi crashes exiting the corner, wheel hits Russell's car",
             "lap": 10, "type": "SC", "point": [590.0, 2010.0],
             "source": "en.wikipedia.org"},
            {"year": 2019, "corner": "1", "corner_label": "Turn 1 (La Source)",
             "who": "Räikkönen turns into Verstappen, who later hits the "
                    "Turn 4 barrier", "lap": 1, "type": "SC",
             "point": [582.0, 500.0],
             "source": "en.wikipedia.org / lightsoutblog.com"},
            {"year": 2018, "corner": "1", "corner_label": "Turn 1 (La Source)",
             "who": "Hülkenberg hits Alonso, who flies over Leclerc's halo",
             "lap": 1, "type": "SC", "point": [582.0, 500.0],
             "source": "racefans.net / espn.com"},
            {"year": 2017, "corner": "2", "corner_label": "Turn 2 (Eau Rouge)",
             "who": "Pérez squeezes Ocon (Force India teammates), debris SC",
             "lap": 30, "type": "SC", "point": [998.0, 852.0],
             "source": "racefans.net / motorsport.com"},
            {"year": 2016, "corner": "3", "corner_label": "Turn 3 (Raidillon)",
             "who": "Magnussen crashes at 12.5g, damages the barrier",
             "lap": 9, "type": "REDFLAG", "point": [1100.0, 878.0],
             "source": "en.wikipedia.org / lightsoutblog.com"},
            {"year": 2016, "corner": "5", "corner_label": "Turn 5 (Les Combes)",
             "who": "Sainz, tyre failure", "lap": 1, "type": "VSC",
             "point": [1468.0, 1790.0],
             "source": "en.wikipedia.org / lightsoutblog.com"},
            {"year": 2015, "corner": "18", "corner_label": "Turn 18 (Bus Stop)",
             "who": "Ricciardo retires, system failure — F1's first-ever VSC",
             "lap": 20, "type": "VSC", "point": [750.0, 910.0],
             "source": "lightsoutblog.com / fia.com"},
            {"year": 2012, "corner": "1", "corner_label": "Turn 1 (La Source)",
             "who": "Grosjean launches over Alonso; Hamilton, Pérez, "
                    "Kobayashi also collected", "lap": 1, "type": "SC",
             "point": [582.0, 500.0],
             "source": "racefans.net / en.wikipedia.org"},
            {"year": 2011, "corner": "5", "corner_label": "Turn 5 (Les Combes)",
             "who": "Hamilton and Kobayashi collide, Hamilton retires",
             "lap": 13, "type": "SC", "point": [1468.0, 1790.0],
             "source": "en.wikipedia.org"},
            {"year": 2009, "corner": "5", "corner_label": "Turn 5 (Les Combes)",
             "who": "Grosjean into Button; Hamilton and Alguersuari also crash",
             "lap": 1, "type": "SC", "point": [1468.0, 1790.0],
             "source": "en.wikipedia.org"},
            {"year": 2005, "corner": "3", "corner_label": "Turn 3 (Raidillon)",
             "who": "Fisichella spins and hits the barrier heavily",
             "lap": 11, "type": "SC", "point": [1100.0, 878.0],
             "source": "autosport.com / en.wikipedia.org"},
            {"year": 2004, "corner": "straight", "corner_label": "Kemmel Straight",
             "who": "Coulthard hits the back of Klien, debris in bodywork",
             "lap": 39, "type": "SC", "point": [1270.0, 1377.5],
             "source": "en.wikipedia.org / lightsoutblog.com"},
            {"year": 2004, "corner": "straight", "corner_label": "Kemmel Straight",
             "who": "Button, rear tyre failure at ~205mph, hits Baumgartner",
             "lap": 31, "type": "SC", "point": [1270.0, 1377.5],
             "source": "en.wikipedia.org / lightsoutblog.com"},
            {"year": 2004, "corner": "2", "corner_label": "Turn 2 (Eau Rouge)",
             "who": "Sato/Webber/Pantano/Bruni collide, fire on Bruni's car",
             "lap": 1, "type": "SC", "point": [998.0, 852.0],
             "source": "en.wikipedia.org / lightsoutblog.com"},
            {"year": 1998, "corner": "1", "corner_label": "Turn 1 (La Source)",
             "who": "Häkkinen spins, Herbert crashes into him (second start)",
             "lap": 1, "type": "SC", "point": [582.0, 500.0],
             "source": "grandprix.com / lightsoutblog.com"},
            {"year": 1998, "corner": "1", "corner_label": "Turn 1 (La Source)",
             "who": "13-car pileup on the run out of La Source in the rain "
                    "(first start)", "lap": 1, "type": "REDFLAG",
             "point": [582.0, 500.0],
             "source": "formula1.com / en.wikipedia.org"},
        ],
        "incidents_note": ("This isn't every Belgian GP incident on record, "
                            "only the ones public reporting let us confirm "
                            "cleanly enough to place at a specific corner. "
                            "Left off rather than guessed: a widely-repeated "
                            "claim of a lap-28 Fisichella/Nakano Bus Stop "
                            "collision in the 1998 race came back "
                            "contradicted by other sources (Fisichella "
                            "actually retired lap 26 with no Bus Stop "
                            "mention, and Nakano finished the race) and was "
                            "dropped. Several other listed cautions (1995, "
                            "1996, 1997, 2000, a second 2010 incident) had no "
                            "corner named in any source and are excluded. "
                            "The 2023 Belgian Grand Prix ran its full race "
                            "distance clean — no Safety Car, VSC or red "
                            "flag at all (that weekend's SC drama was "
                            "entirely in the Sprint, excluded here, matching "
                            "the convention used elsewhere in this file). "
                            "2017's earlier lap-1 Pérez/Ocon contact (a "
                            "separate incident from their SC-triggering "
                            "lap-30 clash) isn't confirmed to have itself "
                            "caused a caution, so only the lap-30 one is "
                            "listed."),
    },

    "silverstone": {
        "name": "Silverstone Circuit",
        "location": "Silverstone, United Kingdom",
        "corners": 18,
        "length_km": 5.891,
        "view_box": [0, 0, 1654, 2200],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2026
        # Silverstone Event - Circuit Map" PDF (fia.com) as part of
        # rebuilding every circuit's map in the new visual format.
        # Corner-number positions read directly off the PDF's own blue
        # corner labels (this map's yellow boxes are a separate "FIA
        # Marshal Light No." sequence, not corner numbers); tight clusters
        # (3/4/5, 10-14, 16/17/18) individually re-cropped and verified.
        # Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 445.0, 1560.0), ("1", 700.0, 1245.0), ("2", 848.0, 1298.0),
            ("3", 1023.0, 1135.0), ("4", 1098.0, 1283.0), ("5", 1158.0, 1108.0),
            ("6", 700.0, 765.0), ("7", 603.0, 860.0), ("8", 660.0, 620.0),
            ("9", 1120.0, 580.0), ("10", 1193.0, 1037.0), ("11", 1275.0, 1095.0),
            ("12", 1263.0, 1205.0), ("13", 1308.0, 1310.0), ("14", 1147.0, 1375.0),
            ("15", 815.0, 1935.0), ("16", 565.0, 1690.0), ("17", 505.0, 1775.0),
            ("18", 395.0, 1615.0),
        ],
        "corner_labels": [
            ["1", 700, 1245], ["2", 848, 1298], ["3", 1023, 1135], ["4", 1098, 1283],
            ["5", 1158, 1108], ["6", 700, 765], ["7", 603, 860], ["8", 660, 620],
            ["9", 1120, 580], ["10", 1193, 1037], ["11", 1275, 1095], ["12", 1263, 1205],
            ["13", 1308, 1310], ["14", 1147, 1375], ["15", 815, 1935],
            ["16", 565, 1690], ["17", 505, 1775], ["18", 395, 1615],
        ],
        "start_finish": {"x1": 425, "y1": 1540, "x2": 465, "y2": 1580,
                          "label_x": 485, "label_y": 1595},
        # DRS: two zones per the FIA map's own legend ("Detection1 25m
        # before T3", "Detection2 at T11", "Activation1 30m after T5",
        # "Activation2 at T14"), marker positions read directly off the
        # PDF. Speed trap "140m before Turn 15", same way.
        "drs_zones": [
            {"detection": [1010.0, 1115.0], "activation": [1080.0, 980.0]},
            {"detection": [1275.0, 1095.0], "activation": [1147.0, 1375.0]},
        ],
        "speed_trap": [895.0, 1780.0],
        # Turn 1 (Abbey) is drawn as a highlighted ring on the page -- the
        # repeat flashpoint (3 named incidents across 3 different eras:
        # 2016/2018/2022, and 3 different caution types).
        "highlight_point": [700.0, 1245.0],
        "headline": "Turn 1 (Abbey) has triggered a real, named caution in "
                     "three different eras — 2016, 2018 and 2022.",
        "dek": ("Nine real, named incidents since 2014, and the clearest "
                "repeat is Abbey — the fast right-hander right after the "
                "pit straight has caught out Wehrlein aquaplaning there in "
                "2016, Ericsson crashing in 2018, and Zhou's frightening "
                "barrel roll there in 2022. The next-clearest pattern is "
                "Copse, the daunting high-speed right-hander a third of the "
                "way round the lap — Grosjean and Sainz collided there in "
                "2018, and Verstappen and Hamilton's title-fight crash there "
                "in 2021 needed a full red flag to repair the barrier. "
                "2025's rain-hit race alone needed separate stoppages at "
                "The Loop and Farm inside the first six laps."),
        "incidents": [
            {"year": 2025, "corner": "2", "corner_label": "Turn 2 (Farm)",
             "who": "Bortoleto spins, damages rear wing", "lap": 6, "type": "VSC",
             "point": [848.0, 1298.0],
             "source": "racefans.net"},
            {"year": 2025, "corner": "4", "corner_label": "Turn 4 (The Loop)",
             "who": "Ocon collides with Lawson", "lap": 1, "type": "VSC",
             "point": [1098.0, 1283.0],
             "source": "lightsoutblog.com / medium.com"},
            {"year": 2023, "corner": "straight", "corner_label": "Wellington Straight",
             "who": "Magnussen, power unit fire", "lap": 33, "type": "SC",
             "point": [929.0, 936.5],
             "source": "formula1.com"},
            {"year": 2022, "corner": "1", "corner_label": "Turn 1 (Abbey)",
             "who": "Zhou barrel-rolls after contact with Russell/Gasly",
             "lap": 1, "type": "REDFLAG", "point": [700.0, 1245.0],
             "source": "motorsport.com / skysports.com"},
            {"year": 2021, "corner": "9", "corner_label": "Turn 9 (Copse)",
             "who": "Verstappen/Hamilton collide", "lap": 1, "type": "REDFLAG",
             "point": [1120.0, 580.0],
             "source": "racefans.net / autosport.com"},
            {"year": 2018, "corner": "9", "corner_label": "Turn 9 (Copse)",
             "who": "Grosjean/Sainz collide", "lap": 38, "type": "SC",
             "point": [1120.0, 580.0],
             "source": "motorsport.com"},
            {"year": 2018, "corner": "1", "corner_label": "Turn 1 (Abbey)",
             "who": "Ericsson crashes", "lap": 32, "type": "SC",
             "point": [700.0, 1245.0],
             "source": "lightsoutblog.com"},
            {"year": 2016, "corner": "1", "corner_label": "Turn 1 (Abbey)",
             "who": "Wehrlein aquaplanes", "lap": 7, "type": "VSC",
             "point": [700.0, 1245.0],
             "source": "skysports.com"},
            {"year": 2014, "corner": "5", "corner_label": "Turn 5 (Aintree)",
             "who": "Räikkönen runs wide, crashes, collects Massa", "lap": 1,
             "type": "REDFLAG", "point": [1158.0, 1108.0],
             "source": "racefans.net / bleacherreport.com"},
        ],
        "incidents_note": ("This isn't every British GP incident since 2014, "
                            "only the ones public reporting let us confirm "
                            "cleanly enough to place at a specific corner. "
                            "Left off rather than guessed: 2019's Giovinazzi "
                            "spin (the actual Safety Car trigger that year) "
                            "came back with sources split between Vale and "
                            "Club; that same race's well-known Vettel/"
                            "Verstappen collision happened under green flag "
                            "after the restart, so it never triggered a "
                            "caution itself. 2020's three famous late-race "
                            "tyre failures (Bottas, Sainz, Hamilton) are "
                            "reported only relative to the pit entrance, "
                            "never a numbered corner. 2025's Hadjar/Antonelli "
                            "Safety Car-triggering crash was reported only as "
                            "happening 'in the spray,' with no corner named."),
    },

    "austin": {
        "name": "Circuit of the Americas",
        "location": "Austin, Texas, United States",
        "corners": 20,
        "length_km": 5.513,
        "view_box": [0, 0, 1654, 2200],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024 United
        # States Grand Prix - Event Notes - Circuit Map, Pit Lane Drawing
        # and Red Zones" PDF (fia.com) as part of rebuilding every
        # circuit's map in the new visual format. Corner-number positions
        # read directly off the PDF's own blue corner labels -- this map's
        # yellow boxes are a separate "FIA Marshal Light No." sequence
        # that reuses the same digits as the real (blue) corner numbers
        # and sits right next to them in several places; an initial pass
        # misread Turn 12's position for exactly this reason (confused
        # with its own nearby yellow panel, well off the real track line)
        # and was re-cropped and corrected before finalizing. The Turn
        # 13-18 "snake" was individually re-cropped and verified too.
        # Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 355.0, 2070.0), ("1", 990.0, 2040.0), ("2", 840.0, 1890.0),
            ("3", 912.0, 1625.0), ("4", 828.0, 1535.0), ("5", 932.0, 1445.0),
            ("6", 852.0, 1300.0), ("7", 1052.0, 1245.0), ("8", 1042.0, 1055.0),
            ("9", 1160.0, 1105.0), ("10", 1300.0, 935.0), ("11", 1272.0, 520.0),
            ("12", 605.0, 1395.0), ("13", 745.0, 1468.0), ("14", 670.0, 1550.0),
            ("15", 475.0, 1535.0), ("16", 640.0, 1628.0), ("17", 680.0, 1710.0),
            ("18", 607.0, 1777.0), ("19", 345.0, 1740.0), ("20", 215.0, 2035.0),
        ],
        "corner_labels": [
            ["1", 990, 2040], ["2", 840, 1890], ["3", 912, 1625], ["4", 828, 1535],
            ["5", 932, 1445], ["6", 852, 1300], ["7", 1052, 1245], ["8", 1042, 1055],
            ["9", 1160, 1105], ["10", 1300, 935], ["11", 1272, 520], ["12", 605, 1395],
            ["13", 745, 1468], ["14", 670, 1550], ["15", 475, 1535], ["16", 640, 1628],
            ["17", 680, 1710], ["18", 607, 1777], ["19", 345, 1740], ["20", 215, 2035],
        ],
        "start_finish": {"x1": 335, "y1": 2050, "x2": 375, "y2": 2090,
                          "label_x": 395, "label_y": 2095},
        # DRS: two zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "180m before Turn 12",
        # same way.
        "drs_zones": [
            {"detection": [1295.0, 870.0], "activation": [1045.0, 835.0]},
            {"detection": [580.0, 1773.0], "activation": [230.0, 2040.0]},
        ],
        "speed_trap": [650.0, 1420.0],
        # Turn 15 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint spanning over a decade (2014, 2025).
        "highlight_point": [475.0, 1535.0],
        "headline": "Turn 15 has caused a real, named Safety Car or VSC "
                     "eleven years apart — 2014 and 2025.",
        "dek": ("Six real, named incidents since COTA's 2013 sophomore "
                "race, and the clearest repeat is Turn 15 — both times a "
                "driver misjudging a pass into the tightening left-hander: "
                "Sergio Pérez hit the back of Räikkönen and speared into "
                "Sutil there on the opening lap of 2014, and Carlos Sainz "
                "collided with Antonelli lunging for the same corner in "
                "2025. The other repeat is Turn 19, the fast downhill left "
                "before the final corner — Bottas (2022) and Hamilton "
                "(2024) were both beached in the gravel there by the same "
                "reported cause, a sudden gust of wind. 2022 is also the "
                "only USGP to need two separate Safety Cars in one race: "
                "Bottas's spin at Turn 19, then Alonso launched airborne "
                "into Stroll at Turn 12 four laps later."),
        "incidents": [
            {"year": 2025, "corner": "15", "corner_label": "Turn 15",
             "who": "Sainz collides with Antonelli", "lap": 7, "type": "VSC",
             "point": [475.0, 1535.0],
             "source": "motorsport.com / racingnews365.com"},
            {"year": 2024, "corner": "19", "corner_label": "Turn 19",
             "who": "Hamilton spins into the gravel (wind gust)", "lap": 2,
             "type": "SC", "point": [345.0, 1740.0],
             "source": "planetf1.com / racefans.net"},
            {"year": 2022, "corner": "19", "corner_label": "Turn 19",
             "who": "Bottas spins into the gravel (wind gust)", "lap": 18,
             "type": "SC", "point": [345.0, 1740.0],
             "source": "thecheckeredflag.co.uk / racefans.net"},
            {"year": 2022, "corner": "12", "corner_label": "Turn 12",
             "who": "Alonso launched airborne into Stroll", "lap": 22,
             "type": "SC", "point": [605.0, 1395.0],
             "source": "planetf1.com / motorsportmagazine.com"},
            {"year": 2014, "corner": "15", "corner_label": "Turn 15",
             "who": "Pérez hits Räikkönen, collects Sutil", "lap": 1,
             "type": "SC", "point": [475.0, 1535.0],
             "source": "motorsportweek.com"},
            {"year": 2013, "corner": "straight", "corner_label": "Back straight",
             "who": "Sutil/Maldonado collide", "lap": 1, "type": "SC",
             "point": [938.5, 957.5],
             "source": "formula1.com / crash.net"},
        ],
        "incidents_note": ("Restricted to the Grand Prix itself -- the "
                            "2023-2025 Sprint races' own Safety Cars are a "
                            "separate session and excluded, the same "
                            "convention this file uses elsewhere. Also left "
                            "off rather than guessed: 2015's Ericsson "
                            "stoppage is real but sources conflict on the "
                            "exact corner ('after Turn 10' vs 'after Turn "
                            "11'); 2016's Verstappen and 2018's Ricciardo "
                            "retirements each triggered a VSC but were "
                            "reported only as 'trackside' with no corner "
                            "given; a 2021 VSC for track debris named "
                            "neither a driver nor a corner; Vettel's 2019 "
                            "Turn 9 suspension failure is well documented "
                            "but did not itself trigger a Safety Car or VSC "
                            "— he coasted off safely. The 2012 inaugural "
                            "race could not be confirmed to have had a "
                            "Safety Car at all from available sourcing."),
    },

    "mexico city": {
        "name": "Autódromo Hermanos Rodríguez",
        "location": "Mexico City, Mexico",
        "corners": 17,
        "length_km": 4.304,
        "view_box": [0, 0, 1654, 2200],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024 Mexico
        # City Grand Prix - Event Notes - Circuit Map" PDF (fia.com) as
        # part of rebuilding every circuit's map in the new visual format.
        # Corner-number glyphs (blue) distinguished from the separate red
        # "Marshal Post" and yellow "FIA Marshal Light" number sequences
        # that share the same digits on this map. The Foro Sol stadium
        # section (12-17, a tight S-curve into a hairpin) was individually
        # re-cropped and verified. Verified 0 crossings, no degenerate
        # interior angle.
        "points": [
            ("SF", 295.0, 1830.0), ("1", 535.0, 591.0), ("2", 660.0, 630.0),
            ("3", 655.0, 540.0), ("4", 1292.0, 872.0), ("5", 1340.0, 830.0),
            ("6", 1448.0, 975.0), ("7", 1097.0, 945.0), ("8", 1023.0, 1035.0),
            ("9", 947.0, 1035.0), ("10", 868.0, 1065.0), ("11", 795.0, 1135.0),
            ("12", 710.0, 1305.0), ("13", 463.0, 1855.0), ("14", 565.0, 1930.0),
            ("15", 470.0, 1965.0), ("16", 510.0, 2095.0), ("17", 420.0, 2015.0),
        ],
        "corner_labels": [
            ["1", 535, 591], ["2", 660, 630], ["3", 655, 540], ["4", 1292, 872],
            ["5", 1340, 830], ["6", 1448, 975], ["7", 1097, 945], ["8", 1023, 1035],
            ["9", 947, 1035], ["10", 868, 1065], ["11", 795, 1135], ["12", 710, 1305],
            ["13", 463, 1855], ["14", 565, 1930], ["15", 470, 1965], ["16", 510, 2095],
            ["17", 420, 2015],
        ],
        "start_finish": {"x1": 275, "y1": 1810, "x2": 315, "y2": 1850,
                          "label_x": 335, "label_y": 1860},
        # DRS: two real detection points per the FIA map's own legend
        # ("Detection1 70m after T9", "Detection2 exit T15") -- Detection2
        # feeds two activation points further round the lap (Activation2
        # after T17, Activation3 after T3), so only the two genuine
        # detections are stored, each paired with its nearest following
        # activation. Marker positions read directly off the PDF. Speed
        # trap "234m before Turn 1", same way.
        "drs_zones": [
            {"detection": [900.0, 1045.0], "activation": [730.0, 1200.0]},
            {"detection": [470.0, 1965.0], "activation": [350.0, 1900.0]},
        ],
        "speed_trap": [560.0, 700.0],
        # Turn 1 is drawn as a highlighted ring on the page -- the repeat
        # flashpoint (4 named incidents across 2016/2018/2023/2024).
        "highlight_point": [535.0, 591.0],
        "headline": "Turn 1 has triggered a Safety Car or Virtual Safety "
                     "Car in 4 separate years — 2016, 2018, 2023 and 2024.",
        "dek": ("Eight real, named incidents since 2015, and the clearest "
                "repeat is Turn 1 — the very long, heavy-braking zone at "
                "the end of the pit straight, taken at some of the highest "
                "approach speeds of the year thanks to the circuit's "
                "altitude thinning the air. Wehrlein was punted off there "
                "at the first race back in 2016, Ricciardo's Red Bull went "
                "up in smoke on the outside of it in 2018, Leclerc's own "
                "front-wing endplate came off there in 2023, and Tsunoda "
                "and Albon wiped each other out there on the opening lap "
                "of 2024. The other repeat offender is Turn 2, right after "
                "it — Räikkönen and Magnussen's contact there in 2019, "
                "and Tsunoda beached there in the three-car pile-up (with "
                "Schumacher and Ocon) that opened 2021."),
        "incidents": [
            {"year": 2024, "corner": "1", "corner_label": "Turn 1",
             "who": "Tsunoda/Albon collide, both retire", "lap": 1, "type": "SC",
             "point": [535.0, 591.0],
             "source": "formula1.com / gpfans.com / racingnews365.com"},
            {"year": 2023, "corner": "9", "corner_label": "Turn 9",
             "who": "Magnussen crashes heavily, suspension failure", "lap": 33,
             "type": "REDFLAG", "point": [947.0, 1035.0],
             "source": "en.wikipedia.org"},
            {"year": 2023, "corner": "1", "corner_label": "Turn 1",
             "who": "Leclerc's front-wing endplate breaks off", "lap": 5,
             "type": "VSC", "point": [535.0, 591.0],
             "source": "en.wikipedia.org"},
            {"year": 2021, "corner": "2", "corner_label": "Turn 2",
             "who": "Tsunoda/Schumacher collide (Ocon wedged between them)",
             "lap": 1, "type": "SC", "point": [660.0, 630.0],
             "source": "motorsportmagazine.com / espn.com"},
            {"year": 2019, "corner": "2", "corner_label": "Turn 2",
             "who": "Räikkönen/Magnussen contact, debris", "lap": 1,
             "type": "VSC", "point": [660.0, 630.0],
             "source": "en.wikipedia.org"},
            {"year": 2018, "corner": "1", "corner_label": "Turn 1",
             "who": "Ricciardo retires, hydraulic failure and smoke", "lap": 62,
             "type": "VSC", "point": [535.0, 591.0],
             "source": "grandprix.com / espn.com / abc.net.au"},
            {"year": 2016, "corner": "1", "corner_label": "Turn 1",
             "who": "Wehrlein punted off by a Sauber", "lap": 1, "type": "SC",
             "point": [535.0, 591.0],
             "source": "en.wikipedia.org"},
            {"year": 2015, "corner": "7", "corner_label": "Turn 7",
             "who": "Vettel spins, hits the barriers", "lap": 53, "type": "SC",
             "point": [1097.0, 945.0],
             "source": "en.wikipedia.org"},
        ],
        "incidents_note": ("This isn't every Mexican GP incident since "
                            "2015, only the ones public reporting let us "
                            "confirm cleanly enough to place at a specific "
                            "corner. Left off rather than guessed: Sainz's "
                            "2018 retirement (sources disagree on both the "
                            "lap — 28 or 31 — and give no corroborated "
                            "corner); Alonso's 2022 retirement (lap number "
                            "conflicts between sources, no confirmed corner "
                            "or caution tie-in); Hartley's 2017 VSC (real, "
                            "but no corner given); Sainz's 2025 VSC "
                            "(reported only as 'trackside')."),
    },

    "singapore": {
        "name": "Marina Bay Street Circuit",
        "location": "Singapore",
        "corners": 19,
        "length_km": 4.927,
        "view_box": [0, 0, 1654, 2100],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Geometry is the CURRENT layout only (raced 2023 onward, post the
        # reconfiguration that removed the old Turns 16-19 loop around the
        # Float at Marina Bay in favour of a straight, and renumbered the
        # old Turns 20-23 to the new Turns 16-19). Re-derived 2026-12-18
        # directly off the official FIA "2024 Singapore Grand Prix - Event
        # Notes - Circuit Map" PDF (fia.com) as part of rebuilding every
        # circuit's map in the new visual format. Corner-number positions
        # read directly off the PDF's own blue corner labels; tight
        # clusters (1-5, 16-19) individually re-cropped and verified.
        # Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 1500.0, 850.0), ("1", 1180.0, 505.0), ("2", 1110.0, 585.0),
            ("3", 1005.0, 520.0), ("4", 1065.0, 705.0), ("5", 1255.0, 913.0),
            ("6", 805.0, 1130.0), ("7", 405.0, 1083.0), ("8", 378.0, 1227.0),
            ("9", 203.0, 1245.0), ("10", 122.0, 1700.0), ("11", 298.0, 1700.0),
            ("12", 328.0, 1830.0), ("13", 525.0, 1860.0), ("14", 443.0, 1265.0),
            ("15", 645.0, 1270.0), ("16", 1145.0, 1145.0), ("17", 1225.0, 1180.0),
            ("18", 1430.0, 1088.0), ("19", 1535.0, 960.0),
        ],
        "corner_labels": [
            ["1", 1180, 505], ["2", 1110, 585], ["3", 1005, 520], ["4", 1065, 705],
            ["5", 1255, 913], ["6", 805, 1130], ["7", 405, 1083], ["8", 378, 1227],
            ["9", 203, 1245], ["10", 122, 1700], ["11", 298, 1700], ["12", 328, 1830],
            ["13", 525, 1860], ["14", 443, 1265], ["15", 645, 1270], ["16", 1145, 1145],
            ["17", 1225, 1180], ["18", 1430, 1088], ["19", 1535, 960],
        ],
        "start_finish": {"x1": 1480, "y1": 830, "x2": 1520, "y2": 870,
                          "label_x": 1540, "label_y": 815},
        # DRS: three real detection points per the FIA map's own legend
        # ("Detection1 at T4", "Detection2 102m before T13", "Detection3
        # 105m after apex T17"), each paired with its nearest following
        # activation (of the four listed, since one detection can feed
        # more than one activation further round the lap). Marker
        # positions read directly off the PDF. Speed trap "150m before
        # Turn 1", same way.
        "drs_zones": [
            {"detection": [1065.0, 705.0], "activation": [1175.0, 850.0]},
            {"detection": [420.0, 1800.0], "activation": [480.0, 1790.0]},
            {"detection": [1290.0, 1150.0], "activation": [1535.0, 960.0]},
        ],
        "speed_trap": [1220.0, 460.0],
        # Turn 1 is drawn as a highlighted ring -- the only corner with
        # more than one same-corner Safety Car in the modern-numbering era.
        "highlight_point": [1180.0, 505.0],
        "headline": "Turn 1 has triggered a full Safety Car twice — a "
                     "first-lap pileup in 2017 and a suspension-breaking "
                     "clash in 2019 — and it's still the only corner at "
                     "Marina Bay with more than one Safety Car to its name "
                     "under the current numbering.",
        "dek": ("Turn 8 has its own smaller repeat: Grosjean clipped "
                "Russell into the wall there in 2019, and Albon hit it "
                "himself in 2022. What's NOT here matters as much as what "
                "is — Singapore renumbered its whole back section for "
                "2023, and the circuit's single most notorious corner, the "
                "old Turn 18 (four separate Safety Car-triggering crashes "
                "from 2008 to 2013, including Kobayashi and Ricciardo), no "
                "longer exists on this layout at all, replaced by a "
                "straight. And the streak that defined this race for a "
                "generation — a Safety Car in every single Singapore GP "
                "from 2008 through 2023 — broke in 2024 and stayed broken "
                "in 2025, both run caution-free."),
        "incidents": [
            {"year": 2022, "corner": "10", "corner_label": "Turn 10",
             "who": "Tsunoda crashes into the barrier", "lap": 36, "type": "SC",
             "point": [122.0, 1700.0],
             "source": "en.wikipedia.org / racefans.net"},
            {"year": 2022, "corner": "8", "corner_label": "Turn 8",
             "who": "Albon hits the wall, loses front wing", "lap": 26,
             "type": "VSC", "point": [378.0, 1227.0],
             "source": "gpfans.com / en.wikipedia.org"},
            {"year": 2022, "corner": "4", "corner_label": "Turn 4",
             "who": "Zhou and Latifi collide, both retire", "lap": 7,
             "type": "SC", "point": [1065.0, 705.0],
             "source": "lightsoutblog.com / en.wikipedia.org"},
            {"year": 2019, "corner": "1", "corner_label": "Turn 1",
             "who": "Kvyat and Räikkönen collide, suspension broken", "lap": 50,
             "type": "SC", "point": [1180.0, 505.0],
             "source": "en.wikipedia.org"},
            {"year": 2019, "corner": "8", "corner_label": "Turn 8",
             "who": "Grosjean clips Russell into the wall", "lap": 34,
             "type": "SC", "point": [378.0, 1227.0],
             "source": "en.wikipedia.org"},
            {"year": 2018, "corner": "3", "corner_label": "Turn 3",
             "who": "Pérez and Ocon collide, Ocon into the wall", "lap": 1,
             "type": "SC", "point": [1005.0, 520.0],
             "source": "racefans.net / autosport.com"},
            {"year": 2017, "corner": "1", "corner_label": "Turn 1",
             "who": "Vettel/Räikkönen/Verstappen chain-reaction pileup "
                    "(Alonso also collected)", "lap": 1, "type": "SC",
             "point": [1180.0, 505.0],
             "source": "racefans.net / espn.co.uk / motorsport.com"},
            {"year": 2009, "corner": "14", "corner_label": "Turn 14",
             "who": "Sutil and Heidfeld collide, Heidfeld eliminated", "lap": 20,
             "type": "SC", "point": [443.0, 1265.0],
             "source": "lightsoutblog.com / en.wikipedia.org"},
        ],
        "incidents_note": ("Restricted to the current 19-turn layout raced "
                            "since 2023 — Turns 1-15 are numbered "
                            "identically before and after that change, but "
                            "the old Turns 16-19 (which looped around the "
                            "Float at Marina Bay) were removed outright in "
                            "favour of a straight, and the old Turns 20-23 "
                            "were renumbered to the new Turns 16-19. That "
                            "renumbering excludes some real history from "
                            "this page rather than guessing it onto new "
                            "geometry: 2008's 'Crashgate' (Piquet Jr's "
                            "deliberate crash, old Turn 17, lap 15) and four "
                            "separate Safety Car-triggering crashes at the "
                            "old Turn 18 alone (Massa/Sutil 2008, Kobayashi/"
                            "Senna 2010, Karthikeyan 2012, Ricciardo 2013) "
                            "all happened on sections of track that no "
                            "longer exist. No incidents are placed on the "
                            "new Turns 16-19 (old 20-23) — none turned up "
                            "in public reporting with a confirmed corner "
                            "number for that section, before or after the "
                            "renumbering. Several other real cautions were "
                            "also left off for lacking a named corner in "
                            "public reporting rather than being guessed: "
                            "2010 (Liuzzi), 2011 (Schumacher), 2012 "
                            "(Schumacher/Vergne), 2014 (Pérez/Sutil), 2015 "
                            "(Massa/Hülkenberg, plus a track-intruder VSC), "
                            "2016 (Hülkenberg), 2019 (Pérez's oil leak), "
                            "2022's two engine-failure VSCs (Alonso, Ocon), "
                            "and 2023's two VSCs (Sargeant debris, Ocon "
                            "gearbox failure)."),
    },

    "las vegas": {
        "name": "Las Vegas Strip Circuit",
        "location": "Las Vegas, Nevada, USA",
        "corners": 17,
        "length_km": 6.201,
        "view_box": [0, 0, 1654, 2200],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024 Las
        # Vegas Grand Prix - Event Notes - Circuit Map and Red Zones" PDF
        # (fia.com) as part of rebuilding every circuit's map in the new
        # visual format. Corner numbers isolated by color (blue "Corner
        # Numbers") -- this map has a second, similarly placed yellow "FIA
        # Marshal Light No." sequence that sits right next to several real
        # corners; Turn 13 in particular is a very subtle kink on the long
        # back straight with no yellow panel anywhere near it, found only
        # by re-cropping the whole straight after an initial pass missed
        # it entirely. Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 945.0, 1970.0), ("1", 1140.0, 1960.0), ("2", 1070.0, 1760.0),
            ("3", 950.0, 1815.0), ("4", 840.0, 1865.0), ("5", 815.0, 1130.0),
            ("6", 1050.0, 1135.0), ("7", 1140.0, 1000.0), ("8", 1050.0, 960.0),
            ("9", 1125.0, 828.0), ("10", 685.0, 805.0), ("11", 630.0, 600.0),
            ("12", 390.0, 525.0), ("13", 185.0, 1100.0), ("14", 165.0, 2070.0),
            ("15", 270.0, 2035.0), ("16", 300.0, 2125.0), ("17", 895.0, 2125.0),
        ],
        "corner_labels": [
            ["1", 1140, 1960], ["2", 1070, 1760], ["3", 950, 1815], ["4", 840, 1865],
            ["5", 815, 1130], ["6", 1050, 1135], ["7", 1140, 1000], ["8", 1050, 960],
            ["9", 1125, 828], ["10", 685, 805], ["11", 630, 600], ["12", 390, 525],
            ["13", 185, 1100], ["14", 165, 2070], ["15", 270, 2035], ["16", 300, 2125],
            ["17", 895, 2125],
        ],
        "start_finish": {"x1": 925, "y1": 1950, "x2": 965, "y2": 1990,
                          "label_x": 985, "label_y": 1935},
        # DRS: two zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "140m before Turn 14",
        # same way.
        "drs_zones": [
            {"detection": [1075.0, 1750.0], "activation": [835.0, 1700.0]},
            {"detection": [235.0, 1075.0], "activation": [210.0, 1325.0]},
        ],
        "speed_trap": [235.0, 1920.0],
        # Turn 1 is drawn as a highlighted ring on the page -- the one
        # real repeat this young circuit has produced (2023 and 2025,
        # both on the opening lap).
        "highlight_point": [1140.0, 1960.0],
        "headline": "Turn 1 has triggered a caution in 2 of Las Vegas's "
                     "first 3 races — both times on the opening lap.",
        "dek": ("Las Vegas has only run three Grands Prix since its "
                "chaotic 2023 debut, so this is a thin sample and it "
                "shows: the clearest thing in it is Turn 1, the tight "
                "right-hander off the pit straight, where a first-lap "
                "incident brought out a caution in both 2023 (Alonso "
                "spins and collects Bottas, Pérez and Sainz all tangle "
                "in the same bottleneck) and 2025 (Lawson, clipped by a "
                "moment involving Piastri and Russell, is damaged and "
                "pits under VSC). 2024 ran clean from start to finish — "
                "no Safety Car, VSC or red flag at all — the opposite "
                "extreme in the same tiny sample. The other named incident "
                "each year has been a green-flag racing collision rather "
                "than a repeat spot: Norris's heavy solo crash at Turn 11 "
                "in 2023, Verstappen and Russell colliding at Turn 12 "
                "fighting for the lead later that same race, and Albon "
                "clipping Hamilton's Ferrari near Turn 14 in 2025."),
        "incidents": [
            {"year": 2025, "corner": "14", "corner_label": "Turn 14",
             "who": "Albon clips Hamilton, front-wing debris", "lap": 16,
             "type": "VSC", "point": [165.0, 2070.0],
             "source": "racefans.net / athlonsports.com"},
            {"year": 2025, "corner": "1", "corner_label": "Turn 1",
             "who": "Lawson, damaged in Turn 1 collision with Piastri, pits",
             "lap": 2, "type": "VSC", "point": [1140.0, 1960.0],
             "source": "en.wikipedia.org / nzherald.co.nz"},
            {"year": 2023, "corner": "12", "corner_label": "Turn 12",
             "who": "Verstappen/Russell collide fighting for position",
             "lap": 26, "type": "SC", "point": [390.0, 525.0],
             "source": "formula1.com / racefans.net / autosport.com"},
            {"year": 2023, "corner": "11", "corner_label": "Turn 11",
             "who": "Norris crashes heavily", "lap": 3, "type": "SC",
             "point": [630.0, 600.0],
             "source": "formula1.com / autosport.com"},
            {"year": 2023, "corner": "1", "corner_label": "Turn 1",
             "who": "Alonso spins, collects Bottas (Pérez/Sainz also tangle)",
             "lap": 1, "type": "VSC", "point": [1140.0, 1960.0],
             "source": "gpfans.com / racefans.net"},
        ],
        "incidents_note": ("Las Vegas has only run three Grands Prix "
                            "(2023-2025) — 2026's race hasn't happened yet "
                            "as of this writing — so this is honestly a "
                            "thin sample, not a settled pattern. 2024 needed "
                            "no Safety Car, VSC or red flag at all. Left off "
                            "rather than guessed or miscategorized: the "
                            "infamous 2023 loose-drain-cover red flag that "
                            "wrecked Sainz's car happened in first practice, "
                            "not the race; a second loose-drain-cover red "
                            "flag (reported near Turn 17) happened in 2025 "
                            "qualifying, also not the race. Norris's 2023 "
                            "Turn 11 crash has minor corner ambiguity in "
                            "sourcing — every account agrees he lost "
                            "control at Turn 11, but the car came to rest "
                            "near Turn 12 after a second impact; Turn 11 is "
                            "used since that's where every source says "
                            "control was actually lost."),
    },

    "interlagos": {
        "name": "Autódromo José Carlos Pace",
        "location": "São Paulo, Brazil",
        "corners": 15,
        "length_km": 4.309,
        "view_box": [0, 0, 1654, 2200],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2024 São
        # Paulo Grand Prix - Event Notes - Circuit Map, Pit Lane Drawing
        # and Red Zones" PDF (fia.com) as part of rebuilding every
        # circuit's map in the new visual format. The map's blue corner
        # numbers (1-15) were kept carefully separate from its yellow "FIA
        # Marshal Light Number" boxes (a different, unrelated sequence);
        # corners 10 and 12 in particular have no yellow panel anywhere
        # near their real position and were found only by re-cropping
        # wider after an initial pass misplaced both. Verified 0
        # crossings, no degenerate interior angle.
        "points": [
            ("SF", 735.0, 1430.0), ("1", 855.0, 1945.0), ("2", 955.0, 1865.0),
            ("3", 1090.0, 1790.0), ("4", 1490.0, 930.0), ("5", 1245.0, 860.0),
            ("6", 905.0, 1355.0), ("7", 760.0, 1250.0), ("8", 690.0, 1070.0),
            ("9", 880.0, 1108.0), ("10", 755.0, 765.0), ("11", 985.0, 895.0),
            ("12", 1230.0, 620.0), ("13", 1035.0, 538.0), ("14", 705.0, 675.0),
            ("15", 585.0, 1188.0),
        ],
        "corner_labels": [
            ["1", 855, 1945], ["2", 955, 1865], ["3", 1090, 1790],
            ["4", 1490, 930], ["5", 1245, 860], ["6", 905, 1355],
            ["7", 760, 1250], ["8", 690, 1070], ["9", 880, 1108],
            ["10", 755, 765], ["11", 985, 895], ["12", 1230, 620],
            ["13", 1035, 538], ["14", 705, 675], ["15", 585, 1188],
        ],
        "start_finish": {"x1": 715, "y1": 1410, "x2": 755, "y2": 1450,
                          "label_x": 775, "label_y": 1460},
        # DRS: two zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "90m before Turn 1", same
        # way.
        "drs_zones": [
            {"detection": [955.0, 1865.0], "activation": [1150.0, 1750.0]},
            {"detection": [900.0, 560.0], "activation": [650.0, 1000.0]},
        ],
        "speed_trap": [790.0, 1700.0],
        # Turn 1 (Senna S) is drawn as a highlighted ring -- the repeat
        # flashpoint (5 named incidents across 3 of the last 5 years,
        # twice needing two separate cautions in the very same race).
        "highlight_point": [855.0, 1945.0],
        "headline": "Turn 1 (Senna S) has caused a Safety Car, VSC or Red "
                     "Flag in 3 of the last 5 São Paulo Grands Prix — and "
                     "twice, in 2021 and again in 2025, it happened not "
                     "once but twice in the same race.",
        "dek": ("Twenty real, named incidents across Interlagos' rain-"
                "soaked history, and Turn 1 is the clearest repeat: "
                "Tsunoda/Stroll then Schumacher/Räikkönen both in 2021, "
                "Albon/Magnussen/Hülkenberg's lap-1 pileup in 2023, then "
                "Bortoleto/Stroll and Piastri/Antonelli/Leclerc both in "
                "2025. Turn 2, the Senna S exit, has its own spread across "
                "eras (2008, 2010, 2017). Curva do Sol (Turn 3) triggered "
                "two separate Safety Cars in the same 2003 race, and Turn 8 "
                "(Bico de Pato/Pinheirinho) has caught out a Ferrari or an "
                "Alpine-family car twice in three years — Ricciardo/"
                "Magnussen in 2022, Sainz in 2024. The pit straight itself "
                "is the other repeat offender, mostly in the rain: 1993 "
                "(one of the first Safety Cars of F1's modern era), 2003, "
                "2012 and three separate times in 2016's chaos-soaked "
                "restart-after-restart race."),
        "incidents": [
            {"year": 2025, "corner": "1", "corner_label": "Turn 1 (Senna S)",
             "who": "Piastri hits Antonelli, who ricochets into Leclerc",
             "lap": 8, "type": "VSC", "point": [855.0, 1945.0],
             "source": "formula1.com"},
            {"year": 2025, "corner": "1", "corner_label": "Turn 1 (Senna S)",
             "who": "Bortoleto crashes after contact with Stroll", "lap": 4,
             "type": "SC", "point": [855.0, 1945.0],
             "source": "formula1.com / en.wikipedia.org"},
            {"year": 2024, "corner": "8", "corner_label": "Turn 8",
             "who": "Sainz spins into the wall, aquaplaning", "lap": 39,
             "type": "SC", "point": [690.0, 1070.0],
             "source": "motorsportweek.com"},
            {"year": 2024, "corner": "1", "corner_label": "Turn 1",
             "who": "Hülkenberg spins", "lap": 28, "type": "VSC",
             "point": [855.0, 1945.0], "source": "en.wikipedia.org"},
            {"year": 2023, "corner": "1", "corner_label": "Turn 1",
             "who": "Albon, Magnussen and Hülkenberg collide, tyre barrier "
                    "damaged", "lap": 1, "type": "REDFLAG",
             "point": [855.0, 1945.0],
             "source": "formula1.com / motorsport.com"},
            {"year": 2022, "corner": "8", "corner_label": "Turn 8",
             "who": "Ricciardo tips Magnussen into a spin, both retire",
             "lap": 1, "type": "SC", "point": [690.0, 1070.0],
             "source": "formula1.com"},
            {"year": 2021, "corner": "1", "corner_label": "Turn 1",
             "who": "Schumacher hits Räikkönen's rear tyre on the restart",
             "lap": 12, "type": "VSC", "point": [855.0, 1945.0],
             "source": "formula1.com"},
            {"year": 2021, "corner": "1", "corner_label": "Turn 1",
             "who": "Tsunoda and Stroll collide, debris SC", "lap": 6,
             "type": "SC", "point": [855.0, 1945.0], "source": "formula1.com"},
            {"year": 2019, "corner": "straight",
             "corner_label": "Back straight (Reta Oposta)",
             "who": "Leclerc and Vettel, Ferrari teammates, collide fighting "
                    "each other", "lap": 66, "type": "SC",
             "point": [1250.0, 1446.0], "source": "en.wikipedia.org"},
            {"year": 2017, "corner": "2", "corner_label": "Turn 2 (Senna S)",
             "who": "Vandoorne hits Ricciardo; Grosjean and Ocon also "
                    "collide", "lap": 1, "type": "SC",
             "point": [955.0, 1865.0], "source": "gtplanet.net"},
            {"year": 2016, "corner": "straight", "corner_label": "Pit straight",
             "who": "Massa crashes near the pit entry", "lap": 49,
             "type": "SC", "point": [735.0, 1430.0],
             "source": "en.wikipedia.org / lightsoutblog.com"},
            {"year": 2016, "corner": "straight", "corner_label": "Pit straight",
             "who": "Räikkönen spins and hits the wall in the rain",
             "lap": 19, "type": "REDFLAG", "point": [735.0, 1430.0],
             "source": "en.wikipedia.org"},
            {"year": 2016, "corner": "straight", "corner_label": "Pit straight",
             "who": "Ericsson crashes", "lap": 13, "type": "SC",
             "point": [735.0, 1430.0], "source": "en.wikipedia.org"},
            {"year": 2012, "corner": "straight",
             "corner_label": "Start/finish straight",
             "who": "di Resta crashes; race finishes behind the Safety Car",
             "lap": 68, "type": "SC", "point": [735.0, 1430.0],
             "source": "en.wikipedia.org"},
            {"year": 2010, "corner": "2", "corner_label": "Turn 2 (Senna S)",
             "who": "Liuzzi's suspension fails, hits the barrier", "lap": 51,
             "type": "SC", "point": [955.0, 1865.0],
             "source": "en.wikipedia.org"},
            {"year": 2008, "corner": "2", "corner_label": "Turn 2 (Senna S)",
             "who": "Rosberg hits Coulthard into Nakajima; Piquet crashes at "
                    "the next corner", "lap": 1, "type": "SC",
             "point": [955.0, 1865.0], "source": "en.wikipedia.org"},
            {"year": 2003, "corner": "3", "corner_label": "Turn 3 (Curva do Sol)",
             "who": "Button crashes heavily into the barrier", "lap": 33,
             "type": "SC", "point": [1090.0, 1790.0],
             "source": "en.wikipedia.org"},
            {"year": 2003, "corner": "3", "corner_label": "Turn 3 (Curva do Sol)",
             "who": "Schumacher aquaplanes, narrowly avoiding the recovery "
                    "crane", "lap": 27, "type": "SC",
             "point": [1090.0, 1790.0], "source": "en.wikipedia.org"},
            {"year": 2003, "corner": "straight",
             "corner_label": "Start/finish straight",
             "who": "Firman's suspension fails, collects Panis at ~190mph",
             "lap": 18, "type": "SC", "point": [735.0, 1430.0],
             "source": "en.wikipedia.org"},
            {"year": 1993, "corner": "straight",
             "corner_label": "Start/finish straight",
             "who": "Katayama and Suzuki crash in the rain -- one of the "
                    "first Safety Car deployments of F1's modern era",
             "lap": 27, "type": "SC", "point": [735.0, 1430.0],
             "source": "en.wikipedia.org"},
        ],
        "incidents_note": ("This isn't every Brazilian/São Paulo GP caution "
                            "on record, only the ones public reporting let "
                            "us confirm at a specific corner. Left off "
                            "rather than guessed: 2024's Colapinto red-flag "
                            "crash, where one source says turns 13-14 but "
                            "every other outlet describes it as happening "
                            "climbing the hill onto the start-finish "
                            "straight (Turn 15) — a real conflict, not "
                            "just vagueness. Also excluded for lacking a "
                            "corner in any source: 2021's lap-30 Stroll "
                            "VSC, 2019's lap-52 Bottas SC, 2012's lap-23 "
                            "debris SC, and 2022's lap-53 Norris VSC/SC "
                            "(one source says Turn 10, nothing else "
                            "corroborates it). Sprint-only incidents (2024, "
                            "2025) are excluded, matching the convention "
                            "used elsewhere in this file."),
    },

    "madring": {
        "name": "Madring",
        "location": "Madrid, Spain",
        "corners": 22,
        "length_km": 5.414,
        "view_box": [0, 0, 1654, 2200],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Re-derived 2026-12-18 directly off the official FIA "2026 Madrid
        # Event - Circuit Map" PDF (fia.com) -- not located in the prior
        # session that first built this entry, which fell back to a
        # Wikimedia vector diagram instead; this PDF is the authoritative
        # source and takes priority. Corner-number positions read directly
        # off the PDF's own blue corner labels. Turn 18 is a genuinely
        # subtle, barely-perceptible kink on the 17->19 run with no blue
        # label visible at all in the rendered map (confirmed by directly
        # re-cropping that exact stretch) -- its position is interpolated
        # along that run at the same proportion the prior session's
        # Wikimedia-sourced geometry placed it, flagged here as the one
        # genuinely estimated point in this entry rather than a real
        # pixel read. Verified 0 crossings, no degenerate interior angle.
        "points": [
            ("SF", 1133.0, 1822.0), ("1", 790.0, 1933.0), ("2", 778.0, 2010.0),
            ("3", 630.0, 1978.0), ("4", 395.0, 1480.0), ("5", 475.0, 1312.0),
            ("5a", 425.0, 1303.0), ("6", 470.0, 1260.0), ("7", 345.0, 1045.0),
            ("8", 375.0, 990.0), ("9", 390.0, 915.0), ("10", 358.0, 770.0),
            ("11", 430.0, 727.0), ("12", 485.0, 525.0), ("13", 435.0, 890.0),
            ("14", 510.0, 993.0), ("15", 555.0, 1190.0), ("16", 705.0, 1223.0),
            ("17", 798.0, 1160.0), ("18", 931.0, 1260.0), ("19", 1045.0, 1320.0),
            ("20", 1115.0, 1650.0), ("20a", 1155.0, 1613.0), ("21", 1220.0, 1628.0),
            ("22", 1295.0, 1873.0),
        ],
        "corner_labels": [
            ["1", 790, 1933], ["2", 778, 2010], ["3", 630, 1978], ["4", 395, 1480],
            ["5", 475, 1312], ["5a", 425, 1303], ["6", 470, 1260], ["7", 345, 1045],
            ["8", 375, 990], ["9", 390, 915], ["10", 358, 770], ["11", 430, 727],
            ["12", 485, 525], ["13", 435, 890], ["14", 510, 993], ["15", 555, 1190],
            ["16", 705, 1223], ["17", 798, 1160], ["18", 931, 1260], ["19", 1045, 1320],
            ["20", 1115, 1650], ["20a", 1155, 1613], ["21", 1220, 1628], ["22", 1295, 1873],
        ],
        "start_finish": {"x1": 1113, "y1": 1802, "x2": 1153, "y2": 1842,
                          "label_x": 1170, "label_y": 1790},
        # DRS: two zones per the FIA map's own legend, marker positions
        # read directly off the PDF. Speed trap "160m before Turn 5", same
        # way.
        "drs_zones": [
            {"detection": [800.0, 1935.0], "activation": [570.0, 1950.0]},
            {"detection": [1250.0, 1820.0], "activation": [1290.0, 1890.0]},
        ],
        "speed_trap": [450.0, 1400.0],
        # Turn 20 is drawn as a highlighted ring on the page -- Madring's
        # ONLY named incident so far (one race run to date), not a repeat
        # pattern.
        "highlight_point": [1115.0, 1650.0],
        "headline": "Madring's debut Grand Prix needed one Virtual Safety "
                     "Car — too new to show a pattern yet.",
        "dek": ("Madring hosted its first Grand Prix in September 2026 "
                "(the Spanish GP's move from Barcelona-Catalunya), and "
                "exactly one race means there's no repeat-corner story to "
                "tell yet — just a single data point. That race needed "
                "one Virtual Safety Car: Lance Stroll's Aston Martin, "
                "brake failure into the wall at Turn 20, lap 14. Three "
                "other retirements that same race — Lewis Hamilton's own "
                "brake failure, a Sainz/Alonso collision at Turn 5, "
                "Sergio Pérez's water-system issue — didn't trigger any "
                "caution at all, so they're left off this list rather "
                "than force-fit in. Check back after a second Madrid GP."),
        "incidents": [
            {"year": 2026, "corner": "20", "corner_label": "Turn 20",
             "who": "Stroll crashes, brake failure", "lap": 14, "type": "VSC",
             "point": [1115.0, 1650.0],
             "source": "formula1.com / espn.com.au"},
        ],
        "incidents_note": ("Madring's entire Grand Prix history is one "
                            "race (September 2026), so this is necessarily "
                            "a single-incident list, not a curated subset "
                            "of a longer one — there's nothing else real "
                            "to add yet, and nothing was padded in to make "
                            "the page look more populated than it is. "
                            "Three other real retirements from that same "
                            "race (Hamilton's brake failure, a Sainz/Alonso "
                            "collision at Turn 5, Pérez's water-system "
                            "issue) are excluded because none of them "
                            "triggered a Safety Car, VSC, or red flag — "
                            "sources agree the race ran the rest of its "
                            "distance green. Multiple red flags did occur "
                            "during practice sessions that weekend, but "
                            "this dataset (matching every other circuit's "
                            "convention here) is race-only."),
    },

    "yas marina circuit": {
        "name": "Yas Marina Circuit",
        "location": "Abu Dhabi, United Arab Emirates",
        "corners": 16,
        "length_km": 5.281,
        "view_box": [0, 0, 1920, 980],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Geometry is the CURRENT layout only (raced 2021 onward, post the
        # reconfiguration that merged the old Turns 4-6 into a single Turn
        # 5 hairpin, replaced the old Turns 11-14 marina/hotel section
        # with a sweeping banked curve, and opened up the old Turns
        # 18-20) -- re-derived 2026-12-18 from a real, labelled circuit-
        # map image (corner numbers, DRS detection zones, speed trap) the
        # user supplied directly, after the previous version's Turn 9 was
        # found to be badly wrong: an 0.09-degree interior angle --
        # effectively a degenerate spike straight out to a point and back,
        # not a real corner -- found by comparing every circuit's sharpest
        # real corner via check_circuit_geometry.py; the next-sharpest
        # real corner on the whole calendar, Madring's Turn 12, is 5.78
        # degrees, and every genuine hairpin elsewhere (Monaco, Montreal,
        # Catalunya) sits in the 10-26 degree range. Every corner was
        # re-plotted from the new image, not just Turn 9, since Turn 5/6
        # were ALSO found swapped in the old data (it put the long back
        # straight's END at a mislabelled "Turn 5" sitting at the peak;
        # the real layout -- confirmed separately against F1.com's own
        # circuit guide -- has Turn 5 BEFORE that straight, feeding it,
        # and Turn 6 AFTER it, at the peak, matching this image's own
        # numbering). This is a schematic fan map, not a precision FIA
        # vector PDF -- positions are read directly off its corner-number
        # labels, not independently gridded survey data the way some other
        # circuits in this file are. Verified 0 crossings and no
        # outlier/degenerate interior angle via check_circuit_geometry.py.
        "points": [
            ("SF", 925, 480), ("1", 845, 895), ("2", 1150, 880),
            ("3", 1230, 645), ("4", 1460, 780), ("5", 1880, 750),
            ("6", 790, 90), ("7", 715, 170), ("8", 555, 290),
            ("9", 55, 795), ("10", 300, 635), ("11", 360, 555),
            ("12", 515, 460), ("13", 460, 640), ("14", 625, 670),
            ("15", 690, 355), ("16", 810, 285),
        ],
        "corner_labels": [
            ["1", 845, 920], ["2", 1150, 905], ["3", 1255, 640], ["4", 1460, 805],
            ["5", 1900, 745], ["6", 790, 65], ["7", 690, 165], ["8", 525, 285],
            ["9", 25, 800], ["10", 270, 645], ["11", 335, 540],
            ["12", 520, 435], ["13", 435, 650], ["14", 640, 695],
            ["15", 695, 330], ["16", 825, 260],
        ],
        "start_finish": {"x1": 905, "y1": 470, "x2": 945, "y2": 490,
                          "label_x": 955, "label_y": 485},
        # DRS zones per the 2025-season F1Technical preview (the last season
        # DRS, rather than 2026's different "Straight Mode" system, applied
        # here -- this page uses DRS terminology throughout, matching the
        # reference image): zone 1 detection 250m before Turn 5 (on the 4->5
        # approach, interpolated at 75% of that segment), zone 2 detection
        # 50m after Turn 7 (on the 7->8 run, interpolated at 15%). Only the
        # detection point renders today; activation is kept for future use.
        "drs_zones": [
            {"detection": [1775, 758], "activation": [1636, 735]},
            {"detection": [691, 188], "activation": [655, 221]},
        ],
        # No speed_trap -- no reliably CURRENT location found (the only
        # source is a pre-reconfiguration article describing the old,
        # pre-2021 layout); left off rather than guessed, same discipline
        # as incidents_note below.
        # No highlight_point -- there's no genuine repeat-corner pattern in
        # the verified data (only one placeable race incident exists on
        # the current layout). Forcing a highlight ring on a single-
        # incident corner would overstate the pattern.
        "headline": "In five seasons on the current layout, Yas Marina "
                     "has produced exactly one Safety Car — and it's the "
                     "most consequential one in F1 history.",
        "dek": ("The 2021 reconfiguration remade the second half of the "
                "lap and, on the record since, also made this one of the "
                "hardest places on the calendar to bring out a Safety "
                "Car: 2022, 2023, 2024 and 2025 all ran start-to-finish "
                "without one. The exception is Turn 14, lap 53 of 2021 — "
                "Nicholas Latifi, fighting Mick Schumacher for 15th "
                "place, crashed there with dirty tyres after already "
                "running wide at Turn 9. The Safety Car that followed set "
                "up the late restart and Max Verstappen's title-deciding "
                "pass on Lewis Hamilton on the final lap. No other corner "
                "at Yas Marina has a second name attached to it since the "
                "layout changed."),
        "incidents": [
            {"year": 2021, "corner": "14", "corner_label": "Turn 14",
             "who": "Latifi crashes fighting Schumacher for 15th, dirty "
                    "tyres after running wide at Turn 9", "lap": 53,
             "type": "SC", "point": [625, 670],
             "source": "en.wikipedia.org"},
        ],
        "incidents_note": ("Restricted to the current 16-turn layout "
                            "raced since 2021 — the old 21-turn Yas "
                            "Marina (a separate Turns 4/5/6 sequence "
                            "merged into today's single Turn 5 hairpin, "
                            "and an entirely different marina/hotel "
                            "section in place of today's Turns 11-14) "
                            "doesn't map onto this geometry, so no "
                            "earlier incidents are placed here. Every "
                            "other 2021-2025 Abu Dhabi GP race (2022, "
                            "2023, 2024, 2025) ran completely "
                            "caution-free — checked directly against "
                            "each year's race report, not assumed. Three "
                            "other real, named incidents were left off: "
                            "Carlos Sainz's heavy Turn 3 crash red-flagged "
                            "FP2 in 2023 and Lewis Hamilton's Turn 9 crash "
                            "red-flagged FP3 in 2025 both happened in "
                            "practice, not the race; Antonio Giovinazzi's "
                            "VSC-triggering retirement on lap 35 of 2021 "
                            "is real but reporting only places it "
                            "'alongside the track' with no corner given, "
                            "so it was left off rather than guessed. Kimi "
                            "Räikkönen's career-ending crash at Turn 6 "
                            "(lap 26, 2021) is also real and corner-"
                            "specific but didn't itself trigger a Safety "
                            "Car, VSC or red flag, so it's outside this "
                            "page's scope."),
    },

    "lusail": {
        "name": "Lusail International Circuit",
        "location": "Lusail, Qatar",
        "corners": 16,
        "length_km": 5.419,
        "view_box": [0, 0, 1654, 2000],
        # (label, x, y) -- "SF" is start/finish, others are corner numbers.
        # Geometry is the current 16-turn Grand Prix layout raced 2023
        # onward. Re-derived 2026-12-18 directly off the official FIA
        # "2025 Lusail Event - Circuit Map" PDF (fia.com, successfully
        # located this time) as part of rebuilding every circuit's map in
        # the new visual format -- supersedes the prior entry's F1-media-
        # image source, now that an actual FIA document is available.
        # Corner-number positions read directly off the PDF's own blue
        # corner labels; the corner-dense 6-10 double-apex middle sector
        # was individually re-cropped and verified. Verified 0 crossings,
        # no degenerate interior angle.
        "points": [
            ("SF", 515.0, 1565.0), ("1", 322.0, 985.0), ("2", 545.0, 1050.0),
            ("3", 603.0, 860.0), ("4", 848.0, 618.0), ("5", 925.0, 695.0),
            ("6", 835.0, 862.0), ("7", 1145.0, 838.0), ("8", 1098.0, 1008.0),
            ("9", 1018.0, 1092.0), ("10", 890.0, 1220.0), ("11", 1078.0, 1368.0),
            ("12", 1365.0, 1347.0), ("13", 1447.0, 1475.0), ("14", 1350.0, 1560.0),
            ("15", 1065.0, 1565.0), ("16", 815.0, 1830.0),
        ],
        "corner_labels": [
            ["1", 322, 985], ["2", 545, 1050], ["3", 603, 860], ["4", 848, 618],
            ["5", 925, 695], ["6", 835, 862], ["7", 1145, 838], ["8", 1098, 1008],
            ["9", 1018, 1092], ["10", 890, 1220], ["11", 1078, 1368], ["12", 1365, 1347],
            ["13", 1447, 1475], ["14", 1350, 1560], ["15", 1065, 1565], ["16", 815, 1830],
        ],
        "start_finish": {"x1": 495, "y1": 1545, "x2": 535, "y2": 1585,
                          "label_x": 555, "label_y": 1535},
        # DRS: a single zone per the FIA map's own legend ("Detection 40m
        # after T15", "Activation 305m after T16"), marker positions read
        # directly off the PDF. Speed trap "205m before Turn 1", same way.
        "drs_zones": [
            {"detection": [1000.0, 1580.0], "activation": [650.0, 1700.0]},
        ],
        "speed_trap": [420.0, 1150.0],
        # Turn 1 is drawn as a highlighted ring -- the only repeat
        # flashpoint this circuit's short history has produced (2023 and
        # 2025).
        "highlight_point": [322.0, 985.0],
        "headline": "Turn 1 has triggered a Safety Car in 2 of Lusail's "
                     "4 Grands Prix so far — both times a collision right "
                     "at the end of the long back straight.",
        "dek": ("Only two real Safety Cars are cleanly placeable at "
                "Lusail since its 2021 debut, and both are the same "
                "corner: Lewis Hamilton speared into George Russell at "
                "Turn 1 on the opening lap of 2023, breaking his own "
                "wheel hub and ending his race in the gravel; two years "
                "later Pierre Gasly ran into the side of Nico Hülkenberg "
                "as he tried to pass around the outside of the same "
                "corner, puncturing Hülkenberg's tyre. 2024 actually "
                "needed three separate Safety Cars — a lap-1 Hülkenberg/"
                "Colapinto/Ocon crash, a mirror-debris clearance from "
                "Albon's car, and a late Hülkenberg/Pérez spin — but no "
                "source ever named a corner for any of the three, so "
                "none is plotted here. 2021's debut race ran entirely "
                "green; its own story was four front-left tyre failures "
                "under one-stop strategies, not a caution."),
        "incidents": [
            {"year": 2025, "corner": "1", "corner_label": "Turn 1",
             "who": "Gasly runs into the side of Hülkenberg, who is "
                    "passing around the outside", "lap": 7, "type": "SC",
             "point": [322.0, 985.0],
             "source": "en.wikipedia.org"},
            {"year": 2023, "corner": "1", "corner_label": "Turn 1",
             "who": "Hamilton turns into Russell, breaks his wheel hub, "
                    "out on the spot", "lap": 1, "type": "SC",
             "point": [322.0, 985.0],
             "source": "en.wikipedia.org"},
        ],
        "incidents_note": ("Lusail has only run four real Grands Prix — "
                            "2022 was skipped from the calendar entirely "
                            "(not a missing data point), and 2021's debut "
                            "ran the whole race green (four front-left "
                            "tyre failures under green-flag one-stop "
                            "strategies, no Safety Car). 2024 is the real "
                            "gap: it's the one Lusail race with genuine "
                            "Safety Car drama (three separate "
                            "deployments), but no source reachable this "
                            "session named a specific corner for any of "
                            "the three incidents — left off rather than "
                            "guessed onto Turn 1 by pattern-matching "
                            "against 2023 and 2025. Sourcing on both "
                            "placed incidents also rests on a single "
                            "outlet (Wikipedia) rather than this file's "
                            "usual 2+-source standard, disclosed honestly "
                            "here rather than presented as equally solid "
                            "as the rest of this page."),
    },
}


# OpenF1 mislabels the second 2026 "Bahrain Grand Prix" (round 18) with
# circuit_short_name "Kuala Lumpur" -- it's the same real Sakhir circuit,
# not a distinct venue (see engine/predictor.py's SC_RATE_CIRCUIT comment),
# so it resolves to the existing "sakhir" entry rather than getting its own.
ALIASES = {"kuala lumpur": "sakhir"}


def get_circuit_guide(circuit: str) -> dict | None:
    """Static guide data for a circuit, or None if we don't have one yet.
    Deliberately a lookup, not a fallback/best-guess -- a circuit not in
    CIRCUITS means nobody has done the (manual, source-checked) research
    for it yet, not that it should render with placeholder data."""
    key = (circuit or "").lower()
    key = ALIASES.get(key, key)
    return CIRCUITS.get(key)
