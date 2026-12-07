"""PixelToy: a little sprout toy that lives on your desktop.

One borderless, always-on-top Tk window holds the sprite. Its background is a
colour key, so everything except the toy is invisible and lets clicks through.
"""
import json
import math
import os
import random
import sys
import time
import tkinter as tk

from . import winapi as w
from .brain import Brain, Bubble
from .sprites import SpriteBank

KEY = "#ff00fe"          # colour-key: drawn as fully transparent
TICK_MS = 15             # ~60 fps motion
WIN_ART_W, WIN_ART_H = 96, 64   # window size in art pixels (room for particles + bubble)

APPDATA = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "PixelToy")
SETTINGS_FILE = os.path.join(APPDATA, "settings.json")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
ENTRY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PixelToy.pyw")


def seq(prefix, idxs, fps):
    return [(f"{prefix}_{i}", 1.0 / fps) for i in idxs]


# name: ([(frame, seconds), ...], loops)
ANIMS = {
    "idle": (seq("idle", range(8), 6), True),
    "blink": (seq("blink", [0, 1, 2, 3], 12), False),
    "walk": (seq("walk", range(6), 10), True),
    "run": (seq("run", range(8), 16), True),
    "sit_down": ([("sit_1", 0.18), ("sit_2", 0.2)], False),
    "sit": ([("sit_3", 1.4), ("sit_2", 0.6), ("sit_3", 2.0), ("sit_1", 0.35), ("sit_2", 0.5)], True),
    "sleep_in": ([("sleep_0", 0.6), ("sleep_1", 0.7), ("sleep_2", 0.5),
                  ("sleep_3", 0.5), ("sleep_4", 0.4)], False),
    "sleep": ([("sleep_4", 1.0), ("sleep_5", 1.0)], True),
    "wake": ([("sleep_3", 0.18), ("sleep_2", 0.18), ("sleep_1", 0.35), ("sleep_0", 0.25)], False),
    "stretch": ([("stretch_0", 0.15), ("stretch_1", 0.2), ("stretch_2", 0.22), ("stretch_3", 1.0),
                 ("stretch_4", 0.22), ("stretch_5", 0.5)], False),
    "play": (seq("play", [2, 3, 4, 5], 8), True),
    "happy": ([("play_6", 0.2), ("play_7", 0.2)], True),
    "giggle": ([("play_0", 0.22), ("play_1", 0.22)], True),
    "crouch": ([("jump_0", 0.11)], False),
    "land": ([("jump_4", 0.07), ("jump_5", 0.16)], False),
    "dangle": ([("jump_1", 0.2), ("jump_3", 0.2)], True),
}

SHRINK = {"heart": "heart_s", "z_big": "z_small", "spark": "spark_s", "dust": "dust_s"}


class Settings:
    def __init__(self):
        self.scale = 0        # 0 = automatic from monitor DPI
        self.chase = True
        self.bubbles = True
        self.breaks = True
        self.affection = 40.0
        self.greeted_day = ""

    @classmethod
    def load(cls):
        s = cls()
        try:
            with open(SETTINGS_FILE) as fh:
                data = json.load(fh)
            s.scale = int(data.get("scale", 0))
            s.chase = bool(data.get("chase", True))
            s.bubbles = bool(data.get("bubbles", True))
            s.breaks = bool(data.get("breaks", True))
            s.affection = float(data.get("affection", 40.0))
            s.greeted_day = str(data.get("greeted_day", ""))
        except Exception:
            pass
        return s

    def save(self):
        try:
            os.makedirs(APPDATA, exist_ok=True)
            with open(SETTINGS_FILE, "w") as fh:
                json.dump({"scale": self.scale, "chase": self.chase, "bubbles": self.bubbles,
                           "breaks": self.breaks, "affection": self.affection,
                           "greeted_day": self.greeted_day}, fh)
        except Exception:
            pass


class Particle:
    __slots__ = ("item", "kind", "x", "y", "vx", "vy", "g", "life", "age", "wobble", "phase", "small")

    def __init__(self, item, kind, x, y, vx, vy, g, life, wobble):
        self.item, self.kind = item, kind
        self.x, self.y, self.vx, self.vy, self.g = x, y, vx, vy, g
        self.life, self.age, self.wobble = life, 0.0, wobble
        self.phase = random.uniform(0, 6.28)
        self.small = False


