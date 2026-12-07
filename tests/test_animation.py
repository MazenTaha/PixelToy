import os
import shutil
import tempfile
import unittest

from PIL import Image

from pixeltoy import config
from pixeltoy.animation.controller import AnimationController
from pixeltoy.animation.definitions import ANIMATIONS, AnimDef, F, all_frame_keys
from pixeltoy.animation.procedural import FX, apply_fx, OUTLINE, LEG_BROWN, pixels
from pixeltoy.animation.sprites import AssetError, SpriteManager
from tests.fakes import sprites


class ControllerTests(unittest.TestCase):
    def test_loop_wraps(self):
        c = AnimationController()
        c.play("idle")
        for _ in range(int(ANIMATIONS["idle"].length / 0.01) + 5):
            c.update(0.01)
        self.assertEqual(c.name, "idle")
        self.assertFalse(c.done)

    def test_once_fires_callback_and_chains(self):
        c = AnimationController()
        fired = []
        c.play("sit_down", on_complete=lambda: fired.append(1))
        for _ in range(60):
            c.update(0.02)
        self.assertEqual(fired, [1])
        self.assertEqual(c.name, "sit")

    def test_hold_keeps_last_frame(self):
        c = AnimationController()
        fired = []
        c.play("crouch", on_complete=lambda: fired.append(1))
        for _ in range(50):
            c.update(0.02)
        self.assertEqual(fired, [1])
        self.assertEqual(c.frame, ANIMATIONS["crouch"].frames[-1])

    def test_non_interruptible_refuses_unless_forced(self):
        c = AnimationController()
        c.play("land")
        self.assertFalse(c.play("idle"))
        self.assertEqual(c.name, "land")
        self.assertTrue(c.play("dangle", force=True))

    def test_interrupted_callback_does_not_fire(self):
        c = AnimationController()
        fired = []
        c.play("stretch", on_complete=lambda: fired.append(1))
        c.update(0.1)
        c.play("walk")
        for _ in range(100):
            c.update(0.05)
        self.assertEqual(fired, [])

    def test_speed_setting(self):
        a, b = AnimationController(), AnimationController()
        b.speed_setting = 2.0
        a.play("walk"); b.play("walk")
        a.update(0.1); b.update(0.1)
        self.assertGreater(b.index, a.index)

    def test_huge_dt_does_not_hang(self):
        c = AnimationController()
        c.play("idle")
        c.update(10_000.0)

    def test_custom_definition(self):
        defs = {"idle": ANIMATIONS["idle"],
                "x": AnimDef("x", (F("idle_0", 0.1), F("idle_1", 0.1)), "once")}
        c = AnimationController(defs)
        c.play("x")
        c.update(0.25)
        self.assertTrue(c.done)


class AssetTests(unittest.TestCase):
    def test_every_animation_frame_exists(self):
        sm = sprites()
        for key in all_frame_keys():
            self.assertTrue(sm.has(key), key)
        self.assertEqual(sm.problems, [])

    def test_all_animations_render_at_scale(self):
        sm = sprites()
        for a in ANIMATIONS.values():
            for f in a.frames:
                im = sm.image(f.key, f.fx, -1, 3)
                self.assertEqual(im.size, (sm.art_w * 3, sm.art_h * 3))


class ProceduralTests(unittest.TestCase):
    def setUp(self):
        self.base = sprites().raw["idle_0"]
        self.colors = set(c for c in pixels(self.base) if c[3])

    def bottom_row(self, im):
        w, h = im.size
        return [im.getpixel((x, h - 1)) for x in range(w)]

    def test_transforms_add_no_new_colours(self):
        for fx in (FX(leaf=2), FX(tilt=-3), FX(squash=2), FX(squash=-1), FX(face_x=1),
                   FX(face_y=-1), FX(legs=1)):
            im = apply_fx(self.base, fx)
            new = set(c for c in pixels(im) if c[3]) - self.colors
            self.assertEqual(new, set(), fx)

    def test_lift_only_adds_leg_colours(self):
        im = apply_fx(self.base, FX(lift=3))
        new = set(c for c in pixels(im) if c[3]) - self.colors
        self.assertTrue(new <= {OUTLINE, LEG_BROWN})

    def test_feet_stay_anchored(self):
        for fx in (FX(leaf=2), FX(tilt=3), FX(squash=2), FX(lift=3), FX(face_x=-1)):
            self.assertEqual(self.bottom_row(apply_fx(self.base, fx)), self.bottom_row(self.base))

    def test_glance_keeps_the_eyes(self):
        def dark(im):
            return sum(1 for c in pixels(im) if c[3] and sum(c[:3]) < 200)
        self.assertEqual(dark(apply_fx(self.base, FX(face_x=1))), dark(self.base))

    def test_two_legs_when_lifted(self):
        sm = sprites()
        self.assertEqual(len(sm.anat("idle_0").feet_x), 2)


class SpriteFallbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.frames = os.path.join(self.tmp, "frames")
        shutil.copytree(config.FRAMES_DIR, self.frames)
        self.meta = os.path.join(self.tmp, "frames.json")
        shutil.copy(config.FRAMES_META, self.meta)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_frame_uses_neighbour(self):
        os.remove(os.path.join(self.frames, "run_3.png"))
        sm = SpriteManager(self.frames, self.meta)
        self.assertEqual(sm.resolve("run_3"), "run_2")
        self.assertTrue(sm.problems)

    def test_corrupt_frame_is_skipped(self):
        with open(os.path.join(self.frames, "walk_1.png"), "wb") as fh:
            fh.write(b"not a png")
        sm = SpriteManager(self.frames, self.meta)
        self.assertNotIn("walk_1", sm.raw)
        sm.image("walk_1", FX(), 1, 2)

    def test_missing_metadata_scans_folder(self):
        os.remove(self.meta)
        sm = SpriteManager(self.frames, self.meta)
        self.assertIn("idle_0", sm.raw)

    def test_missing_standing_frame_is_fatal(self):
        os.remove(os.path.join(self.frames, "idle_0.png"))
        with self.assertRaises(AssetError):
            SpriteManager(self.frames, self.meta)

    def test_wrong_size_frame_rejected(self):
        Image.new("RGBA", (10, 10), (255, 0, 0, 255)).save(os.path.join(self.frames, "sit_2.png"))
        sm = SpriteManager(self.frames, self.meta)
        self.assertNotIn("sit_2", sm.raw)


if __name__ == "__main__":
    unittest.main()
