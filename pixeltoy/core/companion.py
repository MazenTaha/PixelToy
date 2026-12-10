"""Short expressive performances played over a safe, stationary state."""
import json
from collections import Counter, deque
from datetime import datetime
from pathlib import Path

from .. import config
from ..animation.definitions import F

DATA = Path(config.ASSETS) / "companion"
with (DATA / "sequences.json").open(encoding="utf8") as f:
    ROUTINES = json.load(f)
with (DATA / "pools.json").open(encoding="utf8") as f:
    POOLS = {k: v for k, v in json.load(f).items() if not k.startswith("_")}

with (DATA / "calendar.json").open(encoding="utf8") as f:
    CALENDAR = json.load(f)
LINE_HISTORY = 700          # dialogue IDs remembered: more than the library holds
ACTION_HISTORY = 64         # routines remembered for repetition avoidance

# Each pose specifies an original sheet frame, seconds and reversible pixel transforms.
POSES = {
    "inhale": F("idle_2", .32, squash=-1), "exhale": F("idle_5", .36, squash=1),
    "still": F("idle_0", .36), "left": F("idle_0", .32, face_x=-1),
    "right": F("idle_0", .32, face_x=1), "up": F("idle_1", .34, face_y=-1),
    "down": F("idle_2", .28, tilt=1, squash=1), "leaf": F("idle_4", .23, leaf=2),
    "settle": F("idle_6", .28), "blink": F("blink_2", .14),
    "tilt": F("idle_2", .34, tilt=2), "lean": F("idle_3", .36, tilt=-2),
    "wait": F("idle_7", .54), "sit": F("sit_2", .32), "tuck": F("sit_3", .38),
    "rest": F("sit_3", .56, leaf=-1), "rock": F("idle_4", .26, tilt=-1),
    "slow": F("blink_1", .36), "shut": F("blink_2", .42), "tap": F("play_2", .23),
    "switch": F("play_4", .24), "reach": F("stretch_3", .45), "fold": F("stretch_2", .32),
    "smile": F("play_7", .34), "grin": F("play_6", .26), "tall": F("idle_1", .26, squash=-1),
    "dip": F("jump_0", .21, squash=1), "pivot": F("idle_4", .21, flip=True),
    "swish": F("idle_1", .20, leaf=-2), "back": F("idle_2", .21, tilt=-2, face_x=-1),
    "nod": F("idle_3", .22, squash=1),
    # seated details: the sitting frames with the same reversible transforms
    "sit_left": F("sit_3", .36, face_x=-1), "sit_right": F("sit_3", .36, face_x=1),
    "sit_leaf": F("sit_3", .24, leaf=2), "sit_swish": F("sit_2", .22, leaf=-2),
    "sit_sway": F("sit_3", .32, tilt=1), "sit_lean": F("sit_3", .32, tilt=-1),
}
# Conditional steps choose between two existing poses at entry to a routine.
BRANCHES = {"rest_if_tired": ("tuck", "still"), "look_at_cursor": ("left", "right")}

SEATED_FRAMES = ("sit_",)


def seated(step):
    """Whether a pose shows the toy sitting (feet forward, pot lowered)."""
    return POSES[step].key.startswith(SEATED_FRAMES)


def resolve_step(step, pet):
    if step == "rest_if_tired":
        return BRANCHES[step][0 if pet.pers.p.energy < 40 else 1]
    if step == "look_at_cursor":
        return BRANCHES[step][0 if (pet.p.cursor[0]-pet.body.x)*pet.facing < 0 else 1]
    return step

SAFE = {"idle", "sitting", "happy", "petted", "curious", "playing"}
# Emotional bubbles: a symbol instead of words, for moments that need no sentence.
SYMBOLS = {"watch": "?", "startle": "!", "confused": "?!", "long_pet": "♥",
           "sleepy": "…", "shy": "…", "proud": "!"}
EMOTIONS = ("calm", "happy", "excited", "curious", "playful", "affectionate", "relaxed",
            "sleepy", "surprised", "confused", "mildly annoyed", "bored", "proud", "shy")
PRESETS = {"quiet": (.45, .38, .55, .65, .65, .35),
           "balanced": (1, 1, 1, 1, 1, 1), "playful": (1.4, 1.4, 1.5, 1.3, 1.3, 1.4)}
