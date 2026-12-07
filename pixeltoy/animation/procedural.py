"""Reversible, pixel-exact transforms of the existing frames.

Used to build the extra animations (looking around, petting, dangling,
landing squash, balance wobble, leaf wiggle, curious tilt) from the original
art instead of drawing new sprites. Every transform only moves existing
pixels by whole art pixels (or repeats a row of the pot), so the character's
colours, outline and anatomy are preserved: still two legs, no arms.

The one exception is `lift`, which lengthens the two existing legs when the
toy is held up. It draws only in the outline colour and the legs' brown.
"""
from collections import namedtuple, deque

from PIL import Image

# leaf: leaf sway at the leaf tips (px, +right)      tilt: body lean at the top (px)
# squash: rows removed from the pot (+) or added (-)  lift: extra leg length (rows)
# legs: feet swing (px)                               face_x / face_y: eyes+mouth offset
FX = namedtuple("FX", "leaf tilt squash lift legs face_x face_y")
FX.__new__.__defaults__ = (0, 0, 0, 0, 0, 0, 0)
NO_FX = FX()

OUTLINE = (58, 38, 34, 255)
LEG_BROWN = (122, 82, 58, 255)


def _is_cream(p):
    r, g, b, a = p
    return a > 0 and r > 170 and g > 140 and b > 120 and (r - b) < 95


def _is_leaf(p):
    r, g, b, a = p
    return a > 0 and b < 0.62 * min(r, g) and g > 70


