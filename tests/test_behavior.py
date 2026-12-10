"""Scenario tests: the whole pet model, headless, with simulated time."""
import random
import unittest

from pixeltoy.core import states as S
from pixeltoy.interaction.gestures import Gesture
from pixeltoy.interaction.controller import command
from tests.fakes import Harness, MON, MON2


def G(name, **data):
    return Gesture(name, data)


class Base(unittest.TestCase):
    def make(self, **kw):
        h = Harness(**kw)
        h.run(0.5)
        return h

    def run_until(self, h, cond, seconds=10.0, dt=1 / 60):
        for _ in range(int(seconds / dt)):
            h.step(dt)
            if cond(h):
                return True
        return False

    def visited(self, h, *names):
        seen = [t[2] for t in h.pet.machine.history]
        return all(n in seen for n in names)


class ActivityTests(Base):
    def test_sits_after_two_minutes_and_sleeps_after_five(self):
        h = self.make()
        h.idle = 119.0
        self.assertTrue(self.run_until(h, lambda h: h.state == S.SITTING, 5))
        self.assertEqual(h.pet.machine.data.get("why"), "user_idle")
        h.idle = 299.0
        self.assertTrue(self.run_until(h, lambda h: h.state == S.SLEEPING, 5))

    def test_thresholds_are_configurable(self):
        h = self.make(sit_after_min=1.0, sleep_after_min=3.0)
        h.idle = 61.0
        self.assertTrue(self.run_until(h, lambda h: h.state == S.SITTING, 3))
        h.idle = 181.0
        self.assertTrue(self.run_until(h, lambda h: h.state == S.SLEEPING, 3))

    def test_returning_user_wakes_stretches_and_greets(self):
        h = self.make()
        h.idle = 400.0
        self.assertTrue(self.run_until(h, lambda h: h.state == S.SLEEPING, 5))
        h.run(2)
        h.move_cursor(800, 900)
        self.assertTrue(self.run_until(h, lambda h: h.state == S.WAKING, 2))
        self.assertTrue(self.run_until(h, lambda h: h.state == S.STRETCHING, 3))
        self.assertTrue(self.run_until(h, lambda h: h.state in (S.HAPPY, S.JUMPING), 4))

    def test_system_resume_wakes_it(self):
        h = self.make()
        h.pet.machine.force(S.SLEEPING, 3, "test", why="commanded")
        h.wall += 3600                       # the PC slept for an hour
        self.assertTrue(self.run_until(h, lambda h: h.state == S.WAKING, 1))


