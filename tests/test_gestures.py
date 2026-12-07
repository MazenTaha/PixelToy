import unittest

from pixeltoy.interaction.gestures import GestureRecognizer


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.g = GestureRecognizer(scale=4, sensitivity=1.0, double_click_time=0.3)
        self.t = 0.0
        self.pos = (500, 500)
        self.down = False

    def tick(self, seconds=0.0, inside=True):
        out = []
        n = max(1, int(seconds / 0.016))
        for _ in range(n):
            self.t += 0.016
            out += [x.name for x in self.g.update(self.t, self.pos, inside, self.down)]
        return out

    def press(self):
        self.down = True
        self.g.press(*self.pos, self.t)
        return [x.name for x in self.g.take()]

    def release(self):
        self.down = False
        self.g.release(*self.pos, self.t)
        return [x.name for x in self.g.take()]

    def test_single_click_reported_after_double_click_window(self):
        self.press(); self.tick(0.05); self.release()
        self.assertNotIn("click", self.tick(0.1))
        self.assertIn("click", self.tick(0.4))

    def test_double_click_never_also_clicks(self):
        self.press(); self.tick(0.05); self.release(); self.tick(0.08)
        self.press(); self.tick(0.05)
        self.assertEqual(self.release(), ["double_click"])
        self.assertNotIn("click", self.tick(1.0))

    def test_hold(self):
        self.press()
        out = self.tick(0.6)
        self.assertIn("hold", out)
        self.assertEqual(self.release(), ["release"])
        self.assertNotIn("click", self.tick(1.0))

    def test_drag_cancels_click(self):
        self.press(); self.tick(0.05)
        self.pos = (540, 500)
        self.assertIn("drag_start", self.tick(0.02))
        self.assertEqual(self.release(), ["release"])
        self.assertNotIn("click", self.tick(1.0))

    def test_rapid_clicks_debounced(self):
        names = []
        for _ in range(7):
            names += self.press(); self.tick(0.03); names += self.release(); self.tick(0.05)
        names += self.tick(1.0)
        self.assertEqual(names.count("rapid_clicks"), 1)
        self.assertNotIn("click", names)

    def test_hover_start_and_end(self):
        self.assertIn("hover_start", self.tick(0.5, inside=True))
        self.assertIn("hover_end", self.tick(0.5, inside=False))

    def test_petting_needs_back_and_forth(self):
        out = []
        for i in range(60):                      # one-way sweep: not petting
            self.pos = (400 + i * 3, 500)
            out += self.tick(0.016)
        self.assertNotIn("pet", out)
        out = []
        for i in range(90):                      # rubbing: petting
            self.pos = (500 + (40 if (i // 8) % 2 else -40) * ((i % 8) / 8), 500)
            out += self.tick(0.016)
        self.assertIn("pet", out)

    def test_no_hover_or_petting_while_pressed(self):
        self.press()
        out = []
        for i in range(40):
            self.pos = (500 + (i % 2) * 3, 500)
            out += self.tick(0.016)
        self.assertNotIn("pet", out)
        self.assertNotIn("hover_start", out)

    def test_lost_release_is_synthesized(self):
        self.press(); self.tick(0.6)               # holding
        self.down = False                          # released elsewhere, event lost
        self.assertIn("release", self.tick(0.3))

    def test_sensitivity_changes_thresholds(self):
        a = GestureRecognizer(4, 0.5)
        b = GestureRecognizer(4, 2.0)
        self.assertGreater(a.pet_dist, b.pet_dist)
        self.assertGreater(a.hold_time, b.hold_time)


if __name__ == "__main__":
    unittest.main()
