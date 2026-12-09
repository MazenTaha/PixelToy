"""Deterministic companion scenarios with synthetic input and no desktop access.

Runs the scenarios from the behaviour spec over several seeds and reports how
varied the toy is: dialogue and routine diversity, repetition, which dialogue
categories and routine groups were reached, and the cost of an update.

    python tools/simulate_companion.py            # full report
    python tools/simulate_companion.py --quick    # one seed
"""
import math
import os
import statistics
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.fakes import Harness  # noqa: E402
from pixeltoy.core.companion import ROUTINES, POOLS  # noqa: E402
from pixeltoy.core.dialogue import LIBRARY  # noqa: E402
from pixeltoy.core.states import AIRBORNE, HELD  # noqa: E402
from pixeltoy.interaction.gestures import Gesture  # noqa: E402
from pixeltoy.persistence.state_store import CharacterState  # noqa: E402

DT = 0.1
G = Gesture


class Recorder:
    """Watches one Harness: speech, routines, states, invariants, cost."""

    def __init__(self, h):
        self.h = h
        self.lines, self.cats, self.routines, self.groups = [], Counter(), [], Counter()
        self.states = Counter()
        self.symbols = Counter()
        self.serial = -1
        self.cost = []
        self.problems = []
        h.pet.bus.subscribe("routine", self._routine)

    def _routine(self, event):
        self.routines.append(event["routine"])
        self.groups[event["context"]] += 1

    def step(self, gestures=(), dt=DT):
        h, p = self.h, self.h.pet
        t0 = time.perf_counter_ns()
        h.step(dt, list(gestures))
        p.render_frame()
        self.cost.append((time.perf_counter_ns() - t0) / 1000)
        sp = p.speech
        if sp.serial != self.serial and sp.text:
            if sp.category == "expression":          # emotion symbols: counted apart
                self.symbols[sp.text] += 1
            else:
                self.lines.append(sp.text)
                self.cats[sp.category] += 1
        self.serial = sp.serial
        st = p.machine.state
        self.states[st] += 1
        b = p.body
        x0, y0, x1, y1 = p.monitor.work
        if not (x0 - 1 <= b.x <= x1 + 1 and y0 - 1 <= b.y <= y1 + 1):
            self.problems.append(f"off screen at t={h.t:.1f}: {b.x:.0f},{b.y:.0f} in {st} ({p.machine.reason})")
        if not b.grounded and st not in AIRBORNE and st not in HELD:
            self.problems.append(f"floating in {st} at t={h.t:.1f}")

    def run(self, seconds, each=None):
        for i in range(int(seconds / DT)):
            g = each(i * DT) if each else ()
            self.step(g or ())

    def gesture(self, *names, **data):
        self.step([G(n, dict(data)) for n in names])


def repeats_within(seq, window):
    hits = 0
    for i, x in enumerate(seq):
        if x in seq[max(0, i - window):i]:
            hits += 1
    return hits / max(1, len(seq))


# ---------------------------------------------------------------- scenarios
def active_hour(seed):
    """An hour at the desk: typing bursts, music, browsing, some attention."""
    h = Harness(seed=seed)
    r = Recorder(h)
    for i in range(int(3600 / DT)):
        sec = i * DT
        h.typing = sec % 300 < 110
        h.music = 1500 <= sec < 1800
        h.idle = 0.0 if (h.typing or i % 10 == 0) else h.idle
        if i % 10 == 0 and not h.typing:
            h.move_cursor(960 + 700 * math.sin(sec * .021), 600 + 300 * math.cos(sec * .05))
        g = []
        if not h.typing:
            k = i % 1400
            if k == 300:
                g = [G("click", {})]
            elif k == 520:
                g = [G("double_click", {})]
            elif 700 <= k < 760 and k % 4 == 0:
                g = [G("pet", {})]
            elif k == 900:
                g = [G("hover_start", {})]
            elif k == 935:
                g = [G("hover_long", {})]
            elif k == 960:
                g = [G("hover_end", {})]
        r.step(g)
    return r


def inactivity(seed):
    """Work a bit, leave for 90 minutes, come back."""
    h = Harness(seed=seed)
    r = Recorder(h)
    r.run(60, lambda t: h.move_cursor(800 + 200 * math.sin(t), 700) or ())
    h.idle = 0
    for _ in range(int(90 * 60 / DT)):
        r.step()
    h.move_cursor(1000, 650)
    r.run(60, lambda t: setattr(h, "idle", 0.0))
    return r


def clicking(seed):
    """Bursts of 1 to 8 clicks at varied spacing, then a frenzy."""
    h = Harness(seed=seed)
    r = Recorder(h)
    for burst in range(1, 9):
        for _ in range(burst):
            b = h.pet.body
            h.move_cursor(b.x, b.y - h.pet.body_h / 2)
            r.gesture("click")
            r.run(1.2 + 0.3 * (burst % 3))
        r.run(25)
    r.gesture("rapid_clicks")
    r.run(10)
    return r


