"""Data-driven animation table.

Each animation is a list of frames (sprite key, seconds, procedural fx, flip)
plus a playback mode:
  loop  - repeats until something else plays
  once  - plays once, fires its completion callback, then switches to `next`
          (or holds the last frame when there is no `next`)
  hold  - plays once and holds the final frame (completion fires once)

`speed_ref` names the movement speed the animation was drawn for ("walk",
"run"); the controller scales playback so the feet match the ground speed.
Animations marked `interruptible=False` finish before another can start
(unless forced by a physical event such as being grabbed).

The original sprite sheet provides idle, blink, walk, run, sit, sleep, jump,
play and stretch. Everything else here reuses those frames, sometimes with
small pixel-exact transforms (procedural.FX): no new limbs, no new colours.
"""
from collections import namedtuple
from dataclasses import dataclass

from .procedural import FX, NO_FX

Frame = namedtuple("Frame", "key dur fx flip")
Frame.__new__.__defaults__ = (NO_FX, False)


@dataclass(frozen=True)
class AnimDef:
    name: str
    frames: tuple
    mode: str = "loop"            # loop | once | hold
    next: str = None
    interruptible: bool = True
    speed_ref: str = None

    @property
    def length(self):
        return sum(f.dur for f in self.frames)


def seq(prefix, idxs, fps, fx=NO_FX):
    return [Frame(f"{prefix}_{i}", 1.0 / fps, fx) for i in idxs]


def F(key, dur, flip=False, **fx):
    return Frame(key, dur, FX(**fx) if fx else NO_FX, flip)


