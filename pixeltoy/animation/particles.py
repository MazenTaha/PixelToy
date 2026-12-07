"""Tiny pixel-art effects (hearts, Z's, dust...) and their simulation.

The simulation is pure Python; ui/pet_window.py draws the particles.
"""
import math
from itertools import count

from PIL import Image

# Palette taken from the sprite sheet.
CREAM = (250, 234, 216)
PINK = (236, 104, 134)
PINK_LIGHT = (255, 176, 190)
YELLOW = (244, 214, 84)
LIME = (168, 190, 60)
OUTLINE = (58, 38, 34)
LAVENDER = (214, 206, 255)
DUST = (232, 220, 204)
DUST_DARK = (190, 172, 156)

# One character per art pixel.
PARTICLES = {
    "heart": ([".oo.oo.", "opPoPPo", "oPPPPPo", ".oPPPo.", "..oPo..", "...o..."],
              {"o": OUTLINE, "P": PINK, "p": PINK_LIGHT}),
    "heart_s": (["P.P", "PPP", ".P."], {"P": PINK}),
    "z_big": (["ZZZZZ", "...Z.", "..Z..", ".Z...", "ZZZZZ"], {"Z": LAVENDER}),
    "z_small": (["ZZZ", ".Z.", "ZZZ"], {"Z": LAVENDER}),
    "dust": ([".dd.", "dDDd", ".dd."], {"d": DUST_DARK, "D": DUST}),
    "dust_s": (["DD", "DD"], {"D": DUST}),
    "spark": (["..Y..", "..Y..", "YYWYY", "..Y..", "..Y.."], {"Y": YELLOW, "W": (255, 250, 220)}),
    "spark_s": ([".Y.", "YWY", ".Y."], {"Y": YELLOW, "W": (255, 250, 220)}),
    "exclaim": (["oYo", "oYo", "oYo", "oYo", ".o.", "oYo", ".o."], {"o": OUTLINE, "Y": YELLOW}),
    "question": ([".ooo.", "oYYYo", "o..Yo", "..oYo", "..Yo.", "..o..", "..Y.."],
                 {"o": OUTLINE, "Y": YELLOW}),
    "note": (["..ooo", "..oYo", "..o..", "..o..", "ooo..", "oYo..", "ooo.."],
             {"o": OUTLINE, "Y": LIME}),
    "star": (["..Y..", ".YYY.", "YYYYY", ".Y.Y."], {"Y": YELLOW}),
}

SHRINK = {"heart": "heart_s", "z_big": "z_small", "spark": "spark_s", "dust": "dust_s"}

MAX_PARTICLES = 40


def particle_image(kind):
    rows, colors = PARTICLES[kind]
    w, h = len(rows[0]), len(rows)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in colors:
                im.putpixel((x, y), colors[ch] + (255,))
    return im


class Particle:
    __slots__ = ("id", "kind", "x", "y", "vx", "vy", "g", "life", "age", "wobble", "phase")

    def __init__(self, pid, kind, x, y, vx, vy, g, life, wobble, phase):
        self.id, self.kind = pid, kind
        self.x, self.y, self.vx, self.vy, self.g = x, y, vx, vy, g
        self.life, self.age, self.wobble, self.phase = life, 0.0, wobble, phase

    @property
    def shown_kind(self):
        if self.age > self.life * 0.65 and self.kind in SHRINK:
            return SHRINK[self.kind]
        return self.kind

    def draw_pos(self):
        wob = math.sin(self.age * 6 + self.phase) * self.wobble
        return self.x + wob, self.y


class ParticleSystem:
    def __init__(self, rng):
        self.rng = rng
        self.items = []
        self._ids = count(1)

    def spawn(self, kind, x, y, vx=0.0, vy=0.0, g=0.0, life=1.0, wobble=0.0):
        if len(self.items) >= MAX_PARTICLES:
            return None
        p = Particle(next(self._ids), kind, x, y, vx, vy, g, life, wobble,
                     self.rng.uniform(0, 6.28))
        self.items.append(p)
        return p

    def update(self, dt):
        alive = []
        for p in self.items:
            p.age += dt
            if p.age >= p.life:
                continue
            p.vy += p.g * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            alive.append(p)
        self.items = alive

    def clear(self, *kinds):
        if kinds:
            self.items = [p for p in self.items if p.kind not in kinds]
        else:
            self.items = []

    @property
    def active(self):
        return bool(self.items)
