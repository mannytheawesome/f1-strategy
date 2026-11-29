"""
Unit tests for engine.tyre_inventory — synthetic data only, no network.
Each test reconstructs a real scenario debugged against actual OpenF1 data
this session, so a regression here means one of those bugs came back.
"""
import pytest

from conftest import make_driver, make_stint
from engine.tyre_inventory import (
    ALLOCATION, COMPOUNDS, SHORT_STINT_LAPS, compute_inventory,
    remap_fp1_substitutes,
)

DRIVERS = {1: make_driver(1, "NOR")}


def _inv(stints_by_session, session_is_qualifying=None, is_sprint=False):
    result = compute_inventory(stints_by_session, DRIVERS, is_sprint=is_sprint,
                                session_is_qualifying=session_is_qualifying)
    assert len(result) == 1
    return result[0]


class TestAllocation:
    def test_standard_allocation_values(self):
        assert ALLOCATION["standard"] == {"HARD": 2, "MEDIUM": 3, "SOFT": 8}

    def test_sprint_allocation_values(self):
        # MEDIUM was wrongly 3 in an earlier version — Article B6.2.4's
        # Alternative Format table gives sprint weekends an extra Medium,
        # not an extra Soft.
        assert ALLOCATION["sprint"] == {"HARD": 2, "MEDIUM": 4, "SOFT": 6}

    def test_untouched_driver_gets_full_allocation(self):
        inv = _inv([[]])
        r = inv.reconciled()
        for c in COMPOUNDS:
            assert r[c] == {"used": 0, "new": ALLOCATION["standard"][c]}

    @pytest.mark.parametrize("is_sprint", [False, True])
    def test_used_discarded_new_always_sums_to_allocation(self, is_sprint):
        session = [
            make_stint(1, "SOFT", 1, 3, tyre_age_at_start=0),   # short -> used
            make_stint(1, "SOFT", 4, 20, tyre_age_at_start=3),  # continuation, long
            make_stint(1, "MEDIUM", 21, 22, tyre_age_at_start=0),
        ]
        inv = _inv([session], is_sprint=is_sprint)
        r = inv.reconciled()
        alloc = ALLOCATION["sprint" if is_sprint else "standard"]
        for c in COMPOUNDS:
            total = r[c]["used"] + inv.discarded.get(c, 0) + r[c]["new"]
            assert total == alloc[c]
            assert r[c]["used"] <= alloc[c]
            assert r[c]["new"] >= 0


class TestLengthClassification:
    """The core fix from this session: a set's fate is decided by how many
    laps it actually ran, not by which session it was opened in."""

    def test_short_stint_stays_used_and_available(self):
        session = [make_stint(1, "SOFT", 1, SHORT_STINT_LAPS["SOFT"], tyre_age_at_start=0)]
        inv = _inv([session])
        r = inv.reconciled()
        assert r["SOFT"]["used"] == 1
        assert inv.discarded.get("SOFT", 0) == 0

    def test_long_stint_is_discarded_not_used(self):
        session = [make_stint(1, "SOFT", 1, SHORT_STINT_LAPS["SOFT"] + 1, tyre_age_at_start=0)]
        inv = _inv([session])
        r = inv.reconciled()
        assert r["SOFT"]["used"] == 0
        assert inv.discarded.get("SOFT", 0) == 1

    def test_boundary_at_exactly_short_stint_laps_counts_as_short(self):
        session = [make_stint(1, "HARD", 1, SHORT_STINT_LAPS["HARD"], tyre_age_at_start=0)]
        inv = _inv([session])
        assert inv.reconciled()["HARD"]["used"] == 1

    def test_medium_and_hard_get_a_looser_threshold_than_soft(self):
        # Real data (30 real Qualifying sessions, 2023-2026, pulled while
        # investigating the Madrid case below): Soft has a clean two-cluster
        # shape with a genuine dip at 5 laps, so it keeps the tighter
        # threshold; Medium/Hard have far too little real Qualifying usage
        # to draw their own line, but physically tolerate more mileage
        # before meaningful wear, so they share a looser one instead of
        # inheriting Soft's.
        assert SHORT_STINT_LAPS["MEDIUM"] > SHORT_STINT_LAPS["SOFT"]
        assert SHORT_STINT_LAPS["HARD"] > SHORT_STINT_LAPS["SOFT"]

    def test_six_lap_qualifying_medium_stint_stays_used_and_available(self):
        # Real case, Madrid 2026 (user-reported): HAM/LEC/VER each opened
        # Qualifying on a Medium for a normal 6-lap Q1 banker/track-position
        # stint before switching to Softs. At a shared SHORT_STINT_LAPS=5
        # (the first fix attempt) this was wrongly discarded, and combined
        # with two genuinely worn Mediums from FP1/FP2 long runs, wiped
        # their whole 3-set Medium allocation to zero available going into
        # the race. A compound-specific MEDIUM threshold fixes it without
        # loosening SOFT's separately-calibrated one.
        fp1 = [make_stint(1, "MEDIUM", 1, 15, tyre_age_at_start=0)]   # genuinely worn
        fp2 = [make_stint(1, "MEDIUM", 1, 18, tyre_age_at_start=0)]   # genuinely worn
        quali = [
            make_stint(1, "MEDIUM", 1, 6, tyre_age_at_start=0, stint_number=1),
            make_stint(1, "SOFT", 7, 15, tyre_age_at_start=0, stint_number=2),
        ]
        inv = _inv([fp1, fp2, quali], session_is_qualifying=[False, False, True])
        r = inv.reconciled()
        assert r["MEDIUM"]["used"] == 1
        assert inv.discarded.get("MEDIUM", 0) == 2
        assert r["MEDIUM"]["new"] == 0


