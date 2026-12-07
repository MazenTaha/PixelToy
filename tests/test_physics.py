import unittest

from pixeltoy.physics import collision
from pixeltoy.physics.engine import Body, PhysicsEngine, PhysicsParams
from pixeltoy.physics.movement import MovementController

WORK = (0, 0, 1920, 1040)


def drop(fps, height=600.0, vx=0.0):
    eng = PhysicsEngine(PhysicsParams(scale=4))
    b = Body(x=900, y=WORK[3] - height)
    eng.launch(b, vx, 0.0)
    t, dt = 0.0, 1.0 / fps
    surfaces = [collision.floor_of(WORK)]
    while t < 10:
        landing, _ = eng.step_air(b, dt, WORK, surfaces, 40, 100)
        t += dt
        if landing:
            return t, landing, b
    raise AssertionError("never landed")


class PhysicsTests(unittest.TestCase):
    def test_frame_rate_independent(self):
        results = [drop(fps)[0] for fps in (30, 60, 144)]
        self.assertLess(max(results) - min(results), 1 / 25)

    def test_fall_time_matches_gravity(self):
        t, landing, _ = drop(240, height=600.0)
        g = 560 * 4
        self.assertAlmostEqual(t, (2 * 600 / g) ** 0.5, delta=0.02)
        self.assertGreater(landing.impact, 0)
        self.assertAlmostEqual(landing.height, 150, delta=2)        # 600 px / scale 4

    def test_lands_exactly_on_floor(self):
        _, _, b = drop(60)
        self.assertEqual(b.y, WORK[3])
        self.assertTrue(b.grounded)
        self.assertEqual(b.vx, 0)

    def test_wall_bounce_stays_in_bounds(self):
        eng = PhysicsEngine(PhysicsParams(scale=4))
        b = Body(x=1800, y=300)
        eng.launch(b, 5000.0, -500.0)
        walls = []
        for _ in range(300):
            landing, wall = eng.step_air(b, 1 / 60, WORK, [collision.floor_of(WORK)], 40, 100)
            walls.append(wall)
            self.assertTrue(40 <= b.x <= 1880)
            if landing:
                break
        self.assertIn(1, walls)

    def test_ceiling(self):
        eng = PhysicsEngine(PhysicsParams(scale=4))
        b = Body(x=500, y=200)
        eng.launch(b, 0.0, -5000.0)
        eng.step_air(b, 0.1, WORK, [collision.floor_of(WORK)], 40, 100)
        self.assertGreaterEqual(b.y - 100, WORK[1])

    def test_lands_on_window_ledge(self):
        eng = PhysicsEngine(PhysicsParams(scale=4))
        ledge = collision.Surface(500, 300, 900, 1234)
        b = Body(x=600, y=300)
        eng.launch(b, 0.0, 0.0)
        for _ in range(200):
            landing, _ = eng.step_air(b, 1 / 60, WORK, [collision.floor_of(WORK), ledge], 40, 100)
            if landing:
                break
        self.assertEqual(landing.surface.owner, 1234)
        self.assertEqual(b.y, 500)

    def test_acceleration_is_gradual(self):
        eng = PhysicsEngine(PhysicsParams(scale=4))
        b = Body(x=500, y=1040, grounded=True)
        eng.drive(b, 200.0, 1 / 60)
        self.assertLess(b.vx, 200.0)
        self.assertGreater(b.vx, 0)
        for _ in range(120):
            eng.drive(b, 200.0, 1 / 60)
        self.assertEqual(b.vx, 200.0)

    def test_arrives_without_overshoot(self):
        eng = PhysicsEngine(PhysicsParams(scale=4))
        mc = MovementController(eng)
        b = Body(x=200, y=1040, grounded=True)
        max_x = 0
        for _ in range(600):
            arrived, _, _ = mc.steer_to(b, 800, 300, 1 / 60, WORK, 40, 8)
            max_x = max(max_x, b.x)
            if arrived:
                break
        self.assertTrue(arrived)
        self.assertLess(max_x, 812)

    def test_screen_edge_stops_walking(self):
        eng = PhysicsEngine(PhysicsParams(scale=4))
        b = Body(x=1870, y=1040, grounded=True, vx=300)
        wall = eng.step_ground(b, 0.5, WORK, 40)
        self.assertEqual(wall, 1)
        self.assertEqual(b.x, 1880)
        self.assertEqual(b.vx, 0)

    def test_huge_dt_is_capped(self):
        eng = PhysicsEngine(PhysicsParams(scale=4))
        b = Body(x=500, y=100)
        eng.launch(b, 0, 0)
        eng.step_air(b, 30.0, WORK, [collision.floor_of(WORK)], 40, 100)
        self.assertLess(b.y, 300)


class CollisionTests(unittest.TestCase):
    def test_window_ledges_clip_covered_parts(self):
        wins = [(1, (400, 200, 800, 600)),       # front
                (2, (200, 300, 1200, 900))]      # behind, top edge partly covered
        led = collision.window_ledges(wins, WORK, min_len=50)
        segs = sorted((s.owner, s.x0, s.x1) for s in led)
        self.assertEqual(segs, [(1, 400, 800), (2, 200, 400), (2, 800, 1200)])

    def test_maximised_windows_are_not_ledges(self):
        self.assertEqual(collision.window_ledges([(1, (0, 0, 1920, 1040))], WORK, 50), [])

    def test_support_and_clamp(self):
        s = [collision.floor_of(WORK)]
        self.assertIsNotNone(collision.support_at(s, 100, 1040, 5, 3))
        self.assertIsNone(collision.support_at(s, 100, 900, 5, 3))
        self.assertEqual(collision.clamp_x(-50, WORK, 40), (40, -1))

    def test_nearest_rect(self):
        rects = [(0, 0, 100, 100), (100, 0, 200, 100)]
        self.assertEqual(collision.nearest_rect(rects, 150, 50), 1)
        self.assertEqual(collision.nearest_rect(rects, 500, 50), 1)
        self.assertEqual(collision.nearest_rect(rects, -500, 50), 0)


if __name__ == "__main__":
    unittest.main()
