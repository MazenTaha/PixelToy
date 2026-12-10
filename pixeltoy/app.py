"""PixelToy: a little plant-pot toy that lives on your desktop.

Composition root: builds the parts, runs the adaptive-rate main loop, and
connects settings, menu, tray and windows to the behavior engine.
"""
import logging
import logging.handlers
import os
import sys
import time
import tkinter as tk
from tkinter import messagebox

from . import config
from .animation.sprites import AssetError, SpriteManager
from .core.pet import Pet
from .core.perception import Perception
from .core.states import HELD, SLEEPING
from .environment.desktop import WindowsDesktop
from .environment.senses import Senses
from .interaction import controller
from .interaction.gestures import GestureRecognizer
from .persistence.settings import Settings
from .persistence.state_store import CharacterState
from .personality.attributes import PersonalityEngine
from .physics import collision
from .platform import startup
from .platform import win32 as w
from .ui.menu import SEP, MenuItem, PixelMenu
from .ui.pet_window import PetWindow
from .ui.rope_window import RopeWindow
from .core.games import GAMES

log = logging.getLogger("pixeltoy")

# Frame intervals. FAST runs with a 1 ms system timer (60 fps). The others use
# Windows' default 15.6 ms timer, which rounds waits up to its next tick:
# 30 ms lands on two ticks (32 fps) where 33 ms would become three (21 fps).
FAST_MS, NORMAL_MS, SLOW_MS, HIDDEN_MS = 16, 30, 100, 500


def setup_logging():
    os.makedirs(config.data_dir(), exist_ok=True)
    h = logging.handlers.RotatingFileHandler(os.path.join(config.data_dir(), "pixeltoy.log"),
                                             maxBytes=256_000, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)