class TestNonQualifyingSessionCap:
    """Real bug (NOR's Hungary 2026 FP1): OpenF1 fragments ONE physical
    tyre into multiple tyre_age_at_start==0 stints across pit-lane in/out
    cycles within a single Practice run. Each fresh flag after the first
    must fold into the same group, not start a new one, or a genuinely
    13-lap worn tyre gets misclassified as three short "fresh" fragments."""

    def test_multiple_fresh_flags_in_one_practice_session_are_one_set(self):
        # Mirrors NOR's real FP1: stints of 2, 3, and 8 laps, all flagged
        # fresh, all really the same physical tyre (13 laps total -> worn).
        session = [
            make_stint(1, "SOFT", 10, 11, tyre_age_at_start=0, stint_number=2),
            make_stint(1, "SOFT", 12, 14, tyre_age_at_start=0, stint_number=3),
            make_stint(1, "SOFT", 19, 26, tyre_age_at_start=0, stint_number=5),
        ]
        inv = _inv([session], session_is_qualifying=[False])
        r = inv.reconciled()
        # One real set, and it's long (13 laps) -> discarded, not used.
        assert r["SOFT"]["used"] == 0
        assert inv.discarded.get("SOFT", 0) == 1

    def test_genuine_continuation_stint_folds_into_same_group(self):
        session = [
            make_stint(1, "SOFT", 1, 4, tyre_age_at_start=0, stint_number=1),
            make_stint(1, "SOFT", 5, 7, tyre_age_at_start=4, stint_number=2),
        ]
        inv = _inv([session], session_is_qualifying=[False])
        r = inv.reconciled()
        assert r["SOFT"]["used"] == 0  # 7 laps total, over the threshold
        assert inv.discarded.get("SOFT", 0) == 1


