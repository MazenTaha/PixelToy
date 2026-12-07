"""The toy's mind: needs, moods and reactions to what you are doing.

Mixed into `Pet`. Instead of picking actions at random, the toy keeps a few
needs that change with what happens on the computer, and reacts to events
from `Senses` (typing, mouse wiggles, music, windows, battery, time of day).
"""
import random
import time

from .senses import Senses
from .sprites import OUTLINE

# What the toy says. Kept short: the bubble is small.
LINES = {
    "morning": ["Good morning!", "Morning!", "Hi! New day!"],
    "welcome": ["Welcome back!", "You're back!", "Missed you!"],
    "break": ["Stretch break?", "Time for a break?", "Drink some water!", "Rest your eyes?"],
    "late": ["It's late...", "Sleepy time?", "*yawn*"],
    "battery_low": ["Battery low!", "Charge me?", "Running out..."],
    "plugged": ["Yum, power!", "Ahh, charging!"],
    "music": ["Ooh, music!", "I love this one!", "Dance time!"],
    "chase": ["Gonna get you!", "Play time!", "Hehe!"],
    "caught": ["Gotcha!", "Got it!", "Mine!"],
    "bored": ["Hmm...", "So bored...", "Play with me?"],
    "attention": ["Hi!", "Psst!", "Hey there!", "Play with me?"],
    "petted": ["Hehe", "That tickles!", "More!"],
    "annoyed": ["Stop it!", "Hey!!", "Rude!"],
    "woken": ["Huh?!", "Five more minutes...", "Wha-?"],
    "throw": ["Wheee!", "Weee!"],
    "ouch": ["Ouch...", "Owie", "Dizzy..."],
    "hey": ["Hey!", "Whoa!"],
    "whee": ["Whoa!", "Wheee!", "Slow down!"],
    "cheer": ["Nice work!", "You got this!", "Go go go!"],
    "curious": ["Ooh?", "What's that?", "Hmm?"],
    "sleepy": ["*yawn*", "So sleepy..."],
    "hello": ["Hi!", "Hello!"],
}


