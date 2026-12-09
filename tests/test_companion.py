from collections import Counter
from pathlib import Path
import math
import random
import pytest

from pixeltoy.core.companion import ROUTINES, POSES, EMOTIONS, BRANCHES, resolve_step
from pixeltoy.core.dialogue import LIBRARY, Dialogue
from pixeltoy.core.games import GAMES
from pixeltoy.interaction.gestures import Gesture
from pixeltoy.persistence.state_store import CharacterState
from tests.fakes import Harness


def tap(h, name="click"):
    h.step(gestures=[Gesture(name,{})])


def test_asset_and_content_inventory():
    lines = [l for group in LIBRARY.values() for l in group]
    assert len({l.text for l in lines}) == len({l.id for l in lines}) == len(lines) >= 400
    recipes = [tuple(s) for group in ROUTINES.values() for s in group.values()]
    assert len(set(recipes)) == len(recipes) >= 100
    pet=Harness().pet
    for clip in {option for seq in recipes for step in seq for option in BRANCHES.get(step,(step,))}:
        frame=POSES[clip]
        assert frame.key in pet.sprites.raw
        original=pet.sprites.raw[frame.key]
        rendered=pet.sprites.art(frame.key,frame.fx)
        assert rendered.size==original.size and rendered.getbbox()


def test_dialogue_history_cooldown_context_and_restart(tmp_path):
    h=Harness()
    state=CharacterState(str(tmp_path/"state.json"))
    words=[]
    for i in range(9):                    # one of the ten needs affection 40
        p=h.pet
        assert p.say("hello",important=True)          # greetings always answer
        words.append(p.speech.text)
        assert not p.say("hello",important=True)
        state.memory=p.mind.memory.export()
        state.save()
        h=Harness(seed=i+2)
        h.pet.mind.memory.restore(CharacterState(state.store.path).load().memory)
    assert len(set(words))==9
    h.settings.set("focus_mode",True)
    assert not h.pet.say("hello",important=True)
    h.pet.mind.memory.restore({})
    assert not h.pet.mind.memory.lines
    h.settings.set("adaptation",False)
    tap(h)
    assert not h.pet.mind.memory.counts


def test_sequence_interrupt_and_emotional_crossfade():
    h=Harness()
    h.pet.mind.perform("look")
    assert h.pet.mind.pose()
    tap(h,"hold")
    assert h.state=="picked_up" and not h.pet.mind.pose()
    mind=h.pet.mind
    mind.feel("shy")
    h.run(1.1)
    mind.feel("proud",.1)
    assert mind.emotion=="shy"
    for emo in EMOTIONS*3:
        mind.feel(emo,.3)
        h.step(.1)
    assert max(mind.levels.values())<=2


@pytest.mark.parametrize("key", GAMES)
def test_game_can_be_won_and_cancelled(key):
    h=Harness(autonomous=False)
    g=h.pet.games
    assert g.start(key)
    g.finish("cancelled")
    assert not g.key
    assert g.start(key)
    for i in range(6000):
        gesture=[]
        if key=="trail":
            h.move_cursor(g.target,700)
        if key=="chase":
            b=h.pet.body
            h.move_cursor(b.x+(0 if g.armed else 300),b.y-h.pet.body_h/2)
        hit = (key=="tag" or key=="hide" and g.phase=="hidden" or
               key in ("reaction","jump") and h.t>g.go+.05 or key=="rhythm" and g.cue=="اخبط!" or
               key=="hurdle" and g.phase!="air" or key=="memory" and g.phase=="recall")
        if hit and h.state=="activity":
            name="double_click" if key=="memory" and g.pattern[g.score]=="double" else "click"
            gesture=[Gesture(name,{})]
        h.step(1/60,gesture)
        if not g.key:
            break
    assert "won" in g.last_result,(key,g.last_result,h.state,g.phase,g.score)


def test_game_cancel_during_jump():
    h=Harness()
    assert h.pet.games.start("hurdle")
    tap(h)
    h.pet.games.finish("cancelled")
    h.run(4)
    assert h.pet.body.grounded and h.state!="activity"


def test_focused_hour_and_absence():
    h=Harness(focus_mode=True)
    for i in range(36000):
        h.idle=0
        h.step(.1)
        assert h.pet.speech.text is None and not h.pet.games.key
    h.idle=400
    h.run(4)
    assert h.state=="sleeping"