class TestCrossSessionOrphanSeeding:
    """Real gap found comparing against the official Mexico City 2026
    race-morning tyre chart: OpenF1's stint_number does NOT reset per
    session -- a session can open on stint_number 2+, tyre_age_at_start
    already nonzero, because the car kept the same physical tyre across
    the session boundary. The old code treated a non-fresh stint with no
    local group to fold into as having no mileage at all, undercounting
    several drivers' real Medium consumption by a full set."""

    def test_orphan_stint_is_seeded_from_its_real_tyre_age_not_dropped(self):
        # No stint_number=1 for this session at all -- the car arrived
        # already on a tyre with 11 laps on it (confirmed shape: GAS's
        # real Mexico City 2026 FP3). 11 + 8 more laps run here = 19,
        # well past MEDIUM's threshold -- discarded, not invisible.
        session = [
            make_stint(1, "MEDIUM", 12, 19, tyre_age_at_start=11, stint_number=2),
        ]
        inv = _inv([session], session_is_qualifying=[False])
        r = inv.reconciled()
        assert r["MEDIUM"]["used"] == 0
        assert inv.discarded.get("MEDIUM", 0) == 1

    def test_orphan_short_enough_still_counts_as_used_not_dropped(self):
        # Real age (2) + this stint's laps (3) = 5, still short enough to
        # stay race-viable -- the orphan isn't always discarded, it's
        # classified by total laps exactly like any other group.
        session = [
            make_stint(1, "MEDIUM", 5, 7, tyre_age_at_start=2, stint_number=2),
        ]
        inv = _inv([session], session_is_qualifying=[False])
        r = inv.reconciled()
        assert r["MEDIUM"]["used"] == 1
        assert inv.discarded.get("MEDIUM", 0) == 0

    def test_later_fresh_stint_in_the_same_session_still_folds_into_the_orphan(self):
        # The existing non-Qualifying one-group-per-session cap still
        # applies once the orphan has seeded a group -- a later
        # tyre_age_at_start==0 flag in the SAME session folds into it
        # rather than starting a second group (unaffected by this fix).
        session = [
            make_stint(1, "MEDIUM", 12, 15, tyre_age_at_start=11, stint_number=2),
            make_stint(1, "MEDIUM", 16, 18, tyre_age_at_start=0, stint_number=3),
        ]
        inv = _inv([session], session_is_qualifying=[False])
        r = inv.reconciled()
        assert r["MEDIUM"]["used"] == 0
        assert inv.discarded.get("MEDIUM", 0) == 1

    def test_orphan_across_two_sessions_each_tracked_independently(self):
        # Mirrors ANT's real Mexico City 2026 shape: a discarded group in
        # FP2, then a SEPARATE orphan in FP3 that's also real (and also
        # ends up discarded) -- two real sets consumed, not one.
        fp2 = [make_stint(1, "MEDIUM", 1, 24, tyre_age_at_start=0, stint_number=1)]
        fp3 = [make_stint(1, "MEDIUM", 5, 14, tyre_age_at_start=4, stint_number=2)]
        inv = _inv([fp2, fp3], session_is_qualifying=[False, False])
        assert inv.discarded.get("MEDIUM", 0) == 2

    def test_a_set_that_was_still_short_when_a_session_ended_is_not_also_counted_used(self):
        # Real bug found comparing against the official Mexico City 2026
        # chart again, this time caused by the orphan-seeding fix itself:
        # NOR opened a fresh 6-lap Medium in FP2 (short enough to lock in
        # as "used" at FP2's own end), then continued running the SAME
        # physical tyre into FP3 (tyre_age_at_start=7, close enough to
        # FP2's own 6-lap total to be the same set, not a separate orphan)
        # for 6 more laps -- 12-13 total, past the Medium threshold. The
        # old per-session-commit code counted it BOTH as FP2's "used" set
        # AND FP3's "discarded" one -- one physical tyre charged against
        # two allocation slots. It must be classified exactly once, by its
        # real total mileage.
        fp2 = [make_stint(1, "MEDIUM", 1, 6, tyre_age_at_start=0, stint_number=1)]
        fp3 = [make_stint(1, "MEDIUM", 8, 13, tyre_age_at_start=7, stint_number=2)]
        inv = _inv([fp2, fp3], session_is_qualifying=[False, False])
        r = inv.reconciled()
        assert r["MEDIUM"]["used"] == 0
        assert inv.discarded.get("MEDIUM", 0) == 1
        assert r["MEDIUM"]["new"] == 2


