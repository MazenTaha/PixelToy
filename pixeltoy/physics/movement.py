"""Walking / running toward a goal with smooth acceleration and braking."""
from dataclasses import dataclass

# Base speeds in art pixels per second (scaled by sprite size, the movement
# speed setting and energy).
WALK_SPEED = 17.0
RUN_SPEED = 58.0


@dataclass
class Gait:
    walk: float
    run: float


class MovementController:
    def __init__(self, engine):
        self.engine = engine
        self.speed_setting = 1.0

    def gait(self, energy_factor=1.0):
        S = self.engine.params.scale
        k = S * self.speed_setting * energy_factor
        return Gait(WALK_SPEED * k, RUN_SPEED * k)

    def steer_to(self, body, target_x, max_speed, dt, bounds, half_w, stop_radius):
        """Move toward target_x. Returns (arrived, wall_hit, facing or 0)."""
        dx = target_x - body.x
        dist = abs(dx)
        if dist <= stop_radius:
            self.engine.drive(body, 0.0, dt)
            wall = self.engine.step_ground(body, dt, bounds, half_w)
            return abs(body.vx) < max_speed * 0.15, wall, 0
        direction = 1 if dx > 0 else -1
        speed = self.engine.arrive_speed(dist - stop_radius, max_speed)
        self.engine.drive(body, direction * speed, dt)
        wall = self.engine.step_ground(body, dt, bounds, half_w)
        return False, wall, direction

    def stop(self, body, dt, bounds, half_w):
        self.engine.drive(body, 0.0, dt)
        return self.engine.step_ground(body, dt, bounds, half_w)

    @staticmethod
    def anim_rate(speed, reference):
        """Playback speed so the feet match the ground speed (no sliding)."""
        if reference <= 0:
            return 1.0
        return max(0.35, min(1.7, abs(speed) / reference))
