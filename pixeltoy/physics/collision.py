"""Surfaces the toy can stand on, and collision queries against them.

Coordinates are screen pixels. A surface is a horizontal segment: the floor
(bottom of a monitor's work area, `owner=None`) or the visible top edge of an
application window (`owner=hwnd`, optional feature).
"""
from collections import namedtuple

Surface = namedtuple("Surface", "y x0 x1 owner")


def floor_of(work):
    return Surface(work[3], work[0], work[2], None)


def window_ledges(windows, work, min_len, min_top_gap=24, body_h=0):
    """Top edges of windows (front to back) not covered by windows in front.

    windows: [(owner, (l, t, r, b)), ...] ordered front to back.
    """
    out = []
    for i, (owner, r) in enumerate(windows):
        top = r[1]
        if top <= work[1] + min_top_gap or top >= work[3] - body_h * 0.5:
            continue                    # maximized, or too low to stand on
        segs = [(max(r[0], work[0]), min(r[2], work[2]))]
        for _, r2 in windows[:i]:       # cut away parts hidden by windows in front
            if r2[1] <= top < r2[3] + 2:
                nxt = []
                for a, b in segs:
                    if r2[2] <= a or r2[0] >= b:
                        nxt.append((a, b))
                    else:
                        if r2[0] > a:
                            nxt.append((a, r2[0]))
                        if r2[2] < b:
                            nxt.append((r2[2], b))
                segs = nxt
                if not segs:
                    break
        for a, b in segs:
            if b - a >= min_len:
                out.append(Surface(top, a, b, owner))
    return out


def support_at(surfaces, x, y, up, down, usable=None):
    """Surface under the feet at (x, y), within `up` above / `down` below."""
    best = None
    for s in surfaces:
        if s.x0 <= x <= s.x1 and y - up <= s.y <= y + down and (usable is None or usable(s)):
            if best is None or abs(s.y - y) < abs(best.y - y):
                best = s
    return best


def landing_between(surfaces, x, y0, y1, usable=None):
    """Highest surface crossed while falling from y0 to y1 at x."""
    best = None
    for s in surfaces:
        if s.x0 <= x <= s.x1 and y0 - 1 <= s.y <= y1 and (usable is None or usable(s)):
            if best is None or s.y < best.y:
                best = s
    return best


def clamp_x(x, bounds, half_w):
    """Keep the body inside [left, right] of `bounds`. Returns (x, wall) where
    wall is -1 (hit left), +1 (hit right) or 0."""
    lo, hi = bounds[0] + half_w, bounds[2] - half_w
    if hi < lo:                                 # absurdly narrow area: centre it
        return (bounds[0] + bounds[2]) / 2.0, 0
    if x < lo:
        return lo, -1
    if x > hi:
        return hi, 1
    return x, 0


def point_in(rect, x, y):
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]


def nearest_rect(rects, x, y):
    """Index of the rect containing (x, y), else the closest one."""
    best, best_d = 0, None
    for i, r in enumerate(rects):
        if point_in(r, x, y):
            return i
        dx = max(r[0] - x, 0, x - r[2])
        dy = max(r[1] - y, 0, y - r[3])
        d = dx * dx + dy * dy
        if best_d is None or d < best_d:
            best, best_d = i, d
    return best