class TestQualifyingNoCap:
    """Real case (NOR's Hungary 2026 Quali): Q1/Q2/Q3 run under one
    session_key, and a driver can genuinely open a distinct fresh set for
    each segment (plus an extra Q3 attempt). Length alone must separate a
    worn set from several genuinely fresh ones — no per-session cap."""

    def test_three_independent_short_groups_all_count_as_used(self):
        session = [
            make_stint(1, "SOFT", 1, 4, tyre_age_at_start=0, stint_number=1),
            make_stint(1, "SOFT", 5, 7, tyre_age_at_start=4, stint_number=2),  # Q1, worn (7 laps)
            make_stint(1, "SOFT", 8, 10, tyre_age_at_start=0, stint_number=3),   # Q2, short
            make_stint(1, "SOFT", 11, 13, tyre_age_at_start=0, stint_number=4),  # Q3 attempt 1
            make_stint(1, "SOFT", 14, 16, tyre_age_at_start=0, stint_number=5),  # Q3 attempt 2
        ]
        inv = _inv([session], session_is_qualifying=[True])
        r = inv.reconciled()
        assert r["SOFT"]["used"] == 3
        assert inv.discarded.get("SOFT", 0) == 1

    def test_qualifying_group_count_not_capped_at_three(self):
        # Four independent short groups should all count -- there is no
        # inherent ceiling, unlike the old session-count-based model. Uses
        # SOFT (allocation 8) so the allocation floor itself (tested
        # separately below) doesn't mask what's being checked here.
        session = [
            make_stint(1, "SOFT", 1, 3, tyre_age_at_start=0, stint_number=1),
            make_stint(1, "SOFT", 4, 6, tyre_age_at_start=0, stint_number=2),
            make_stint(1, "SOFT", 7, 9, tyre_age_at_start=0, stint_number=3),
            make_stint(1, "SOFT", 10, 12, tyre_age_at_start=0, stint_number=4),
        ]
        inv = _inv([session], session_is_qualifying=[True])
        assert inv.reconciled()["SOFT"]["used"] == 4


class TestFP1SubstituteRemap:
    """Real case (Monza 2026 FP1): a team's mandatory rookie/reserve outing
    runs a different driver number under the same car for that one session.
    Without remapping, that driver number isn't in the weekend's primary
    roster at all, so compute_inventory silently drops every set the
    substitute opened -- inflating the regular driver's shown availability
    (confirmed: VER's shown HARD count was wrong by a full set vs F1.com's
    own published number until this fix)."""

    PRIMARY = {
        3: make_driver(3, "VER", team_name="Red Bull Racing"),
        11: make_driver(11, "PER", team_name="Cadillac"),
    }

    def test_substitute_stints_remap_to_the_regular_driver_by_team(self):
        session_drivers = {
            36: make_driver(36, "IWA", team_name="Red Bull Racing"),  # subs for VER
            11: make_driver(11, "PER", team_name="Cadillac"),          # PER drove as normal
        }
        stints = [
            make_stint(36, "HARD", 1, 15, tyre_age_at_start=0),
            make_stint(11, "SOFT", 1, 3, tyre_age_at_start=0),
        ]
        out = remap_fp1_substitutes(stints, session_drivers, self.PRIMARY)
        nums = sorted(s["driver_number"] for s in out)
        assert nums == [3, 11]

    def test_driver_number_proximity_is_not_used_as_a_tiebreaker(self):
        # HER (25) is numerically closer to VER (3) than IWA (36) is, but
        # HER is Cadillac -- the same team as PER (11), not Red Bull. Only
        # team_name may decide the pairing.
        session_drivers = {
            25: make_driver(25, "HER", team_name="Cadillac"),  # subs for PER, not VER
        }
        stints = [make_stint(25, "HARD", 1, 5, tyre_age_at_start=0)]
        out = remap_fp1_substitutes(stints, session_drivers, self.PRIMARY)
        assert out[0]["driver_number"] == 11

    def test_ambiguous_team_pairing_is_left_unmapped(self):
        # Two regular drivers missing from the same team in one session --
        # no way to tell which car the substitute is standing in for, so
        # leave the stint keyed to a number outside the primary roster
        # (compute_inventory then simply ignores it, same as today).
        primary = {
            3: make_driver(3, "VER", team_name="Red Bull Racing"),
            22: make_driver(22, "TSU", team_name="Red Bull Racing"),
        }
        session_drivers = {36: make_driver(36, "IWA", team_name="Red Bull Racing")}
        stints = [make_stint(36, "HARD", 1, 5, tyre_age_at_start=0)]
        out = remap_fp1_substitutes(stints, session_drivers, primary)
        assert out[0]["driver_number"] == 36

    def test_no_substitution_leaves_stints_unchanged(self):
        session_drivers = {3: make_driver(3, "VER", team_name="Red Bull Racing")}
        stints = [make_stint(3, "SOFT", 1, 5, tyre_age_at_start=0)]
        out = remap_fp1_substitutes(stints, session_drivers, self.PRIMARY)
        assert out == stints

    def test_remapped_stints_feed_into_the_regular_drivers_inventory(self):
        # End-to-end: a substitute's long HARD stint, once remapped, is what
        # actually gets VER's shown HARD availability down from 2 to 1.
        session_drivers = {36: make_driver(36, "IWA", team_name="Red Bull Racing")}
        fp1 = remap_fp1_substitutes(
            [make_stint(36, "HARD", 1, 15, tyre_age_at_start=0)],
            session_drivers, self.PRIMARY)
        result = compute_inventory([fp1], self.PRIMARY, session_is_qualifying=[False])
        ver = next(i for i in result if i.acronym == "VER")
        assert ver.reconciled()["HARD"]["new"] == 1