_defs = [
    # ---------------------------------------------------------- from the sheet
    AnimDef("idle", tuple(seq("idle", range(8), 6))),
    AnimDef("blink", tuple(seq("blink", range(4), 12)), "once", next="idle"),
    AnimDef("walk", (F("walk_0", .1), F("walk_1", .1, leaf=-1), F("walk_2", .1, leaf=-1),
                     F("walk_3", .1), F("walk_4", .1, leaf=-1), F("walk_5", .1, leaf=-1)),
            speed_ref="walk"),
    AnimDef("run", tuple(seq("run", range(8), 16)), speed_ref="run"),
    AnimDef("sit_down", (F("sit_1", .18), F("sit_2", .2)), "once", next="sit"),
    AnimDef("sit", (F("sit_3", 1.4), F("sit_2", .6), F("sit_3", 2.0), F("sit_1", .35),
                    F("sit_2", .5))),
    AnimDef("stand_up", (F("sit_2", .12), F("sit_1", .12), F("idle_0", .1, squash=-1)),
            "once", next="idle"),
    AnimDef("sleep_in", (F("sleep_0", .6), F("sleep_1", .7), F("sleep_2", .5), F("sleep_3", .5),
                         F("sleep_4", .4)), "once", next="sleep"),
    AnimDef("sleep", (F("sleep_4", 1.0), F("sleep_5", 1.0))),
    AnimDef("stretch", (F("stretch_0", .15), F("stretch_1", .2), F("stretch_2", .22),
                        F("stretch_3", 1.0), F("stretch_4", .22), F("stretch_5", .5)), "once"),
    AnimDef("play", tuple(seq("play", [2, 3, 4, 5], 8))),          # playing with its feet
    AnimDef("giggle", (F("play_0", .22), F("play_1", .22))),
    # ------------------------------------------------ built from existing frames
    # waking up: the fall-asleep frames in reverse, then a blink (6)
    AnimDef("wake", (F("sleep_5", .25), F("sleep_4", .2), F("sleep_3", .18), F("sleep_2", .18),
                     F("sleep_1", .3), F("blink_2", .18)), "once", interruptible=False),
    # stirring in its sleep (5): eyes half open, then drift off again
    AnimDef("stir", (F("sleep_4", .2), F("sleep_3", .25), F("sleep_2", .9), F("sleep_3", .4),
                     F("sleep_4", .5)), "once", next="sleep"),
    # looking left and right (6): eyes glance, body stays
    AnimDef("look_around", (F("idle_0", .45, face_x=-1), F("idle_1", .4, face_x=-1),
                            F("idle_2", .2), F("idle_3", .45, face_x=1), F("idle_4", .4, face_x=1),
                            F("idle_5", .25)), "once", next="idle"),
    # looking up (4)
    AnimDef("look_up", (F("idle_0", .15, face_y=-1), F("idle_1", .5, face_y=-1, squash=-1),
                        F("idle_2", .6, face_y=-1), F("idle_3", .25)), "once", next="idle"),
    # curious body tilt (4), then a gentle hold with leaf wiggle (hovering)
    AnimDef("curious", (F("idle_0", .12, tilt=1), F("idle_1", .14, tilt=2),
                        F("idle_2", .5, tilt=2, face_y=-1), F("idle_3", .3, tilt=2, leaf=1)),
            "once", next="curious_hold"),
    AnimDef("curious_hold", (F("idle_3", .35, tilt=2, leaf=1), F("idle_4", .35, tilt=2),
                             F("idle_5", .35, tilt=2, leaf=-1), F("idle_6", .35, tilt=2))),
    # excited leaf movement (6)
    AnimDef("excited", (F("play_6", .1, leaf=-2), F("play_7", .1, leaf=-1), F("play_6", .1, leaf=1),
                        F("play_7", .1, leaf=2), F("play_6", .1, leaf=1), F("play_7", .1, leaf=-1))),
    # enjoying being petted (6): happy squint, squish, leaves wiggle
    AnimDef("petted", (F("play_6", .16, squash=1, leaf=-1), F("play_7", .16, squash=1),
                       F("play_6", .16, squash=2, leaf=1), F("play_7", .16, squash=1),
                       F("play_6", .16, squash=1, leaf=-1), F("play_7", .2))),
    # being picked up (4): legs stretch as it is lifted
    AnimDef("picked_up", (F("idle_0", .08, squash=-1), F("idle_0", .08, lift=1),
                          F("idle_0", .08, lift=2, leaf=1), F("idle_0", .1, lift=3)),
            "once", next="dangle", interruptible=False),
    # dangling legs (6); while dragged the pendulum in the behavior adds swing
    AnimDef("dangle", (F("idle_0", .12, lift=3), F("idle_0", .12, lift=3, legs=1, leaf=-1),
                       F("idle_0", .12, lift=3, legs=1), F("idle_0", .12, lift=3),
                       F("idle_0", .12, lift=3, legs=-1, leaf=1), F("idle_0", .12, lift=3, legs=-1))),
    # jumping: anticipation squash, rising stretch, apex
    AnimDef("crouch", (F("jump_0", .07, squash=1), F("jump_0", .07, squash=2)), "hold",
            interruptible=False),
    AnimDef("rise", (F("jump_1", .1, squash=-1), F("jump_1", .1))),
    AnimDef("apex", (F("jump_2", .2),)),
    # falling (4): leaves flutter
    AnimDef("fall", (F("jump_3", .09, leaf=1), F("jump_3", .09, leaf=2), F("jump_3", .09, leaf=1),
                     F("jump_3", .09))),
    # landing (4): compress, then recover
    AnimDef("land", (F("jump_4", .06, squash=2), F("jump_4", .07, squash=1), F("jump_5", .08),
                     F("idle_0", .08, squash=-1)), "once", next="idle", interruptible=False),
    # losing and recovering balance (6)
    AnimDef("balance", (F("idle_0", .12, tilt=3, leaf=-2), F("idle_1", .14, tilt=-2, leaf=2),
                        F("idle_2", .14, tilt=2, leaf=-1), F("idle_3", .14, tilt=-1, leaf=1),
                        F("idle_4", .12, tilt=1), F("idle_5", .14)), "once", next="idle",
            interruptible=False),
    # turning around (4): flip happens mid-way
    AnimDef("turn", (F("walk_0", .07), F("idle_0", .08, squash=1), F("idle_0", .07, flip=True),
                     F("walk_0", .08, flip=True)), "once"),
    # quiet company while you work / focus mode
    AnimDef("observe", (F("sit_3", 2.4), F("sit_2", .5), F("sit_3", 3.0), F("sit_2", .5))),
    AnimDef("focus", (F("sit_3", 3.5), F("sit_2", .9))),
    # rope: kicks the hook up with a foot (she has no arms), watches it fly,
    # climbs with alternating feet (each push moves her up), hangs at the top
    AnimDef("kick", (F("play_5", .1), F("play_2", .1), F("play_3", .22), F("play_4", .12)),
            "once", next="gaze_up"),
    AnimDef("gaze_up", (F("idle_1", .5, face_y=-1), F("idle_2", .5, face_y=-1))),
    AnimDef("climb", (F("play_3", .2), F("jump_1", .14, squash=-1),
                      F("play_3", .2, flip=True), F("jump_1", .14, flip=True, squash=-1))),
    # music
    AnimDef("dance", (F("play_6", .22, leaf=-2), F("play_7", .22, leaf=2), F("play_6", .22, leaf=-1),
                      F("play_7", .22, leaf=1))),
]

ANIMATIONS = {a.name: a for a in _defs}

# Frames whose eyes can follow the cursor (procedural glance).
GAZE_X_FRAMES = {f"idle_{i}" for i in range(8)} | {f"blink_{i}" for i in (0, 3)} | {"sit_3"}
GAZE_Y_FRAMES = {f"idle_{i}" for i in range(8)}


def all_frame_keys():
    return sorted({f.key for a in _defs for f in a.frames})
