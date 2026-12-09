"""Weighted, context-filtered dialogue with stable IDs and bounded histories.

Lines live in assets/companion/dialogue.json (a plain string, or an object
overriding any `Line` field). Per-category settings live in categories.json:
bubble kind, cooldown, chance of speaking, and whether the category is an
unprompted ("ambient") remark that shares the hourly chatter budget.

Selection, in order:
  1. the category must be off cooldown, pass its chance roll (silence is a
     valid answer) and, if ambient, fit within the hourly budget;
  2. lines are filtered by state, emotion, energy, affection, hour and
     interaction count, and each line's own cooldown;
  3. lines not shown recently are preferred; the history covers the whole
     library, so a line returns only after the rest of its category was used;
  4. a weighted draw among what is left.
"""
import json
from collections import deque
from dataclasses import dataclass

from .companion import DATA

HISTORY = 700                  # more than the library holds: every line cycles before repeating
AMBIENT_PER_HOUR = 6           # unprompted remarks an hour at dialogue frequency 1.0


@dataclass(frozen=True)
class Line:
    id: str
    category: str
    text: str
    kind: str = "speech"
    states: tuple = ()
    emotions: tuple = ()
    energy: tuple = (0, 100)
    affection: tuple = (0, 100)
    hours: tuple = ()
    interactions: int = 0
    priority: int = 1
    weight: float = 1.
    cooldown: float = 90.
    rarity: float = 1.
    duration: float = 0.
    interrupt: bool = False


def categories():
    raw = json.loads((DATA / "categories.json").read_text(encoding="utf8"))
    base = raw.get("_defaults", {})
    return {k: dict(base, **v) for k, v in raw.items() if not k.startswith("_")}, base


CATEGORIES, CATEGORY_DEFAULTS = categories()


def category(key):
    return CATEGORIES.get(key, CATEGORY_DEFAULTS)


def library():
    result = {}
    for key, rows in json.loads((DATA / "dialogue.json").read_text(encoding="utf8")).items():
        cat = category(key)
        lines = []
        for i, raw in enumerate(rows):
            meta = dict(id=f"{key}.{i + 1}", category=key, kind=cat.get("kind", "speech"),
                        priority=cat.get("priority", 1), interrupt=cat.get("interrupt", False))
            if isinstance(raw, str):
                meta["text"] = raw
            else:
                meta.update(raw)
            for k in ("states", "emotions", "energy", "affection", "hours"):
                if isinstance(meta.get(k), list):
                    meta[k] = tuple(meta[k])
            lines.append(Line(**meta))
        result[key] = tuple(lines)
    return result


LIBRARY = library()


class Dialogue:
    def __init__(self, rng):
        self.rng = rng
        self.enabled = True
        self.text = None
        self.kind = "speech"
        self.serial = 0
        self.last = -1e9
        self.until = 0
        self.said = {}
        self.used = {}
        self.recent = deque(maxlen=HISTORY)
        self.ambient = deque(maxlen=64)          # times of recent unprompted remarks
        self.category = ""
        self.priority = 0
        self.silenced = 0                         # how often silence was chosen (diagnostics)

    def say(self, key, now, important=False, cooldown=60., seconds=2.6, muted=False, pet=None):
        if not self.enabled or muted or key not in LIBRARY:
            return False
        mind = pet.mind if pet else None
        st = pet.machine.state if pet else ""
        if st == "sleeping" and key not in ("sleep", "sleepy", "woken", "hey"):   # a fall wakes it
            return False
        frequency = mind.knob("dialogue_frequency") if mind else 1
        if not frequency:
            return False
        cat = category(key)
        history = mind.memory.lines if mind and pet.settings.adaptation else self.recent
        gap = (2.5 if important else 25) / frequency
        if mind and pet.settings.adaptation:
            gap *= 1 + min(4, mind.memory.counts["dismiss." + key]) * .6
        rest = max(cooldown, cat.get("cooldown", 60)) / max(.5, frequency)
        if now - self.last < gap or now - self.said.get(key, -1e9) < rest:
            return False
        if cat.get("ambient") and not important:
            while self.ambient and now - self.ambient[0] > 3600:
                self.ambient.popleft()
            if len(self.ambient) >= AMBIENT_PER_HOUR * frequency:
                return False
        pool = []
        for line in LIBRARY[key]:
            if self.text and now < self.until and not (line.interrupt and line.priority > self.priority):
                continue
            if now - self.used.get(line.id, -1e9) < line.cooldown:
                continue
            if pet:
                p = pet.pers.p
                if (line.states and st not in line.states
                        or line.emotions and mind.emotion not in line.emotions
                        or line.hours and pet.p.hour not in line.hours
                        or not line.energy[0] <= p.energy <= line.energy[1]
                        or not line.affection[0] <= p.affection <= line.affection[1]
                        or sum(pet.counters.values()) < line.interactions):
                    continue
            pool.append(line)
        if not pool:
            return False
        # Silence is a natural answer too: roll after eligibility, so a refused
        # category does not burn its cooldown.
        if self.rng.random() > cat.get("chance", 1.0):
            self.said[key] = now - rest / 2          # try again a little sooner
            self.silenced += 1
            return False
        # Prefer unseen lines; then draw from the oldest eligible third.
        order = {value: i for i, value in enumerate(history)}
        fresh = [line for line in pool if line.id not in order]
        pool = fresh or sorted(pool, key=lambda line: order[line.id])[:max(1, len(pool) // 3)]
        line = self.rng.choices(pool, [line.weight * line.rarity * (1 + .3 * bool(line.emotions))
                                       for line in pool])[0]
        self.used[line.id] = self.said[key] = self.last = now
        if line.id in history:
            history.remove(line.id)
        history.append(line.id)
        if cat.get("ambient") and not important:
            self.ambient.append(now)
        self.category, self.priority, self.kind = key, line.priority, line.kind
        self.text = line.text
        duration = line.duration or max(seconds, 1.5 + len(line.text) / 16)
        self.until = now + duration * (pet.settings.bubble_duration if pet else 1)
        self.serial += 1
        return True

    def clear(self):
        if self.text:
            self.text = None
            self.serial += 1

    def update(self, now):
        if self.text and now >= self.until:
            self.clear()