class TestAllocationNeverExceeded:
    """Real bug (NOR/VER/LAW on a real cached race): MEDIUM new+used
    summed to more than the compound's own 3-set allocation -- a plain
    arithmetic contradiction. Must be impossible by construction now."""

    def test_used_floored_at_allocation_even_with_excess_raw_opens(self):
        # Five independent short "opens" of a compound with only a 3-set
        # allocation -- reconciled() must still floor used at 3, not 5.
        session = [
            make_stint(1, "MEDIUM", 1, 2, tyre_age_at_start=0, stint_number=1),
            make_stint(1, "MEDIUM", 3, 4, tyre_age_at_start=0, stint_number=2),
            make_stint(1, "MEDIUM", 5, 6, tyre_age_at_start=0, stint_number=3),
            make_stint(1, "MEDIUM", 7, 8, tyre_age_at_start=0, stint_number=4),
            make_stint(1, "MEDIUM", 9, 10, tyre_age_at_start=0, stint_number=5),
        ]
        inv = _inv([session], session_is_qualifying=[True])
        r = inv.reconciled()
        assert r["MEDIUM"]["used"] <= ALLOCATION["standard"]["MEDIUM"]
        assert r["MEDIUM"]["new"] >= 0


class TestLiveFlagsOverride:
    """engine.tyre_inventory's tyre_age_at_start==0 heuristic can't tell a
    genuinely new set from a refitted used one -- found via a real Austin
    2026 mismatch against F1.com's chart, traced to deep-Q3 runners (ANT,
    HAM, RUS, PIA) taking an extra Qualifying banker lap on an already-
    scrubbed set. F1's live timing feed carries the real declared flag;
    data.live_timing_feed.load_captured_flags surfaces it as
    live_flags_by_session, matched positionally against driver_stints."""

    def test_live_flag_false_does_not_start_a_new_group(self):
        # Four Qualifying SOFT stints, all tyre_age_at_start==0 (indistinguishable
        # by the old heuristic) -- the real feed says the 4th was a refit, not a
        # genuinely new set, so it must fold into the 3rd group instead of
        # counting as a 4th used SOFT.
        session = [
            make_stint(1, "SOFT", 1, 2, stint_number=1),
            make_stint(1, "SOFT", 3, 4, stint_number=2),
            make_stint(1, "SOFT", 5, 6, stint_number=3),
            make_stint(1, "SOFT", 7, 8, stint_number=4),
        ]
        live_flags = {1: [
            {"compound": "SOFT", "new": True, "total_laps": 2},
            {"compound": "SOFT", "new": True, "total_laps": 2},
            {"compound": "SOFT", "new": True, "total_laps": 2},
            {"compound": "SOFT", "new": False, "total_laps": 2},   # the refit
        ]}
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[True],
                                    live_flags_by_session=[live_flags])
        r = result[0].reconciled()
        # 3 genuine opens, not 4 -- matches F1.com, not the age-based guess.
        # (The refit's laps fold onto the 3rd group, still well under the
        # short-stint threshold, so it stays "used" rather than flipping to
        # "discarded" -- a separate, correct effect of folding mileage in.)
        assert r["SOFT"]["used"] == 3

    def test_no_captured_data_falls_back_to_heuristic_unchanged(self):
        # Same shape as above but with no live capture at all (the situation
        # for every session before this feature existed, and most sessions
        # after it) -- must come out exactly as it did before this feature,
        # i.e. all 4 counted (the pre-existing, known-imperfect behaviour).
        session = [
            make_stint(1, "SOFT", 1, 3, stint_number=1),
            make_stint(1, "SOFT", 4, 6, stint_number=2),
            make_stint(1, "SOFT", 7, 9, stint_number=3),
            make_stint(1, "SOFT", 10, 12, stint_number=4),
        ]
        with_none_list = compute_inventory([session], DRIVERS, session_is_qualifying=[True],
                                           live_flags_by_session=[None])
        without_param = compute_inventory([session], DRIVERS, session_is_qualifying=[True])
        assert with_none_list[0].reconciled() == without_param[0].reconciled()
        assert with_none_list[0].reconciled()["SOFT"]["used"] == 4

    def test_mid_session_capture_drop_folds_the_unconfirmed_tail(self):
        # Capture only saw the first two of three real stints (e.g. the
        # websocket dropped mid-session and was never retried -- confirmed
        # directly against real Mexico City 2026 Qualifying data, where
        # several drivers' captures stopped partway through). The old
        # behaviour guessed the uncaptured tail from tyre_age_at_start==0,
        # which produced the bug: Qualifying never folds fresh-flagged
        # stints, so each untrusted tail stint became its own spurious
        # "fresh" group on top of the live-confirmed ones. The fix trusts
        # the live-confirmed prefix (stint 1 fresh, stint 2 a real refit --
        # both folded into one 4-lap group) and treats the unconfirmed tail
        # (stint 3) as a continuation of that same group rather than
        # guessing it's fresh: one 6-lap group, worn past SOFT's 5-lap
        # threshold, so it's discarded, not counted as a usable set.
        session = [
            make_stint(1, "SOFT", 1, 2, stint_number=1, tyre_age_at_start=0),
            make_stint(1, "SOFT", 3, 4, stint_number=2, tyre_age_at_start=0),
            make_stint(1, "SOFT", 5, 6, stint_number=3, tyre_age_at_start=0),
        ]
        live_flags = {1: [
            {"compound": "SOFT", "new": True, "total_laps": 2},
            {"compound": "SOFT", "new": False, "total_laps": 2},
        ]}
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[True],
                                    live_flags_by_session=[live_flags])
        r = result[0].reconciled()
        assert r["SOFT"]["used"] == 0
        assert r["SOFT"]["new"] == 7  # 8 allocated - 1 discarded group

    def test_empty_live_list_has_no_positional_reference_so_falls_back(self):
        # The capture connected but dropped before confirming even the
        # first stint -- an empty list, not a short one. There's no
        # positional reference at all here, so this must behave exactly
        # like no live data: both stints read fresh from
        # tyre_age_at_start==0 and fold (not Qualifying), one 4-lap group,
        # still short enough to count as used.
        session = [
            make_stint(1, "SOFT", 1, 2, stint_number=1, tyre_age_at_start=0),
            make_stint(1, "SOFT", 3, 4, stint_number=2, tyre_age_at_start=0),
        ]
        live_flags = {1: []}
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[False],
                                    live_flags_by_session=[live_flags])
        r = result[0].reconciled()
        assert r["SOFT"]["used"] == 1

    def test_full_length_match_still_overrides_every_stint(self):
        # The live list covers every real stint this driver ran this
        # session (the normal, successful case) -- live data is trusted
        # for all of them, including correcting a refit the age heuristic
        # alone would have missed (stint 2 reports tyre_age_at_start==0,
        # i.e. "fresh" by the old guess, but the real declared flag says
        # it's a refit of stint 1's set).
        session = [
            make_stint(1, "SOFT", 1, 2, stint_number=1, tyre_age_at_start=0),
            make_stint(1, "SOFT", 3, 4, stint_number=2, tyre_age_at_start=0),
        ]
        live_flags = {1: [
            {"compound": "SOFT", "new": True, "total_laps": 2},
            {"compound": "SOFT", "new": False, "total_laps": 2},
        ]}
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[True],
                                    live_flags_by_session=[live_flags])
        r = result[0].reconciled()
        assert r["SOFT"]["used"] == 1

    def test_live_flags_for_a_different_driver_do_not_affect_this_one(self):
        session = [make_stint(1, "SOFT", 1, 3, stint_number=1)]
        live_flags = {99: [{"compound": "SOFT", "new": False, "total_laps": 3}]}
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[True],
                                    live_flags_by_session=[live_flags])
        assert result[0].reconciled()["SOFT"]["used"] == 1