class MouseTests(Base):
    def test_click_happy_jump(self):
        h = self.make()
        h.step(gestures=[G("click")])
        self.assertEqual(h.state, S.JUMPING)
        self.assertTrue(self.run_until(h, lambda h: h.state == S.HAPPY, 4))
        self.assertTrue(self.visited(h, S.FALLING, S.LANDING))

    def test_click_while_sleeping_wakes_first(self):
        h = self.make()
        h.pet.machine.force(S.SLEEPING, 3, "test", why="tired")
        h.run(1)
        h.step(gestures=[G("click")])
        self.assertEqual(h.state, S.WAKING)
        self.assertFalse(self.visited(h, S.JUMPING))

    def test_double_click_plays(self):
        h = self.make()
        h.step(gestures=[G("double_click")])
        self.assertEqual(h.state, S.PLAYING)

    def test_click_while_landing_is_ignored(self):
        h = self.make()
        h.pet.machine.force(S.LANDING, 2, "test")
        h.step(gestures=[G("click")])
        self.assertEqual(h.state, S.LANDING)

    def test_hold_then_release_near_ground_lands_gently(self):
        h = self.make()
        b = h.pet.body
        h.cursor = (b.x, b.y - 20)
        h.step(gestures=[G("hold")])
        self.assertEqual(h.state, S.PICKED_UP)
        h.run(0.5)
        self.assertLess(b.y, MON.work[3])               # lifted a little
        h.step(gestures=[G("release", dragged=False)])
        self.assertEqual(h.state, S.LANDING)
        self.assertTrue(b.grounded)

    def test_drag_and_drop_from_high_falls_and_recovers(self):
        h = self.make()
        b = h.pet.body
        h.cursor = (b.x, b.y - 20)
        h.step(gestures=[G("drag_start")])
        self.assertEqual(h.state, S.DRAGGED)
        for i in range(30):                               # carry it up and across
            h.cursor = (b.x + 10, 200 - i)
            h.step()
        self.assertTrue(h.pet.dyn_fx and h.pet.dyn_fx["lift"] == 3)   # legs dangle
        h.step(gestures=[G("release", dragged=True)])
        self.assertEqual(h.state, S.FALLING)
        self.assertTrue(self.run_until(h, lambda h: h.state in (S.RECOVERING, S.LANDING), 5))
        self.assertTrue(self.run_until(h, lambda h: h.pet.body.grounded and
                                       h.state not in S.PHYSICAL, 5))
        self.assertAlmostEqual(b.y, MON.work[3])

    def test_drag_while_jumping(self):
        h = self.make()
        h.step(gestures=[G("click")])
        h.run(0.3)
        h.step(gestures=[G("drag_start")])
        self.assertEqual(h.state, S.DRAGGED)

    def test_petting(self):
        h = self.make()
        h.step(gestures=[G("pet")])
        self.assertEqual(h.state, S.PETTED)
        before = h.pers.p.happiness
        for _ in range(4):
            h.run(0.5)
            h.step(gestures=[G("pet")])
        self.assertGreater(h.pers.p.happiness, before)
        self.assertTrue(self.run_until(h, lambda h: h.state == S.HAPPY, 2))

    def test_hover_makes_it_curious(self):
        h = self.make()
        h.step(gestures=[G("hover_start")])
        self.assertEqual(h.state, S.CURIOUS)
        h.run(0.5)
        h.step(gestures=[G("hover_end")])
        self.assertNotEqual(h.state, S.CURIOUS)

    def test_rapid_clicks_dizzy_not_stuck(self):
        h = self.make()
        h.step(gestures=[G("rapid_clicks")])
        self.assertEqual(h.state, S.RECOVERING)
        self.assertTrue(self.run_until(h, lambda h: h.state not in S.PHYSICAL and
                                       h.state != S.SITTING, 6))


class ModeTests(Base):
    def test_follow_walks_runs_stops_and_sits(self):
        h = self.make(follow=True)
        self.assertTrue(self.run_until(h, lambda h: h.state == S.FOLLOWING, 2))
        b = h.pet.body
        h.move_cursor(b.x + 300, 600)
        h.cursor_still = 0.0
        self.assertTrue(self.run_until(h, lambda h: h.pet.machine.data["sub"] == "walk", 2))
        h.move_cursor(b.x + 1500 if b.x < 400 else 60, 600)
        self.assertTrue(self.run_until(h, lambda h: h.pet.machine.data["sub"] == "run", 2))
        self.assertTrue(self.run_until(h, lambda h: h.pet.machine.data["sub"] == "stand", 15))
        self.assertLess(abs(h.cursor[0] - b.x), 60 * h.pet.scale)
        self.assertTrue(self.run_until(h, lambda h: h.pet.machine.data["sub"] == "sit", 8))

    def test_follow_stops_when_cursor_close(self):
        h = self.make(follow=True)
        h.run(1)
        h.move_cursor(h.pet.body.x + 10, 500)
        h.run(2)
        self.assertEqual(h.pet.machine.data["sub"], "stand")
        self.assertLess(abs(h.pet.body.vx), 1)

    def test_follow_crosses_to_other_monitor(self):
        h = self.make(follow=True, monitors=(MON, MON2))
        h.run(1)
        h.move_cursor(2500, 500)
        self.assertTrue(self.run_until(h, lambda h: h.pet.monitor == MON2, 4))
        self.assertTrue(MON2.work[0] <= h.pet.body.x <= MON2.work[2])

    def test_focus_mode_is_quiet_and_still(self):
        h = self.make(focus_mode=True)
        self.assertTrue(self.run_until(h, lambda h: h.state == S.FOCUS, 2))
        x = h.pet.body.x
        h.run(60)
        self.assertEqual(h.state, S.FOCUS)
        self.assertAlmostEqual(h.pet.body.x, x)
        self.assertIsNone(h.pet.speech.text)

    def test_focus_switched_on_during_landing_waits(self):
        h = self.make()
        h.pet.machine.force(S.LANDING, 2, "test")
        h.pet.anim.play("land", force=True)
        h.settings.set("focus_mode", True, save=False)
        command(h.pet.behaviors, "focus")
        self.assertEqual(h.state, S.LANDING)
        self.assertTrue(self.run_until(h, lambda h: h.state == S.FOCUS, 3))

    def test_menu_sleep_then_wake(self):
        h = self.make()
        command(h.pet.behaviors, "sleep")
        self.assertEqual(h.state, S.SLEEPING)
        h.run(3)
        command(h.pet.behaviors, "wake")
        self.assertEqual(h.state, S.WAKING)

    def test_autonomous_off_stays_put(self):
        h = self.make(autonomous=False)
        x = h.pet.body.x
        h.idle = 0
        for _ in range(60):
            h.idle = 0
            h.run(1)
        self.assertAlmostEqual(h.pet.body.x, x, delta=1)


