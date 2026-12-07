"""Frame-rate independent 2D physics for one small body.

All distances are screen pixels; tuning constants are in *art pixels* and are
multiplied by the sprite scale, so the toy behaves the same at every size.
The integrator is semi-implicit Euler with fixed sub-steps, so results do not
depend on the frame rate (see tests/test_physics.py).
"""
import math
from dataclasses import dataclass

from . import collision

SUBSTEP = 1.0 / 240.0
MAX_DT = 0.1                     # longer gaps (system sleep, debugger) are not simulated


@dataclass
class Body:
    x: float = 0.0               # centre of the feet
    y: float = 0.0               # feet line
    vx: float = 0.0
    vy: float = 0.0
    grounded: bool = False
    surface: collision.Surface = None
    fall_from: float = 0.0       # y where the current fall started (for impact height)


@dataclass
class PhysicsParams:
    scale: float = 4.0
    gravity: float = 560.0       # art px / s^2
    air_drag: float = 0.6        # 1/s, horizontal
    max_fall: float = 1400.0     # art px / s
    wall_bounce: float = 0.45
    ceiling_bounce: float = 0.2
    accel: float = 160.0         # art px / s^2 when speeding up on the ground
    decel: float = 220.0         # art px / s^2 when braking
    friction: float = 9.0        # 1/s, ground friction with no drive

    def g(self):
        return self.gravity * self.scale


@dataclass
class Landing:
    surface: collision.Surface
    impact: float                # vertical speed at touchdown, art px / s
    height: float                # fall height, art px


class PhysicsEngine:
    def __init__(self, params=None):
        self.params = params or PhysicsParams()

    # ------------------------------------------------------------- airborne
    def step_air(self, body, dt, bounds, surfaces, half_w, body_h, usable=None):
        """Advance a flying body. Returns (Landing or None, wall_hit)."""
        p = self.params
        S = p.scale
        dt = min(dt, MAX_DT)
        wall_hit = 0
        n = max(1, int(math.ceil(dt / SUBSTEP)))
        h = dt / n
        for _ in range(n):
            y0 = body.y
            body.vy = min(body.vy + p.g() * h, p.max_fall * S)
            body.vx *= max(0.0, 1.0 - p.air_drag * h)
            body.x += body.vx * h
            body.y += body.vy * h
            body.x, wall = collision.clamp_x(body.x, bounds, half_w)
            if wall:
                wall_hit = wall
                body.vx = -wall * abs(body.vx) * p.wall_bounce
            if body.y - body_h < bounds[1] and body.vy < 0:      # ceiling
                body.y = bounds[1] + body_h
                body.vy = abs(body.vy) * p.ceiling_bounce
            if body.vy >= 0:
                s = collision.landing_between(surfaces, body.x, y0, body.y, usable)
                if s is None and body.y >= bounds[3]:
                    s = collision.floor_of(bounds)               # never fall through the floor
                if s is not None:
                    impact = body.vy / S
                    height = max(0.0, (s.y - body.fall_from) / S)
                    self.settle(body, s)
                    return Landing(s, impact, height), wall_hit
        return None, wall_hit

    def launch(self, body, vx, vy):
        body.grounded = False
        body.surface = None
        body.vx, body.vy = vx, vy
        body.fall_from = body.y

    def jump_velocity(self, height_px):
        """Upward speed (screen px/s, negative) that reaches `height_px`."""
        return -math.sqrt(2.0 * self.params.g() * max(height_px, 1.0))

    def settle(self, body, surface):
        body.grounded = True
        body.surface = surface
        body.y = surface.y
        body.vy = 0.0
        body.vx = 0.0

    # --------------------------------------------------------------- ground
    def drive(self, body, target_vx, dt):
        """Accelerate / brake toward a target horizontal speed (no instant changes)."""
        p = self.params
        S = p.scale
        dv = target_vx - body.vx
        if target_vx == 0.0:
            rate = p.decel * S
        elif body.vx * target_vx < 0 or abs(target_vx) < abs(body.vx):
            rate = p.decel * S                                   # braking / turning
        else:
            rate = p.accel * S
        step = rate * dt
        body.vx = target_vx if abs(dv) <= step else body.vx + math.copysign(step, dv)

    def arrive_speed(self, distance, max_speed):
        """Fastest speed that can still brake to a stop within `distance`."""
        return min(max_speed, math.sqrt(2.0 * self.params.decel * self.params.scale
                                        * max(0.0, distance)))

    def step_ground(self, body, dt, bounds, half_w):
        """Move along the ground; returns the wall hit (-1/0/+1)."""
        body.x += body.vx * min(dt, MAX_DT)
        body.x, wall = collision.clamp_x(body.x, bounds, half_w)
        if wall:
            body.vx = 0.0
        return wall

    def check_support(self, body, surfaces, usable=None):
        """Still standing on something? Updates body.surface; False = start falling."""
        S = self.params.scale
        s = collision.support_at(surfaces, body.x, body.y, 5 * S, 3 * S, usable)
        if s is None:
            return False
        body.surface = s
        body.y = s.y
        return True