KNOBS = ("dialogue_frequency", "roaming", "playfulness", "interest", "expression", "rarity")


class Memory:
    def __init__(self):
        self.counts = Counter()
        self.actions = deque(maxlen=ACTION_HISTORY)
        self.lines = deque(maxlen=LINE_HISTORY)
        self.calendar = deque(maxlen=16)

    def note(self, key):
        self.counts[key] = min(10000, self.counts[key] + 1)

    def export(self):
        return dict(counts=dict(self.counts), actions=list(self.actions),
                    lines=list(self.lines), calendar=list(self.calendar))

    def restore(self, data):
        self.__init__()
        if not isinstance(data, dict):
            return
        for attr in ("actions", "lines", "calendar"):
            values = data.get(attr)
            if isinstance(values, list):
                store = getattr(self, attr)
                store.extend(v for v in values[-store.maxlen:] if isinstance(v, str) and len(v) < 100)
        counts = data.get("counts")
        if isinstance(counts, dict):
            self.counts.update({k: min(v, 10000) for k,v in list(counts.items())[:512]
                                if isinstance(k,str) and len(k)<100 and type(v) is int and v>0})


class Companion:
    def __init__(self, pet):
        self.pet = pet
        self.memory = Memory()
        self.levels = dict.fromkeys(EMOTIONS, 0.)
        self.levels["calm"] = .4
        self.emotion = "calm"
        self.reaction = ""
        self.recent = deque(maxlen=ACTION_HISTORY)
        self.last_click = self.last_stroke = -1e9
        self.clicks = self.strokes = 0
        self.next_detail = pet.now + 2
        self.rare_after = pet.now + 180
        self.next_feeling = pet.now
        self.sequence = None
        self.last_sequence = ""
        self.last_greeting = ""
        self.last_combo = -1e9
        self.lift_origin = None
        self.carried = False            # held since it last stood on the ground
        self.after_landing = None       # routine to play once it is standing again

    def knob(self, key):
        s = self.pet.settings
        if s.companion_preset == "custom":
            return s.get(key)
        return PRESETS[s.companion_preset][KNOBS.index(key)]

    def remember(self, key):
        if self.pet.settings.adaptation:
            self.memory.note(key)

    def feel(self, emotion, amount=.75):
        self.remember("reaction."+emotion)
        self.levels[emotion] = min(2., self.levels[emotion]+amount*self.knob("expression"))
        self.reaction = emotion

    def tick(self):
        p = self.pet
        if p.now < self.next_feeling:
            return
        self.next_feeling = p.now + 1
        hour = p.p.hour if p.settings.time_behaviors else 14
        energy = p.pers.p.energy
        quiet = p.now-p.behaviors.last_interaction
        target = "sleepy" if energy<30 or hour<5 or hour>=23 else (
            "relaxed" if hour>=18 or p.seated else "bored" if quiet>90 else
            "curious" if hour<12 and p.pers.p.curiosity>50 else "calm")
        for e, strength in self.levels.items():
            self.levels[e] = strength*.92 + (.045 if e==target else 0)
        best = max(self.levels, key=self.levels.get)
        if self.levels[best] > self.levels[self.emotion]+.04:
            self.emotion = best
        if p.settings.focus_mode or p.p.typing or p.p.fullscreen:
            self.sequence = None
            if p.speech.kind!="status" or p.speech.category!="focus" or not p.settings.focus_mode:
                p.speech.clear()
            return
        if p.games.key:
            return
        if p.settings.time_behaviors and p.now>=self.next_detail and p.machine.state in SAFE:
            day = datetime.fromtimestamp(p.p.wall)
            stamp = day.date().isoformat()
            if stamp != self.last_greeting and stamp not in self.memory.calendar:
                key = self.occasion(day, hour)
                if p.say(key, important=key not in ("morning", "afternoon", "evening", "late")):
                    self.last_greeting = stamp
                    if p.settings.adaptation:
                        self.memory.calendar.append(stamp)
                        self.memory.note("days")
        if p.now < self.next_detail or p.machine.state not in {"idle","sitting"} or not p.settings.autonomous:
            return
        # Calm or sleepy: fewer little performances; excited or playful: more.
        pace = {"excited": .7, "playful": .8, "curious": .9, "relaxed": 1.3,
                "sleepy": 1.5, "bored": 1.1}.get(self.emotion, 1.0)
        self.next_detail = p.now + p.rng.uniform(9, 20) * pace / max(.35, self.knob("expression"))
        x0,_,x1,_ = p.bounds
        at_edge = min(p.body.x-x0,x1-p.body.x)<20*p.scale
        key = ("edge" if at_edge else "sleepy" if self.emotion=="sleepy" else
               "relax" if p.seated else "bored" if quiet>90 else
               "look" if p.p.cursor_speed>20 else "idle")
        if p.now>self.rare_after and p.rng.random()<.025*self.knob("rarity"):
            key = "rare"
            self.rare_after = p.now + 600
        self.perform(key)
        if key=="rare":
            self.feel("playful")
        if key=="rare" or p.rng.random()<(.5 if key=="edge" else .14):   # the edge is worth a word
            roll = p.rng.random()
            p.say({"idle": "pun" if roll < .3 else "thought", "look": "curious",
                   "relax": "pun" if roll < .15 else "relax",
                   "bored": "pun" if roll < .4 else "bored"}.get(key, key))

    def perform(self, key):
        p = self.pet
        if p.machine.state not in SAFE or not p.body.grounded or p.settings.focus_mode or p.p.typing or p.p.fullscreen:
            return
        choice = self.pick(key)
        if choice is None:
            return False
        name, steps = choice
        self.last_sequence = name
        p.bus.publish("routine", p.now, routine=name, context=key)
        self.recent.append(name)
        if p.settings.adaptation:
            self.memory.actions.append(name)
        self.sequence = (p.machine.state, steps, p.now)
        mark = SYMBOLS.get(key)
        if mark:
            self.symbol(mark)
        self.next_detail = max(self.next_detail,p.now+3)
        return True

    def pick(self, key):
        """Least-recently-used routine from the situation's pool, in the right posture."""
        p = self.pet
        sitting = bool(p.seated)
        history = list(self.memory.actions if p.settings.adaptation else self.recent)
        last_seen = {n: i for i, n in enumerate(history)}
        names, weights, plans = [], [], []
        for group, gw in POOLS.get(key, {key: 1}).items():
            for name, raw in ROUTINES.get(group, {}).items():
                steps = tuple(resolve_step(st, p) for st in raw)
                # never pop between sitting and standing: match the current
                # posture at the end, and at the start unless sitting down now
                if seated(steps[-1]) != sitting:
                    continue
                if seated(steps[0]) != sitting and key != "settle":
                    continue
                if name == self.last_sequence:
                    continue
                age = len(history) - last_seen[name] if name in last_seen else ACTION_HISTORY * 2
                w = gw * min(1.0, age / 24) ** 2          # recently played: much less likely
                if w > 0:
                    names.append(name)
                    weights.append(w)
                    plans.append(steps)
        if not names:
            return None
        i = p.rng.choices(range(len(names)), weights)[0]
        return names[i], plans[i]

    def symbol(self, symbol):
        p=self.pet
        if (not p.settings.focus_mode and not p.p.typing and not p.p.fullscreen
                and p.machine.state!="sleeping" and p.settings.speech and not p.speech.text
                and p.now-p.speech.last>12):
            p.speech.text=symbol
            p.speech.kind="emotion"
            p.speech.category="expression"
            p.speech.priority=0
            p.speech.last=p.now
            p.speech.until=p.now+1.2*p.settings.bubble_duration
            p.speech.serial+=1

    def pose(self):
        if self.sequence:
            p = self.pet
            state, steps, start = self.sequence
            if state==p.machine.state and p.body.grounded and not p.settings.focus_mode and not p.p.typing and not p.p.fullscreen:
                age = (p.now-start)*p.settings.animation_speed
                for step in steps:
                    f = POSES[step]
                    if age<f.dur:
                        return f
                    age -= f.dur
            self.sequence = None
        return None

    def transition(self, prev, state, layer, reason):
        p = self.pet
        self.sequence = None
        if reason=="resume":
            return
        self.remember("state."+state)
        if state=="sitting":
            x0,_,x1,_=p.bounds
            self.remember("seat."+str(min(3,max(0,int(4*(p.body.x-x0)/max(1,x1-x0))))))
        group = {"happy":"happy","curious":"curious","playing":"play","sitting":"settle",
                 "petted":"pet","idle":"stretch" if prev=="stretching" else None}.get(state)
        if state=="happy":
            group = ("greet" if prev=="stretching" else "excited" if self.emotion=="excited"
                     else "proud" if self.reaction=="proud" else "happy")
        if state=="happy" and reason=="after landed" and self.reaction=="happy":
            group="click"
        if state=="idle" and prev=="stretching":
            group="stretch"
        if state=="curious":
            self.feel("curious",.35)
        if state=="curious" and self.emotion=="shy":
            group="shy"
        if state=="sleeping":
            # keep the "getting sleepy" line it just said on the way down
            if not (p.speech.text and p.speech.category in ("sleepy", "sleep")):
                p.speech.clear()
            if p.machine.data.get("why")=="commanded":
                p.say("sleep",important=True)
        elif state=="happy" and p.rng.random()<.25:
            p.say("happy")
        if group:
            self.perform(group)
        if state in ("picked_up","dragged"):
            if prev not in ("picked_up","dragged"):
                self.lift_origin = p.body.x,p.body.y
                p.say("lift", important=True)
        if state in ("picked_up", "dragged"):
            self.carried = True
            self.after_landing = None
        if self.after_landing and state in SAFE:
            # waits through a dazed sit until the posture fits (shaking is done standing)
            if self.perform(self.after_landing):
                self.after_landing = None
                self.carried = False
                return
        if state in ("landing", "recovering"):
            self.react_to_landing(state, p.machine.data)
        elif state not in ("falling", "jumping", "picked_up", "dragged"):
            self.carried = False
        if state in ("walking","running") and p.rng.random()<.16 or state=="stretching" and p.rng.random()<.4:
            p.say({"walking":"walk","running":"run","stretching":"stretch"}[state])

    def occasion(self, day, hour):
        """The first remark of a new day: a birthday, a date from calendar.json,
        a round number of days together, or a time-of-day greeting."""
        p = self.pet
        md = day.strftime("%m-%d")
        if md == p.settings.birthday:
            return "birthday"
        if md in CALENDAR["dates"]:
            return CALENDAR["dates"][md]
        if p.settings.adaptation and self.memory.counts["days"] + 1 in CALENDAR["days_together"]:
            return "friendship"
        return ("morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else
                "evening" if 17 <= hour < 23 else "late")

    def react_to_landing(self, state, data):
        """Gentle placement, a hop, a drop and a hard fall each feel different."""
        p = self.pet
        height = data.get("height", 0) / p.scale        # in art pixels
        carried = self.carried
        if data.get("soft"):                           # put down gently
            self.feel("relaxed", .4)
            self.after_landing = "settle" if p.seated else "idle"
            return
        if state == "recovering":                      # a rough landing: steady, then shake off
            self.feel("surprised")
            self.after_landing = "shake"
            if not data.get("dizzy"):
                p.say("land")
            return
        if not carried and height < 30:                # its own hop: nothing to remark on
            return
        self.feel("surprised" if height > 60 else "curious", .4)
        self.after_landing = "shake"                    # shake out the leaves once standing
        if carried or height > 60:
            p.say("land")

    def score(self, name):
        p = self.pet
        attrs = p.pers.p
        moving = name in ("wander","zoomies","hop","climb","rope_climb","investigate","approach")
        v = .32*(self.knob("roaming")-1) if moving else 0
        if name in ("investigate","look_around","approach"):
            v += .18*(self.knob("interest")-1) + (.08 if self.emotion=="curious" else 0)
        if name in ("play","hop","zoomies"):
            v += .24*(self.knob("playfulness")-1) + (.12 if self.emotion in ("playful","excited","proud") else 0)
        if name in ("rest","nap","sit"):
            v += .12 if self.emotion in ("sleepy","relaxed") else 0
        if moving and p.settings.time_behaviors and (p.p.hour>=18 or p.p.hour<5):
            v -= .10
        if p.settings.adaptation:
            typical=self.memory.counts["hour."+str(p.p.hour)]
            if name=="approach" and typical>=12 and p.now-p.behaviors.last_interaction>90:
                v+=.04
            if moving and self.memory.counts["quiet."+str(p.p.hour)]>=3:
                v -= .18
            if name=="approach" and self.memory.counts["gesture.pet"]>=10 and attrs.affection>40:
                v += .06
            if name=="play" and self.memory.counts["games"]>=4:
                v += .06
        return v