def petting(seed):
    """Short pats, long strokes, and one very long cuddle."""
    h = Harness(seed=seed)
    r = Recorder(h)
    for session, strokes in enumerate((3, 6, 14, 30, 4, 9)):
        for _ in range(strokes):
            r.gesture("pet")
            r.run(0.5)
        r.run(40 + 15 * session)
    return r


def drag_and_drop(seed):
    """Gentle and fast lifts, short and long carries, drops from many heights."""
    h = Harness(seed=seed)
    r = Recorder(h)
    for i in range(24):
        p = h.pet
        while p.machine.state not in ("idle", "sitting", "walking", "happy", "curious",
                                      "playing", "petted", "observing", "running"):
            r.step()
        b = p.body
        h.move_cursor(b.x, b.y - p.body_h / 2)
        r.gesture("hold")
        fast = i % 2 == 1
        r.gesture("drag_start", fast=fast)
        distance = (40, 160, 600)[i % 3] * p.scale / 4
        lift = (2, 30, 120, 260)[i % 4] * p.scale / 4
        steps = 6 if fast else 40
        x0, y0 = b.x, b.y - p.body_h / 2
        tx = x0 + (distance if x0 < 960 else -distance)
        for k in range(1, steps + 1):
            f = k / steps
            h.move_cursor(x0 + (tx - x0) * f, y0 - lift * f)
            r.step(dt=1 / 60)
        r.gesture("release", dragged=True)
        r.run(6)
    return r


def mood_swings(seed):
    """Rapidly alternating interactions to stress emotional transitions."""
    h = Harness(seed=seed)
    r = Recorder(h)
    seq = ("click", "pet", "pet", "double_click", "hover_start", "hover_end", "click",
           "click", "orbit", "pet")
    for i in range(240):
        b = h.pet.body
        h.move_cursor(b.x + 30 * math.sin(i), b.y - h.pet.body_h / 2)
        r.gesture(seq[i % len(seq)])
        r.run(1.0 + (i % 4) * 0.7)
    return r


def focus_session(seed):
    """Two hours of focus mode with typing; the toy must stay quiet."""
    h = Harness(seed=seed, focus_mode=True)
    r = Recorder(h)
    for i in range(int(7200 / DT)):
        h.typing = (i * DT) % 120 < 80
        h.idle = 0
        if i % 30 == 0:
            h.move_cursor(300 + (i % 900), 500)
        r.step()
    return r


def restarts(seed):
    """Five sessions with memory saved and restored in between."""
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "state.json")
    total = None
    for run in range(5):
        h = Harness(seed=seed * 10 + run)
        st = CharacterState(path).load()
        h.pet.mind.memory.restore(st.memory)
        r = Recorder(h)
        r.run(4)
        for k in range(6):
            r.gesture(("click", "pet", "double_click")[k % 3])
            r.run(8)
        st.memory = h.pet.mind.memory.export()
        st.save()
        if total is None:
            total = r
        else:
            total.lines += r.lines
            total.cats.update(r.cats)
            total.routines += r.routines
            total.groups.update(r.groups)
            total.states.update(r.states)
            total.symbols.update(r.symbols)
            total.cost += r.cost
            total.problems += r.problems
    return total


