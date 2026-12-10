"""What each state does: entry, per-tick update, exit, plus reactions.

Every state ends through an explicit condition (animation finished, timer,
arrival, an event) and hands control back to the decision maker, or chains
to a named follow-up state (`then`). See core/states.py for the table of
priorities, interruptibility and watchdogs.
"""
import math
import time

from ..physics import collision
from . import states as S_
from .states import (BLINKING, CLIMBING, CURIOUS, DANCING, DRAGGED, FALLING, FOCUS, FOLLOWING, HAPPY,
                     IDLE, JUMPING, LANDING, OBSERVING, PETTED, PICKED_UP, PLAYING, RECOVERING,
                     RUNNING, SITTING, SLEEPING, STRETCHING, TURNING, WAKING, WALKING,
                     AIRBORNE, HELD)

ART_HOLD_LIFT = 6          # art px the toy is lifted when picked up
ROPE_MISS = 0.35           # chance the first rope throw falls short
CLIMB_PUSH = 60.0          # art px / s she rises during each push of the climb
SLIDE_ACCEL, SLIDE_MAX = 400.0, 170.0   # sliding back down (art px / s^2, art px / s)
ROPE_EVERY = 240.0         # seconds between rope climbs
TIRED = 25.0               # energy below which she stops wandering and naps