class Pet(Brain):
    def __init__(self, root):
        self.root = root
        self.settings = Settings.load()
        self.bank = SpriteBank()
        root.overrideredirect(True)
        root.configure(bg=KEY)
        root.wm_attributes("-transparentcolor", KEY)
        root.wm_attributes("-topmost", True)
        self.canvas = tk.Canvas(root, bg=KEY, highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True)
        root.update_idletasks()
        self.hwnd = w.toplevel_hwnd(root)
        w.make_overlay(self.hwnd)

        # world state (screen pixels): x = centre of feet, y = feet line
        cx, cy = w.cursor_pos()
        self.monitor = w.monitor_at(cx, cy)
        mon, work, dpi = self.monitor
        self.apply_scale(self.settings.scale or self.auto_scale(dpi))
        self.x = random.uniform(work[0] + 200, max(work[0] + 201, work[2] - 200))
        self.y = work[1] + self.win_h
        self.vx = self.vy = 0.0
        self.facing = random.choice((-1, 1))
        self.airborne = True
        self.ground = None           # (y, x0, x1, hwnd) we stand on
        self.ground_rect = None
        self.surfaces = []
        self.win_rects = {}
        self.ignore = (None, 0.0)
        self.energy = random.uniform(65, 90)
        self.state = "fall"
        self.state_t = 0.0
        self.state_dur = 0.0
        self.data = {}
        self.anim = None
        self.play("dangle")
        self.shown_frame = None
        self.particles = []
        self.next_blink = time.perf_counter() + 3
        self.hidden = False
        self.hidden_until = 0.0
        self.paused_for_fullscreen = False

        # mouse
        self.cursor = (cx, cy)
        self.cursor_speed = 0.0
        self.cursor_still = 0.0
        self.press = None
        self.dragging = False
        self.drag_v = (0.0, 0.0)
        self.clicks = []
        self.pet_dist = 0.0
        self.pet_last = 0.0
        self.pet_cool = 0.0
        self.chase_cool = time.perf_counter() + 8
        self.sleep_for_user = False
        self.init_brain()

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_menu)
        self.canvas.bind("<Motion>", self.on_hover)
        self.build_menu()

        self.last = time.perf_counter()
        self.t_surf = 0.0
        self.t_top = 0.0
        self.t_full = 0.0
        self.t_mon = 0.0
        self.refresh_surfaces()
        self.place_window(force=True)
        w.show(self.hwnd, True)
        self.root.after(TICK_MS, self.tick)

    # ------------------------------------------------------------------ setup
    @staticmethod
    def auto_scale(dpi):
        return max(2, int(round(3 * dpi / 96.0)))

    def apply_scale(self, s):
        self.S = s
        self.bank.build(s)
        self.win_w = WIN_ART_W * s
        self.win_h = WIN_ART_H * s
        self.root.geometry(f"{self.win_w}x{self.win_h}")
        self.canvas.config(width=self.win_w, height=self.win_h)
        self.canvas.delete("all")
        self.sprite = self.canvas.create_image(self.win_w // 2, self.win_h, anchor="s")
        self.shown_frame = None
        self.particles = []
        self.bubble = Bubble(self.canvas, s, self.win_w)
        # physics in screen pixels
        self.G = 560 * s
        self.walk_speed = 17 * s
        self.run_speed = 58 * s
        self.half_w = self.bank.body_w * s / 2
        self.body_h = self.bank.body_h * s

    def build_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        self.var_chase = tk.BooleanVar(value=self.settings.chase)
        self.var_scale = tk.IntVar(value=self.settings.scale)
        self.var_startup = tk.BooleanVar(value=self.startup_enabled())
        self.var_bubbles = tk.BooleanVar(value=self.settings.bubbles)
        self.var_breaks = tk.BooleanVar(value=self.settings.breaks)
        m.add_command(label="Sprout", state="disabled")
        m.add_separator()
        m.add_command(label="Play with me", command=lambda: self.do_play(force=True))
        m.add_command(label="Go to sleep", command=lambda: self.go_sleep(force=True))
        m.add_command(label="Wake up", command=self.wake)
        m.add_separator()
        m.add_checkbutton(label="Chase my mouse (wiggle it)", variable=self.var_chase,
                          command=self.toggle_chase)
        m.add_checkbutton(label="Speech bubbles", variable=self.var_bubbles,
                          command=self.toggle_bubbles)
        m.add_checkbutton(label="Break reminders", variable=self.var_breaks,
                          command=self.toggle_breaks)
        size = tk.Menu(m, tearoff=0)
        for label, val in (("Auto", 0), ("Small", 2), ("Medium", 3), ("Large", 4), ("Huge", 6)):
            size.add_radiobutton(label=label, value=val, variable=self.var_scale,
                                 command=self.change_scale)
        m.add_cascade(label="Size", menu=size)
        m.add_checkbutton(label="Start with Windows", variable=self.var_startup,
                          command=self.toggle_startup)
        m.add_separator()
        m.add_command(label="Hide for 10 minutes", command=lambda: self.hide_for(600))
        m.add_command(label="Say goodbye (quit)", command=self.quit)
        self.menu = m

    # --------------------------------------------------------------- settings
    def toggle_bubbles(self):
        self.settings.bubbles = self.var_bubbles.get()
        self.settings.save()
        if not self.settings.bubbles:
            self.bubble.clear()

    def toggle_breaks(self):
        self.settings.breaks = self.var_breaks.get()
        self.settings.save()

    def toggle_chase(self):
        self.settings.chase = self.var_chase.get()
        self.settings.save()
        if not self.settings.chase and self.state == "chase":
            self.set_state("idle")

    def change_scale(self):
        self.settings.scale = self.var_scale.get()
        self.settings.save()
        self.apply_scale(self.settings.scale or self.auto_scale(self.monitor[2]))
        self.place_window(force=True)

    def startup_enabled(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, "PixelToy")
                return True
        except Exception:
            return False

    def toggle_startup(self):
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if self.var_startup.get():
                    exe = sys.executable
                    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
                    if os.path.exists(pyw):
                        exe = pyw
                    winreg.SetValueEx(k, "PixelToy", 0, winreg.REG_SZ, f'"{exe}" "{ENTRY}"')
                else:
                    try:
                        winreg.DeleteValue(k, "PixelToy")
                    except FileNotFoundError:
                        pass
        except Exception:
            pass
        self.var_startup.set(self.startup_enabled())

    def hide_for(self, seconds):
        self.hidden_until = time.perf_counter() + seconds
        self.hidden = True
        w.show(self.hwnd, False)

    def quit(self):
        self.settings.affection = round(self.affection, 1)
        self.settings.save()
        self.root.destroy()

    # ------------------------------------------------------------- animation
    def play(self, name, restart=True):
        if self.anim == name and not restart:
            return
        self.anim = name
        self.anim_i = 0
        self.anim_t = 0.0
        self.anim_done = False

    def step_anim(self, dt, speed=1.0):
        frames, loop = ANIMS[self.anim]
        self.anim_t += dt * speed
        while not self.anim_done and self.anim_t >= frames[self.anim_i][1]:
            self.anim_t -= frames[self.anim_i][1]
            if self.anim_i + 1 < len(frames):
                self.anim_i += 1
            elif loop:
                self.anim_i = 0
            else:
                self.anim_done = True
        return frames[self.anim_i][0]

    # ------------------------------------------------------------- particles
    def spawn(self, kind, x, y, vx=0.0, vy=0.0, g=0.0, life=1.0, wobble=0.0):
        if self.hidden:
            return
        item = self.canvas.create_image(0, 0, image=self.bank.particles[kind], anchor="c")
        self.particles.append(Particle(item, kind, x, y, vx, vy, g, life, wobble))

    def hearts(self, n=3):
        S = self.S
        for i in range(n):
            self.spawn("heart", self.x + random.uniform(-10, 10) * S, self.y - self.body_h - 2 * S,
                       vx=random.uniform(-14, 14) * S, vy=random.uniform(-34, -22) * S,
                       life=random.uniform(0.9, 1.3), wobble=6 * S)

    def dust(self, n=3, spread=1.0):
        S = self.S
        for i in range(n):
            side = random.choice((-1, 1))
            self.spawn("dust", self.x + side * random.uniform(4, 9) * S, self.y - 2 * S,
                       vx=side * random.uniform(10, 30) * S * spread, vy=random.uniform(-14, -4) * S,
                       g=30 * S, life=random.uniform(0.35, 0.6))

    def mark(self, kind):
        self.spawn(kind, self.x + 9 * self.S * self.facing, self.y - self.body_h - 6 * self.S,
                   vy=-8 * self.S, life=0.9)

    def update_particles(self, dt, ox, oy):
        alive = []
        for p in self.particles:
            p.age += dt
            if p.age >= p.life:
                self.canvas.delete(p.item)
                continue
            p.vy += p.g * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            if not p.small and p.age > p.life * 0.65 and p.kind in SHRINK:
                p.small = True
                self.canvas.itemconfig(p.item, image=self.bank.particles[SHRINK[p.kind]])
            wob = math.sin(p.age * 6 + p.phase) * p.wobble
            self.canvas.coords(p.item, round(p.x + wob - ox), round(p.y - oy))
            alive.append(p)
        self.particles = alive

    # --------------------------------------------------------------- surfaces
    def refresh_surfaces(self):
        mon, work, dpi = self.monitor
        surfaces = [(work[3], work[0], work[2], None)]
        rects = {}
        try:
            wins = w.app_windows(exclude={self.hwnd})
        except Exception:
            wins = []
        min_len = self.bank.body_w * self.S
        for i, (h, r) in enumerate(wins):
            rects[h] = r
            top = r[1]
            if top <= work[1] + 24 or top >= work[3] - self.body_h * 0.5:
                continue                      # maximised, or too low to stand on
            segs = [(max(r[0], work[0]), min(r[2], work[2]))]
            for _, r2 in wins[:i]:            # cut away parts hidden by windows in front
                if r2[1] <= top and r2[3] > top - 2:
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
                    surfaces.append((top, a, b, h))
        self.surfaces = surfaces
        # ride along when the window we stand on moves
        if not self.airborne and self.ground and self.ground[3] is not None:
            h = self.ground[3]
            old = self.ground_rect
            new = rects.get(h)
            if new is None:
                self.chat("hey", important=True, cooldown=10)
                self.mark("exclaim")
                self.start_fall()
            elif old and new != old:
                moved = abs(new[0] - old[0]) + abs(new[1] - old[1])
                self.x += new[0] - old[0]
                self.y += new[1] - old[1]
                self.ground_rect = new
                if moved > 60 * self.S:
                    self.chat("whee", important=True, cooldown=12)
        self.win_rects = rects

    def usable(self, s):
        return s[3] is None or s[3] != self.ignore[0] or time.perf_counter() > self.ignore[1]

    def support_at(self, x, y, up=None, down=None):
        up = 5 * self.S if up is None else up
        down = 3 * self.S if down is None else down
        best = None
        for s in self.surfaces:
            if s[1] <= x <= s[2] and y - up <= s[0] <= y + down and self.usable(s):
                if best is None or abs(s[0] - y) < abs(best[0] - y):
                    best = s
        return best

    def landing_between(self, x, y0, y1):
        best = None
        for s in self.surfaces:
            if s[1] <= x <= s[2] and y0 - 1 <= s[0] <= y1 and self.usable(s):
                if best is None or s[0] < best[0]:
                    best = s
        return best

    def stand_on(self, s):
        self.ground = s
        self.y = s[0]
        self.ground_rect = self.win_rects.get(s[3]) if s[3] is not None else None

    @property
    def on_floor(self):
        return self.ground is not None and self.ground[3] is None

    # ------------------------------------------------------------------ input
    def on_press(self, e):
        self.press = (e.x_root, e.y_root, time.perf_counter(), self.x - e.x_root, self.y - e.y_root)
        self.dragging = False

    def on_drag(self, e):
        if not self.press:
            return
        if not self.dragging and abs(e.x_root - self.press[0]) + abs(e.y_root - self.press[1]) > 6:
            self.dragging = True
            self.clear_particles_of("z_big", "z_small")
            self.airborne = True
            self.ground = None
            self.set_state("dragged")
            self.play("dangle")
            self.mark("exclaim")

    def on_release(self, e):
        if not self.press:
            return
        if self.dragging:
            self.dragging = False
            self.press = None
            vx, vy = self.drag_v
            cap = 1600 * self.S / 3
            self.vx = max(-cap, min(cap, vx))
            self.vy = max(-cap, min(cap, vy))
            self.monitor = w.monitor_at(self.x, self.y - 1)
            self.refresh_surfaces()
            self.set_state("fall")
            if abs(self.vx) + abs(self.vy) > 700 * self.S / 3:
                self.chat("throw", important=True, cooldown=8)
            return
        self.press = None
        self.on_click()

    def on_hover(self, e):
        """Rubbing the cursor over the toy pets it."""
        now = time.perf_counter()
        if self.press or now < self.pet_cool:
            return
        if now - self.pet_last > 0.6:
            self.pet_dist = 0.0
            self.pet_prev = (e.x_root, e.y_root)
        px, py = getattr(self, "pet_prev", (e.x_root, e.y_root))
        self.pet_dist += abs(e.x_root - px) + abs(e.y_root - py)
        self.pet_prev = (e.x_root, e.y_root)
        self.pet_last = now
        if self.pet_dist > 220 * self.S / 3:
            self.pet_dist = 0.0
            self.pet_cool = now + 2.5
            self.on_petted()

    def on_menu(self, e):
        self.menu.entryconfigure(0, label=f"Sprout is {self.mood()}  -  energy {int(self.energy)}%")
        try:
            w.user32.SetForegroundWindow(self.hwnd)
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def on_click(self):
        now = time.perf_counter()
        self.clicks = [t for t in self.clicks if now - t < 2.5] + [now]
        if self.airborne:
            return
        self.social = max(0.0, self.social - 15)
        self.boredom = max(0.0, self.boredom - 10)
        if self.state in ("sleep", "sleep_in"):
            self.mark("exclaim")
            self.chat("woken", important=True, cooldown=20)
            self.wake()
            return
        if len(self.clicks) >= 5:
            self.clicks = []
            self.affection = max(10.0, self.affection - 3)
            self.chat("annoyed", important=True, cooldown=10)
            self.mark("exclaim")
            cx, _ = w.cursor_pos()
            self.set_state("flee", dur=random.uniform(1.6, 2.4), dir=1 if self.x >= cx else -1)
            return
        self.affection = min(100.0, self.affection + 1)
        r = random.random()
        if r < 0.15:
            self.chat("hello", important=True, cooldown=30)
        if r < 0.4:
            self.hearts(2)
            self.jump(height=14 * self.S, vx=0, then="happy")
        elif r < 0.65:
            self.set_state("giggle", dur=random.uniform(1.2, 1.8))
        elif r < 0.85:
            self.mark("exclaim")
            self.jump(height=30 * self.S, vx=0)
        else:
            self.set_state("play", dur=random.uniform(1.5, 2.5))

    def on_petted(self):
        if self.airborne or self.state in ("dragged", "fall"):
            return
        if self.state == "sleep":
            self.spawn("heart_s", self.x, self.y - self.body_h * 0.6, vy=-14 * self.S, life=1.0,
                       wobble=3 * self.S)
            return
        self.affection = min(100.0, self.affection + 2)
        self.social = max(0.0, self.social - 20)
        self.boredom = max(0.0, self.boredom - 10)
        self.chat("petted", important=True, cooldown=45)
        self.hearts(3)
        if self.state not in ("happy",):
            self.set_state("happy", dur=random.uniform(1.6, 2.4))

    def clear_particles_of(self, *kinds):
        keep = []
        for p in self.particles:
            if p.kind in kinds:
                self.canvas.delete(p.item)
            else:
                keep.append(p)
        self.particles = keep

    # ----------------------------------------------------------------- states
    def set_state(self, name, dur=0.0, **data):
        self.state = name
        self.state_t = 0.0
        self.state_dur = dur
        self.data = data
        if name == "idle":
            self.play("idle", restart=False)
        elif name in ("walk", "walk_off", "climb", "approach", "investigate"):
            self.play("walk", restart=False)
        elif name == "watch":
            self.play("sit_down")
        elif name == "dance":
            self.play("happy")
        elif name == "flee":
            self.play("run", restart=False)
        elif name == "run":
            self.play("run", restart=False)
        elif name == "sit":
            self.play("sit_down")
        elif name == "sleep_in":
            self.play("sleep_in")
        elif name == "wake":
            self.play("wake")
        elif name == "stretch":
            self.play("stretch")
        elif name == "play":
            self.play("play")
        elif name == "happy":
            self.play("happy")
        elif name == "giggle":
            self.play("giggle")

    def jump(self, height, vx=0.0, then=None):
        """Crouch, then leap up by `height` screen pixels."""
        self.set_state("crouch", vjump=-math.sqrt(2 * self.G * max(height, 4)), vxjump=vx, then=then)
        self.play("crouch")

    def start_fall(self):
        self.airborne = True
        self.ground = None
        self.vy = 0.0
        self.vx *= 0.6
        self.set_state("fall")

    def do_play(self, force=False):
        if force and self.state in ("sleep", "sleep_in"):
            self.wake()
            return
        if not self.airborne:
            self.set_state("play", dur=random.uniform(2.5, 4.5))

    def go_sleep(self, force=False):
        if self.airborne:
            return
        if not self.on_floor and not force:
            self.set_state("walk_off")
            return
        self.set_state("sleep_in")

    def wake(self):
        if self.state in ("sleep", "sleep_in"):
            self.sleep_for_user = False
            self.clear_particles_of("z_big", "z_small")
            self.set_state("wake")

    def pick_target(self, lo, hi):
        S = self.S
        x0, x1 = self.ground[1], self.ground[2]
        margin = self.half_w + 2 * S
        explore = self.ground[3] is not None and random.random() < 0.2
        for _ in range(8):
            d = random.uniform(lo, hi) * S / 3 * random.choice((-1, 1))
            t = self.x + d
            if explore or x0 + margin <= t <= x1 - margin:
                return t
        return min(max(self.x + random.uniform(-1, 1) * lo, x0 + margin), x1 - margin)

    def climb_target(self, prefer=None):
        """A window ledge above us that a jump can reach: (x, surface)."""
        S = self.S
        reach = 120 * S
        best = None
        for s in self.surfaces:
            if s[3] is None or (prefer is not None and s[3] != prefer):
                continue
            rise = self.y - s[0]
            if self.body_h < rise < reach and s[2] - s[1] > 50 * S:
                tx = min(max(self.x, s[1] + 20 * S), s[2] - 20 * S)
                d = abs(tx - self.x)
                if d < 500 * S / 3 and (best is None or d < best[0]):
                    best = (d, tx, s)
        return None if best is None else (best[1], best[2])

    def start_chase(self):
        self.mark("exclaim")
        self.set_state("chase", dur=random.uniform(7, 12))
        self.chase_cool = time.perf_counter() + 25

    # ------------------------------------------------------------------- tick
    def tick(self):
        now = time.perf_counter()
        dt = min(0.05, now - self.last)
        self.last = now
        try:
            self.update(now, dt)
        except Exception:
            import traceback
            traceback.print_exc()
        self.root.after(TICK_MS, self.tick)

    def update(self, now, dt):
        S = self.S
        # periodic housekeeping
        if now - self.t_mon > 2.0 and not self.dragging:
            self.t_mon = now
            self.monitor = w.monitor_at(self.x, self.y - 1)
        if now - self.t_surf > 0.15:
            self.t_surf = now
            self.refresh_surfaces()
        if now - self.t_top > 1.5:
            self.t_top = now
            w.keep_on_top(self.hwnd)
        if now - self.t_full > 1.0:
            self.t_full = now
            self.check_visibility(now)
        if self.hidden:
            return

        # senses and mind
        box = (self.x - self.half_w, self.y - self.body_h, self.x + self.half_w, self.y)
        self.senses.update(now, dt, self.hwnd, box)
        cx, cy = self.cursor = self.senses.cursor
        self.cursor_speed = self.senses.cursor_speed
        self.cursor_still = self.senses.cursor_still
        self.update_brain(now, dt)

        # energy
        if self.state in ("sleep", "sleep_in"):
            self.energy = min(100.0, self.energy + dt * 0.6)
        else:
            cost = 0.35 if self.state in ("run", "chase", "flee", "dance") else 0.1
            self.energy = max(0.0, self.energy - dt * cost)

        if self.dragging:
            self.update_drag(dt, cx, cy)
        elif self.airborne:
            self.update_air(dt)
        else:
            self.update_ground(now, dt, cx, cy)

        frame = self.current_frame(dt)
        self.state_t += dt
        self.place_window()
        ox, oy = self.origin()
        self.update_particles(dt, ox, oy)
        self.bubble.update(now)
        key = (frame, self.facing)
        if key != self.shown_frame:
            self.shown_frame = key
            self.canvas.itemconfig(self.sprite, image=self.bank.frame(frame, self.facing))

    def current_frame(self, dt):
        if self.state == "dragged":
            return self.step_anim(dt)
        if self.airborne and self.state != "crouch":
            v = self.vy / self.S
            if v < -70:
                return "jump_1"
            if v < 70:
                return "jump_2"
            return "jump_3"
        speed = 1.0
        if self.anim == "walk":
            speed = max(0.4, min(1.6, abs(self.vx) / self.walk_speed))
        elif self.anim == "run":
            speed = max(0.5, min(1.4, abs(self.vx) / self.run_speed))
        return self.step_anim(dt, speed)

    def check_visibility(self, now):
        if self.hidden_until and now >= self.hidden_until:
            self.hidden_until = 0.0
            self.hidden = False
            w.show(self.hwnd, True)
            return
        if self.hidden_until:
            return
        full = w.foreground_is_fullscreen(self.monitor[0]) and not self.dragging
        if full != self.paused_for_fullscreen:
            self.paused_for_fullscreen = full
            self.hidden = full
            w.show(self.hwnd, not full)
            if not full:
                self.last = time.perf_counter()

    def origin(self):
        return round(self.x - self.win_w / 2), round(self.y - self.win_h)

    def place_window(self, force=False):
        o = self.origin()
        if force or o != getattr(self, "_last_origin", None):
            self._last_origin = o
            w.move_window(self.hwnd, *o)

    def clamp_x(self):
        mon, work, dpi = self.monitor
        lo, hi = work[0] + self.half_w, work[2] - self.half_w
        if self.x < lo:
            self.x = lo
            return -1
        if self.x > hi:
            self.x = hi
            return 1
        return 0

    # ------------------------------------------------------------- physics
    def update_drag(self, dt, cx, cy):
        _, _, _, gx, gy = self.press
        nx, ny = cx + gx, cy + gy
        if dt > 0:
            vx, vy = (nx - self.x) / dt, (ny - self.y) / dt
            a = min(1.0, dt * 12)
            self.drag_v = (self.drag_v[0] + (vx - self.drag_v[0]) * a,
                           self.drag_v[1] + (vy - self.drag_v[1]) * a)
        if abs(nx - self.x) > 2:
            self.facing = 1 if nx > self.x else -1
        self.x, self.y = nx, ny

    def update_air(self, dt):
        S = self.S
        mon, work, dpi = self.monitor
        y0 = self.y
        self.vy = min(self.vy + self.G * dt, 1400 * S)
        self.vx *= (1 - min(1.0, dt * 0.6))
        self.x += self.vx * dt
        self.y += self.vy * dt
        wall = self.clamp_x()
        if wall:
            self.vx = -wall * abs(self.vx) * 0.45
            self.facing = -wall
        if self.y - self.body_h < work[1] and self.vy < 0:
            self.y = work[1] + self.body_h
            self.vy = abs(self.vy) * 0.2
        if self.vy >= 0:
            s = self.landing_between(self.x, y0, self.y)
            if s is None and self.y > work[3]:
                s = self.surfaces[0]
            if s is not None:
                self.land(s)

    def land(self, s):
        S = self.S
        impact = self.vy
        self.airborne = False
        self.stand_on(s)
        self.vy = 0.0
        self.vx = 0.0
        then = self.data.get("then") if self.state in ("jump",) else None
        if self.state == "chase_jump":
            then = "chase"
        big = impact > 420 * S
        if impact > 150 * S:
            self.dust(4 if big else 2, 1.4 if big else 0.8)
        if big:
            for i in range(3):
                self.spawn("star", self.x + (i - 1) * 7 * S, self.y - self.body_h,
                           vx=(i - 1) * 10 * S, vy=-20 * S, g=60 * S, life=0.7)
        self.set_state("land", then=then, dizzy=big, chase_left=self.data.get("chase_left", 0))
        self.play("land")

    def update_ground(self, now, dt, cx, cy):
        S = self.S
        st = self.state
        # keep standing on something
        s = self.support_at(self.x, self.y)
        if s is None:
            self.start_fall()
            return
        self.stand_on(s)

        # sleeping toy wakes up when you come back to the computer
        if st == "sleep" and self.sleep_for_user and w.user_idle_seconds() < 1.0:
            if self.state_t > 3 and random.random() < dt * 0.8:
                self.mark("exclaim")
                self.wake()
                self.data["greet"] = True
                return

        done = self.state_dur and self.state_t >= self.state_dur

        if st in ("watch", "approach", "investigate", "dance"):
            self.update_smart(st, now, dt, done)
            return

        if st == "idle":
            self.ease_vx(0, dt)
            if self.anim == "idle" and now > self.next_blink:
                self.play("blink")
                self.next_blink = now + random.uniform(2.5, 6)
            elif self.anim == "blink" and self.anim_done:
                self.play("idle")
            if done:
                self.choose_next()

        elif st in ("walk", "run", "flee"):
            if st == "flee":
                target_dir = self.data["dir"]
                speed = self.run_speed * 1.1
            else:
                dx = self.data["target"] - self.x
                target_dir = 1 if dx > 0 else -1
                speed = self.walk_speed if st == "walk" else self.run_speed
                if abs(dx) < 4 * S:
                    self.set_state("idle", dur=random.uniform(1.0, 3.5))
                    return
                if abs(dx) < 25 * S:   # slow down when arriving
                    speed *= max(0.35, abs(dx) / (25 * S))
            self.facing = target_dir
            self.ease_vx(target_dir * speed, dt)
            self.x += self.vx * dt
            if st != "walk" and random.random() < dt * 6:
                self.spawn("dust_s", self.x - self.facing * 6 * S, self.y - S,
                           vx=-self.facing * 10 * S, vy=-6 * S, life=0.3)
            if self.clamp_x():
                self.facing *= -1
                self.vx = 0
                self.set_state("idle", dur=random.uniform(0.5, 2))
                return
            if done:
                self.set_state("idle", dur=random.uniform(1.0, 3.0))

        elif st == "walk_off":
            # head for the nearer end of the ledge and drop off it
            x0, x1 = self.ground[1], self.ground[2]
            if self.ground[3] is None:
                self.set_state("idle", dur=1)
                return
            d = -1 if self.x - x0 < x1 - self.x else 1
            if "dir" not in self.data:
                self.data["dir"] = d
            self.facing = self.data["dir"]
            self.ease_vx(self.facing * self.walk_speed * 1.3, dt)
            self.x += self.vx * dt
            wall = self.clamp_x()
            if wall:
                # ledge runs into the screen edge: hop off it instead
                self.ignore = (self.ground[3], time.perf_counter() + 0.5)
                self.vx = -wall * 40 * S
                self.start_fall()
                self.vx = -wall * 40 * S

        elif st == "climb":
            tx, ledge = self.data["target"]
            dx = tx - self.x
            if abs(dx) > 3 * S:
                self.facing = 1 if dx > 0 else -1
                self.ease_vx(self.facing * self.walk_speed * 1.6, dt)
                self.x += self.vx * dt
                self.play("walk", restart=False)
            else:
                rise = self.y - ledge[0]
                self.jump(height=rise + 10 * S, vx=0)
                return
            if done:
                self.set_state("idle", dur=1.5)

        elif st == "sit":
            self.ease_vx(0, dt)
            if self.anim == "sit_down" and self.anim_done:
                self.play("sit")
            if done:
                if self.data.get("then") == "sleep":
                    self.set_state("sleep_in")
                elif self.state_dur > 6 and random.random() < 0.35:
                    self.set_state("stretch")
                else:
                    self.set_state("idle", dur=random.uniform(0.6, 1.5))

        elif st == "sleep_in":
            if self.anim_done:
                self.set_state("sleep", dur=random.uniform(40, 120))
                self.play("sleep")
                self.data["z"] = 0.6

        elif st == "sleep":
            self.data["z"] = self.data.get("z", 1.5) - dt
            if self.data["z"] <= 0:
                self.data["z"] = random.uniform(1.3, 2.0)
                big = random.random() < 0.6
                self.spawn("z_big" if big else "z_small",
                           self.x + random.uniform(2, 8) * S, self.y - 14 * S,
                           vx=random.uniform(4, 10) * S, vy=-random.uniform(9, 14) * S,
                           life=random.uniform(1.8, 2.4), wobble=3 * S)
            if done and self.energy >= 95 and not self.sleep_for_user:
                self.wake()

        elif st == "wake":
            if self.anim_done:
                greet = self.data.get("greet")
                self.set_state("stretch", greet=greet)

        elif st == "stretch":
            if self.anim_i == 3 and random.random() < dt * 2:
                self.spawn("spark_s", self.x + random.uniform(-10, 10) * S, self.y - self.body_h * 0.7,
                           vy=-12 * S, life=0.5)
            if self.anim_done:
                if self.data.get("greet"):
                    self.chat("welcome", important=True, cooldown=600)
                    self.hearts(2)
                    self.set_state("happy", dur=1.5)
                else:
                    self.set_state("idle", dur=random.uniform(1.0, 2.5))

        elif st == "play":
            self.ease_vx(0, dt)
            if random.random() < dt * 1.5:
                self.spawn("spark_s", self.x + self.facing * random.uniform(6, 12) * S,
                           self.y - self.body_h * random.uniform(0.3, 0.7),
                           vx=self.facing * 15 * S, vy=-15 * S, life=0.4)
            if done:
                self.play("happy")
                self.set_state("happy", dur=0.8)

        elif st in ("happy", "giggle"):
            self.ease_vx(0, dt)
            if st == "giggle" and random.random() < dt * 2.2:
                self.spawn("note", self.x + random.uniform(-6, 10) * S, self.y - self.body_h,
                           vx=random.uniform(-8, 8) * S, vy=-22 * S, life=1.0, wobble=4 * S)
            if done:
                self.set_state("idle", dur=random.uniform(1.0, 2.5))

        elif st == "crouch":
            if self.anim_done:
                then = self.data.get("then")
                self.airborne = True
                self.vy = self.data["vjump"]
                self.vx = self.data["vxjump"]
                if abs(self.vx) > 1:
                    self.facing = 1 if self.vx > 0 else -1
                self.dust(2, 0.6)
                chase_left = self.data.get("chase_left", 0)
                self.set_state("chase_jump" if self.data.get("chase") else "jump", then=then,
                               chase_left=chase_left)

        elif st == "land":
            if self.anim_done:
                then = self.data.get("then")
                if self.data.get("dizzy"):
                    self.chat("ouch", important=True, cooldown=15)
                    self.spawn("question", self.x + 8 * S * self.facing, self.y - self.body_h - 4 * S,
                               vy=-6 * S, life=1.0)
                    self.set_state("sit", dur=1.4)
                elif then == "chase" and self.data.get("chase_left", 0) > 0:
                    self.set_state("chase", dur=self.data["chase_left"])
                elif then == "happy":
                    self.hearts(2)
                    self.set_state("happy", dur=1.2)
                elif then == "dance" and self.senses.music:
                    self.set_state("dance")
                else:
                    self.set_state("idle", dur=random.uniform(0.8, 2.5))

        elif st == "chase":
            self.update_chase(now, dt, cx, cy)

        elif st in ("fall", "jump", "chase_jump", "dragged"):
            # landed via a path that skipped land(): settle
            self.set_state("idle", dur=1.0)

    def update_chase(self, now, dt, cx, cy):
        S = self.S
        dx = cx - self.x
        rise = self.y - cy            # how far above our feet the cursor is
        left = self.state_dur - self.state_t
        bored = self.cursor_still > 2.5 or left <= 0
        if bored:
            self.spawn("question", self.x + 8 * S * self.facing, self.y - self.body_h - 4 * S,
                       vy=-6 * S, life=1.0)
            self.set_state("sit", dur=random.uniform(2, 4))
            return
        # caught it!
        if abs(dx) < self.half_w and 0 < rise < self.body_h:
            self.chat("caught", important=True, cooldown=15)
            self.affection = min(100.0, self.affection + 3)
            self.boredom = max(0.0, self.boredom - 40)
            self.social = max(0.0, self.social - 25)
            self.hearts(3)
            self.set_state("happy", dur=1.6)
            self.chase_cool = now + 20
            return
        if abs(dx) > 10 * S:
            self.facing = 1 if dx > 0 else -1
            fast = abs(dx) > 120 * S / 3
            speed = (self.run_speed * 1.2) if fast else self.walk_speed * 1.8
            self.ease_vx(self.facing * speed, dt)
            self.x += self.vx * dt
            self.play("run" if fast else "walk", restart=False)
            if fast and random.random() < dt * 8:
                self.spawn("dust_s", self.x - self.facing * 6 * S, self.y - S,
                           vx=-self.facing * 12 * S, vy=-6 * S, life=0.3)
            if self.clamp_x():
                self.vx = 0
                self.play("play", restart=False)
        else:
            self.ease_vx(0, dt)
            if self.body_h * 0.8 < rise < 130 * S and self.data.get("pounce_t", 0) <= self.state_t:
                self.data["pounce_t"] = self.state_t + 1.0
                h = rise - self.body_h * 0.5
                self.set_state("crouch", vjump=-math.sqrt(2 * self.G * h), vxjump=dx * 2,
                               then="chase", chase=True, chase_left=left)
                self.play("crouch")
                return
            self.play("play", restart=False)

    def ease_vx(self, target, dt, k=7.0):
        self.vx += (target - self.vx) * min(1.0, dt * k)


def main():
    w.set_dpi_aware()
    mutex = w.single_instance()
    if mutex is None:
        return
    root = tk.Tk()
    root.withdraw()
    root.title(w.PET_WINDOW_TITLE)
    root.deiconify()
    Pet(root)
    root.mainloop()


if __name__ == "__main__":
    main()
