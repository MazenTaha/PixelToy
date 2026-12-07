"""Maps gestures and menu commands to behavior requests (priority layer 3).

Nothing here changes animations directly: everything goes through the state
machine, so a click while landing is ignored, a click while asleep wakes it
up first, and so on.
"""
from ..core.states import (AIRBORNE, CURIOUS, DRAGGED, FOCUS, FOLLOWING, HELD, HAPPY, LANDING,
                           PETTED, PICKED_UP, PLAYING, RECOVERING, SITTING, SLEEPING, WAKING,
                           IDLE)

BUSY = AIRBORNE | HELD | {LANDING, RECOVERING, WAKING}


def handle_gesture(beh, g):
    pet = beh.pet
    m = pet.machine
    st = m.state
    name = g.name
    pet.bus.publish("gesture", pet.now, gesture=name)
    asleep = st == SLEEPING

    if name == "hold":
        beh.grip = (pet.body.x - pet.p.cursor[0], pet.body.y - pet.p.cursor[1])
        m.request(PICKED_UP, 2, "click and hold", from_sleep=asleep)
    elif name == "drag_start":
        if st not in HELD:
            beh.grip = (pet.body.x - pet.p.cursor[0], pet.body.y - pet.p.cursor[1])
            if asleep:
                pet.mark("exclaim")
        m.request(DRAGGED, 2, "dragged")
    elif name == "release":
        if st in HELD:
            beh.release(throw=g.data.get("dragged", False))
    elif name == "click":
        pet.counters["clicks"] += 1
        if asleep:
            pet.say("woken", important=True, cooldown=20)
            beh.wake("clicked while asleep", layer=3, startled=True)
        elif st in BUSY:
            return                                   # finish the physical action first
        else:
            pet.pers.apply("clicked")
            ex = pet.pers.excitement()
            beh.jump(14 + 16 * ex, 0.0, layer=3, reason="single click: happy jump",
                     then=(HAPPY, 3, {"dur": 0.6 + ex}))
    elif name == "double_click":
        if asleep:
            beh.wake("double-clicked while asleep", layer=3, startled=True)
            m.data["then"] = None
        elif st not in BUSY:
            pet.pers.apply("clicked")
            m.request(PLAYING, 3, "double click: play", direct=True)
    elif name == "rapid_clicks":
        if st not in HELD and st not in AIRBORNE:
            S = pet.scale
            for i in range(3):
                pet.spawn("star", pet.body.x + (i - 1) * 7 * S, pet.body.y - pet.body_h,
                          vx=(i - 1) * 10 * S, vy=-20 * S, g=60 * S, life=0.8)
            if asleep:
                beh.wake("lots of clicks", layer=3, startled=True)
            else:
                pet.pers.apply("dizzy")
                m.force(RECOVERING, 2, "too many clicks: dizzy", dizzy=True, clicks=True)
    elif name == "hover_start":
        if st in (IDLE, SITTING, CURIOUS) and not pet.settings.focus_mode:
            m.request(CURIOUS, 3, "cursor hovering over it", hover=True)
        elif asleep and pet.pers.p.affection > 40:
            pet.spawn("heart_s", pet.body.x, pet.body.y - pet.body_h * 0.6,
                      vy=-14 * pet.scale, life=1.0, wobble=3 * pet.scale)
    elif name == "hover_end":
        if st == CURIOUS and m.data.get("hover"):
            m.complete("cursor left")
    elif name == "pet":
        if asleep:
            beh.wake("petted while asleep", layer=3)
            return
        if st in BUSY:
            return
        if st != PETTED:
            m.request(PETTED, 3, "petting recognised")
        if m.state == PETTED:
            beh.stroke()


def command(beh, cmd):
    """Menu / tray commands. Settings-backed modes are toggled by the caller."""
    pet = beh.pet
    m = pet.machine
    st = m.state
    beh.last_interaction = pet.now
    pet.bus.publish("command", pet.now, command=cmd)
    if cmd == "play":
        if st == SLEEPING:
            beh.wake("asked to play", layer=3)
            m.data["then"] = (PLAYING, 3, {"direct": True})
        else:
            m.request(PLAYING, 3, "menu: let's play", queue=True, direct=True)
    elif cmd == "sit":
        if st != SLEEPING:
            m.request(SITTING, 3, "menu: sit down", queue=True, dur=60.0, why="commanded")
    elif cmd == "sleep":
        if st != SLEEPING:
            m.request(SLEEPING, 3, "menu: go to sleep", queue=True, why="commanded")
    elif cmd == "wake":
        if st == SLEEPING:
            beh.wake("menu: wake up", layer=3)
    elif cmd in ("follow", "focus"):
        # mode switched on: take effect now (queued behind a landing etc.)
        target = FOLLOWING if cmd == "follow" else FOCUS
        if st == SLEEPING:
            beh.wake("mode switched on", layer=3)
        else:
            m.request(target, 4, f"{cmd} mode switched on", queue=True)
    elif cmd in ("unfollow", "unfocus"):
        if st in (FOLLOWING, FOCUS):
            m.complete(f"{cmd[2:]} mode switched off")
    elif cmd == "reset_position":
        pet.relocate(pet._pick_start_monitor(None), reason="menu: reset position")