class SafetyTests(Base):
    def test_monitor_disconnect_relocates_to_visible_screen(self):
        h = self.make(monitors=(MON, MON2))
        h.pet.set_monitor(MON2)
        h.pet.body.x = 3000
        h.pet.update_monitors([MON])
        h.monitors = [MON]
        self.assertTrue(self.run_until(h, lambda h: h.pet.body.grounded and
                                       h.state not in S.PHYSICAL, 6))
        self.assertTrue(MON.work[0] <= h.pet.body.x <= MON.work[2])

    def test_teleported_off_screen_comes_back(self):
        h = self.make()
        h.pet.body.x = -5000
        h.step()
        self.assertTrue(self.run_until(h, lambda h: h.pet.body.grounded, 6))
        self.assertTrue(MON.work[0] <= h.pet.body.x <= MON.work[2])

    def test_long_random_session_never_stuck_or_lost(self):
        """Ten simulated minutes of random input: always valid, never stuck."""
        rng = random.Random(7)
        h = self.make(seed=11)
        names = ["click", "double_click", "hold", "drag_start", "release", "pet",
                 "hover_start", "hover_end", "rapid_clicks"]
        stuck_since = {}
        for i in range(60 * 600):
            gestures = []
            if rng.random() < 0.004:
                gestures.append(G(rng.choice(names), dragged=rng.random() < 0.5))
            if rng.random() < 0.01:
                h.move_cursor(rng.uniform(0, 1920), rng.uniform(0, 1040))
            if rng.random() < 0.0005:
                h.idle = rng.choice([0, 130, 320])
            h.step(gestures=gestures)
            b = h.pet.body
            st = h.state
            if st not in S.HELD:
                self.assertTrue(-1 <= b.x <= 1921 and 0 <= b.y <= 1041, (i, st, b))
            if st in S.HELD:
                if rng.random() < 0.02:
                    h.step(gestures=[G("release", dragged=True)])
            spec = S.SPECS[st]
            self.assertLessEqual(h.pet.machine.time_in_state, spec.max_time + 0.5, st)
            p = h.pers.p
            for v in (p.happiness, p.energy, p.affection, p.curiosity):
                self.assertTrue(0 <= v <= 100)


class DecisionTests(Base):
    def test_low_energy_prefers_rest(self):
        h = self.make()
        h.pers.p.energy = 10
        names = [n for n, *_ in h.pet.decider.options()]
        best = h.pet.decider.choose()[0]
        self.assertIn(best, ("sit", "nap", "rest"))
        self.assertNotIn("zoomies", names)

    def test_choice_is_explained(self):
        h = self.make()
        h.pet.machine.complete()
        h.step()
        self.assertTrue(h.pet.reason_detail or h.pet.machine.reason)

    def test_does_not_repeat_the_same_choice_forever(self):
        h = self.make(seed=5)
        picks = []
        for _ in range(14):
            picks.append(h.pet.decider.choose()[0])
            h.pet.decider.recent = (h.pet.decider.recent + [picks[-1]])[-6:]
        self.assertGreater(len(set(picks)), 2)
        # walking is what she mostly does
        self.assertGreater(picks.count("wander"), len(picks) / 2)