def long_run(seed):
    """Eight simulated hours of mixed use, to measure long-term variety."""
    h = Harness(seed=seed)
    r = Recorder(h)
    names = ("click", "double_click", "pet", "hover_start", "hover_end", "orbit")
    for i in range(int(8 * 3600 / DT)):
        sec = i * DT
        h.hour = (7 + int(sec // 3600) * 2) % 24        # 7:00 through to 21:00
        h.typing = sec % 600 < 240
        h.music = sec % 3600 > 3300
        h.idle = 0.0 if (h.typing or i % 10 == 0) else h.idle
        if i % 10 == 0 and not h.typing:
            h.move_cursor(960 + 700 * math.sin(sec * .013), 600 + 250 * math.cos(sec * .047))
        g = []
        if not h.typing and i % 997 == 0:
            g = [G(names[(i // 997) % len(names)], {})]
        r.step(g)
    return r


def occasions(seed):
    """Absences, menu commands, modes, power and typing events, the calendar,
    hard drops, slow carries, the screen edge and the mini-games."""
    from datetime import datetime
    from pixeltoy.interaction.controller import command
    h = Harness(seed=seed)
    r = Recorder(h)
    p = h.pet
    beh = p.behaviors

    def settle(seconds=6):
        r.run(seconds, lambda t: setattr(h, "idle", 0.0))

    def wait_for_ground():
        for _ in range(200):
            if p.machine.state not in AIRBORNE | HELD | {"landing", "recovering", "waking"}:
                return
            r.step()

    settle(4)
    # short absences: sitting, then sleeping, then back
    h.idle = 0
    r.run(150)
    h.move_cursor(700, 650)
    settle(8)
    h.idle = 0
    r.run(400)
    h.move_cursor(900, 650)
    settle(12)
    # menu commands
    command(beh, "sleep")
    r.run(8)
    r.gesture("click")                       # woken by a click
    settle(10)
    command(beh, "sleep")
    r.run(6)
    command(beh, "wake")
    settle(10)
    h.settings.set("focus_mode", True, save=False)
    command(beh, "focus")
    settle(20)
    h.settings.set("focus_mode", False, save=False)
    command(beh, "unfocus")
    settle(4)
    # follow mode, until tired
    h.settings.set("follow", True, save=False)
    command(beh, "follow")
    for i in range(int(60 / DT)):
        h.idle = 0
        h.move_cursor(200 if (i // 80) % 2 else 1700, 900)
        r.step()
    p.pers.p.energy = 10
    settle(20)
    h.settings.set("follow", False, save=False)
    command(beh, "unfollow")
    p.pers.p.energy = 70
    settle(6)
    # desktop events
    b = p.body
    for name, data in (("shake", {"x": b.x + 120 * p.scale, "y": b.y - 20}),
                       ("plugged_in", {}), ("battery_low", {})):
        wait_for_ground()
        h.step(DT, [], [(name, data)])
        settle(8)
    p.pers.p.energy = 70
    for _ in range(3):                          # a long typing session ends
        h.typing = True
        settle(6)
        h.typing = False
        h.step(DT, [], [("typing_stopped", {"lasted": 200})])
        settle(500)
    p.pers.p.energy = 70
    # a long working stretch: break reminder
    h.active_streak = 3100
    beh.last_break = -1e9                       # as if the app had run for an hour
    settle(5)
    h.active_streak = 0
    # the clock and the calendar
    for when, hour in ((datetime(2026, 12, 9, 19, 0), 19), (datetime(2026, 12, 10, 23, 30), 23),
                       (datetime(2027, 1, 1, 10, 0), 10), (datetime(2027, 2, 14, 11, 0), 11),
                       (datetime(2027, 3, 14, 15, 0), 15), (datetime(2027, 3, 20, 9, 0), 9),
                       (datetime(2027, 10, 31, 16, 0), 16), (datetime(2027, 12, 25, 12, 0), 12),
                       (datetime(2027, 12, 31, 18, 0), 18)):
        if when.month == 3 and when.day == 14:
            h.settings.set("birthday", "03-14", save=False)
        if when.month == 3 and when.day == 20:      # the 30th day together
            p.mind.memory.counts["days"] = 29
        h.wall = when.timestamp()
        h.hour = hour
        settle(90)
    # a late, tired night: it nods off by itself
    p.pers.p.energy = 12
    h.hour = 23
    settle(240)
    h.hour = 14
    p.pers.p.energy = 70
    for _ in range(3):                          # woken a few times: wake, stretch, greet
        command(beh, "sleep")
        r.run(5)
        command(beh, "wake")
        settle(15)
    # a hard drop from high up, and a slow, long carry
    wait_for_ground()
    b = p.body
    h.move_cursor(b.x, b.y - p.body_h / 2)
    r.gesture("hold")
    r.gesture("drag_start")
    x0, y0 = b.x, b.y - p.body_h / 2
    for k in range(30):                        # lift it to the top of the screen
        h.move_cursor(x0, y0 * (1 - k / 30) + 60 * k / 30)
        r.step(dt=1 / 60)
    r.gesture("release", dragged=False)
    settle(8)
    wait_for_ground()
    b = p.body
    h.move_cursor(b.x, b.y - p.body_h / 2)
    r.gesture("hold")
    r.gesture("drag_start")
    x0, y0 = b.x, b.y - p.body_h
    for k in range(240):                       # 4 s, a long way, slowly
        h.move_cursor(x0 + (500 if x0 < 960 else -500) * k / 240, y0)
        r.step(dt=1 / 60)
    r.gesture("release", dragged=True)
    settle(8)
    # resting at the edge of the screen
    wait_for_ground()
    for _ in range(6):                          # resting at the edge of the screen
        wait_for_ground()
        p.body.x = p.bounds[0] + p.half_w + 2
        p.pers.p.energy = 25
        settle(120)
    p.pers.p.energy = 70
    # standing on a window that closes
    from pixeltoy.physics.collision import Surface
    h.settings.set("walk_on_windows", True, save=False)
    wait_for_ground()
    ledge = Surface(600, p.body.x - 200, p.body.x + 200, 4242)
    h.ledges = [ledge]
    r.step()
    p.physics.settle(p.body, ledge)
    settle(2)
    h.ledges = []
    settle(6)
    h.settings.set("walk_on_windows", False, save=False)
    # invited games: one won, one lost
    wait_for_ground()
    if p.games.start("tag"):
        for _ in range(3):
            r.run(1.0)
            r.gesture("click")
        settle(6)
    wait_for_ground()
    if p.games.start("reaction"):
        settle(50)
    if p.games.start("chase"):
        for i in range(int(20 / DT)):
            b = p.body
            h.move_cursor(b.x + (0 if p.games.armed else 300 * p.scale / 4), b.y - p.body_h / 2)
            r.step()
        settle(6)
    return r


SCENARIOS = [("one hour of normal desktop use", active_hour),
             ("90 min away, then back", inactivity),
             ("repeated clicking", clicking),
             ("repeated petting", petting),
             ("dragging and dropping", drag_and_drop),
             ("rapid mood swings", mood_swings),
             ("two hours in focus mode", focus_session),
             ("five restarts with memory", restarts),
             ("eight hours of mixed use", long_run),
             ("occasions, commands, events and games", occasions)]


def report(seeds):
    all_cats, all_groups, all_lines, all_routines = Counter(), Counter(), set(), set()
    problems = []
    costs = []
    out = []
    for title, fn in SCENARIOS:
        rows = []
        for seed in seeds:
            r = fn(seed)
            all_cats.update(r.cats)
            all_groups.update(r.groups)
            all_lines.update(r.lines)
            all_routines.update(r.routines)
            problems += [f"{title} (seed {seed}): {p}" for p in r.problems[:3]]
            costs += r.cost
            rows.append(r)
        n = len(rows)
        spoken = sum(len(r.lines) for r in rows) / n
        uniq = sum(len(set(r.lines)) / max(1, len(r.lines)) for r in rows) / n
        rep20 = sum(repeats_within(r.lines, 20) for r in rows) / n
        rout = sum(len(r.routines) for r in rows) / n
        rout_u = sum(len(set(r.routines)) / max(1, len(r.routines)) for r in rows) / n
        rrep = sum(repeats_within(r.routines, 10) for r in rows) / n
        top, symbols = Counter(), Counter()
        for r in rows:
            top.update(r.states)
            symbols.update(r.symbols)
        tot = sum(top.values())
        states = ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in top.most_common(4))
        out.append(f"\n{title}\n"
                   f"  lines spoken {spoken:6.1f}   unique {100 * uniq:4.0f}%   "
                   f"repeated within last 20: {100 * rep20:4.1f}%\n"
                   f"  routines     {rout:6.1f}   unique {100 * rout_u:4.0f}%   "
                   f"repeated within last 10: {100 * rrep:4.1f}%\n"
                   f"  emotion symbols: {dict(symbols) or '-'}\n"
                   f"  states: {states}")
    lib_lines = sum(len(v) for v in LIBRARY.values())
    lib_routines = sum(len(v) for v in ROUTINES.values())
    out.append("\nCoverage over all scenarios and seeds")
    out.append(f"  dialogue categories reached: {len(all_cats)}/{len(LIBRARY)}")
    out.append(f"  never reached: {sorted(set(LIBRARY) - set(all_cats))}")
    out.append(f"  distinct lines shown: {len(all_lines)}/{lib_lines}")
    contexts = set(POOLS)
    out.append(f"  situations that started a routine: {len(contexts & set(all_groups))}/{len(contexts)}")
    out.append(f"  never reached: {sorted(contexts - set(all_groups))}")
    owner = {name: group for group, names in ROUTINES.items() for name in names}
    played = {owner[n] for n in all_routines if n in owner}
    out.append(f"  routine groups played: {len(played)}/{len(ROUTINES)}")
    out.append(f"  never played: {sorted(set(ROUTINES) - played)}")
    out.append(f"  distinct routines played: {len(all_routines)}/{lib_routines}")
    costs.sort()
    out.append(f"\nUpdate cost: median {statistics.median(costs):.1f} us, "
               f"p99 {costs[int(.99 * len(costs))]:.1f} us over {len(costs)} updates")
    out.append(f"Invariant problems: {len(problems)}")
    out += ["  " + p for p in problems[:10]]
    return "\n".join(out), dict(cats=all_cats, groups=all_groups, problems=problems)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")      # the lines are Arabic
    seeds = [1] if "--quick" in sys.argv else [1, 2, 3]
    t0 = time.time()
    text, _ = report(seeds)
    print(text)
    print(f"\n({time.time() - t0:.0f} s)")