class TestLiveConfirmedBypassesSameSessionCap:
    """Real bug found 2026-11-29 against Qatar 2026 FP3 data: the
    non-Qualifying "cap at 1 real group per compound per session" rule
    (see the comment above compute_inventory) exists purely to protect the
    unreliable tyre_age_at_start==0 guess from Practice's pit-lane in/out
    fragments -- it has no business overriding a GENUINE live-declared
    "new" flag, which isn't a guess at all. RUS's real FP3 had a second,
    truly fresh SOFT fitted mid-session (live-confirmed new=true) after an
    earlier SOFT had already been touched that session; the cap was
    silently folding the second genuinely-new stint into the first span."""

    def test_second_live_confirmed_fresh_stint_same_session_starts_new_group(self):
        session = [
            make_stint(1, "SOFT", 1, 3, stint_number=1, tyre_age_at_start=0),
            make_stint(1, "SOFT", 4, 9, stint_number=2, tyre_age_at_start=0),
        ]
        live_flags = {1: [
            {"compound": "SOFT", "new": True, "total_laps": 3},
            {"compound": "SOFT", "new": True, "total_laps": 6},   # genuinely new again
        ]}
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[False],
                                    live_flags_by_session=[live_flags])
        r = result[0].reconciled()
        # Stint 1 (3 laps) stays used; stint 2 (6 laps) is its own genuine
        # new set, long enough to be discarded -- NOT folded into stint 1
        # (which would have made one 9-lap discarded group instead).
        assert r["SOFT"]["used"] == 1
        assert result[0].discarded.get("SOFT", 0) == 1

    def test_without_live_data_the_same_shape_still_folds_as_before(self):
        # Same raw shape, no live flags at all -- the existing age-based-
        # guess behaviour (cap at 1 per session) must be completely
        # unaffected by this fix.
        session = [
            make_stint(1, "SOFT", 1, 3, stint_number=1, tyre_age_at_start=0),
            make_stint(1, "SOFT", 4, 9, stint_number=2, tyre_age_at_start=0),
        ]
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[False])
        r = result[0].reconciled()
        assert r["SOFT"]["used"] == 0
        assert result[0].discarded.get("SOFT", 0) == 1   # one 9-lap folded group

    def test_live_confirmed_non_fresh_repeat_still_folds_normally(self):
        # A live-confirmed "new: false" repeat touch of an already-open
        # compound this session must still fold -- the bypass only matters
        # when is_fresh is True; this guards against it also disabling the
        # ordinary continuation path.
        session = [
            make_stint(1, "SOFT", 1, 3, stint_number=1, tyre_age_at_start=0),
            make_stint(1, "SOFT", 4, 6, stint_number=2, tyre_age_at_start=3),
        ]
        live_flags = {1: [
            {"compound": "SOFT", "new": True, "total_laps": 3},
            {"compound": "SOFT", "new": False, "total_laps": 6},
        ]}
        result = compute_inventory([session], DRIVERS, session_is_qualifying=[False],
                                    live_flags_by_session=[live_flags])
        r = result[0].reconciled()
        assert r["SOFT"]["used"] == 0
        assert result[0].discarded.get("SOFT", 0) == 1   # one folded 6-lap group
