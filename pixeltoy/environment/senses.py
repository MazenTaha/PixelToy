"""What the toy notices each tick, built from the desktop interface.

Everything is polled (no hooks, nothing recorded): cursor position and
buttons, the time of the last input (never which key), the foreground window,
the speaker peak level, battery and the clock. Discrete happenings are
returned as events: (name, data).
"""
import time


class Senses:
    def __init__(self, desktop, now=None):
        self.desktop = desktop
        now = time.perf_counter() if now is None else now
        self.cursor = desktop.cursor()
        self._prev_cursor = self.cursor
        self.cursor_speed = 0.0          # px/s, smoothed
        self.cursor_vx = 0.0
        self.cursor_still = 0.0          # seconds without movement
        self.mouse_down = False
        # keyboard / wheel activity = input while the cursor stays put
        self._last_tick = None
        self.key_rate = 0.0
        self.typing = False
        self.typing_for = 0.0
        self.typing_quiet = 99.0
        self.active_streak = 0.0         # seconds of continuous work
        # wiggle
        self._last_sign = 0
        self._reversals = []
        # windows
        self.fg = None
        self._fg_since = now
        # sound
        self.audio_level = 0.0
        self.audio_avg = 0.0
        self.music_for = 0.0
        self.music_quiet = 99.0
        self.music = False
        self._beat_cool = 0.0
        self._t_audio = 0.0
        self.listen = True               # off while asleep / setting off
        # battery
        self.battery = None
        self._t_power = -1e9
        self._low_said = False
        self.events = []

    def emit(self, name, **data):
        self.events.append((name, data))

    def take_events(self):
        ev, self.events = self.events, []
        return ev

    @property
    def hour(self):
        return time.localtime().tm_hour

    @property
    def night(self):
        h = self.hour
        return h >= 23 or h < 5

    def update(self, now, dt, idle_seconds, pet_box, exclude=()):
        dt = max(dt, 1e-3)
        self._mouse(now, dt, pet_box)
        self._keys(dt, idle_seconds)
        self._foreground(now, exclude)
        if self.listen and now - self._t_audio > 0.1:
            self._sound(now, min(0.5, now - self._t_audio) if self._t_audio else 0.1)
            self._t_audio = now
        if now - self._t_power > 20:
            self._t_power = now
            self._power()

    # ---------------------------------------------------------------- mouse
    def _mouse(self, now, dt, pet_box):
        cx, cy = self.desktop.cursor()
        px, py = self._prev_cursor
        dx, dy = cx - px, cy - py
        d = (dx * dx + dy * dy) ** 0.5
        k = min(1.0, dt * 8)
        self.cursor_speed += (d / dt - self.cursor_speed) * k
        self.cursor_vx += (dx / dt - self.cursor_vx) * k
        self.cursor_still = self.cursor_still + dt if d < 1 else 0.0
        self.cursor = self._prev_cursor = (cx, cy)
        # quick left-right wiggle
        vx = dx / dt
        if abs(vx) > 700:
            sign = 1 if vx > 0 else -1
            if self._last_sign and sign != self._last_sign:
                self._reversals.append(now)
            self._last_sign = sign
        self._reversals = [t for t in self._reversals if now - t < 1.2]
        if len(self._reversals) >= 4:
            self._reversals = []
            self.emit("shake", x=cx, y=cy)
        # clicks elsewhere on the screen
        down = self.desktop.button_down("left")
        if down and not self.mouse_down:
            x0, y0, x1, y1 = pet_box
            if not (x0 <= cx <= x1 and y0 <= cy <= y1):
                self.emit("click", x=cx, y=cy)
        self.mouse_down = down

    # ------------------------------------------------------------- keyboard
    def _keys(self, dt, idle_seconds):
        tick = self.desktop.last_input_tick()
        burst = 0.0
        if self._last_tick is not None and tick != self._last_tick:
            if self.cursor_still > 0 and not self.mouse_down:
                burst = 1.0
        self._last_tick = tick
        self.key_rate += (burst / dt - self.key_rate) * min(1.0, dt * 1.5)
        was = self.typing
        self.typing = self.key_rate > 2.5 or (was and self.key_rate > 0.8)
        if self.typing:
            self.typing_for += dt
            self.typing_quiet = 0.0
        else:
            self.typing_quiet += dt
            if was:
                self.emit("typing_stopped", lasted=self.typing_for)
            if self.typing_quiet > 4:
                self.typing_for = 0.0
        if idle_seconds < 120:
            self.active_streak += dt
        elif idle_seconds > 300:
            self.active_streak = 0.0

    # -------------------------------------------------------------- windows
    def _foreground(self, now, exclude):
        fg = self.desktop.foreground(exclude)
        h = fg[0] if fg else None
        if h is not None and (self.fg is None or h != self.fg[0]):
            if now - self._fg_since > 0.5:
                self.emit("focus", hwnd=h, rect=fg[1])
            self._fg_since = now
        if fg is not None:
            self.fg = fg

    # ---------------------------------------------------------------- sound
    def _sound(self, now, dt):
        lvl = self.desktop.audio_peak(now)
        self.audio_level = lvl
        self.audio_avg += (lvl - self.audio_avg) * min(1.0, dt * 1.5)
        if lvl > 0.03:
            self.music_for += dt
            self.music_quiet = 0.0
        else:
            self.music_quiet += dt
            if self.music_quiet > 2.5:
                self.music_for = 0.0
        was = self.music
        self.music = self.music_for > 4.0
        if self.music and not was:
            self.emit("music_start")
        elif was and not self.music:
            self.emit("music_stop")
        if self.music and now > self._beat_cool and lvl > max(0.08, self.audio_avg * 1.5):
            self._beat_cool = now + 0.28
            self.emit("beat", level=lvl)

    def stop_listening(self):
        self.listen = False
        if self.music:
            self.music = False
            self.music_for = 0.0
            self.emit("music_stop")

    # -------------------------------------------------------------- battery
    def _power(self):
        b = self.desktop.battery()
        prev = self.battery
        self.battery = b
        if b is None or prev is None:
            return
        pct, plugged = b
        if plugged and not prev[1]:
            self.emit("plugged_in")
            self._low_said = False
        elif not plugged and pct <= 15 and not self._low_said:
            self._low_said = True
            self.emit("battery_low", pct=pct)