class WalkingAndRopeTests(Base):
    def keep_active(self, h):
        h.idle = 0.0                           # the user is at the computer

    def test_walks_most_of_the_time_and_naps_when_tired(self):
        from pixeltoy.personality.attributes import Personality
        h = self.make(personality=Personality(energy=34.0), rope_climb=False)
        start = h.pet.pers.p.energy
        walked = 0.0
        for _ in range(int(400 * 30)):
            h.step(1 / 30)
            self.keep_active(h)
            walked += (1 / 30) if h.state == S.WALKING else 0.0
            if h.state == S.SLEEPING:
                break
        self.assertEqual(h.state, S.SLEEPING)
        self.assertEqual(h.pet.machine.data.get("why"), "tired")
        self.assertLess(h.pet.pers.p.energy, start)
        self.assertGreater(walked, 60)          # it got tired by walking

    def climb(self, h, side=-1):
        S_ = h.pet.scale
        x0, _, x1, _ = h.pet.bounds
        tx = x0 + h.pet.half_w + 3 * S_ if side < 0 else x1 - h.pet.half_w - 3 * S_
        h.pet.machine.request(S.WALKING, 3, "test: to the corner", purpose="rope",
                              target=tx, side=side)
        seen = {"phases": set(), "top": 1e9, "rope": set()}

        def check(h):
            if h.state == S.CLIMBING:
                seen["phases"].add(h.pet.machine.data["phase"])
            seen["top"] = min(seen["top"], h.pet.body.y)
            seen["rope"].add(h.pet.rope.phase)
            if h.state == S.LANDING and "land_x" not in seen:
                seen["land_x"] = h.pet.body.x
            self.keep_active(h)
        return seen, check

    def test_walks_to_a_corner_kicks_the_rope_up_and_climbs(self):
        import pixeltoy.core.behaviors as B
        h = self.make(seed=3)
        old, B.ROPE_MISS = B.ROPE_MISS, 0.0
        try:
            seen, check = self.climb(h, side=-1)
            h.run(60, dt=1 / 30, check=check)
        finally:
            B.ROPE_MISS = old
        self.assertTrue({"aim", "kick", "watch", "climb", "top", "slide"} <= seen["phases"])
        self.assertTrue({"flying", "hooked", "dropping"} <= seen["rope"])
        top = h.pet.bounds[1] + h.pet.body_h + 8 * h.pet.scale
        self.assertLessEqual(seen["top"], top + 1)            # reached the top corner
        self.assertTrue(h.pet.body.grounded)                  # and slid back down
        self.assertTrue(h.pet.on_floor)
        self.assertLess(seen["land_x"], h.pet.bounds[0] + 3 * h.pet.half_w)   # in the corner
        self.assertFalse(h.pet.rope.active)                   # the rope is gone again
        self.assertNotEqual(h.state, S.CLIMBING)

    def test_a_missed_throw_is_tried_again(self):
        import pixeltoy.core.behaviors as B
        h = self.make(seed=4)
        old, B.ROPE_MISS = B.ROPE_MISS, 1.0
        try:
            seen, check = self.climb(h, side=1)
            tries = []
            h.run(60, dt=1 / 30, check=lambda h: (check(h), tries.append(
                h.pet.machine.data.get("tries", 0) if h.state == S.CLIMBING else 0)))
        finally:
            B.ROPE_MISS = old
        self.assertIn("fallen", seen["rope"])
        self.assertEqual(max(tries), 2)
        self.assertIn("top", seen["phases"])

    def test_picked_up_off_the_rope_drops_it(self):
        h = self.make(seed=3)
        seen, check = self.climb(h, side=-1)
        self.assertTrue(self.run_until(
            h, lambda h: (check(h), h.state == S.CLIMBING
                          and h.pet.machine.data["phase"] == "climb"
                          and h.pet.machine.time_in_state > 4)[1], 60))
        h.cursor = (h.pet.body.x, h.pet.body.y - 10)
        h.step(gestures=[G("hold")])
        self.assertEqual(h.state, S.PICKED_UP)
        self.assertEqual(h.pet.rope.phase, "dropping")
        h.step(gestures=[G("release")])
        self.assertTrue(self.run_until(h, lambda h: h.pet.body.grounded and not h.pet.rope.active, 10))


if __name__ == "__main__":
    unittest.main()


class TransientTests(Base):
    def test_turn_completes_while_following(self):
        h = self.make(follow=True)
        h.run(1)
        h.pet.facing = 1
        h.move_cursor(h.pet.body.x - 30 * h.pet.scale, 500)
        h.pet.machine.request(S.TURNING, 7, "test")
        self.assertTrue(self.run_until(h, lambda h: h.state == S.FOLLOWING, 2))
        self.assertEqual(h.pet.machine.history[-1][4], "resume")
        self.assertEqual(h.pet.facing, -1)
