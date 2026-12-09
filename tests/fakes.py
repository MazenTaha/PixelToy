"""Test doubles: a scriptable desktop and a headless pet harness."""
import random

from pixeltoy.animation.sprites import SpriteManager
from pixeltoy.core.perception import Perception
from pixeltoy.core.pet import Pet
from pixeltoy.environment.desktop import Monitor
from pixeltoy.persistence.settings import Settings
from pixeltoy.personality.attributes import Personality, PersonalityEngine

_SPRITES = None


def sprites():
    global _SPRITES
    if _SPRITES is None:
        _SPRITES = SpriteManager()
    return _SPRITES


MON = Monitor(0, (0, 0, 1920, 1080), (0, 0, 1920, 1040), 120, True)
MON2 = Monitor(1, (1920, 0, 3840, 1080), (1920, 0, 3840, 1080), 96, False)


class Harness:
    """Runs a Pet without Tk or Win32. Time is simulated."""

    def __init__(self, seed=1, monitors=(MON,), personality=None, **settings):
        self.settings = Settings()
        for k, v in settings.items():
            self.settings.set(k, v, save=False)
        self.pers = PersonalityEngine(personality or Personality(), self.settings.personality)
        self.t = 100.0
        self.wall = 1_000_000.0
        self.monitors = list(monitors)
        self.pet = Pet(sprites(), self.settings, self.pers, self.monitors, now=self.t,
                       rng=random.Random(seed), start_x_frac=0.5)
        self.cursor = (300, 500)
        self.cursor_speed = 0.0
        self.cursor_vx = 0.0
        self.cursor_still = 10.0
        self._prev_cursor = self.cursor
        self.idle = 0.0
        self.typing = False
        self.music = False
        self.fullscreen = False
        self.hour = 14
        self.active_streak = 0.0
        self.ledges = []

    def perception(self):
        return Perception(now=self.t, wall=self.wall, cursor=self.cursor,
                          cursor_speed=self.cursor_speed, cursor_vx=self.cursor_vx,
                          cursor_still=self.cursor_still,
                          typing=self.typing, typing_quiet=0.0 if self.typing else 99.0,
                          music=self.music, idle=self.idle, hour=self.hour,
                          active_streak=self.active_streak, ledges=list(self.ledges),
                          night=self.hour >= 23 or self.hour < 6,
                          monitors=self.monitors, fullscreen=self.fullscreen)

    def step(self, dt=1 / 60, gestures=(), events=()):
        self.t += dt
        self.wall += dt
        self.idle += dt
        self.cursor_still += dt
        # cursor speed from how far it moved since the last step, as Senses does
        dx = self.cursor[0] - self._prev_cursor[0]
        dy = self.cursor[1] - self._prev_cursor[1]
        self._prev_cursor = self.cursor
        if dx or dy:
            self.cursor_speed = (dx * dx + dy * dy) ** 0.5 / dt
            self.cursor_vx = dx / dt
        else:
            self.cursor_speed = self.cursor_vx = 0.0
        self.pet.update(self.perception(), gestures, events)

    def run(self, seconds, dt=1 / 60, check=None):
        n = int(seconds / dt)
        for _ in range(n):
            self.step(dt)
            if check:
                check(self)

    def move_cursor(self, x, y):
        self.cursor = (x, y)
        self.cursor_still = 0.0
        self.idle = 0.0

    @property
    def state(self):
        return self.pet.machine.state


class FakeDesktop:
    """Implements the environment.desktop interface for Senses tests."""

    def __init__(self):
        self.pos = (100, 100)
        self.down = False
        self.tick = 1000
        self.idle = 0.0
        self.mons = [MON]
        self.fg = None
        self.level = 0.0
        self.batt = None

    def cursor(self):
        return self.pos

    def button_down(self, which="left"):
        return self.down

    def last_input_tick(self):
        return self.tick

    def idle_seconds(self):
        return self.idle

    def double_click_time(self):
        return 0.5

    def monitors(self):
        return self.mons

    def windows(self, exclude=()):
        return []

    def fullscreen(self, monitor):
        return False

    def foreground(self, exclude=()):
        return self.fg

    def battery(self):
        return self.batt

    def audio_peak(self, now):
        return self.level
