"""Character state between runs: personality, where it stood, small memories."""
import os
import time

from .. import config
from ..personality.attributes import Personality
from .store import JsonStore


class CharacterState:
    def __init__(self, path=None):
        self.store = JsonStore(path or os.path.join(config.data_dir(), "state.json"))
        self.personality = Personality()
        self.monitor_index = None     # which monitor it was on
        self.x_frac = None            # horizontal position on that monitor's work area, 0..1
        self.last_seen = None         # wall-clock time of the last save
        self.greeted_day = ""
        self.memory = {}
        self.counters = {"pets": 0, "plays": 0, "clicks": 0}

    @property
    def exists(self):
        return os.path.exists(self.store.path)

    def adopt_legacy(self, legacy):
        """Take over what version 1 kept in its settings file."""
        aff = legacy.get("affection")
        if isinstance(aff, (int, float)) and not isinstance(aff, bool) and aff == aff:
            self.personality.affection = aff
            self.personality.clamp()
        gd = legacy.get("greeted_day")
        if isinstance(gd, str):
            self.greeted_day = gd

    def load(self):
        data = self.store.load()
        self.memory = data.get("memory", {})
        self.personality = Personality.from_dict(data.get("personality"))
        mi = data.get("monitor_index")
        self.monitor_index = mi if isinstance(mi, int) and 0 <= mi < 16 else None
        xf = data.get("x_frac")
        self.x_frac = float(xf) if isinstance(xf, (int, float)) and 0.0 <= xf <= 1.0 else None
        ls = data.get("last_seen")
        self.last_seen = float(ls) if isinstance(ls, (int, float)) and ls > 0 else None
        gd = data.get("greeted_day")
        self.greeted_day = gd if isinstance(gd, str) else ""
        counters = data.get("counters")
        if isinstance(counters, dict):
            for k in self.counters:
                v = counters.get(k)
                if isinstance(v, int) and v >= 0:
                    self.counters[k] = v
        return self

    def seconds_away(self, now=None):
        if self.last_seen is None:
            return 0.0
        return max(0.0, (now or time.time()) - self.last_seen)

    def save(self):
        self.last_seen = time.time()
        return self.store.save({
            "personality": self.personality.to_dict(),
            "memory": self.memory,
            "monitor_index": self.monitor_index,
            "x_frac": self.x_frac,
            "last_seen": self.last_seen,
            "greeted_day": self.greeted_day,
            "counters": self.counters,
        })