class App:
    def __init__(self, root, debug=False):
        self.root = root
        self.settings = Settings.load()
        for p in self.settings.problems:
            log.warning("settings: %s", p)
        if debug:
            self.settings.set("debug", True, save=False)
        self.sprites = SpriteManager()
        for p in self.sprites.problems:
            log.warning("sprites: %s", p)
        self.state = CharacterState().load()
        if self.settings.legacy and not self.state.exists:
            self.state.adopt_legacy(self.settings.legacy)
            log.info("carried over from version 1: %s", self.settings.legacy)
            self.state.save()
            self.settings.save()                 # rewrite without the old keys
        self.desktop = WindowsDesktop()
        self.monitors = self.desktop.monitors()
        pers = PersonalityEngine(self.state.personality, self.settings.personality)
        pers.restore_after_absence(self.state.seconds_away())
        now = time.perf_counter()
        self.pet = Pet(self.sprites, self.settings, pers, self.monitors, now=now,
                       start_x_frac=self.state.x_frac, start_monitor=self.state.monitor_index)
        self.pet.counters = self.state.counters
        self.pet.greeted_day = self.state.greeted_day
        if self.settings.adaptation:
            self.pet.mind.memory.restore(self.state.memory)
        self.window = PetWindow(root, self.sprites, self.on_press, self.on_release,
                                self.on_right_click)
        self.window.set_topmost(self.settings.always_on_top)
        self.rope_win = RopeWindow(root)
        self.senses = Senses(self.desktop, now)
        self.senses.listen = self.settings.react_to_music
        self.gestures = GestureRecognizer(self.pet.scale, self.settings.sensitivity,
                                          self.desktop.double_click_time())
        self.menu = PixelMenu(root)
        self.settings_win = None
        self.status_win = None
        self.debug = None
        self.tray = None
        self._make_tray()
        self.settings.on_change(self.on_setting)
        self.pet.machine.listeners.append(self._trace)
        if self.settings.start_with_windows != startup.is_enabled():
            self.settings.set("start_with_windows", startup.is_enabled(), save=True)
        if self.settings.debug:
            self._toggle_debug(True)
        self.hidden = False
        self.display_dirty = False
        self.ledge_rects = {}
        self.ledges = []
        self.last = now
        self.t_monitors = now
        self.t_fullscreen = 0.0
        self.t_top = 0.0
        self.t_ledges = 0.0
        self.t_save = now
        self.t_ui = 0.0
        self.fps_frames, self.fps_t, self.fps = 0, now, 0.0
        self.tick_ms = NORMAL_MS
        self.timer_res = w.TimerResolution()
        self.errors = 0
        self.window.render(self.pet)
        self.window.show(True)
        root.after(FAST_MS, self.tick)

    # ================================================================ input
    def on_press(self, x, y):
        if self.menu.is_open:
            self.menu.close()
        x0, y0, x1, y1 = self.pet.box()
        if self.window.bubble.hit(x-self.window.origin[0], y-self.window.origin[1]) and not self.pet.games.key:
            self.pet.mind.remember("dismiss."+self.pet.speech.category)
            self.pet.speech.clear()
        elif x0 - 4 <= x <= x1 + 4 and y0 - 4 <= y <= y1 + 2:
            self.gestures.press(x, y, time.perf_counter())
        else:
            if self.pet.speech.text:
                self.pet.mind.remember("dismiss."+self.pet.speech.category)
            self.pet.speech.clear()                 # clicked the bubble: dismiss it

    def on_release(self, x, y):
        self.gestures.release(x, y, time.perf_counter())

    def on_right_click(self, x, y):
        if self.pet.machine.state in HELD:
            return
        self.open_menu(x, y)

    # ================================================================= menu
    def open_menu(self, x=None, y=None):
        if x is None:
            x, y = self.desktop.cursor()
        s = self.settings
        st = self.pet.machine.state
        asleep = st == SLEEPING
        items = [
            MenuItem("Follow me", lambda: s.set("follow", True), "heart_s", enabled=not s.follow),
            MenuItem("Stop following", lambda: s.set("follow", False), "heart_s",
                     enabled=s.follow),
            MenuItem("Activities...", self.open_games, "note", enabled=not asleep and not s.focus_mode),
            MenuItem("End activity", lambda: self.pet.games.finish("cancelled"), enabled=bool(self.pet.games.key)),
            MenuItem("Let's play", lambda: self.command("play"), "spark_s"),
            MenuItem("Climb the rope", lambda: self.command("rope"), "star",
                     enabled=not asleep and self.pet.on_floor and st != "climbing"),
            MenuItem("Sit down", lambda: self.command("sit"), "dust_s", enabled=not asleep),
            MenuItem("Go to sleep", lambda: self.command("sleep"), "z_small", enabled=not asleep),
            MenuItem("Wake up", lambda: self.command("wake"), "exclaim", enabled=asleep),
            MenuItem("Focus mode", lambda: s.set("focus_mode", not s.focus_mode),
                     checked=s.focus_mode),
            SEP,
            MenuItem("Pet status", self.show_status, "heart"),
            MenuItem("Settings", self.show_settings, "star"),
            MenuItem("Reset position", lambda: self.command("reset_position"), "question"),
            SEP,
            MenuItem("Exit", self.quit, None),
        ]
        mon = self.pet.monitor_at(x, y)
        self.menu.open(x, y, items, config.PET_NAME, f"feeling {self.pet.pers.mood()}", mon.work, mon.dpi,
                       time.perf_counter())

    def open_games(self):
        x,y=self.desktop.cursor()
        mon=self.pet.monitor_at(x,y)
        games = list(GAMES)
        if self.settings.adaptation:
            games.sort(key=lambda k: -self.pet.mind.memory.counts["game."+k])
        items=[MenuItem(GAMES[k], lambda k=k:self.pet.games.start(k), "note") for k in games]
        self.menu.open(x,y,items,"Activities","Choose a game",mon.work,mon.dpi,time.perf_counter())

    def clear_learning(self):
        self.pet.mind.memory.restore({})
        self.pet.speech.recent.clear()
        self.save_state()

    def command(self, name):
        controller.command(self.pet.behaviors, name)

    def show_settings(self):
        from .ui.settings_window import SettingsWindow
        if self.settings_win is not None and self.settings_win.is_open:
            self.settings_win.focus()
            return
        self.settings_win = SettingsWindow(self.root, self.settings, self.monitors,
                                           self.reset_personality, on_clear=self.clear_learning)

    def show_status(self):
        from .ui.status_window import StatusWindow
        if self.status_win is not None and self.status_win.is_open:
            self.status_win.focus()
            return
        self.status_win = StatusWindow(self.root, self.pet)

    def reset_personality(self):
        self.pet.pers.reset()
        self.save_state()

    def _make_tray(self):
        try:
            from .platform.tray import TrayIcon
            self.tray = TrayIcon(
                config.ICON_FILE, "PixelToy",
                on_left=lambda: self.root.after(0, self.open_menu),
                on_right=lambda: self.root.after(0, self.open_menu),
                on_double=lambda: self.root.after(0, self.show_status),
                on_resume=lambda: self.pet.activity.notify_resume(),
                on_display_change=self._display_changed)
        except Exception:
            log.exception("tray icon unavailable")
            self.tray = None

    def _display_changed(self):
        self.display_dirty = True

    # ============================================================= settings
    def on_setting(self, key, value):
        pet = self.pet
        if key in ("scale", "animation_speed", "movement_speed", "gravity", "speech",
                   "personality", "sit_after_min", "sleep_after_min"):
            pet.apply_settings()
        if key in ("scale", "sensitivity"):
            self.gestures.set_params(pet.scale, self.settings.sensitivity)
        if key == "adaptation" and not value:
            self.clear_learning()
        if key == "follow":
            self.command("follow" if value else "unfollow")
        elif key == "focus_mode":
            self.command("focus" if value else "unfocus")
        elif key == "always_on_top":
            self.window.set_topmost(value)
        elif key == "walk_on_windows":
            self.ledges = []
            pet.p.ledges = []
            pet.refresh_surfaces()
        elif key == "monitor" and value >= 0:
            for m in self.monitors:
                if m.index == value:
                    pet.relocate(m, reason="preferred monitor changed")
        elif key == "start_with_windows":
            actual = startup.set_enabled(value)
            if actual != value:
                self.root.after(1, lambda: self.settings.set("start_with_windows", actual))
        elif key == "debug":
            self._toggle_debug(value)
        elif key == "react_to_music":
            if value:
                self.senses.listen = True
            else:
                self.senses.stop_listening()
        elif key == "fullscreen" and value == "ignore" and self.hidden:
            self.set_hidden(False)
        if self.settings_win is not None:
            self.settings_win.refresh(key, value)

    def _trace(self, prev, new, layer, reason):
        """Debug mode: log every transition with its reason."""
        if self.settings.debug:
            log.info("state %s -> %s [layer %s] %s | %s", prev, new, layer, reason,
                     self.pet.reason_detail)

    def _toggle_debug(self, on):
        if on and self.debug is None:
            from .ui.debug_overlay import DebugOverlay
            self.debug = DebugOverlay(self.root)
        elif not on and self.debug is not None:
            self.debug.close()
            self.debug = None

    # ================================================================= loop
    def tick(self):
        now = time.perf_counter()
        try:
            self.update(now)
            self.errors = 0
        except Exception:
            self.errors += 1
            log.exception("tick failed (%d in a row)", self.errors)
            if self.errors >= 3:                 # recover instead of freezing
                self.pet.relocate(self.pet.monitor, reason="recovered from an error")
                self.errors = 0
        # Schedule against a deadline: the frame's own cost comes off the wait.
        self.timer_res.set(self.tick_ms <= FAST_MS)
        spent_ms = (time.perf_counter() - now) * 1000.0
        self.root.after(max(1, round(self.tick_ms - spent_ms)), self.tick)

    def set_hidden(self, hidden):
        self.hidden = hidden
        self.window.show(not hidden)
        if hidden:
            self.rope_win.show(False)
            self.pet.games.finish('cancelled')
            self.menu.close()

    def update(self, now):
        dt = min(0.1, now - self.last)
        self.last = now
        wall = time.time()
        pet = self.pet
        held = pet.machine.state in HELD

        # ---- safety: displays, visibility, z-order
        if self.display_dirty or now - self.t_monitors > 3.0:
            self.t_monitors = now
            self.display_dirty = False
            mons = self.desktop.monitors()
            if mons != self.monitors:
                log.info("displays changed: %s", mons)
                self.monitors = mons
                pet.update_monitors(mons)
                self.gestures.set_params(pet.scale, self.settings.sensitivity)
        fullscreen = False
        if self.settings.fullscreen != "ignore" and now - self.t_fullscreen > 1.0 and not held:
            self.t_fullscreen = now
            fullscreen = self.desktop.fullscreen(pet.monitor)
            self._fullscreen = fullscreen
            want_hidden = fullscreen and self.settings.fullscreen == "hide"
            if want_hidden != self.hidden:
                self.set_hidden(want_hidden)
        fullscreen = getattr(self, "_fullscreen", False) and self.settings.fullscreen != "ignore"
        if self.hidden:
            self.tick_ms = HIDDEN_MS
            if now - self.t_save > 60:            # keep saving while hidden
                self.t_save = now
                self.save_state()
            return
        if self.settings.always_on_top and now - self.t_top > 1.5:
            self.t_top = now
            self.window.keep_on_top()

        # ---- senses
        idle = self.desktop.idle_seconds()
        exclude = {self.window.hwnd, self.rope_win.hwnd}
        self.senses.update(now, dt, idle, pet.box(), exclude)
        if self.settings.walk_on_windows and now - self.t_ledges > 0.2:
            self.t_ledges = now
            self._update_ledges(exclude)
        cursor = self.senses.cursor
        x0, y0, x1, y1 = pet.box()
        inside = x0 <= cursor[0] <= x1 and y0 <= cursor[1] <= y1 and not self.menu.is_open
        gestures = self.gestures.update(now, cursor, inside, self.senses.mouse_down)
        s = self.senses
        perception = Perception(
            now=now, wall=wall, cursor=cursor, cursor_speed=s.cursor_speed,
            cursor_vx=s.cursor_vx, cursor_still=s.cursor_still, mouse_down=s.mouse_down,
            typing=s.typing, typing_quiet=s.typing_quiet, typing_for=s.typing_for,
            active_streak=s.active_streak, music=s.music, audio_level=s.audio_level, idle=idle,
            hour=s.hour, night=s.night, monitors=self.monitors, fullscreen=fullscreen,
            ledges=self.ledges, battery=s.battery)
        events = s.take_events()

        # ---- think, move, draw
        pet.update(perception, gestures, events)
        if pet.scale != self.window.scale:
            self.gestures.set_params(pet.scale, self.settings.sensitivity)
        self.window.render(pet)
        self.rope_win.render(pet, self.window.hwnd)
        self.senses.listen = (self.settings.react_to_music and pet.machine.state != SLEEPING)
        self.menu.poll(cursor, s.mouse_down or self.desktop.button_down("right"), now)

        # ---- side windows
        if now - self.t_ui > 0.2:
            self.t_ui = now
            if self.status_win is not None and self.status_win.is_open:
                self.status_win.update()
            if self.debug is not None:
                self.debug.update(pet, self.fps, self.tick_ms)
            if self.tray is not None and int(now) % 5 == 0:
                self.tray.set_tooltip(f"{config.PET_NAME} is {pet.pers.mood()}")
        if now - self.t_save > 60:
            self.t_save = now
            self.save_state()

        # ---- adaptive rate: smooth when moving, cheap when still or asleep
        self.fps_frames += 1
        if now - self.fps_t >= 1.0:
            self.fps = self.fps_frames / (now - self.fps_t)
            self.fps_frames, self.fps_t = 0, now
        # 60 fps only while something actually moves or the mouse is on it;
        # a cursor resting nearby is followed fine at 30 fps.
        if self.gestures.state != "idle" or self.menu.is_open or self.debug is not None:
            self.tick_ms = FAST_MS
        elif pet.machine.state == SLEEPING and pet.speech.text is None:
            self.tick_ms = SLOW_MS          # drifting Zzz look fine at 10 fps
        elif pet.busy_rendering:
            self.tick_ms = FAST_MS
        else:
            self.tick_ms = NORMAL_MS

    def _update_ledges(self, exclude):
        """Window tops as surfaces (optional), and ride along when they move."""
        pet = self.pet
        try:
            wins = self.desktop.windows(exclude)
        except Exception:
            wins = []
        rects = dict(wins)
        b = pet.body
        if b.grounded and b.surface is not None and b.surface.owner is not None:
            old = self.ledge_rects.get(b.surface.owner)
            new = rects.get(b.surface.owner)
            if old and new and new != old:
                b.x += new[0] - old[0]
                b.y += new[1] - old[1]
                if abs(new[0] - old[0]) + abs(new[1] - old[1]) > 60 * pet.scale:
                    pet.say("whee", important=True, cooldown=12)
        self.ledge_rects = rects
        self.ledges = collision.window_ledges(wins, pet.bounds, pet.sprites.body_w * pet.scale,
                                              body_h=pet.body_h)

    # ============================================================= shutdown
    def save_state(self):
        pet = self.pet
        st = self.state
        st.personality = pet.pers.p
        st.monitor_index = pet.monitor.index
        work = pet.monitor.work
        st.x_frac = min(1.0, max(0.0, (pet.body.x - work[0]) / max(1, work[2] - work[0])))
        st.greeted_day = pet.greeted_day
        st.counters = pet.counters
        st.memory = pet.mind.memory.export() if self.settings.adaptation else {}
        st.save()

    def quit(self):
        try:
            self.save_state()
            self.settings.save()
        finally:
            self.menu.close()
            if self.tray is not None:
                self.tray.remove()
            self._toggle_debug(False)
            self.timer_res.set(False)
            self.rope_win.destroy()
            self.window.destroy()
            self.root.destroy()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    setup_logging()
    w.set_dpi_aware()
    mutex = w.single_instance()
    if mutex is None:
        log.info("already running; exiting")
        return 0
    root = tk.Tk()
    root.withdraw()
    root.title(w.PET_WINDOW_TITLE)
    try:
        app = App(root, debug="--debug" in argv)
    except AssetError as exc:
        log.error("%s", exc)
        messagebox.showerror("PixelToy", f"Can't start: {exc}\n\nRun tools/extract_frames.py "
                                         "to rebuild the frames.")
        root.destroy()
        return 1
    root.deiconify()
    root.protocol("WM_DELETE_WINDOW", app.quit)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        app.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
