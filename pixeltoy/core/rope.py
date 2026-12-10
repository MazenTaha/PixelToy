"""The rope Soso kicks up to a top corner and climbs (no Tk here: the app draws it).

A grappling hook on a rope, thrown straight up along the screen edge. It flies
on its own gravity, so a short throw (a miss) peaks early and falls back down.
The rope always runs from the hook down to the floor.

phase: None (no rope) -> flying -> hooked -> dropping -> coiled -> None
                          flying -> fallen (missed: lies on the floor until thrown again)
"""
import math

GRAVITY = 1100.0        # art px / s^2 (times the scale)
COILED_FOR = 1.2        # seconds the dropped rope lies on the floor before it is gone


class Rope:
    def __init__(self):
        self.phase = None
        self.x = self.top = self.floor = self.hook_y = 0.0
        self.vy = 0.0
        self.scale = 1
        self.aimed = False
        self.t = 0.0
        self.serial = 0              # bumps on every change the window must redraw

    @property
    def active(self):
        return self.phase is not None

    def throw(self, x, from_y, top, floor, scale, reach=1.0):
        """Launch the hook from `from_y` up toward `top`; reach < 1 falls short."""
        self.x, self.top, self.floor, self.scale = x, top, floor, scale
        self.hook_y = from_y
        h = max(1.0, (from_y - top) * reach)
        self.vy = -math.sqrt(2 * GRAVITY * scale * h)
        self.aimed = reach >= 1.0      # a good throw catches at its peak, whatever the frame rate
        self.phase = "flying"
        self.t = 0.0
        self.serial += 1

    def drop(self):
        """Unhook: the hook falls to the floor, the rope lies there, then it is gone."""
        if self.phase in ("flying", "hooked"):
            self.phase = "dropping"
            self.vy = max(self.vy, 0.0)
            self.serial += 1
        elif self.phase == "fallen":
            self.phase, self.t = "coiled", 0.0
            self.serial += 1

    def update(self, dt):
        if self.phase in ("flying", "dropping"):
            self.vy += GRAVITY * self.scale * dt
            self.hook_y += self.vy * dt
            if self.phase == "flying" and (self.hook_y <= self.top + 12 * self.scale
                                           or self.aimed and self.vy >= 0):
                self.hook_y, self.vy, self.phase = self.top, 0.0, "hooked"
            elif self.hook_y >= self.floor:
                self.hook_y, self.vy = self.floor, 0.0
                self.phase = "fallen" if self.phase == "flying" else "coiled"
                self.t = 0.0
            self.serial += 1
        elif self.phase == "coiled":
            self.t += dt
            if self.t >= COILED_FOR:
                self.phase = None
                self.serial += 1
