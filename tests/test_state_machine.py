import unittest

from pixeltoy.core.machine import StateMachine
from pixeltoy.core import states as S


class StateMachineTests(unittest.TestCase):
    def setUp(self):
        self.m = StateMachine(now=0.0)
        self.entered = []
        for name in S.SPECS:
            self.m.enter_hooks[name] = lambda data, n=name: self.entered.append(n)

    def test_higher_priority_replaces_lower(self):
        self.m.force(S.WALKING, 6, "wander")
        self.assertTrue(self.m.request(S.SITTING, 5, "you went idle"))
        self.assertEqual(self.m.state, S.SITTING)

    def test_lower_priority_is_refused(self):
        self.m.force(S.PETTED, 3, "petting")
        self.assertFalse(self.m.request(S.WALKING, 6, "wander"))
        self.assertEqual(self.m.state, S.PETTED)

    def test_non_interruptible_only_yields_to_physical(self):
        self.m.force(S.LANDING, 2, "land")
        self.assertFalse(self.m.request(S.HAPPY, 3, "click"))
        self.assertTrue(self.m.request(S.DRAGGED, 2, "grabbed"))

    def test_finished_state_accepts_anything(self):
        self.m.force(S.PETTED, 3, "petting")
        self.m.complete()
        self.assertTrue(self.m.request(S.WALKING, 6, "wander"))

    def test_cooldown_blocks_repeat(self):
        self.m.force(S.PLAYING, 6, "play")
        self.m.request(S.IDLE, 6, "rest")                 # leaving starts the cooldown
        self.m.complete()
        self.assertFalse(self.m.request(S.PLAYING, 6, "again"))
        self.m.update(10.0)
        self.assertTrue(self.m.request(S.PLAYING, 6, "later"))

    def test_physical_layer_ignores_cooldown(self):
        self.m.force(S.FALLING, 2, "fall")
        self.m.cooldowns[S.LANDING] = 99
        self.assertTrue(self.m.request(S.LANDING, 2, "touchdown"))

    def test_transient_state_resumes_previous(self):
        self.m.force(S.SITTING, 6, "rest", dur=30)
        self.m.update(2.0)
        self.assertTrue(self.m.request(S.BLINKING, 7, "blink"))
        self.m.complete("blinked")
        self.assertEqual(self.m.state, S.SITTING)
        self.assertEqual(self.m.data["dur"], 30)
        self.assertAlmostEqual(self.m.time_in_state, 2.0)

    def test_queued_request_runs_when_allowed(self):
        self.m.force(S.LANDING, 2, "land")
        self.assertFalse(self.m.request(S.FOCUS, 4, "focus on", queue=True))
        self.m.complete()
        self.m.update(0.1)
        self.assertEqual(self.m.state, S.FOCUS)

    def test_watchdog_never_lets_a_state_hang(self):
        self.m.force(S.LANDING, 2, "land")
        self.m.update(S.SPECS[S.LANDING].max_time + 0.1)
        self.assertTrue(self.m.finished)
        self.assertIn("watchdog", self.m.reason)

    def test_every_state_has_a_spec_and_animation(self):
        from pixeltoy.animation.definitions import ANIMATIONS
        for spec in S.SPECS.values():
            self.assertIn(spec.anim, ANIMATIONS, spec.name)
            self.assertGreater(spec.max_time, 0)
            self.assertTrue(spec.entry and spec.exit, spec.name)


if __name__ == "__main__":
    unittest.main()
