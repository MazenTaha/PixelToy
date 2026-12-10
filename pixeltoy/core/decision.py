"""Chooses what to do next.

1. `demand()` returns the highest-priority situation that *requires* a state
   (physical, user modes, environment). It is re-checked twice a second, so
   e.g. going idle while the toy is wandering makes it sit down.
2. When nothing is required and the current state has finished, a small
   utility system scores each self-initiated activity from personality and
   context. Each score is explained (shown in the debug overlay), recent
   choices are penalised so it does not repeat itself, and randomness is
   limited to a tiny jitter between near-equal options.
"""
from ..physics import collision
from .behaviors import TIRED
from .states import (AIRBORNE, CLIMBING, CURIOUS, DANCING, FALLING, FOCUS, FOLLOWING, HELD, IDLE,
                     LANDING, OBSERVING, PLAYING, RECOVERING, RUNNING, SITTING, SLEEPING,
                     STRETCHING, WAKING, WALKING)

RECONSIDER_EVERY = 0.5


class DecisionMaker:
    def __init__(self, pet):
        self.pet = pet
        self.recent = []                 # last chosen activities (novelty penalty)
        self.t_reconsider = 0.0
        self.last_scores = []
        self.cool = {}                   # activity -> earliest next time

    # ------------------------------------------------------- required states
    def demand(self):
        """(state, layer, reason, data) the situation requires, or None."""
        pet = self.pet
        st = pet.machine.state
        p = pet.p
        s = pet.settings
        if st == CLIMBING and not pet.machine.finished:
            return None                   # on the rope: she finishes the climb first
        if not pet.body.grounded and st not in AIRBORNE and st not in HELD:
            return FALLING, 2, "nothing underfoot", {}
        if st in AIRBORNE or st in HELD or st in (LANDING, RECOVERING, WAKING):
            return None
        away = pet.activity.level == "away"
        idle = pet.activity.level == "idle"
        # explicit modes (layer 4)
        if s.follow and not s.focus_mode and not away:
            return FOLLOWING, 4, "follow mode is on", {}
        if s.focus_mode and not away:
            return FOCUS, 4, "focus mode is on", {}
        # environment (layer 5)
        if away:
            if st == SLEEPING:
                return SLEEPING, 5, "you are away", {"why": "user_away"}
            return SLEEPING, 5, (f"no input for {p.idle / 60:.0f} min "
                                 f"(sleep after {s.sleep_after_min:g})"), {"why": "user_away"}
        if idle and st != SLEEPING:
            return SITTING, 5, (f"no input for {p.idle / 60:.1f} min "
                                f"(sit after {s.sit_after_min:g})"), {"why": "user_idle"}
        if p.fullscreen and s.fullscreen == "quiet" and st != SLEEPING:
            return SITTING, 5, "fullscreen app: staying quiet", {"why": "fullscreen"}
        if st == SLEEPING:
            return None
        if p.typing and s.observe_typing and st != OBSERVING:
            return OBSERVING, 5, "you are typing: keeping you company quietly", {}
        if (p.music and s.react_to_music and pet.pers.p.energy > 15 and not p.typing
                and st != DANCING):
            return DANCING, 5, "music is playing", {}
        return None

    def maybe_reconsider(self):
        pet = self.pet
        if pet.now < self.t_reconsider:
            return
        self.t_reconsider = pet.now + RECONSIDER_EVERY
        m = pet.machine
        if m.spec.transient:
            return                        # let a blink / turn finish first
        d = self.demand()
        if d is None:
            return
        name, layer, reason, data = d
        if name == m.state:
            if data:
                m.data.update(data)
            return
        if name == SITTING and m.state in (SLEEPING, FOCUS, OBSERVING, FOLLOWING):
            return                        # already resting quietly
        m.request(name, layer, reason, queue=layer <= 4, **data)

    # ---------------------------------------------------------- free choice
    def decide(self):
        pet = self.pet
        m = pet.machine
        d = self.demand()
        if d is not None:
            name, layer, reason, data = d
            if m.request(name, layer, reason, **data):
                pet.reason_detail = ""
                return
        if not pet.settings.autonomous:
            m.request(IDLE, 7, "autonomous behavior is off", dur=4.0)
            return
        choice, score, why, data = self.choose()
        state, layer = data.pop("_state"), 6
        pet.reason_detail = f"{choice} scored {score:.2f}: {why}"
        self.recent = (self.recent + [choice])[-6:]
        if state == "jump":
            m.complete("chose to hop")
            pet.behaviors.jump(data["height"], data["vx"], layer=6, reason=f"chose {choice}")
            if pet.machine.finished:
                m.request(IDLE, 7, "could not hop", dur=1.0)
            return
        if not m.request(state, layer, f"chose {choice}", **data):
            m.request(IDLE, 7, f"{choice} unavailable", dur=1.5)

    def options(self):
        """Yield (activity, score, explanation, data) for each possible activity."""
        pet = self.pet
        pp = pet.pers.p
        prof = pet.pers.profile
        p = pet.p
        S = pet.scale
        night = p.night and pet.settings.time_behaviors
        sleepy = pet.pers.sleepiness(night)
        play = pet.pers.playfulness()
        act = prof["activity"]
        on_floor = pet.on_floor
        idle_t = pet.now - pet.behaviors.last_interaction
        still_t = pet.now - pet.behaviors.last_active
        b = pet.body

        tired = pp.energy <= TIRED
        yield ("rest", 0.15 + 0.1 * prof["rest"], "baseline calm", {"_state": IDLE})
        yield ("look_around", 0.08 + pp.curiosity / 400, f"curiosity {pp.curiosity:.0f}",
               {"_state": IDLE, "look_around": True, "dur": 2.6})
        yield ("sit", 0.1 + 0.5 * sleepy, f"sleepiness {sleepy:.2f}", {"_state": SITTING})
        if on_floor and (tired or sleepy > 0.55):
            yield ("nap", (1.2 if tired else 0.2 + sleepy * 0.9) + (0.3 if night else 0.0),
                   f"energy {pp.energy:.0f}{', night' if night else ''}",
                   {"_state": SITTING, "dur": 1.5, "then_sleep": True,
                    "sleep_why": "night" if night else "tired"})
        if pet.settings.adaptation and on_floor and pp.energy<65:
            visits=[pet.mind.memory.counts["seat."+str(i)] for i in range(4)]
            tx=pet.bounds[0]+(visits.index(max(visits))+.5)*(pet.bounds[2]-pet.bounds[0])/4
            if max(visits)>=3 and abs(tx-b.x)>40*S:
                yield ("rest_spot",.42+sleepy/2,"familiar resting place",
                       {"_state":WALKING,"purpose":"rest_spot","target":tx})
        if not tired:
            # walking is what she does: other things only win now and then,
            # as each walk in a row makes the next one a little less likely
            streak = 0
            for name in reversed(self.recent):
                if name != "wander":
                    break
                streak += 1
            wander = 0.75 + 0.05 * act + min(0.2, still_t / 30) - 0.09 * streak
            tx = self._wander_target(150, 700)
            yield ("wander", wander, f"walking is her thing ({streak} walks in a row)",
                   {"_state": WALKING, "target": tx, "purpose": "wander"})
        if pp.energy > 60 and not p.typing:
            zoom = (pp.energy - 60) / 80 * act + max(0, pp.happiness - 70) / 200
            yield ("zoomies", zoom, f"energy {pp.energy:.0f}, happiness {pp.happiness:.0f}",
                   {"_state": RUNNING, "target": self._wander_target(250, 900), "purpose": "wander"})
        if play > 0.2 and not p.typing:
            yield ("play", 0.3 * play + min(0.2, still_t / 120), f"playfulness {play:.2f}",
                   {"_state": PLAYING})
        if pp.energy > 35 and not p.typing:
            yield ("hop", 0.1 + 0.15 * pet.pers.excitement(), "bouncy mood",
                   {"_state": "jump", "height": pet.rng.uniform(10, 22),
                    "vx": pet.facing * pet.rng.uniform(15, 35)})
        # come and say hi: affection-driven, rate limited, never while you type
        if (pp.affection > 35 and p.activity == "active" and not p.typing
                and pet.cursor_on_my_monitor() and pet.now > self.cool.get("approach", 0)):
            dx, _, _ = pet.cursor_rel()
            if abs(dx) > 150 * S:
                yield ("approach", pp.affection / 160 + min(0.3, idle_t / 900),
                       f"affection {pp.affection:.0f}, no attention for {idle_t:.0f}s",
                       {"_state": WALKING, "purpose": "approach", "target": p.cursor[0]})
        # a window you just switched to (curiosity), optionally climb on it
        lf = pet.behaviors.last_focus
        if lf and pet.now - lf[0] < 30 and pp.curiosity > 45 and not p.typing:
            r = lf[2]
            mid = (r[0] + r[2]) / 2
            if pet.monitor.work[0] <= mid <= pet.monitor.work[2]:
                ledge = self._ledge_of(lf[1]) if pet.settings.walk_on_windows else None
                yield ("investigate", pp.curiosity / 130, f"new window, curiosity {pp.curiosity:.0f}",
                       {"_state": WALKING, "purpose": "investigate", "target": mid, "ledge": ledge})
        if pet.settings.walk_on_windows:
            if on_floor:
                ct = self._climb_target()
                if ct is not None and pp.energy > 40:
                    yield ("climb", 0.12 + pp.curiosity / 250, "a window ledge within reach",
                           {"_state": WALKING, "purpose": "climb", "target": ct[0], "ledge": ct[1]})
            elif b.surface is not None:
                yield ("leave_ledge", 0.15 + sleepy, "wants to get down",
                       {"_state": WALKING, "purpose": "leave_ledge",
                        "target": (b.surface.x0 - 40 * S if b.x - b.surface.x0 < b.surface.x1 - b.x
                                   else b.surface.x1 + 40 * S)})
        # the corner rope: walk to the nearer corner, kick a hook up, climb
        if (pet.settings.rope_climb and on_floor and pp.energy > 45 and not p.typing
                and pet.now > self.cool.get("rope", 0)
                and b.y - pet.bounds[1] > pet.body_h * 4):
            tx, side = self.rope_corner()
            yield ("rope_climb", 0.3 + pp.curiosity / 300 + 0.2 * pet.pers.excitement(),
                   f"curiosity {pp.curiosity:.0f}: what's up in that corner?",
                   {"_state": WALKING, "purpose": "rope", "target": tx, "side": side})
        if pet.machine.time_in_state > 15 and pet.machine.state == SITTING:
            yield ("stretch", 0.4, "sat for a while", {"_state": STRETCHING})

    def choose(self):
        pet = self.pet
        scored = []
        for name, score, why, data in self.options():
            score += pet.mind.score(name)
            if name != "wander":                   # walking has its own streak rule
                score -= .035*self.recent.count(name)
                if name in self.recent[-1:]:
                    score -= 0.25                  # don't repeat the same thing
                elif name in self.recent:
                    score -= 0.1
            score += pet.rng.uniform(-0.04, 0.04)  # subtle natural variation only
            scored.append((score, name, why, data))
        scored.sort(key=lambda t: t[0], reverse=True)
        self.last_scores = [(n, round(s, 2)) for s, n, _, _ in scored[:5]]
        score, name, why, data = scored[0]
        if name == "approach":
            self.cool["approach"] = pet.now + 180
        elif name == "rope_climb":
            self.cool["rope"] = pet.now + 60      # the climb itself sets the long cooldown
        return name, score, why, data

    # -------------------------------------------------------------- helpers
    def rope_corner(self):
        """(x to walk to, side) of the nearer bottom corner of this screen."""
        pet = self.pet
        x0, _, x1, _ = pet.bounds
        side = -1 if pet.body.x - x0 < x1 - pet.body.x else 1
        inset = pet.half_w + 3 * pet.scale
        return (x0 + inset if side < 0 else x1 - inset), side

    def _wander_target(self, lo, hi):
        pet = self.pet
        S = pet.scale
        s = pet.body.surface or collision.floor_of(pet.bounds)
        x0, x1 = max(s.x0, pet.bounds[0]), min(s.x1, pet.bounds[2])
        margin = pet.half_w + 2 * S
        for _ in range(8):
            d = pet.rng.uniform(lo, hi) * S / 3 * pet.rng.choice((-1, 1))
            t = pet.body.x + d
            if x0 + margin <= t <= x1 - margin:
                return t
        # pick the roomier side
        return x0 + margin if pet.body.x - x0 > x1 - pet.body.x else x1 - margin

    def _climb_target(self):
        pet = self.pet
        S = pet.scale
        best = None
        for s in pet.surfaces:
            if s.owner is None:
                continue
            rise = pet.body.y - s.y
            if pet.body_h < rise < 120 * S and s.x1 - s.x0 > 50 * S:
                tx = min(max(pet.body.x, s.x0 + 20 * S), s.x1 - 20 * S)
                d = abs(tx - pet.body.x)
                if d < 500 * S / 3 and (best is None or d < best[0]):
                    best = (d, tx, s)
        return None if best is None else (best[1], best[2])

    def _ledge_of(self, owner):
        ct = None
        for s in self.pet.surfaces:
            if s.owner == owner and 0 < self.pet.body.y - s.y < 120 * self.pet.scale:
                ct = s
        return ct


__all__ = ["DecisionMaker", "CURIOUS"]