class Anatomy:
    """Rows and pixels of the body parts in one frame, found by colour."""

    def __init__(self, grid, w, h):
        rows = [y for y in range(h) if any(grid[y][x][3] for x in range(w))]
        self.top = rows[0] if rows else 0
        self.bottom = rows[-1] if rows else h - 1
        height = max(1, self.bottom - self.top)
        # rim: first row from the top with a run of cream (the pot starts there)
        self.rim = self.top + height // 3
        for y in range(self.top, self.bottom + 1):
            if sum(1 for x in range(w) if _is_cream(grid[y][x])) >= 5:
                self.rim = y
                break
        self.feet_top = self.bottom - 4
        self.cut = self.bottom - max(3, round(0.28 * height))      # pot row to squash
        self.features = self._face(grid, w, h)
        # feet centres from the bottom-most rows (for drawing longer legs)
        self.feet_x = self._feet(grid, w)

    def _face(self, grid, w, h):
        """Eyes, mouth, cheeks: non-cream pixels enclosed by the cream pot."""
        reached = [[False] * w for _ in range(h)]
        q = deque()
        for y in range(h):
            for x in range(w):
                if (x in (0, w - 1) or y in (0, h - 1)) and not _is_cream(grid[y][x]):
                    reached[y][x] = True
                    q.append((x, y))
        while q:
            x, y = q.popleft()
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < w and 0 <= ny < h and not reached[ny][nx]:
                    if not _is_cream(grid[ny][nx]):
                        reached[ny][nx] = True
                        q.append((nx, ny))
        # eyes and mouth only (dark pixels): cheeks stay put, so the face
        # glances rather than sliding around on the pot
        lo = self.rim + 2                       # skip the ribbed rim pattern
        hi = self.bottom - 2
        out = []
        for y in range(max(0, lo), min(h, hi)):
            for x in range(w):
                p = grid[y][x]
                if p[3] and not reached[y][x] and p[0] + p[1] + p[2] < 360:
                    out.append((x, y))
        return out

    def _feet(self, grid, w):
        # the two fluffy feet are the two cream blobs in the bottom rows
        for y in (self.bottom - 2, self.bottom - 1, self.bottom - 3):
            runs, start = [], None
            for x in range(w + 1):
                on = x < w and _is_cream(grid[y][x])
                if on and start is None:
                    start = x
                elif not on and start is not None:
                    runs.append((start, x - 1))
                    start = None
            if len(runs) >= 2:
                runs.sort(key=lambda r: r[1] - r[0], reverse=True)
                a, b = sorted(runs[:2])
                return ((a[0] + a[1]) // 2, (b[0] + b[1]) // 2)
        return None


def pixels(im):
    """All pixels as a flat list (Pillow 12+ renamed getdata)."""
    get = getattr(im, "get_flattened_data", None)
    return list(get() if get else im.getdata())


def to_grid(im):
    w, h = im.size
    data = pixels(im)
    return [data[y * w:(y + 1) * w] for y in range(h)], w, h


def from_grid(grid, w, h):
    im = Image.new("RGBA", (w, h))
    im.putdata([p for row in grid for p in row])
    return im


CLEAR = (0, 0, 0, 0)


def _shift_row(row, dx):
    if dx == 0:
        return list(row)
    w = len(row)
    if dx > 0:
        return [CLEAR] * dx + list(row[:w - dx])
    return list(row[-dx:]) + [CLEAR] * (-dx)


def face_shift(grid, w, h, anat, dx, dy):
    """Glance: move the block holding the eyes and mouth by (dx, dy).

    The whole block (with the pot colour around the features) moves, and the
    column / row it leaves is filled from just outside the block, so nothing
    is left behind. Cancelled when the block would leave the pot.
    """
    if not anat.features or (dx == 0 and dy == 0):
        return grid
    xs = [x for x, _ in anat.features]
    ys = [y for _, y in anat.features]
    x0, x1 = min(xs) - 1, max(xs) + 1
    y0, y1 = min(ys) - 1, max(ys) + 1
    # the destination edge must be pot, not outline or background
    for y in range(y0, y1 + 1):
        for x in (x0 - 1, x1 + 1):
            if not (0 <= x < w and 0 <= y < h and _is_cream(grid[y][x]) or
                    0 <= x < w and 0 <= y < h and grid[y][x][3] and
                    grid[y][x][0] > 150):
                return grid
    for x in range(x0, x1 + 1):
        for y in (y0 - 1, y1 + 1):
            if not (0 <= y < h and grid[y][x][3] and grid[y][x][0] > 150):
                return grid
    g = [list(r) for r in grid]
    for y in range(y0 - abs(dy), y1 + abs(dy) + 1):
        for x in range(x0 - abs(dx), x1 + abs(dx) + 1):
            sx, sy = x - dx, y - dy
            # source clamped into the block's 1-px frame: vacated cells copy
            # the pot colour right next to the block
            sx = min(max(sx, x0 - 1), x1 + 1)
            sy = min(max(sy, y0 - 1), y1 + 1)
            g[y][x] = grid[sy][sx]
    return g


def squash(grid, w, h, anat, k):
    """k > 0: remove k pot rows (squashed); k < 0: repeat a pot row (stretched)."""
    if k == 0:
        return grid
    cut = anat.cut
    if k > 0:
        keep = grid[:cut - k + 1] + grid[cut + 1:]
        return [[CLEAR] * w for _ in range(k)] + keep
    n = -k
    return grid[n:cut + 1] + [list(grid[cut]) for _ in range(n)] + grid[cut + 1:]


def lift(grid, w, h, anat, k):
    """Lengthen the two legs by k rows (held up, feet hanging)."""
    if k <= 0 or anat.feet_x is None:
        return grid
    ft = anat.feet_top
    upper = grid[k:ft]                          # body moves up by k
    gap = []
    for _ in range(k):
        row = [CLEAR] * w
        for fx in anat.feet_x:
            for x, col in ((fx - 1, OUTLINE), (fx, LEG_BROWN), (fx + 1, OUTLINE)):
                if 0 <= x < w:
                    row[x] = col
        gap.append(row)
    return upper + gap + grid[ft:]


def legs_swing(grid, w, h, anat, dx):
    if dx == 0:
        return grid
    g = list(grid)
    for y in range(anat.feet_top + 1, h):
        g[y] = _shift_row(grid[y], dx)
    return g


def leaf_sway(grid, w, h, anat, dx, offset=0):
    """Bend the leaves: tips move dx, the base stays attached to the pot."""
    if dx == 0:
        return grid
    g = list(grid)
    top, base = anat.top - offset, anat.rim - offset
    span = max(1, base - top)
    for y in range(max(0, top), max(0, base)):
        s = round(dx * (base - y) / span)
        if s:
            g[y] = _shift_row(grid[y], s)
    return g


def tilt(grid, w, h, anat, t):
    """Lean the whole body: top moves t px, the feet stay put."""
    if t == 0:
        return grid
    g = list(grid)
    span = max(1, anat.feet_top - anat.top)
    for y in range(0, anat.feet_top + 1):
        s = round(t * (anat.feet_top - y) / span)
        if s:
            g[y] = _shift_row(grid[y], s)
    return g


def apply_fx(im, fx, anat=None):
    """Return a new image with all transforms of `fx` applied (feet anchored)."""
    if fx == NO_FX:
        return im
    grid, w, h = to_grid(im)
    anat = anat or Anatomy(grid, w, h)
    grid = face_shift(grid, w, h, anat, fx.face_x, fx.face_y)
    grid = squash(grid, w, h, anat, fx.squash)
    grid = lift(grid, w, h, anat, fx.lift)
    grid = legs_swing(grid, w, h, anat, fx.legs)
    # rows above the feet moved by squash / lift: keep the leaf band in step
    grid = leaf_sway(grid, w, h, anat, fx.leaf, offset=fx.lift - fx.squash)
    grid = tilt(grid, w, h, anat, fx.tilt)
    return from_grid(grid, w, h)