class Behaviors:
    def __init__(self, pet):
        self.pet = pet
        m = pet.machine
        for name in S_.SPECS:
            enter = getattr(self, f"enter_{name}", None)
            if enter:
                m.enter_hooks[name] = enter
            ex = getattr(self, f"exit_{name}", None)
            if ex:
                m.exit_hooks[name] = ex
            res = getattr(self, f"resume_{name}", None)
            m.resume_hooks[name] = res or (lambda data, n=name: self._resume_anim(n))
        m.listeners.append(self._on_transition)
        self.next_blink = pet.now + 3.0
        self.turn_cool = 0.0
        self.noticed = False            # cursor currently inside the notice radius
        self.look_at = None             # (x, y, until): something to look at
        self.last_focus = None          # (time, hwnd, rect)
        self.grip = (0.0, 0.0)
        self.drag_v = (0.0, 0.0)
        self.pend = [0.0, 0.0]          # dangling pendulum angle, angular speed
        self.last_stroke = -1e9
        self.last_interaction = pet.now
        self.last_active = pet.now          # last time it moved about (walk/run/play)
        self.t_context = pet.now + 3.0
        self.last_break = pet.now
        self.last_late = -1e9
        self.other_monitor_since = None

    # ===================================================== generic plumbing
    @property
    def m(self):
        return self.pet.machine

    def _on_transition(self, prev, new, layer, reason):
        if prev in (WALKING, RUNNING, PLAYING, FOLLOWING, DANCING) or new in (WALKING, RUNNING):
            self.last_active = self.pet.now
        self.pet.bus.publish("state", self.pet.now, prev=prev, new=new, reason=reason)
        if new not in (BLINKING, TURNING, CURIOUS) and prev != new:
            self.pet.gaze = (0, 0) if new not in (IDLE, SITTING, OBSERVING, FOCUS, FOLLOWING) \
                else self.pet.gaze
        if new not in HELD:
            self.pet.dyn_fx = None

    def _resume_anim(self, name):
        anim = {SITTING: "sit", OBSERVING: "observe", FOCUS: "focus", SLEEPING: "sleep"}.get(name)
        self.pet.anim.play(anim or S_.SPECS[name].anim, force=True)

    def play(self, name, on_complete=None, restart=True, force=False, rate=1.0):
        return self.pet.anim.play(name, restart=restart, on_complete=on_complete, force=force,
                                  rate=rate)

    def chain(self, then, default_reason="done"):
        """Finish the current state and go to `then` = (state, layer, data) or decide."""
        self.m.complete(default_reason)
        if then:
            name, layer, data = then
            self.m.request(name, layer, reason=f"after {default_reason}", **data)

    def update(self, dt):
        st = self.m.state
        fn = getattr(self, f"update_{st}", None)
        if fn is not None:
            fn(dt)
        self._dangle_relax(dt)
        if self.pet.now >= self.t_context:
            self.t_context = self.pet.now + 1.0
            self.context_checks()

    # ------------------------------------------------------------- common
    def stand_still(self, dt):
        pet = self.pet
        if not self._grounded_ok():
            return False
        pet.move.stop(pet.body, dt, pet.bounds, pet.half_w)
        return True

    def _grounded_ok(self):
        """Still something underfoot? Otherwise start falling (physics layer)."""
        pet = self.pet
        b = pet.body
        if not b.grounded:
            self.m.request(FALLING, 2, "not on the ground")
            return False
        if not pet.physics.check_support(b, pet.surfaces, pet.usable):
            if b.surface is not None and b.surface.owner is not None:
                pet.say("hey", important=True, cooldown=10)
                pet.mark("exclaim")
            pet.physics.launch(b, b.vx * 0.6, 0.0)
            self.m.request(FALLING, 2, "ground disappeared")
            return False
        return True

    def attend(self, allow_turn=True, curious_ok=True):
        """Look at the cursor when it is close; turn toward it; get curious."""
        pet = self.pet
        dx, up, dist = pet.cursor_rel()
        radius = pet.pers.notice_radius(pet.scale) * (.6+.4*pet.mind.knob("interest"))
        now = pet.now
        target = None
        if self.look_at and now < self.look_at[2]:
            target = (self.look_at[0] - pet.body.x, pet.body.y - self.look_at[1])
        elif dist < radius and pet.cursor_on_my_monitor():
            target = (dx, up)
            if not self.noticed:
                self.noticed = True
                pet.bus.publish("noticed_cursor", now)
                # approaching cursor + a curious mood = curious tilt
                if (curious_ok and pet.pers.p.curiosity > 50 and pet.p.cursor_speed > 60
                        and self.m.state in (IDLE, SITTING) and not pet.settings.focus_mode):
                    self.m.request(CURIOUS, 6, "cursor approached (curiosity "
                                   f"{pet.pers.p.curiosity:.0f})")
                    if self.m.state==CURIOUS:
                        fast = pet.p.cursor_speed>200*pet.scale
                        pet.mind.feel("surprised" if fast else "curious")
                        pet.mind.perform("startle" if fast else "approach")
                    return
        elif dist > radius * 1.2:
            self.noticed = False
        if target is None:
            pet.gaze = (0, 0)
            return
        tx, tup = target
        gx = 0 if abs(tx) < pet.half_w * 0.7 else (1 if tx > 0 else -1)
        gy = -1 if tup > pet.body_h * 1.3 and abs(tx) < pet.body_h * 2 else 0
        if gx and gx != pet.facing:
            if allow_turn and now > self.turn_cool and abs(tx) > pet.half_w * 1.5:
                self.turn_cool = now + 1.5
                self.m.request(TURNING, 7, "turn toward the cursor")
                return
            gx = 0
        pet.gaze = (gx, gy)

    def blink_tick(self):
        pet = self.pet
        if pet.now >= self.next_blink and pet.anim.name in ("idle", "sit", "observe", "focus"):
            self.next_blink = pet.now + pet.rng.uniform(2.5, 6.0)      # natural variation
            if pet.anim.name == "idle":
                self.m.request(BLINKING, 7, "blink timer")

    # =============================================================== states
    # ---- idle
    def enter_idle(self, data):
        pet = self.pet
        prof = pet.pers.profile["activity"]
        data.setdefault("dur", pet.rng.uniform(2.0, 4.0) / max(0.5, prof))
        if pet.seated:
            pet.seated = False
            self.play("stand_up")
        elif data.get("look_around"):
            self.play("look_around")
        elif pet.anim.name not in ("idle", "land", "balance", "stand_up", "look_around"):
            self.play("idle")

    def update_idle(self, dt):
        if not self.stand_still(dt):
            return
        self.attend()
        self.blink_tick()
        if self.m.state == IDLE and self.m.time_in_state >= self.m.data["dur"]:
            self.m.complete("idle time over")

    # ---- blink / turn (transient: the paused state resumes afterwards)
    def enter_blinking(self, data):
        self.play("blink", on_complete=lambda: self.m.complete("blinked"), force=True)

    def enter_turning(self, data):
        def done():
            self.pet.facing *= -1
            self.m.complete("turned")
        self.play("turn", on_complete=done, force=True)

    def update_turning(self, dt):
        self.stand_still(dt)

    # ---- curious
    def enter_curious(self, data):
        pet = self.pet
        pet.seated = False
        self.play("curious")
        c = pet.pers.p.curiosity
        data.setdefault("dur", 1.8 + 3.0 * c / 100.0)
        pet.pers.apply("looked")
        if c > 70 and not data.get("hover"):
            pet.mark("question")

    def update_curious(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        self.attend(allow_turn=False, curious_ok=False)
        if self.m.state != CURIOUS:
            return
        if self.m.data.get("hover"):
            if self.m.time_in_state > 10:
                self.m.complete("hovered long enough")
            return
        _, _, dist = pet.cursor_rel()
        if self.m.time_in_state >= self.m.data["dur"] or dist > pet.pers.notice_radius(pet.scale) * 1.3:
            self.m.complete("lost interest")

    # ---- observing (keeps you company while you type)
    def enter_observing(self, data):
        pet = self.pet
        data.setdefault("dur", pet.rng.uniform(60, 150))
        if pet.seated:
            self.play("observe")
        else:
            pet.seated = True
            self.play("sit_down", on_complete=lambda: self.play("observe"))

    def update_observing(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        self.attend(allow_turn=True, curious_ok=False)
        self.blink_tick()
        if self.m.state != OBSERVING:
            return
        if (not pet.p.typing and pet.p.typing_quiet > 6) or self.m.time_in_state > self.m.data["dur"]:
            self.m.complete("you stopped typing")

    # ---- happy
    def enter_happy(self, data):
        pet = self.pet
        pet.seated = False
        self.play("excited")
        ex = pet.pers.excitement()
        data.setdefault("dur", 1.0 + 1.2 * ex)
        n = data.get("hearts", 1 + int(2 * ex + pet.pers.p.affection / 50))
        if n:
            pet.hearts(n)

    def update_happy(self, dt):
        if not self.stand_still(dt):
            return
        if self.m.time_in_state >= self.m.data["dur"]:
            self.chain(self.m.data.get("then"), "happy moment over")

    # ---- walking / running
    def enter_walking(self, data):
        self.pet.seated = False
        self.play("walk", restart=False)

    def enter_running(self, data):
        self.pet.seated = False
        self.play("run", restart=False)

    def update_walking(self, dt, run=False):
        pet = self.pet
        if not self._grounded_ok():
            return
        d = self.m.data
        purpose = d.get("purpose", "wander")
        if purpose == "approach":                  # keep updating: the cursor moves
            cx = pet.p.cursor[0]
            side = 1 if pet.body.x > cx else -1
            d["target"] = cx + side * 26 * pet.scale
        target = d.get("target", pet.body.x)
        target, _ = collision.clamp_x(target, pet.bounds, pet.half_w)
        if purpose == "leave_ledge" and pet.body.surface is not None:
            target = d["target"]                     # walk past the end of the ledge
        gait = pet.move.gait(pet.pers.speed_factor())
        tempo = {"excited":1.12,"playful":1.06,"shy":.92,"sleepy":.85}.get(pet.mind.emotion,1.)
        speed = (gait.run if run else gait.walk)*tempo
        if d.get("hurry"):
            speed *= 1.5
        arrived, wall, direction = pet.move.steer_to(pet.body, target, speed, dt, pet.bounds,
                                                     pet.half_w, 2 * pet.scale)
        if direction:
            pet.facing = direction
        ref = gait.run if run else gait.walk
        pet.anim.rate = pet.move.anim_rate(pet.body.vx, ref)
        if run and pet.rng.random() < dt * 6:
            S = pet.scale
            pet.spawn("dust_s", pet.body.x - pet.facing * 6 * S, pet.body.y - S,
                      vx=-pet.facing * 10 * S, vy=-6 * S, life=0.3)
        if purpose == "wander" and pet.pers.p.energy < TIRED - 5:
            self.m.complete("too tired to keep walking")
            return
        if wall:
            if purpose == "rope":
                self.arrive(purpose)                 # the corner is right at the edge
                return
            if purpose == "leave_ledge" and not pet.on_floor:
                # the ledge ends at the screen edge: hop off it instead
                pet.ignore_surface = (pet.body.surface.owner, pet.now + 0.6)
                pet.physics.launch(pet.body, -wall * 40 * pet.scale, -60 * pet.scale)
                self.m.request(FALLING, 2, "hopped off the ledge")
                return
            self.m.complete("reached the screen edge")
            return
        if arrived:
            self.arrive(purpose)

    def update_running(self, dt):
        self.update_walking(dt, run=True)

    def arrive(self, purpose):
        pet = self.pet
        d = self.m.data
        if purpose == "rope":
            self.chain((CLIMBING, 6, {"side": d.get("side")}), "reached the corner")
        elif purpose == "rest_spot":
            self.chain((SITTING,6,{"dur":8,"why":"favourite corner"}),"found resting spot")
        elif purpose == "approach":
            pet.facing = 1 if pet.p.cursor[0] > pet.body.x else -1
            if pet.pers.p.affection > 35:
                pet.hearts(1)
            self.chain((SITTING, 6, {"dur": pet.rng.uniform(5, 9), "why": "beside you"}),
                       "arrived next to you")
        elif purpose in ("investigate", "climb"):
            ledge = d.get("ledge")
            if ledge is not None and pet.settings.walk_on_windows:
                rise = pet.body.y - ledge.y
                self.m.complete("at the window")
                self.jump(rise / pet.scale + 10, 0.0, layer=6, reason="climb onto the window")
            else:
                pet.mark("question")
                pet.pers.apply("investigated")
                self.chain((CURIOUS, 6, {"dur": 2.5}), "investigated")
        else:
            self.m.complete("arrived")

    # ---- following (mode)
    def enter_following(self, data):
        data.setdefault("sub", "stand")
        data["still_since"] = self.pet.now
        if data.get("temporary"):
            self.pet.say("chase", important=True, cooldown=30)
        else:
            self.pet.say("follow", important=True, cooldown=120)   # you asked: acknowledge
        if self.pet.seated:
            self.pet.seated = False
            self.play("stand_up")

    def update_following(self, dt):
        pet = self.pet
        d = self.m.data
        if not self._grounded_ok():
            return
        temporary = d.get("temporary")
        if temporary and pet.now > d.get("until", 0):
            self.m.complete("chase over")
            return
        if not temporary and not pet.settings.follow:
            self.m.complete("follow mode off")
            return
        if pet.activity.level == "away":
            self.chain((SLEEPING, 4, {"why": "user_away"}), "you went away")
            return
        S = pet.scale
        # cursor on another monitor: walk over there (appear at the near edge)
        if not pet.cursor_on_my_monitor():
            if self.other_monitor_since is None:
                self.other_monitor_since = pet.now
            elif pet.now - self.other_monitor_since > 1.5:
                self.other_monitor_since = None
                cx, cy = pet.p.cursor
                mon = pet.monitor_at(cx, cy)
                side = 1 if mon.rect[0] >= pet.monitor.rect[2] - 1 else -1
                x = mon.work[0] + pet.half_w if side > 0 else mon.work[2] - pet.half_w
                pet.set_monitor(mon)
                pet.body.x, pet.body.y = x, mon.work[3]
                pet.physics.settle(pet.body, pet.surfaces[0])
                pet.facing = side
                return
        else:
            self.other_monitor_since = None
        dx = pet.p.cursor[0] - pet.body.x
        dist = abs(dx)
        sub = d["sub"]
        gait = pet.move.gait(pet.pers.speed_factor())
        tired = pet.pers.p.energy < 15 or (sub == "tired" and pet.pers.p.energy < 35)
        if tired:
            if sub != "tired":
                d["sub"] = "tired"
                pet.say("tired", cooldown=120)
                pet.seated = True
                self.play("sit_down")
            pet.move.stop(pet.body, dt, pet.bounds, pet.half_w)
            return
        # hysteresis so it never flickers between walking and standing
        start_r, stop_r, run_r, walk_r = 40 * S, 20 * S, 120 * S, 70 * S
        moving = sub in ("walk", "run")
        if sub == "sit" or sub == "tired":
            if dist > start_r * 1.5 and pet.p.cursor_still < 0.5:
                pet.seated = False
                self.play("stand_up")
                d["sub"] = sub = "stand"
            else:
                pet.move.stop(pet.body, dt, pet.bounds, pet.half_w)
                self.attend(allow_turn=False, curious_ok=False)
                return
        if moving and dist < stop_r:
            d["sub"] = sub = "stand"
            d["still_since"] = pet.now
        elif not moving and dist > start_r and pet.anim.name != "stand_up":
            d["sub"] = sub = "run" if dist > run_r else "walk"
        elif sub == "walk" and dist > run_r:
            d["sub"] = sub = "run"
        elif sub == "run" and dist < walk_r:
            d["sub"] = sub = "walk"
        if sub in ("walk", "run"):
            speed = gait.run if sub == "run" else gait.walk * 1.4
            target = pet.p.cursor[0] - math.copysign(stop_r * 0.6, dx)
            _, wall, direction = pet.move.steer_to(pet.body, target, speed, dt, pet.bounds,
                                                   pet.half_w, stop_r * 0.3)
            if direction:
                pet.facing = direction
            self.play(sub, restart=False)
            pet.anim.rate = pet.move.anim_rate(pet.body.vx, gait.run if sub == "run" else gait.walk)
            if wall:
                d["sub"] = "stand"
            if pet.rng.random() < dt * 0.1:
                pet.pers.apply("followed")
        else:
            pet.move.stop(pet.body, dt, pet.bounds, pet.half_w)
            if pet.anim.name not in ("stand_up", "blink"):
                self.play("idle", restart=False)
            self.attend(allow_turn=True, curious_ok=False)
            if pet.p.cursor_still > 3.0 and pet.now - d["still_since"] > 3.0:
                d["sub"] = "sit"                    # relaxes, then sits
                pet.seated = True
                self.play("sit_down")

    def exit_following(self, to):
        self.other_monitor_since = None

    # ---- sitting
    def enter_sitting(self, data):
        pet = self.pet
        data.setdefault("dur", pet.rng.uniform(6, 14) * pet.pers.profile["rest"])
        if pet.seated:
            self.play("sit", restart=False)
        else:
            pet.seated = True
            self.play("sit_down")

    def update_sitting(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        self.attend(allow_turn=True, curious_ok=False)
        if self.m.state != SITTING:
            return
        d = self.m.data
        why = d.get("why")
        if why == "user_idle":
            return                                  # ends when you return / go away
        if why == "fullscreen" and pet.p.fullscreen:
            return
        if self.m.time_in_state >= d["dur"]:
            if d.get("then_sleep"):
                self.chain((SLEEPING, 5, {"why": d.get("sleep_why", "tired")}), "sat down to sleep")
            elif self.m.time_in_state > 20 and pet.pers.p.energy > 30:
                self.chain((STRETCHING, 6, {}), "stiff after sitting")
            else:
                self.m.complete("rested")

    # ---- sleeping
    def enter_sleeping(self, data):
        pet = self.pet
        data.setdefault("why", "tired")
        data["z"] = 0.8
        pet.seated = False
        pet.gaze = (0, 0)
        self.play("sleep_in")
        if data["why"] in ("tired", "night"):
            pet.say("sleepy", important=True, cooldown=600)   # one drowsy word on the way down

    def update_sleeping(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        d = self.m.data
        d["z"] -= dt
        if d["z"] <= 0 and pet.anim.name == "sleep":
            S = pet.scale
            d["z"] = pet.rng.uniform(1.3, 2.0)
            big = pet.rng.random() < 0.6
            pet.spawn("z_big" if big else "z_small",
                      pet.body.x + pet.facing * pet.rng.uniform(2, 8) * S, pet.body.y - 14 * S,
                      vx=pet.facing * pet.rng.uniform(4, 10) * S, vy=-pet.rng.uniform(9, 14) * S,
                      life=pet.rng.uniform(1.8, 2.4), wobble=3 * S)
        why = d["why"]
        if why in ("tired", "night", "commanded"):
            min_t = 300 if why == "commanded" else 60
            if (pet.pers.p.energy >= 95 and self.m.time_in_state > min_t
                    and not (pet.p.night and why == "night") and pet.activity.level == "active"):
                self.wake("rested", greet=False)

    def stir(self, reason):
        """A small disturbance in deep sleep: half-open eyes, then back to sleep.
        A third disturbance within a minute, or a light sleeper, wakes up properly."""
        pet = self.pet
        d = self.m.data
        now = pet.now
        d["stirs"] = [t for t in d.get("stirs", ()) if now - t < 60] + [now]
        deep = (d.get("why") in ("tired", "night", "commanded")
                and (pet.pers.p.energy < 60 or pet.p.night))
        if len(d["stirs"]) >= 3 or not deep:
            return False
        if pet.anim.name in ("sleep", "stir"):
            self.play("stir", force=True)
        pet.bus.publish("stirred", now, reason=reason)
        return True

    def exit_sleeping(self, to):
        self.pet.particles.clear("z_big", "z_small")
        self.pet.p.music = False

    def wake(self, reason, greet=False, layer=5, startled=False):
        if startled:
            self.pet.mark("exclaim")
        # waking is sleep's own exit, so it may always end the sleep
        if self.m.state == SLEEPING:
            layer = min(layer, self.m.layer)
        return self.m.request(WAKING, layer, reason, greet=greet)

    # ---- waking
    def enter_waking(self, data):
        self.pet.seated = False
        self.play("wake", force=True,
                  on_complete=lambda: self.chain((STRETCHING, 5, {"greet": data.get("greet"),
                                                                  "then": data.get("then")}),
                                                 "woke up"))

    def update_waking(self, dt):
        self.stand_still(dt)

    # ---- stretching
    def enter_stretching(self, data):
        self.pet.seated = False
        self.play("stretch", on_complete=self._stretched)

    def _stretched(self):
        pet = self.pet
        d = self.m.data
        if d.get("greet"):
            self.greet(d.get("greet"))
        elif d.get("then"):
            self.chain(d["then"], "stretched")
        else:
            self.m.complete("stretched")

    def update_stretching(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        if pet.anim.index == 3 and pet.rng.random() < dt * 2:
            S = pet.scale
            pet.spawn("spark_s", pet.body.x + pet.rng.uniform(-10, 10) * S,
                      pet.body.y - pet.body_h * 0.7, vy=-12 * S, life=0.5)

    def greet(self, how):
        """Greeting: enthusiasm grows with affection and happiness."""
        pet = self.pet
        pet.pers.apply("greeted")
        aff = pet.pers.p.affection
        big = aff > 55 and pet.pers.p.happiness > 55
        pet.say("welcome_big" if big or how=="long" else "welcome", important=True, cooldown=300)
        pet.facing = 1 if pet.p.cursor[0] > pet.body.x else -1
        if big:
            self.m.complete("greeting")
            self.jump(14 + 12 * pet.pers.excitement(), 0.0, layer=5, reason="happy greeting",
                      then=(HAPPY, 5, {"hearts": 3}))
        else:
            self.chain((HAPPY, 5, {"hearts": 1 if aff > 25 else 0, "dur": 1.2}), "greeting")

    # ---- playing
    def enter_playing(self, data):
        pet = self.pet
        pet.seated = False
        self.play("play")
        data.setdefault("dur", 2.0 + 3.0 * pet.pers.playfulness())
        if data.get("direct"):
            pet.say("play", cooldown=60)

    def update_playing(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        S = pet.scale
        if pet.rng.random() < dt * 1.5:
            pet.spawn("spark_s", pet.body.x + pet.facing * pet.rng.uniform(6, 12) * S,
                      pet.body.y - pet.body_h * pet.rng.uniform(0.3, 0.7),
                      vx=pet.facing * 15 * S, vy=-15 * S, life=0.4)
        if self.m.time_in_state >= self.m.data["dur"] or pet.pers.p.energy < 8:
            pet.pers.apply("played")
            pet.counters["plays"] += 1
            self.chain((HAPPY, self.m.layer if self.m.layer < 99 else 6, {"dur": 0.9}),
                       "played")

    # ---- petted
    def enter_petted(self, data):
        pet = self.pet
        pet.seated = False
        self.play("petted")
        self.last_stroke = pet.now
        pet.say("petted", cooldown=45)

    def stroke(self):
        """One petting stroke (from gesture recognition)."""
        pet = self.pet
        if pet.now - self.last_stroke > 0.45:
            pet.pers.apply("petted", scale=0.5)
            pet.counters["pets"] += 1
            if pet.counters["pets"] in (10,50,100,250,500):
                pet.mind.feel("affectionate")
                pet.say("milestone",important=True)
            if pet.rng.random() < 0.4 + pet.pers.p.affection / 200:
                pet.hearts(1)
        self.last_stroke = pet.now

    def update_petted(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        if pet.now - self.last_stroke > 0.8:
            self.chain((HAPPY, 3, {"dur": 0.8, "hearts": 1}), "petting stopped")

    # ---- picked up / dragged
    def enter_picked_up(self, data):
        pet = self.pet
        pet.seated = False
        pet.body.grounded = False
        pet.body.surface = None
        pet.body.vx = pet.body.vy = 0.0
        pet.particles.clear("z_big", "z_small")
        self.pend = [0.0, 0.0]
        self.play("picked_up", force=True)
        if data.get("from_sleep"):
            pet.mark("exclaim")

    def update_picked_up(self, dt):
        pet = self.pet
        cx, cy = pet.p.cursor
        gx, gy = self.grip
        tx, ty = cx + gx, cy + gy - ART_HOLD_LIFT * pet.scale
        k = min(1.0, dt * 14)
        pet.body.x += (tx - pet.body.x) * k
        pet.body.y += (ty - pet.body.y) * k

    def enter_dragged(self, data):
        pet = self.pet
        pet.body.grounded = False
        pet.body.surface = None
        self.drag_v = (0.0, 0.0)
        if pet.anim.name not in ("picked_up", "dangle"):
            self.play("dangle", force=True)

    def update_dragged(self, dt):
        pet = self.pet
        cx, cy = pet.p.cursor
        gx, gy = self.grip
        nx, ny = cx + gx, cy + gy - ART_HOLD_LIFT * pet.scale
        if dt > 0:
            vx, vy = (nx - pet.body.x) / dt, (ny - pet.body.y) / dt
            a = min(1.0, dt * 12)
            ovx = self.drag_v[0]
            self.drag_v = (ovx + (vx - ovx) * a, self.drag_v[1] + (vy - self.drag_v[1]) * a)
            # pendulum: the legs and leaves swing against the motion
            ax = (self.drag_v[0] - ovx) / dt / max(1.0, pet.scale * 60)
            th, om = self.pend
            om += (-40.0 * th - 5.0 * om - ax * 0.9) * dt
            th += om * dt
            th = max(-1.2, min(1.2, th))
            self.pend = [th, om]
        if abs(nx - pet.body.x) > 2:
            pet.facing = 1 if nx > pet.body.x else -1
        if pet.mind.lift_origin:
            distance = math.dist((nx,ny),pet.mind.lift_origin)
            speed = math.hypot(*self.drag_v)/pet.scale
            if distance>80*pet.scale and not self.m.data.get("travelled"):
                self.m.data["travelled"]=True
                pet.mind.feel("surprised" if speed>150 else "curious")
                pet.say("whee" if speed>150 else "carry",important=True,cooldown=12)
        pet.body.x, pet.body.y = nx, ny
        th = self.pend[0] * pet.facing           # in art space
        pet.dyn_fx = {"lift": 3, "legs": max(-2, min(2, round(th * 3))),
                      "leaf": max(-2, min(2, -round(th * 2.5))),
                      "tilt": max(-2, min(2, round(th * 1.5)))}
        if pet.anim.name == "dangle" and abs(self.pend[0]) > 0.05:
            pet.dyn_fx["legs"] = max(-2, min(2, round(th * 3)))

    def _dangle_relax(self, dt):
        if self.m.state != DRAGGED:
            self.pend = [0.0, 0.0]

    def release(self, throw=True):
        """Mouse released while holding the toy."""
        pet = self.pet
        b = pet.body
        mon = pet.monitor_at(b.x, b.y - 1)
        if mon != pet.monitor:
            pet.set_monitor(mon)
        b.x, _ = collision.clamp_x(b.x, pet.bounds, pet.half_w)
        if b.y > pet.bounds[3]:
            b.y = pet.bounds[3]
        if b.y - pet.body_h < pet.bounds[1]:
            b.y = pet.bounds[1] + pet.body_h
        pet.refresh_surfaces()
        vx, vy = self.drag_v if (throw and self.m.state == DRAGGED) else (0.0, 0.0)
        cap = 1600 * pet.scale / 3
        vx, vy = max(-cap, min(cap, vx)), max(-cap, min(cap, vy))
        below = collision.landing_between(pet.surfaces, b.x, b.y - 1, b.y + 1e6, pet.usable)
        gap = (below.y - b.y) if below is not None else 1e9
        if gap < 12 * pet.scale and abs(vx) + abs(vy) < 300 * pet.scale / 3:
            # released near the ground: set down gently
            pet.physics.settle(b, below)
            self.m.force(LANDING, 2, "set down gently", soft=True)
            return
        pet.physics.launch(b, vx, vy)
        b.fall_from = b.y
        if abs(vx) + abs(vy) > 700 * pet.scale / 3:
            pet.say("throw", important=True, cooldown=8)
        self.m.force(FALLING, 2, "released in the air")

    # ---- jumping / falling / landing
    def jump(self, height_art, vx_art=0.0, layer=3, reason="jump", then=None):
        pet = self.pet
        h = height_art * pet.scale * (0.85 + 0.3 * pet.pers.p.energy / 100)
        return self.m.request(JUMPING, layer, reason, height=h, vx=vx_art * pet.scale, then=then)

    def enter_jumping(self, data):
        pet = self.pet
        pet.seated = False
        if pet.body.grounded:
            data["phase"] = "crouch"
            self.play("crouch", force=True, on_complete=self._launch)
        else:
            self._launch()

    def _launch(self):
        pet = self.pet
        d = self.m.data
        if self.m.state != JUMPING:
            return
        pet.physics.launch(pet.body, d.get("vx", 0.0), pet.physics.jump_velocity(d["height"]))
        if abs(d.get("vx", 0.0)) > 1:
            pet.facing = 1 if d["vx"] > 0 else -1
        d["phase"] = "air"
        pet.dust(2, 0.6)
        self.play("rise", force=True)

    def update_jumping(self, dt):
        pet = self.pet
        if self.m.data.get("phase") != "air":
            pet.move.stop(pet.body, dt, pet.bounds, pet.half_w)
            return
        if self._air(dt):
            return
        if pet.body.vy > -30 * pet.scale:
            self.m.force(FALLING, 2, "top of the jump", then=self.m.data.get("then"),
                         from_jump=True)

    def enter_falling(self, data):
        pet = self.pet
        pet.seated = False
        b = pet.body
        if b.grounded:
            pet.physics.launch(b, b.vx * 0.6, 0.0)
        self.play("apex" if data.get("from_jump") else "fall", force=True)

    def update_falling(self, dt):
        pet = self.pet
        if self._air(dt):
            return
        vy = pet.body.vy / pet.scale
        want = "rise" if vy < -60 else "apex" if vy < 60 else "fall"
        if pet.anim.name != want and not (want == "apex" and pet.anim.name == "fall"):
            self.play(want, restart=False, force=True)

    def _air(self, dt):
        """Fly; returns True when it landed (and changed state)."""
        pet = self.pet
        landing, wall = pet.physics.step_air(pet.body, dt, pet.bounds, pet.surfaces,
                                             pet.half_w, pet.body_h, pet.usable)
        if wall:
            pet.facing = -wall
        if landing is None:
            return False
        self.on_land(landing)
        return True

    def on_land(self, landing):
        pet = self.pet
        then = self.m.data.get("then")
        impact, height = landing.impact, landing.height
        pet.bus.publish("landed", pet.now, impact=round(impact), height=round(height))
        # art pixels: 200 is about three-quarters of a 1080p screen at 4x
        if impact > 480 or height > 200:
            pet.dust(4, 1.4)
            S = pet.scale
            for i in range(3):
                pet.spawn("star", pet.body.x + (i - 1) * 7 * S, pet.body.y - pet.body_h,
                          vx=(i - 1) * 10 * S, vy=-20 * S, g=60 * S, life=0.8)
            pet.pers.apply("hard_landing")
            self.m.force(RECOVERING, 2, f"hard landing ({impact:.0f})", dizzy=True, then=then,
                         impact=impact, height=height)
        elif impact > 300:
            pet.dust(3, 1.0)
            self.m.force(RECOVERING, 2, f"wobbly landing ({impact:.0f})", then=then,
                         impact=impact, height=height)
        else:
            if impact > 120:
                pet.dust(2, 0.8)
            self.m.force(LANDING, 2, f"landed ({impact:.0f})", then=then,
                         impact=impact, height=height)

    def enter_landing(self, data):
        self.play("land", force=True,
                  on_complete=lambda: self.chain(self.m.data.get("then"), "landed"))

    def update_landing(self, dt):
        self.stand_still(dt)

    def enter_recovering(self, data):
        pet = self.pet
        if data.get("dizzy"):
            pet.say("dizzy" if data.get("clicks") else "ouch", important=True, cooldown=15)
        self.play("balance", force=True, on_complete=self._recovered)

    def _recovered(self):
        pet = self.pet
        d = self.m.data
        if d.get("dizzy"):
            pet.mark("question")
            self.chain((SITTING, 2, {"dur": 1.6, "why": "dazed"}), "dazed")
        else:
            self.chain(d.get("then"), "regained balance")

    def update_recovering(self, dt):
        self.stand_still(dt)

    # ---- climbing a rope in a corner
    def enter_climbing(self, data):
        pet = self.pet
        pet.seated = False
        if data.get("side") is None:
            data["side"] = -1 if pet.body.x < (pet.bounds[0] + pet.bounds[2]) / 2 else 1
        pet.facing = data["side"]
        data.update(phase="aim", t=pet.now, tries=0)
        pet.decider.cool["rope"] = pet.now + ROPE_EVERY
        self.play("look_up", force=True)

    def _climb_phase(self, name, anim=None):
        self.m.data.update(phase=name, t=self.pet.now)
        if anim:
            self.play(anim, force=True)

    def update_climbing(self, dt):
        pet = self.pet
        d = self.m.data
        rope, b, S = pet.rope, pet.body, pet.scale
        age = pet.now - d["t"]
        ph = d["phase"]
        if ph in ("aim", "kick", "watch"):
            if not self._grounded_ok():
                return
            pet.move.stop(b, dt, pet.bounds, pet.half_w)
        if ph == "aim":
            if age > 0.9:
                self._climb_phase("kick", "kick")
        elif ph == "kick":
            if age > 0.32:                          # the foot is up: let it fly
                d["tries"] += 1
                miss = d["tries"] == 1 and pet.rng.random() < ROPE_MISS
                rope.throw(b.x, b.y - 4 * S, pet.bounds[1], b.y, S,
                           reach=pet.rng.uniform(0.3, 0.6) if miss else 1.0)
                pet.dust(2, 0.6)
                if d["tries"] == 1:
                    pet.say("rope_throw", cooldown=120)
                self._climb_phase("watch")
        elif ph == "watch":
            if rope.phase == "hooked":
                pet.mark("exclaim")
                b.grounded, b.surface, b.vx, b.vy = False, None, 0.0, 0.0
                self._climb_phase("climb", "climb")
            elif rope.phase != "flying":           # fell short: try again, a bit embarrassed
                pet.say("rope_miss", important=True, cooldown=60)
                pet.mind.feel("shy", .4)
                if d["tries"] >= 3:
                    self.m.complete("gave up on the rope")
                    return
                self._climb_phase("aim", "look_up")
        elif ph == "climb":
            b.x = rope.x
            if pet.anim.frame.key == "jump_1":     # each push moves her up
                b.y -= CLIMB_PUSH * S * pet.pers.speed_factor() * dt
            top = pet.bounds[1] + pet.body_h + 8 * S
            if b.y <= top:
                b.y = top
                pet.hearts(2)
                pet.mind.feel("proud", .5)
                pet.say("rope_top", important=True, cooldown=120)
                self._climb_phase("top", "dangle")
            elif pet.pers.p.energy < 6:
                pet.say("tired", important=True, cooldown=60)
                self._climb_phase("slide", "fall")
        elif ph == "top":
            if age > 1.5 and not d.get("looked"):
                d["looked"] = True                 # enjoy the view the other way too
                pet.facing *= -1
            if age > 3.2:
                d["vy"] = 0.0
                self._climb_phase("slide", "fall")
        elif ph == "slide":
            d["vy"] = min(d.get("vy", 0.0) + SLIDE_ACCEL * S * dt, SLIDE_MAX * S)
            b.y += d["vy"] * dt
            if pet.rng.random() < dt * 8:
                pet.spawn("spark_s", rope.x + pet.rng.uniform(-2, 2) * S, b.y - pet.body_h,
                          vx=pet.rng.uniform(-12, 12) * S, vy=-10 * S, life=0.3)
            floor = pet.surfaces[0]
            if b.y >= floor.y:
                pet.physics.settle(b, floor)
                pet.dust(3, 0.8)
                self.m.force(LANDING, 2, "slid down the rope", soft=True)

    def exit_climbing(self, to):
        self.pet.rope.drop()                       # unhook it: it falls and is gone

    # ---- focus mode
    def enter_focus(self, data):
        pet = self.pet
        pet.say("focus", important=True, cooldown=600)
        if pet.seated:
            self.play("focus")
        else:
            pet.seated = True
            self.play("sit_down", on_complete=lambda: self.play("focus"))

    def enter_activity(self, data):
        self.pet.seated = False
        self.play("play", force=True)

    def update_activity(self, dt):
        if not self.pet.games.key:
            self.m.complete("game ended")

    def update_focus(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        if not pet.settings.focus_mode:
            self.m.complete("focus mode off")
            return
        if pet.activity.level == "away":
            self.chain((SLEEPING, 4, {"why": "user_away"}), "you went away")
            return
        _, _, dist = pet.cursor_rel()
        if dist < pet.body_h * 2:
            self.attend(allow_turn=False, curious_ok=False)
        else:
            pet.gaze = (0, 0)
        self.blink_tick()

    # ---- dancing
    def enter_dancing(self, data):
        pet = self.pet
        pet.seated = False
        self.play("dance", restart=False)
        if not data.get("resumed"):
            pet.say("music", cooldown=300)

    def update_dancing(self, dt):
        pet = self.pet
        if not self.stand_still(dt):
            return
        S = pet.scale
        if pet.rng.random() < dt * (0.8 + pet.p.audio_level * 4):
            pet.spawn("note", pet.body.x + pet.rng.uniform(-10, 10) * S, pet.body.y - pet.body_h,
                      vx=pet.rng.uniform(-10, 10) * S, vy=-24 * S, life=1.1, wobble=4 * S)
        if (not pet.p.music or pet.p.typing or pet.pers.p.energy < 10
                or pet.settings.focus_mode or not pet.settings.react_to_music):
            self.m.complete("music stopped")

    # ======================================================= interactions
    def on_gesture(self, g):
        from ..interaction.controller import handle_gesture
        self.last_interaction = self.pet.now
        handle_gesture(self, g)

    # ======================================================= environment
    def on_event(self, name, data):
        pet = self.pet
        pet.bus.publish(name, pet.now, **data)
        st = self.m.state
        now = pet.now
        sleeping = st == SLEEPING
        if name == "user_returned":
            if sleeping:
                self.wake("you came back", greet=("long" if data.get("away",0)>=1800 else data.get("away", 0) >= pet.activity.sleep_after * 0.9))
            elif st == SITTING and self.m.data.get("why") == "user_idle":
                pet.say("hello", cooldown=120)
                self.m.complete("you came back")
                self.m.request(IDLE, 5, "you came back", look_around=False)
            elif st == FOLLOWING and self.m.data.get("sub") == "sit":
                pass
        elif name == "system_resumed":
            if sleeping:
                self.wake("computer woke up", greet=True)
            elif st not in AIRBORNE | HELD:
                self.m.request(HAPPY, 5, "computer woke up", hearts=1)
        elif name == "shake":
            near = abs(data["x"] - pet.body.x) < 220 * pet.scale
            x0, y0, x1, y1 = pet.box()
            over_body = (x0 - 10 * pet.scale <= data["x"] <= x1 + 10 * pet.scale
                         and y0 - 10 * pet.scale <= data["y"] <= y1)
            if not near or over_body or pet.settings.focus_mode:
                return                      # rubbing over the body is petting, not a wiggle
            if sleeping:
                if not self.stir("mouse wiggled nearby"):
                    self.wake("mouse wiggled nearby", layer=3, startled=True)
            elif (pet.pers.playfulness() > 0.45 and pet.pers.p.energy > 40
                  and st not in (FOLLOWING,) and pet.cursor_on_my_monitor()):
                pet.mark("exclaim")
                self.m.request(FOLLOWING, 5, "a wiggling cursor! (playful)", temporary=True,
                               until=now + 8.0)
            elif st in (IDLE, SITTING, OBSERVING):
                pet.mark("exclaim")
                self.look_at = (data["x"], data["y"], now + 2.0)
        elif name == "click":
            if sleeping or st not in (IDLE, SITTING, OBSERVING, CURIOUS):
                return
            if abs(data["x"] - pet.body.x) < 900 * pet.scale / 3 and pet.pers.p.curiosity > 30:
                self.look_at = (data["x"], data["y"], now + 1.5)
        elif name == "focus":
            self.last_focus = (now, data["hwnd"], data["rect"])
            pet.pers.apply("novelty", scale=0.5)
            if st in (IDLE, SITTING) and not sleeping:
                r = data["rect"]
                self.look_at = ((r[0] + r[2]) / 2, r[1], now + 1.5)
        elif name == "typing_stopped":
            if (data["lasted"] > 90 and st in (IDLE, OBSERVING) and not pet.settings.focus_mode):
                if pet.say("cheer", cooldown=900):
                    self.jump(12, 0.0, layer=5, reason="cheering you on",
                              then=(HAPPY, 5, {"dur": 0.8}))
        elif name == "beat":
            if st == DANCING and self.m.time_in_state > 0.6:
                if pet.rng.random() < 0.4 and pet.pers.p.energy > 20:
                    self.m.complete("hop to the beat")
                    self.jump(pet.rng.uniform(4, 9), 0.0, layer=5, reason="hop to the beat",
                              then=(DANCING, 5, {"resumed": True}))
                else:
                    pet.facing *= -1
        elif name == "plugged_in":
            pet.say("plugged", important=True, cooldown=30)
            if st in (IDLE, SITTING, WALKING, OBSERVING):
                self.jump(14, 0.0, layer=5, reason="charger plugged in", then=(HAPPY, 5, {}))
        elif name == "battery_low":
            pet.pers.p.energy = min(pet.pers.p.energy, 30.0)
            pet.say("battery_low", important=True, cooldown=600)

    def context_checks(self):
        """Once a second: time of day, breaks."""
        pet = self.pet
        st = self.m.state
        p = pet.p
        if st not in (IDLE, SITTING, OBSERVING, WALKING) or pet.settings.focus_mode:
            return
        # Calendar greetings are selected once per local date by Companion.
        if (pet.settings.break_reminders and p.active_streak > 50 * 60
                and pet.now - self.last_break > 50 * 60 and not p.typing and p.typing_quiet > 3):
            self.last_break = pet.now
            pet.say("break", important=True, cooldown=0, seconds=4.0)
            self.m.request(STRETCHING, 5, "break reminder after 50 min of work")
            return
        if pet.settings.time_behaviors and p.night and pet.now - self.last_late > 90 * 60 and not p.typing:
            self.last_late = pet.now
            pet.say("late", important=True, cooldown=0)
