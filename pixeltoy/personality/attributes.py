"""Personality: four 0-100 attributes that change with what happens and steer behavior.

Design rules
- Every value is clamped to 0..100 after every change.
- Nothing is lost while the app is closed or while you are away: happiness and
  curiosity drift back to a friendly baseline, affection never decays, and
  energy is topped up on start (it "slept" while closed).
"""
from dataclasses import dataclass, asdict

ATTRS = ("happiness", "energy", "affection", "curiosity")

# Personality profiles (Settings > Personality).
PROFILES = {
    #             happy  curious  activity  play   chatty
    "calm":     dict(happiness=60, curiosity=40, activity=0.6, play=0.6, rest=1.4),
    "balanced": dict(happiness=65, curiosity=55, activity=1.0, play=1.0, rest=1.0),
    "playful":  dict(happiness=72, curiosity=72, activity=1.4, play=1.5, rest=0.7),
}

# Energy change per second for each kind of activity (negative = tiring).
ENERGY_RATES = {
    "sleep": +0.45,
    "rest": +0.06,        # sitting, observing, focus
    "idle": -0.01,
    "walk": -0.08,        # she walks most of the time: ~15 min from full to tired
    "climb": -0.3,
    "run": -0.22,
    "play": -0.18,
    "dance": -0.15,
    "carried": 0.0,
}

# Instant changes from events: (happiness, affection, curiosity, energy)
EVENT_EFFECTS = {
    "petted":      (+5.0, +1.2, 0.0, 0.0),
    "clicked":     (+2.0, +0.4, 0.0, 0.0),
    "played":      (+4.0, +0.8, -3.0, 0.0),
    "caught":      (+5.0, +1.0, -2.0, 0.0),
    "greeted":     (+3.0, +0.5, 0.0, 0.0),
    "followed":    (+0.5, +0.2, 0.0, 0.0),
    "hard_landing": (-2.0, 0.0, 0.0, -1.0),
    "dizzy":       (-1.0, 0.0, 0.0, -1.0),
    "novelty":     (0.0, 0.0, +6.0, 0.0),
    "investigated": (+1.0, 0.0, -10.0, 0.0),
    "looked":      (0.0, 0.0, -2.0, 0.0),
}


def clamp(v, lo=0.0, hi=100.0):
    return lo if v < lo else hi if v > hi else v


@dataclass
class Personality:
    happiness: float = 65.0
    energy: float = 80.0
    affection: float = 30.0
    curiosity: float = 55.0

    def clamp(self):
        for a in ATTRS:
            setattr(self, a, clamp(float(getattr(self, a))))
        return self

    def to_dict(self):
        return {k: round(v, 2) for k, v in asdict(self).items()}

    @classmethod
    def from_dict(cls, data):
        p = cls()
        if isinstance(data, dict):
            for a in ATTRS:
                try:
                    v = float(data.get(a, getattr(p, a)))
                    if v == v:                      # skip NaN
                        setattr(p, a, v)
                except (TypeError, ValueError):
                    pass
        return p.clamp()


class PersonalityEngine:
    def __init__(self, personality=None, profile="balanced"):
        self.p = (personality or Personality()).clamp()
        self.set_profile(profile)

    def set_profile(self, name):
        self.profile_name = name if name in PROFILES else "balanced"
        self.profile = PROFILES[self.profile_name]

    # --------------------------------------------------------------- updates
    def tick(self, dt, activity, night=False):
        """Drift over `dt` seconds while doing `activity` (a key of ENERGY_RATES)."""
        p = self.p
        rate = ENERGY_RATES.get(activity, -0.01)
        if rate > 0:
            rate *= self.profile["rest"] if activity != "sleep" else 1.0
            if night and activity == "sleep":
                rate *= 0.7                          # sleeps longer at night
        elif night:
            rate *= 1.5                              # tires faster late at night
        p.energy += rate * dt
        # happiness and curiosity relax toward the profile's baseline
        # (both directions: it never sulks for long, never stays manic)
        base_h = self.profile["happiness"]
        if p.energy < 20:
            base_h -= 10                             # a bit grumpy when exhausted
        p.happiness += (base_h - p.happiness) * min(1.0, dt * 0.004)
        p.curiosity += (self.profile["curiosity"] - p.curiosity) * min(1.0, dt * 0.01)
        p.clamp()

    def apply(self, event, scale=1.0):
        """Apply a named event (see EVENT_EFFECTS)."""
        dh, da, dc, de = EVENT_EFFECTS[event]
        p = self.p
        # affection grows more slowly the higher it already is
        da *= 1.0 - p.affection / 150.0
        p.happiness += dh * scale
        p.affection += da * scale
        p.curiosity += dc * scale
        p.energy += de * scale
        p.clamp()

    def restore_after_absence(self, seconds_away):
        """Called on start: rest while closed, never a penalty for being away."""
        p = self.p
        if seconds_away > 3600:
            p.energy = max(p.energy, 85.0)
        elif seconds_away > 300:
            p.energy = max(p.energy, min(100.0, p.energy + seconds_away * 0.02))
        p.happiness = max(p.happiness, self.profile["happiness"])
        p.clamp()

    def reset(self):
        self.p = Personality(happiness=self.profile["happiness"],
                             curiosity=self.profile["curiosity"]).clamp()

    # ----------------------------------------------------- derived influence
    def speed_factor(self):
        """Movement speed multiplier: 0.7 (exhausted) .. 1.1 (full energy)."""
        return 0.7 + 0.4 * self.p.energy / 100.0

    def excitement(self):
        """0..1: how bouncy reactions are (jump height, hearts)."""
        return clamp((self.p.happiness * 0.6 + self.p.energy * 0.4) / 100.0, 0.0, 1.0)

    def playfulness(self):
        """0..1: willingness to play."""
        if self.p.energy < 20:
            return 0.0
        v = (self.p.happiness * 0.5 + self.p.energy * 0.5) / 100.0
        return clamp(v * self.profile["play"], 0.0, 1.0)

    def sleepiness(self, night=False):
        """0..1: urge to rest."""
        v = clamp((60.0 - self.p.energy) / 60.0, 0.0, 1.0)
        if night:
            v = clamp(v + 0.25, 0.0, 1.0)
        return v

    def notice_radius(self, scale):
        """How far (screen px) it notices the cursor: curiosity and affection widen it."""
        art = 60 + 1.0 * self.p.curiosity + 0.6 * self.p.affection
        return art * scale

    def mood(self):
        """Short word for the menu / status window."""
        p = self.p
        if p.energy < 20:
            return "sleepy"
        if p.happiness > 80:
            return "overjoyed" if p.affection > 60 else "very happy"
        if p.happiness > 60:
            return "happy"
        if p.curiosity > 75:
            return "curious"
        if p.happiness > 40:
            return "content"
        return "a bit down"