def test_repeated_gestures_and_drops():
    h=Harness()
    for i in range(7):
        tap(h)
        h.run(2)
    for i in range(13):
        tap(h,"pet")
        h.run(.5)
    assert h.pet.counters["pets"]>0
    for i in range(30):
        tap(h,"hold");tap(h,"drag_start")
        h.move_cursor(200+30*i,300)
        h.step(.05)
        h.step(gestures=[Gesture("release",{"dragged":True})])
        h.run(2)
        assert h.pet.body.grounded



def test_window_closing_under_it_startles_and_drops_it():
    from pixeltoy.physics.collision import Surface
    h=Harness(walk_on_windows=True, autonomous=False)
    p=h.pet
    ledge=Surface(600, p.body.x-200, p.body.x+200, 4242)
    h.ledges=[ledge]
    h.step()
    p.physics.settle(p.body, ledge)
    h.run(1)
    assert p.body.surface.owner==4242
    h.ledges=[]                                   # the window closes
    h.run(.2)
    assert p.speech.category=="hey"
    h.run(3)
    assert p.body.grounded and p.body.surface.owner is None


def test_sleepy_line_survives_falling_asleep():
    h=Harness(seed=4)
    p=h.pet
    p.pers.p.energy=8
    h.hour=23
    for _ in range(60*60*6):
        h.idle=0
        h.step()
        if h.state=="sleeping":
            break
    assert h.state=="sleeping"
    if p.speech.category=="sleepy":               # the roll allowed it to speak
        assert p.speech.text


def test_landing_reaction_depends_on_the_drop():
    h=Harness(autonomous=False)
    p=h.pet
    h.run(2)
    seen=[]
    p.bus.subscribe("routine", lambda e: seen.append(e["context"]))
    # its own little hop: no remark, no leaf shake
    p.behaviors.jump(14, 0, layer=3, reason="test hop")
    h.run(3)
    assert p.speech.category!="land" and "shake" not in seen
    # carried high and dropped: a remark or a leaf shake afterwards
    b=p.body
    x0,y0=b.x,b.y-p.body_h/2
    h.move_cursor(x0,y0)
    tap(h,"hold"); tap(h,"drag_start")
    for k in range(30):
        h.move_cursor(x0, y0-(y0-150)*k/30)
        h.step(1/60)
    h.step(gestures=[Gesture("release",{"dragged":False})])
    h.run(8)
    assert "shake" in seen                        # shook its leaves once steady again


def test_disturbed_sleep_stirs_then_wakes_on_the_third_wiggle():
    from pixeltoy.interaction.controller import command
    h=Harness(seed=2)
    p=h.pet
    h.run(2)
    p.pers.p.energy=20
    command(p.behaviors,"sleep")
    h.run(8)
    assert h.state=="sleeping"
    stirred=[]
    p.bus.subscribe("stirred", lambda e: stirred.append(e))
    wiggle=("shake", {"x": p.body.x+150*p.scale, "y": p.body.y-20})
    for i in range(2):
        h.step(1/30, [], [wiggle])
        h.run(3)
        assert h.state=="sleeping" and p.anim.name in ("stir","sleep")
    assert len(stirred)==2
    h.step(1/30, [], [wiggle])
    h.run(.5)
    assert h.state!="sleeping"


def test_calendar_dates_and_days_together():
    from datetime import datetime
    h=Harness()
    m=h.pet.mind
    assert m.occasion(datetime(2027,10,31,12), 12)=="halloween"
    assert m.occasion(datetime(2027,1,1,9), 9)=="season"
    assert m.occasion(datetime(2027,3,3,9), 9)=="morning"
    m.memory.counts["days"]=6                    # the seventh day together
    assert m.occasion(datetime(2027,3,3,9), 9)=="friendship"
    h.settings.set("birthday","03-03",save=False)
    assert m.occasion(datetime(2027,3,3,9), 9)=="birthday"


def test_slow_repeated_clicks_end_with_a_request_to_stop():
    h=Harness(seed=5)
    p=h.pet
    h.run(2)
    said=[]
    for i in range(6):
        tap(h,"click")
        said.append(p.speech.category)
        h.run(1.4)                               # slower than "rapid clicks"
    assert "enough" in said and p.mind.levels["mildly annoyed"]>0
