"""Drafting primitives. Distances and pitch use the same units as the supplied coordinates."""
from math import hypot, isfinite, ceil, floor


def dashed(a, b, step=1.4, gap=0.55):
    length = hypot(b[0]-a[0], b[1]-a[1])
    if not all(isfinite(x) and x > 0 for x in (length, step, gap)):
        raise ValueError("Invalid dash length")
    n = max(1, ceil((length+gap)/(step+gap)))
    span = length / (n*step+(n-1)*gap)
    def point(d):
        return tuple(x+(y-x)*d*span/length for x, y in zip(a, b))
    return [(point(k*(step+gap)), point(k*(step+gap)+step)) for k in range(n)]


def thread(start, end, y, radius, pitch, depth):
    """Draw a schematic side view, retaining true pitch and clipping incomplete crests."""
    if not all(map(isfinite, (start, end, y, radius, pitch, depth))) or not (end > start and pitch > 0 and 0 < depth < radius):
        raise ValueError("Invalid thread extent")
    n = floor((end-start)/pitch + 1e-9)
    if n < 1 or n > 5000:
        raise ValueError("Check thread length and pitch")
    root = radius-depth
    rows = []
    lines = []
    for sign in (-1, 1):
        points = [(start, y+sign*root)]
        for k in range(n):
            mid = start+(k+0.5)*pitch
            points.extend([(mid, y+sign*radius), (min(end, start+(k+1)*pitch), y+sign*root)])
        if end-points[-1][0] > 1e-7:
            points.append((end, y+sign*root))
        rows.append(points)
    for k in range(n):
        left = start+k*pitch
        lines.append(((left+pitch*0.5, y-radius), (min(end, left+pitch), y+root)))
        lines.append(((left, y-root), (left+pitch*0.5, y+radius)))
    return rows, lines


def end_hex_radius(across_flats):
    if not isfinite(across_flats) or across_flats <= 0:
        raise ValueError("Invalid size across flats")
    return across_flats / 3**0.5


def tip_station(bearing, length, tip):
    if not all(map(isfinite, (bearing, length, tip))) or not 0 <= tip < length:
        raise ValueError("Shoulder must lie inside the shank")
    return bearing + length - tip, bearing + length

def lobes(outer, valley, tip_radius, count=6):
    """Tangent circular arcs for a schematic lobed drive, never a tooling specification.
    Return (cx, cy, radius, start, end) in Cartesian coordinates and CCW degrees.
    """
    from math import pi, cos, sin, atan2, degrees
    if type(count) is not int or not 3 <= count <= 24:
        raise ValueError("Invalid lobe count")
    if not all(map(isfinite, (outer, valley, tip_radius))) or not 0 < tip_radius < valley < outer:
        raise ValueError("Invalid radial input")
    a = outer-tip_radius
    step = pi/count
    denominator = 2*(valley-a*cos(step)-tip_radius)
    if abs(denominator) < 1e-10:
        raise ValueError("Degenerate tangency")
    r = (tip_radius**2-a*a-valley**2+2*a*valley*cos(step))/denominator
    b = valley+r
    if r <= 0 or b*cos(step) <= a or b <= a*cos(step):
        raise ValueError("Cannot form alternating arcs")
    tip_angle = degrees(atan2(b*sin(step), b*cos(step)-a))
    valley_angle = degrees(atan2(a*sin(step), b-a*cos(step)))
    arcs = []
    for k in range(count):
        t = pi/2+k*2*step
        c = degrees(t)
        v = degrees(t+step)+180
        arcs.append((a*cos(t), a*sin(t), tip_radius, (c-tip_angle)%360, (c+tip_angle)%360))
        arcs.append((b*cos(t+step), b*sin(t+step), r, (v-valley_angle)%360, (v+valley_angle)%360))
    return arcs
