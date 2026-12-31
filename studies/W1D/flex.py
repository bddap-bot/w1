"""Inextensible LCD flex centreline through the D2 slot, mm in the XZ plane."""
from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, isclose, pi, sin, sqrt

# See display.md for the source drawings and the limitations of this model.
EXIT_X = 11.45
SLOT_LEFT, SLOT_RIGHT = 11.90, 14.02
SLOT_HALF, SLOT_RADIUS = 5.48, .55
START_Z, END_Z = .55, -1.30
RADIUS = .60
HALF_THICKNESS = .055
STIFFENER = 4.50
INSERTION = 1.30  # Hirose EDC-159714-50-08, sheet 1, detail Q (reference)
# Nominal tongue endpoint at full insertion. Never move J1 to follow a sample.
TIP_X = 2.505


@dataclass(frozen=True)
class Fold:
    points: list
    start: float
    stop: float
    turn_deg: float


def path(length, *, exit_x=EXIT_X, tip_x=TIP_X, start_z=START_Z, end_z=END_Z):
    """Two tangent arcs totalling 180°, with a straight span between them."""
    r = RADIUS
    height = start_z-end_z-2*r
    # A vertical span takes twice the flat length out of the total.
    fixed = exit_x-tip_x+pi*r
    symmetric = (length-fixed-height)/2
    # Keep a longer initial flat on a short flex. Tilt the span inward
    # instead. This is a candidate curve, not a prediction of springback.
    flat = max(symmetric, .90)
    # span length + its horizontal run is known. Their difference
    # follows by factoring span² - run² = height².
    total = length-fixed-2*flat
    assert height > 0 and total > 0
    run = (total-height**2/total)/2
    span = hypot(height, run)
    theta = atan2(height, run)
    stop = flat+pi*r+span
    assert .8 <= flat < stop < 6 and r-HALF_THICKNESS > .45
    assert length-stop > STIFFENER
    x0 = exit_x+flat
    x1 = x0+run
    assert isclose(stop+x1-tip_x, length)
    points = [(exit_x, start_z)]
    for x,z,a,b in [(x0, start_z-r, 0, theta), (x1, end_z+r, theta, pi)]:
        for i in range(33):
            angle = a+(b-a)*i/32
            points.append((x+r*sin(angle), z+r*cos(angle)))
    points.append((tip_x+STIFFENER, end_z))
    # Independently measure the tessellated profile including straight ends.
    actual = sum(hypot(x-u, z-v) for (x,z),(u,v) in zip(points, points[1:]))
    assert 0 <= length-actual-STIFFENER < .0005
    return Fold(points, flat, stop, degrees(theta))


def sweep(nominal):
    lengths = [nominal-.40+i*.01 for i in range(81)]
    forms = [path(length) for length in lengths]
    assert isclose(forms[0].start, .90) and forms[0].turn_deg > 90
    assert isclose(forms[-1].start, 1.275, abs_tol=.0001)
    return {lengths[0]: forms[0], lengths[-1]: forms[-1]}


def corner_inset(half_span, half_slot, radius):
    """Loss of X clearance at the farthest occupied Y in a rounded slot."""
    assert 0 < radius < half_slot and 0 <= half_span < half_slot
    run = max(0, half_span-(half_slot-radius))
    return radius-sqrt(radius**2-run**2)


def unseat(fold, travel):
    """Last straight stroke of the tongue, with the glass still free.

    Slide the two ends in opposite directions. The curved section stays
    still in board coordinates, while the material travels around it.
    This also works for short tails with a tilted central tangent.
    """
    assert 0 <= travel <= INSERTION
    (x,z), *turn, (u,v) = fold.points
    start, stop = fold.start+travel, fold.stop+travel
    assert .8 <= start < stop < 6
    assert turn[-1][0] > u+travel, 'stiffener reached last bend'
    assert isclose(turn[0][0]-(x-travel), start)
    assert isclose(stop+turn[-1][0]-(u+travel), fold.stop+turn[-1][0]-u)
    return Fold([(x-travel,z), *turn, (u+travel,v)], start, stop, fold.turn_deg)


def slot_margin(nominal, registration, *, inset=0, insertion=False):
    """Worst sampled XZ margin with inward walls and optional edge allowance."""
    from itertools import product
    from shapely.geometry import LineString, box

    gaps, stops, free = [], [], []
    left, right = SLOT_LEFT+.20+inset, SLOT_RIGHT-.20-inset
    assert SLOT_LEFT < left < right < SLOT_RIGHT
    for x, pad, tip, board in product((-registration, registration), (-.1, .1),
                                      (-.05, .05), (-.10, .10)):
        # The rear connector moves down as PCB thickness increases.
        edges = (box(0, -.8-board, left, 0), box(right, -.8-board, 20, 0))
        for i in range(81):
            fold = path(nominal-.4+i*.01, exit_x=EXIT_X+x, tip_x=TIP_X+tip,
                        start_z=START_Z+pad, end_z=END_Z-board)
            if insertion:
                open_fold = unseat(fold, INSERTION)
                stops.append(open_fold.stop)
                free.append(open_fold.points[-2][0]-open_fold.points[-1][0])
                # Exact union of the moving centreline over all intermediate
                # strokes. Only the first and last straight portions change.
                line = LineString([open_fold.points[0], *fold.points[1:]])
            else:
                line = LineString(fold.points)
            assert line.is_simple
            gaps.append(min(line.distance(edge) for edge in edges)-HALF_THICKNESS)
    assert len(gaps) == 1296
    # Each arc has 32 chords across at most pi radians. Bound the
    # outward deviation from a chord when screening the curved cable.
    margin = min(gaps)-RADIUS*(1-cos(pi/64))
    if not insertion:
        return margin

    # Negative control. Holding the glass fixed and letting this same
    # two-arc bend move outward puts the neck into the inset slot wall.
    held = path(nominal+.40, tip_x=TIP_X+INSERTION)
    wall = box(right,-.8,20,0)
    assert LineString(held.points).intersects(wall)
    assert max(stops) < 5.34 and min(free) > 3.43
    return dict(xz_gap_mm=round(margin,6), last_bend_end_mm=round(max(stops),6),
                free_before_stiffener_mm=round(min(free),6), samples=len(gaps))