class Bubble:
    """A small speech bubble above the toy's head."""

    def __init__(self, canvas, scale, win_w):
        self.canvas = canvas
        self.S = scale
        self.win_w = win_w
        self.items = []
        self.until = 0.0

    def clear(self):
        for it in self.items:
            self.canvas.delete(it)
        self.items = []
        self.until = 0.0

    def say(self, text, seconds, head_local, facing):
        """head_local: y of the top of the head inside the window."""
        self.clear()
        S = self.S
        size = max(11, int(round(4.2 * S)))
        cx = self.win_w // 2
        top = 2 * S
        txt = self.canvas.create_text(cx, top, text=text, anchor="n",
                                      font=("Segoe UI", -size, "bold"), fill="#3a2622")
        x0, y0, x1, y1 = self.canvas.bbox(txt)
        pad_x, pad_y = 2 * S, S
        x0, x1 = x0 - pad_x, x1 + pad_x
        y0, y1 = y0 - pad_y, y1 + pad_y
        # sit just above the head: tail tip a pixel above the leaves
        dy = (head_local - 5 * S) - y1
        dy = max(dy, S - y0)
        self.canvas.move(txt, 0, dy)
        y0, y1 = y0 + dy, y1 + dy
        if x0 < 0:                       # keep it inside the window
            self.canvas.move(txt, -x0, 0)
            x1 -= x0
            x0 = 0
        if x1 > self.win_w:
            shift = x1 - self.win_w
            self.canvas.move(txt, -shift, 0)
            x0 -= shift
            x1 = self.win_w
        line = "#%02x%02x%02x" % OUTLINE
        bw = max(1, S // 2)
        # hard-edged rounded box (no anti-aliasing against the colour key)
        body = self.canvas.create_rectangle(x0 + S, y0, x1 - S, y1, fill="#fff8ec", outline="")
        side = self.canvas.create_rectangle(x0, y0 + S, x1, y1 - S, fill="#fff8ec", outline="")
        edges = [
            self.canvas.create_rectangle(x0 + S, y0 - bw, x1 - S, y0, fill=line, outline=""),
            self.canvas.create_rectangle(x0 + S, y1, x1 - S, y1 + bw, fill=line, outline=""),
            self.canvas.create_rectangle(x0 - bw, y0 + S, x0, y1 - S, fill=line, outline=""),
            self.canvas.create_rectangle(x1, y0 + S, x1 + bw, y1 - S, fill=line, outline=""),
            self.canvas.create_rectangle(x0, y0, x0 + S, y0 + S, fill=line, outline=""),
            self.canvas.create_rectangle(x1 - S, y0, x1, y0 + S, fill=line, outline=""),
            self.canvas.create_rectangle(x0, y1 - S, x0 + S, y1, fill=line, outline=""),
            self.canvas.create_rectangle(x1 - S, y1 - S, x1, y1, fill=line, outline=""),
        ]
        # little stepped tail pointing at the head
        tx = cx + facing * 3 * S
        tail = []
        for i in range(3):
            w = (3 - i) * S
            tail.append(self.canvas.create_rectangle(tx - w // 2, y1 + i * S, tx + w // 2,
                                                     y1 + (i + 1) * S, fill="#fff8ec", outline=""))
        self.canvas.tag_raise(txt)
        self.items = [body, side, *edges, *tail, txt]
        self.until = time.perf_counter() + seconds

    def update(self, now):
        if self.items and now >= self.until:
            self.clear()


class Brain:
    # ------------------------------------------------------------------ setup
    def init_brain(self):
        self.senses = Senses()
        now = time.perf_counter()
        self.boredom = 30.0
        self.social = 25.0
        self.affection = float(self.settings.affection)
        self.last_chat = 0.0
        self.said = {}
        self.turn_cool = 0.0
        self.t_context = now + 3
        self.t_save = now
        self.last_break = now
        self.last_late = 0.0
        self.last_attention = now
        self.last_near = 0.0
        self.last_curious = 0.0
        self.typing_calm_at = None

    # --------------------------------------------------------------- talking
    def chat(self, key, important=False, cooldown=90.0, seconds=2.6):
        """Say a line, unless the toy has been chatty lately."""
        if not self.settings.bubbles or self.hidden:
            return False
        now = time.perf_counter()
        gap = 2.5 if important else 25.0
        if now - self.last_chat < gap or now - self.said.get(key, -1e9) < cooldown:
            return False
        if not important and self.senses.typing:
            return False                 # don't distract while you type
        self.last_chat = now
        self.said[key] = now
        self.bubble.say(random.choice(LINES[key]), seconds, self.win_h - self.body_h, self.facing)
        return True

    # ------------------------------------------------------------------ mood
    def mood(self):
        if self.state in ("sleep", "sleep_in"):
            return "sleeping"
        if self.energy < 25:
            return "sleepy"
        if self.senses.music:
            return "dancing"
        if self.boredom > 70:
            return "bored"
        if self.social > 80:
            return "lonely"
        if self.affection > 70:
            return "very happy"
        if self.affection > 40:
            return "happy"
        return "content"

    @property
    def interruptible(self):
        return (not self.airborne and not self.dragging
                and self.state in ("idle", "walk", "run", "sit", "watch", "approach",
                                   "investigate", "play", "stretch", "happy", "giggle"))

    @property
    def night(self):
        h = self.senses.hour
        return h >= 23 or h < 5

    # ------------------------------------------------------------ every tick
    def update_brain(self, now, dt):
        s = self.senses
        st = self.state
        S = self.S

        # needs drift
        if st in ("play", "chase", "dance", "happy", "giggle", "climb", "investigate", "approach"):
            self.boredom = max(0.0, self.boredom - dt * 4)
        elif st not in ("sleep", "sleep_in"):
            self.boredom = min(100.0, self.boredom + dt * (0.15 if s.typing else 0.35))
        if s.user_idle < 60 and st not in ("sleep", "sleep_in"):
            self.social = min(100.0, self.social + dt * 0.07)
        self.affection = max(10.0, self.affection - dt * 0.002)

        # look at the cursor (or what you're working on) while resting
        if st in ("idle", "sit", "watch") and not self.airborne and now > self.turn_cool:
            cx = s.cursor[0]
            if abs(cx - self.x) > 30 * S:
                want = 1 if cx > self.x else -1
                if want != self.facing:
                    self.facing = want
                    self.turn_cool = now + random.uniform(1.0, 2.0)

        if not self.dragging:
            for name, data in s.take_events():
                self.react(name, data, now)
        else:
            s.take_events()

        # typing: settle down quietly instead of running around
        if s.typing and st in ("idle", "walk", "run", "play", "investigate") and not self.airborne:
            if self.typing_calm_at is None:
                self.typing_calm_at = now + random.uniform(1.5, 4.0)
            elif now >= self.typing_calm_at:
                self.typing_calm_at = None
                self.set_state("watch", dur=random.uniform(40, 90))
        elif not s.typing:
            self.typing_calm_at = None

        if now >= self.t_context:
            self.t_context = now + 1.0
            self.context_checks(now)
        if now - self.t_save > 120:
            self.t_save = now
            self.settings.affection = round(self.affection, 1)
            self.settings.save()

    def react(self, name, data, now):
        S = self.S
        s = self.senses
        st = self.state
        sleeping = st in ("sleep", "sleep_in")
        if name == "shake":
            near = abs(data["x"] - self.x) < 600 * S / 3
            if sleeping:
                if near and abs(data["y"] - self.y) < 300 * S / 3:
                    self.mark("exclaim")
                    self.chat("woken", important=True)
                    self.wake()
            elif self.settings.chase and self.interruptible and self.energy > 15 and near:
                self.chat("chase", important=True, cooldown=30)
                self.start_chase()
        elif name == "click":
            if sleeping or not self.interruptible:
                return
            dx = data["x"] - self.x
            if abs(dx) < 900 * S / 3 and st in ("idle", "sit", "watch"):
                self.facing = 1 if dx > 0 else -1
                self.turn_cool = now + 1.5
            close = abs(dx) < 70 * S / 3 and 0 < self.y - data["y"] < 120 * S / 3
            if close and not s.typing and now - self.last_curious > 20:
                self.last_curious = now
                self.mark("question")
        elif name == "focus":
            if sleeping or not self.interruptible or s.typing:
                return
            r = data["rect"]
            mid = (r[0] + r[2]) / 2
            self.facing = 1 if mid > self.x else -1
            self.turn_cool = now + 2
            if (self.boredom > 35 and random.random() < 0.4 and r[1] > self.monitor[1][1] + 24
                    and st in ("idle", "sit", "walk")):
                self.chat("curious", cooldown=60)
                self.set_state("investigate", dur=10, tx=mid, hwnd=data["hwnd"])
        elif name == "typing_stopped":
            if data["lasted"] > 90 and self.interruptible and random.random() < 0.5:
                self.chat("cheer", cooldown=600)
                self.jump(height=12 * S, vx=0, then="happy")
        elif name == "music_start":
            if not sleeping and self.interruptible and not s.typing:
                self.chat("music", cooldown=300)
                self.set_state("dance")
        elif name == "music_stop":
            if st == "dance":
                self.set_state("idle", dur=random.uniform(1, 2))
        elif name == "beat":
            if st == "dance" and self.state_t > 0.5:
                if random.random() < 0.45:
                    self.airborne = True
                    self.vy = -((2 * self.G * random.uniform(4, 9) * S) ** 0.5)
                    self.vx = 0.0
                    self.set_state("jump", then="dance")
                else:
                    self.facing *= -1
                    self.play("happy" if self.anim != "happy" else "play")
        elif name == "plugged_in":
            self.chat("plugged", important=True, cooldown=30)
            if self.interruptible:
                self.hearts(2)
                self.jump(height=14 * S, vx=0, then="happy")
        elif name == "battery_low":
            self.energy = min(self.energy, 30.0)
            self.chat("battery_low", important=True, cooldown=600)

    def context_checks(self, now):
        """Slower checks: time of day, breaks, loneliness, cursor resting nearby."""
        s = self.senses
        S = self.S
        st = self.state
        if self.dragging or self.airborne:
            return
        # good morning, once a day, the first time you're around
        today = time.strftime("%Y-%m-%d")
        if (5 <= s.hour < 12 and self.settings.greeted_day != today and s.user_idle < 5
                and self.interruptible):
            self.settings.greeted_day = today
            self.settings.save()
            if self.chat("morning", important=True):
                self.hearts(2)
                self.set_state("happy", dur=1.5)
                return
        # long work stretch: suggest a break when you pause typing
        if (self.settings.breaks and s.active_streak > 50 * 60 and now - self.last_break > 50 * 60
                and not s.typing and s.typing_quiet > 3 and self.interruptible):
            self.last_break = now
            s.active_streak = 0.0
            self.chat("break", important=True, cooldown=0, seconds=4.0)
            self.set_state("stretch")
            return
        # late at night
        if self.night and now - self.last_late > 90 * 60 and self.interruptible and not s.typing:
            self.last_late = now
            self.chat("late", important=True, cooldown=0)
            self.set_state("stretch")
            return
        # cursor resting right next to the toy: it notices and smiles
        cx, cy = s.cursor
        if (st in ("idle", "sit", "watch") and s.cursor_still > 2.0 and now - self.last_near > 40
                and abs(cx - self.x) < 160 * S / 3 and 0 < self.y - cy < 200 * S / 3):
            self.last_near = now
            self.social = max(0.0, self.social - 5)
            if self.affection > 35:
                self.spawn("heart_s", self.x, self.y - self.body_h - 2 * S, vy=-16 * S, life=1.0,
                           wobble=3 * S)
        # lonely and you're around (but not busy typing): come say hi
        if (self.social > 85 and s.user_idle < 20 and not s.typing and st in ("idle", "sit")
                and now - self.last_attention > 15 * 60 and self.ground is not None):
            self.last_attention = now
            self.social -= 30
            self.chat("attention", important=True, cooldown=0)
            self.set_state("approach", dur=12)

    # -------------------------------------------------------------- deciding
    def choose_next(self):
        """Pick the next activity from needs and what you are doing."""
        S = self.S
        s = self.senses
        e = self.energy
        on_floor = self.on_floor
        if (e < 18 or s.user_idle > 150) and not on_floor:
            self.set_state("walk_off")
            return
        if on_floor and (e < 15 or (s.user_idle > 150 and random.random() < 0.7)):
            self.sleep_for_user = s.user_idle > 150
            if e < 15:
                self.chat("sleepy", cooldown=600)
            self.set_state("sit", dur=random.uniform(1.0, 2.0), then="sleep")
            return
        if s.music and e > 15:
            self.set_state("dance")
            return

        b, so = self.boredom, self.social
        tired = max(0.0, (60 - e) / 20)
        if s.typing:
            opts = [("watch", 5.0), ("idle", 2.0), ("stroll", 1.0)]
            if on_floor and e < 35:
                opts.append(("sleep", 2.0))
        else:
            opts = [("idle", 2.0), ("walk", 2.0 + b / 50), ("sit", 1.0 + (1.5 if e < 45 else 0)),
                    ("hop", 0.4), ("stretch", 0.3 + (0.8 if self.data.get("sat_long") else 0))]
            if e > 40:
                opts.append(("run", 0.4 + b / 70))
            if e > 30:
                opts.append(("play", b / 35))
            if so > 50 and s.user_idle < 30:
                opts.append(("approach", so / 40))
            if (self.settings.chase and e > 45 and b > 55 and self.affection > 40
                    and s.user_idle < 10):
                opts.append(("chase", 0.4))
            if on_floor:
                opts.append(("sleep", tired * tired * 0.8 + (1.5 if self.night else 0)))
                if self.climb_target() is not None:
                    opts.append(("climb", 0.3 + b / 50))
            else:
                opts.append(("walk_off", 0.4 + (1.0 if b > 70 else 0)))
        total = sum(wt for _, wt in opts)
        r = random.uniform(0, total)
        name = opts[-1][0]
        for n, wt in opts:
            r -= wt
            if r <= 0:
                name = n
                break

        if name == "idle":
            self.set_state("idle", dur=random.uniform(2.0, 5.0))
        elif name in ("walk", "stroll"):
            far = 400 if name == "walk" else 150
            self.set_state("walk", dur=random.uniform(4, 9), target=self.pick_target(80, far))
        elif name == "run":
            self.set_state("run", dur=random.uniform(2, 4), target=self.pick_target(250, 900))
        elif name == "sit":
            self.set_state("sit", dur=random.uniform(4, 10))
        elif name == "watch":
            self.set_state("watch", dur=random.uniform(30, 70))
        elif name == "hop":
            self.jump(height=random.uniform(10, 24) * S, vx=self.facing * random.uniform(15, 40) * S)
        elif name == "stretch":
            self.set_state("stretch")
        elif name == "play":
            if b > 80:
                self.chat("bored", cooldown=300)
            self.set_state("play", dur=random.uniform(2, 4))
        elif name == "approach":
            self.set_state("approach", dur=10)
        elif name == "chase":
            self.chat("chase", cooldown=120)
            self.start_chase()
        elif name == "sleep":
            if self.night:
                self.chat("sleepy", cooldown=600)
            self.set_state("sit", dur=random.uniform(1.0, 2.0), then="sleep")
        elif name == "climb":
            self.set_state("climb", target=self.climb_target(), dur=12)
        elif name == "walk_off":
            self.set_state("walk_off")

    # ------------------------------------------------------- smart states
    def update_smart(self, st, now, dt, done):
        S = self.S
        s = self.senses
        if st == "watch":
            # sit and quietly keep you company while you work
            self.ease_vx(0, dt)
            if self.anim == "sit_down" and self.anim_done:
                self.play("sit")
            if (not s.typing and s.typing_quiet > 6) or done:
                self.set_state("idle", dur=random.uniform(0.8, 2.0))

        elif st == "approach":
            cx = s.cursor[0]
            side = 1 if self.x > cx else -1
            tx = cx + side * 70 * S / 3
            lo, hi = self.ground[1] + self.half_w, self.ground[2] - self.half_w
            tx = min(max(tx, lo), hi)
            dx = tx - self.x
            if abs(dx) > 4 * S:
                self.facing = 1 if dx > 0 else -1
                speed = self.walk_speed * (2.2 if abs(dx) > 200 * S / 3 else 1.4)
                self.ease_vx(self.facing * speed, dt)
                self.x += self.vx * dt
                self.play("run" if abs(dx) > 200 * S / 3 else "walk", restart=False)
                if self.clamp_x():
                    self.set_state("sit", dur=random.uniform(3, 6))
            else:
                self.facing = 1 if cx > self.x else -1
                if self.affection > 40:
                    self.hearts(1)
                self.set_state("sit", dur=random.uniform(4, 8))
                return
            if done:
                self.set_state("idle", dur=1.5)

        elif st == "investigate":
            tx = self.data["tx"]
            lo, hi = self.ground[1] + self.half_w, self.ground[2] - self.half_w
            tx = min(max(tx, lo), hi)
            dx = tx - self.x
            if abs(dx) > 6 * S:
                self.facing = 1 if dx > 0 else -1
                self.ease_vx(self.facing * self.walk_speed * 1.6, dt)
                self.x += self.vx * dt
                if self.clamp_x():
                    dx = 0
            if abs(dx) <= 6 * S or done:
                # arrived: hop onto that window if its top edge is in reach
                target = self.climb_target(prefer=self.data.get("hwnd"))
                if target is not None and target[1][3] == self.data.get("hwnd"):
                    self.set_state("climb", target=target, dur=8)
                else:
                    self.mark("question")
                    self.set_state("sit", dur=random.uniform(2, 4))

        elif st == "dance":
            self.ease_vx(0, dt)
            if self.anim not in ("happy", "play"):
                self.play("happy")
            if random.random() < dt * (0.8 + s.audio_level * 4):
                self.spawn("note", self.x + random.uniform(-10, 10) * S, self.y - self.body_h,
                           vx=random.uniform(-10, 10) * S, vy=-24 * S, life=1.1, wobble=4 * S)
            if not s.music or s.typing or self.energy < 10:
                self.set_state("idle", dur=random.uniform(1, 2))
