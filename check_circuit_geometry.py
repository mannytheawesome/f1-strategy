"""
Sanity checks for engine/circuit_guide.py's hand-plotted track geometry --
rebuilds the "check_crossings.py" verification this file's own comments
reference several times (Shanghai/Suzuka/Catalunya fixes) but that was
never persisted as a runnable script.

Two checks, run against every circuit's raw `points` polygon:

1. **Self-intersection** (reliable): an F1 track cannot cross itself
   except at a genuine, documented overpass -- Suzuka is the only one on
   the current calendar (segment 9->10 crosses 14->15, a real track
   feature, not a bug). Any OTHER crossing is a real geometry bug.
2. **Degenerate interior angle** (also reliable -- this is what actually
   caught Yas Marina's real Turn 9 bug, 2026-12-18): a vertex's interior
   angle (between vertex->prev and vertex->next) measures how sharply the
   track turns there. A real F1 corner, however tight, still turns
   through a real angle -- the sharpest genuine corner on the whole
   calendar (checked directly across all 24 circuits) is Madring's Turn 12
   at 5.78 degrees. Yas Marina's old Turn 9 measured 0.09 degrees -- a
   degenerate spike (out to a point and almost straight back), not a
   corner, 64x sharper than the next-sharpest real one. Anything below
   `DEGENERATE_ANGLE_DEG` is a near-certain data bug, not a legitimate
   tight hairpin.
3. **Outlier segment length** (a candidate-flagging heuristic ONLY --
   proven unreliable on its own, see below). A segment many times longer
   than a circuit's own median segment COULD be a transcribed coordinate
   error, but several real circuits genuinely have one very long straight
   (Baku's 2.2km straight, Montreal's and Mexico City's own back
   straights, Yas Marina's 1.2km Turn 5->6 straight -- confirmed 2026-12-18
   against real sources, F1.com's own circuit guide and oversteer48.com,
   after this exact heuristic flagged it as a false positive) that scores
   just as extreme. Treat anything this flags as "worth checking against
   a real source before assuming it's wrong," never as a confirmed bug on
   its own -- the self-intersection check is the one that actually proves
   something.
"""
import math

from engine.circuit_guide import CIRCUITS

# Suzuka's one real, documented overpass -- the only crossing that should
# ever show up clean.
KNOWN_INTENTIONAL_CROSSINGS = {
    "suzuka": {frozenset({"9", "10"}) | frozenset({"14", "15"})},
}

OUTLIER_RATIO = 4.0
OUTLIER_MIN_PX = 300.0
# Madring's Turn 12 (5.78 deg) is the sharpest confirmed-real corner found
# across all 24 circuits -- anything under this is presumed a data bug.
DEGENERATE_ANGLE_DEG = 4.0


def _segments_intersect(p1, p2, p3, p4) -> bool:
    def ccw(a, b, c):
        return (c[1] - a[1]) * (b[0] - a[0]) > (b[1] - a[1]) * (c[0] - a[0])
    return ccw(p1, p3, p4) != ccw(p2, p3, p4) and ccw(p1, p2, p3) != ccw(p1, p2, p4)


def find_crossings(circuit: dict) -> list[tuple[str, str, str, str]]:
    """Real, unexpected self-intersections only -- Suzuka's documented
    overpass is filtered out before returning."""
    labels = [p[0] for p in circuit["points"]]
    pts = [(p[1], p[2]) for p in circuit["points"]]
    n = len(pts)
    out = []
    for i in range(n):
        for j in range(i + 1, n):
            if abs(i - j) <= 1 or (i == 0 and j == n - 1):
                continue
            if _segments_intersect(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]):
                out.append((labels[i], labels[(i + 1) % n], labels[j], labels[(j + 1) % n]))
    return out


def find_degenerate_angles(circuit: dict) -> list[tuple[str, float]]:
    """(label, interior_angle_deg) for any vertex sharper than
    DEGENERATE_ANGLE_DEG -- a near-certain data bug, not a real corner."""
    labels = [p[0] for p in circuit["points"]]
    pts = [(p[1], p[2]) for p in circuit["points"]]
    n = len(pts)
    out = []
    for i in range(n):
        bx, by = pts[i]
        ax, ay = pts[(i - 1) % n]
        cx, cy = pts[(i + 1) % n]
        ux, uy = ax - bx, ay - by
        wx, wy = cx - bx, cy - by
        ul, wl = math.hypot(ux, uy), math.hypot(wx, wy)
        cosphi = (ux * wx + uy * wy) / (ul * wl or 1)
        phi = math.degrees(math.acos(max(-1, min(1, cosphi))))
        if phi < DEGENERATE_ANGLE_DEG:
            out.append((labels[i], round(phi, 2)))
    return out


def find_outlier_segments(circuit: dict) -> list[tuple[str, str, float, float]]:
    """Candidates only -- see module docstring. (label_a, label_b, length, median)."""
    pts = [(p[1], p[2]) for p in circuit["points"]]
    labels = [p[0] for p in circuit["points"]]
    n = len(pts)
    dists = [math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1])
            for i in range(n)]
    med = sorted(dists)[len(dists) // 2]
    out = []
    if med <= 0:
        return out
    for i, d in enumerate(dists):
        if d > med * OUTLIER_RATIO and d > OUTLIER_MIN_PX:
            out.append((labels[i], labels[(i + 1) % n], round(d, 1), round(med, 1)))
    return out


def main():
    any_real_crossing = False
    for key, circuit in CIRCUITS.items():
        crossings = find_crossings(circuit)
        expected = KNOWN_INTENTIONAL_CROSSINGS.get(key, set())
        for a, b, c, d in crossings:
            if frozenset({a, b}) | frozenset({c, d}) in expected:
                continue
            any_real_crossing = True
            print(f"{key}: UNEXPECTED CROSSING {a}->{b} x {c}->{d}")

        for label, phi in find_degenerate_angles(circuit):
            any_real_crossing = True  # reuse as "found a real problem"
            print(f"{key}: DEGENERATE CORNER {label} = {phi} deg interior "
                 f"angle -- near-certain data bug")

        for a, b, length, med in find_outlier_segments(circuit):
            print(f"{key}: candidate long segment {a}->{b} = {length}px "
                 f"(median {med}px) -- verify against a real source before touching")

    if not any_real_crossing:
        print("\nNo unexpected self-intersections found.")


if __name__ == "__main__":
    main()
