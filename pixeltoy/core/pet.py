"""The character model: body, animation, personality, state machine, effects.

No Tk and no Win32 in here: the app feeds a Perception and gestures in, and
reads position, frame and effects out. That keeps it testable headless.
"""
import math
import random

from ..animation.controller import AnimationController
from ..animation.definitions import GAZE_X_FRAMES, GAZE_Y_FRAMES
from ..animation.particles import ParticleSystem
from ..animation.procedural import FX
from ..environment.activity import ActivityMonitor
from ..physics import collision
from ..physics.engine import Body, PhysicsEngine, PhysicsParams
from ..physics.movement import MovementController
from .behaviors import Behaviors
from .decision import DecisionMaker
from .events import EventBus
from .machine import StateMachine
from .perception import Perception
from .dialogue import Dialogue
from .companion import Companion
from .games import Games
from .rope import Rope
from .states import AIRBORNE, CLIMBING, HELD, SPECS, FALLING, SLEEPING


def auto_scale(dpi):
    return max(2, int(round(3 * dpi / 96.0)))


class Pet:
    def __init__(self, sprites, settings, personality, monitors, now=0.0, rng=None,
                 start_x_frac=None, start_monitor=None):
        self.sprites = sprites
        self.settings = settings
        self.pers = personality
        self.rng = rng or random.Random()
        self.bus = EventBus()
        self.now = now
        self.machine = StateMachine(now=now)
        self.anim = AnimationController()
        self.physics = PhysicsEngine(PhysicsParams())
        self.move = MovementController(self.physics)
        self.body = Body()
        self.particles = ParticleSystem(self.rng)
        self.speech = Dialogue(self.rng)
        self.mind = Companion(self)
        self.games = Games(self)
        self.rope = Rope()
        self.activity = ActivityMonitor()
        self.p = Perception(now=now)
        self.facing = self.rng.choice((-1, 1))
        self.gaze = (0, 0)
        self.dyn_fx = None             # live overrides (dangling pendulum)
        self.seated = False
        self.monitors = list(monitors)
        self.monitor = None
        self.scale = 0
        self.bounds = (0, 0, 800, 600)
        self.surfaces = []
        self.ignore_surface = (None, 0.0)
        self.frame = None
        self.reason_detail = ""
        self.counters = {"pets": 0, "plays": 0, "clicks": 0}
        self.greeted_day = ""
        self.apply_settings()
        mon = self._pick_start_monitor(start_monitor)
        self.set_monitor(mon)
        # start standing on the floor (a restart never resumes mid-air)
        w = mon.work
        frac = start_x_frac if start_x_frac is not None else self.rng.uniform(0.25, 0.75)
        self.body.x = w[0] + frac * (w[2] - w[0])
        self.body.x, _ = collision.clamp_x(self.body.x, w, self.half_w)
        self.body.y = w[3]
        self.refresh_surfaces()
        self.physics.settle(self.body, self.surfaces[0])
        self.behaviors = Behaviors(self)
        self.decider = DecisionMaker(self)
        self.machine.listeners.append(self.mind.transition)
        self.machine.force("idle", 7, "start", dur=1.5)

    # ------------------------------------------------------------ settings
    def apply_settings(self):
        s = self.settings
        self.anim.speed_setting = s.animation_speed
        self.move.speed_setting = s.movement_speed
        self.physics.params.gravity = 560.0 * s.gravity
        self.speech.enabled = s.speech
        self.activity.set_thresholds(s.sit_after_min * 60.0, s.sleep_after_min * 60.0)
        self.pers.set_profile(s.personality)
        if self.monitor is not None:
            self.set_monitor(self.monitor, force_scale=True)

    def _pick_start_monitor(self, saved_index):
        idx = self.settings.monitor
        if idx < 0 and saved_index is not None:
            idx = saved_index
        for m in self.monitors:
            if m.index == idx:
                return m
        for m in self.monitors:
            if m.primary:
                return m
        return self.monitors[0]

    def set_monitor(self, mon, force_scale=False):
        changed = self.monitor is None or mon != self.monitor
        self.monitor = mon
        self.bounds = mon.work
        scale = self.settings.scale or auto_scale(mon.dpi)
        if scale != self.scale or force_scale:
            self.set_scale(scale)
        if changed:
            self.refresh_surfaces()

    def set_scale(self, scale):
        self.scale = scale
        self.physics.params.scale = scale
        self.half_w = self.sprites.body_w * scale / 2.0
        self.body_h = self.sprites.body_h * scale

    def update_monitors(self, monitors):
        """Displays changed (plugged / unplugged / resolution / scaling)."""
        self.monitors = list(monitors)
        same = [m for m in self.monitors if m.rect == self.monitor.rect]
        if same:
            self.set_monitor(same[0])
            self.ensure_on_screen()
            return
        # our monitor is gone (or changed): go to the preferred / primary one
        mon = self._pick_start_monitor(None)
        self.relocate(mon, reason="monitor changed")

    def monitor_at(self, x, y):
        if not self.monitors:
            return self.monitor
        i = collision.nearest_rect([m.rect for m in self.monitors], x, y)
        return self.monitors[i]

    def relocate(self, mon, x=None, reason="relocate"):
        """Safety: put the toy back on a visible floor (drops in from the top)."""
        self.set_monitor(mon)
        w = mon.work
        self.body.x = (w[0] + w[2]) / 2.0 if x is None else x
        self.body.x, _ = collision.clamp_x(self.body.x, w, self.half_w)
        self.body.y = w[1] + self.body_h + 4 * self.scale
        self.physics.launch(self.body, 0.0, 0.0)
        self.machine.force(FALLING, 1, reason)

    def ensure_on_screen(self):
        """The toy must never end up outside the visible screen."""
        b = self.body
        on_any = any(collision.point_in(m.rect, b.x, b.y - 1) for m in self.monitors)
        if not on_any or not (math.isfinite(b.x) and math.isfinite(b.y)):
            self.relocate(self.monitor_at(b.x if math.isfinite(b.x) else 0,
                                          b.y if math.isfinite(b.y) else 0),
                          reason="off screen")
            return False
        return True

    # ------------------------------------------------------------ surfaces
    def refresh_surfaces(self):
        floor = collision.floor_of(self.bounds)
        ledges = self.p.ledges if self.settings.walk_on_windows else []
        self.surfaces = [floor] + list(ledges)

    def usable(self, s):
        owner, until = self.ignore_surface
        return s.owner is None or s.owner != owner or self.now > until

    @property
    def on_floor(self):
        s = self.body.surface
        return s is not None and s.owner is None

    # ------------------------------------------------------------- helpers
    def say(self, key, important=False, cooldown=60.0, seconds=2.6):
        muted = (self.settings.focus_mode or self.p.typing or self.p.fullscreen)
        return self.speech.say(key, self.now, important, cooldown, seconds, muted, self)

    def spawn(self, kind, x, y, **kw):
        if self.p.fullscreen and self.settings.fullscreen != "ignore":
            return None
        return self.particles.spawn(kind, x, y, **kw)

    def hearts(self, n=2):
        S, b = self.scale, self.body
        for _ in range(n):
            self.spawn("heart", b.x + self.rng.uniform(-10, 10) * S, b.y - self.body_h - 2 * S,
                       vx=self.rng.uniform(-14, 14) * S, vy=self.rng.uniform(-34, -22) * S,
                       life=self.rng.uniform(0.9, 1.3), wobble=6 * S)

    def dust(self, n=2, spread=1.0):
        S, b = self.scale, self.body
        for _ in range(n):
            side = self.rng.choice((-1, 1))
            self.spawn("dust", b.x + side * self.rng.uniform(4, 9) * S, b.y - 2 * S,
                       vx=side * self.rng.uniform(10, 30) * S * spread,
                       vy=self.rng.uniform(-14, -4) * S, g=30 * S, life=self.rng.uniform(0.35, 0.6))

    def mark(self, kind):
        S, b = self.scale, self.body
        self.spawn(kind, b.x + 9 * S * self.facing, b.y - self.body_h - 6 * S, vy=-8 * S, life=0.9)

    def box(self):
        b = self.body
        return (b.x - self.half_w, b.y - self.body_h, b.x + self.half_w, b.y)

    def cursor_rel(self):
        """(dx, height of the cursor above the feet, distance) in screen px."""
        cx, cy = self.p.cursor
        dx = cx - self.body.x
        up = self.body.y - cy
        return dx, up, math.hypot(dx, (self.body.y - self.body_h * 0.5) - cy)

    def cursor_on_my_monitor(self):
        cx, cy = self.p.cursor
        return collision.point_in(self.monitor.rect, cx, cy)

    # ---------------------------------------------------------------- tick
    def update(self, perception, gestures=(), events=()):
        p = self.p = perception
        now = self.now = p.now
        dt = 0.0 if not hasattr(self, "_last") else max(0.0, min(0.1, now - self._last))
        self._last = now
        self.machine.update(now)
        for name, data in self.activity.update(p.idle, p.wall):
            self.behaviors.on_event(name, data)
        p.activity = self.activity.level
        if self.settings.walk_on_windows or len(self.surfaces) > 1:
            self.refresh_surfaces()
        for name, data in events:
            self.behaviors.on_event(name, data)
        for g in gestures:
            if not self.games.gesture(g.name,g.data):
                self.behaviors.on_gesture(g)
        self.games.update(dt)
        self.behaviors.update(dt)
        self.mind.tick()
        if self.machine.finished:
            self.decider.decide()
        else:
            self.decider.maybe_reconsider()
        st = self.machine.state
        self.pers.tick(dt, SPECS[st].activity, night=p.night and self.settings.time_behaviors)
        self.frame = self.anim.update(dt)
        self.particles.update(dt)
        self.rope.update(dt)
        self.speech.update(now)
        if st not in HELD:
            self.ensure_on_screen()

    # ------------------------------------------------------------ rendering
    def render_frame(self):
        """(sprite key, fx, facing) to draw now."""
        f = self.mind.pose() or self.frame or self.anim.frame
        fx = f.fx
        gx, gy = self.gaze
        if gx and f.key in GAZE_X_FRAMES and fx.face_x == 0:
            fx = fx._replace(face_x=gx * self.facing)
        if gy and f.key in GAZE_Y_FRAMES and fx.face_y == 0:
            fx = fx._replace(face_y=gy)
        if self.dyn_fx:
            fx = fx._replace(**self.dyn_fx)
        facing = -self.facing if f.flip else self.facing
        return f.key, fx, facing

    @property
    def busy_rendering(self):
        """Something is moving: render at full rate."""
        st = self.machine.state
        return (abs(self.body.vx) > 1 or st in AIRBORNE or st in HELD or self.particles.active
                or self.speech.text is not None or st == CLIMBING or self.rope.active)

    def debug_info(self):
        m = self.machine
        b = self.body
        p = self.pers.p
        timers = {k: round(v - self.now, 1) for k, v in m.cooldowns.items() if v > self.now}
        return {
            "state": f"{m.state} (layer {m.layer if m.layer < 99 else 'done'})",
            "reason": m.reason + (f" | {self.reason_detail}" if self.reason_detail else ""),
            "feeling": self.mind.emotion,
            "routine": self.mind.last_sequence,
            "anim": f"{self.anim.name} #{self.anim.index}",
            "frame": self.render_frame()[0],
            "last event": self.bus.last[1] if self.bus.last else "-",
            "pos": f"{b.x:.0f}, {b.y:.0f}",
            "vel": f"{b.vx:.0f}, {b.vy:.0f}",
            "grounded": b.grounded,
            "happy/energy": f"{p.happiness:.0f} / {p.energy:.0f}",
            "affect/curious": f"{p.affection:.0f} / {p.curiosity:.0f}",
            "activity": f"{self.activity.level} (idle {self.p.idle:.0f}s)",
            "in state": f"{m.time_in_state:.1f}s",
            "cooldowns": timers or "-",
        }


__all__ = ["Pet", "auto_scale", "FX", "SLEEPING"]
