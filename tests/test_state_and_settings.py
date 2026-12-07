"""Personality, inactivity detection, settings validation and persistence."""
import json
import os
import shutil
import tempfile
import unittest

from pixeltoy.environment.activity import ActivityMonitor
from pixeltoy.environment.senses import Senses
from pixeltoy.persistence.settings import SCHEMA, Settings, validate
from pixeltoy.persistence.state_store import CharacterState
from pixeltoy.persistence.store import JsonStore
from pixeltoy.personality.attributes import Personality, PersonalityEngine
from tests.fakes import FakeDesktop


class PersonalityTests(unittest.TestCase):
    def test_clamped(self):
        e = PersonalityEngine(Personality(happiness=99, energy=1))
        for _ in range(50):
            e.apply("petted")
            e.apply("hard_landing")
        for v in vars(e.p).values():
            self.assertTrue(0 <= v <= 100)

    def test_activity_costs_and_rest_recovers(self):
        e = PersonalityEngine(Personality(energy=50))
        e.tick(60, "run")
        tired = e.p.energy
        self.assertLess(tired, 50)
        e.tick(60, "sleep")
        self.assertGreater(e.p.energy, tired)

    def test_affection_grows_with_interaction_and_never_decays(self):
        e = PersonalityEngine(Personality(affection=30))
        e.apply("petted")
        self.assertGreater(e.p.affection, 30)
        a = e.p.affection
        e.tick(3600, "idle")
        self.assertEqual(e.p.affection, a)

    def test_no_punishment_for_absence(self):
        e = PersonalityEngine(Personality(happiness=20, energy=5))
        e.restore_after_absence(3 * 3600)
        self.assertGreaterEqual(e.p.happiness, e.profile["happiness"])
        self.assertGreaterEqual(e.p.energy, 85)

    def test_happiness_drifts_to_friendly_baseline(self):
        e = PersonalityEngine(Personality(happiness=10, energy=80))
        e.tick(3600, "idle")
        self.assertGreater(e.p.happiness, 50)

    def test_attributes_change_behavior(self):
        lo = PersonalityEngine(Personality(energy=10))
        hi = PersonalityEngine(Personality(energy=95, happiness=90))
        self.assertLess(lo.speed_factor(), hi.speed_factor())
        self.assertEqual(lo.playfulness(), 0.0)
        self.assertGreater(lo.sleepiness(), hi.sleepiness())
        curious = PersonalityEngine(Personality(curiosity=95, affection=80))
        self.assertGreater(curious.notice_radius(4), lo.notice_radius(4))

    def test_from_dict_rejects_garbage(self):
        p = Personality.from_dict({"happiness": "lots", "energy": 1e9, "curiosity": None,
                                   "affection": float("nan")})
        self.assertEqual(p.energy, 100)
        self.assertEqual(p.happiness, Personality().happiness)


class ActivityTests(unittest.TestCase):
    def test_levels_and_events(self):
        a = ActivityMonitor(120, 300)
        self.assertEqual(a.update(10, 1000), [])
        self.assertEqual([e[0] for e in a.update(130, 1001)], ["user_idle"])
        self.assertEqual([e[0] for e in a.update(310, 1002)], ["user_away"])
        ev = a.update(0.5, 1003)
        self.assertEqual(ev[0][0], "user_returned")
        self.assertGreaterEqual(ev[0][1]["away"], 300)

    def test_straight_to_away(self):
        a = ActivityMonitor(120, 300)
        names = [e[0] for e in a.update(400, 1000)]
        self.assertEqual(names, ["user_idle", "user_away"])

    def test_resume_detected_from_clock_jump(self):
        a = ActivityMonitor()
        a.update(1, 1000)
        ev = a.update(1, 1000 + 7200)
        self.assertEqual(ev[0][0], "system_resumed")

    def test_thresholds_validated(self):
        a = ActivityMonitor()
        a.set_thresholds(600, 60)
        self.assertGreaterEqual(a.sleep_after, a.sit_after)


class SensesTests(unittest.TestCase):
    def test_typing_detected_without_reading_keys(self):
        d = FakeDesktop()
        s = Senses(d, now=0)
        t = 0.0
        for i in range(120):                       # input ticks change, cursor still
            t += 1 / 30
            if i % 5 == 0:
                d.tick += 200
            s.update(t, 1 / 30, 0.1, (0, 0, 1, 1))
        self.assertTrue(s.typing)
        for i in range(200):
            t += 1 / 30
            s.update(t, 1 / 30, 3.0, (0, 0, 1, 1))
        self.assertFalse(s.typing)
        self.assertIn("typing_stopped", [e[0] for e in s.take_events()])

    def test_click_elsewhere_and_wiggle(self):
        d = FakeDesktop()
        s = Senses(d, now=0)
        d.down = True
        s.update(0.1, 0.03, 0, (0, 0, 10, 10))
        t = 0.1
        for i in range(30):
            t += 0.03
            d.pos = (500 + (60 if i % 2 else -60), 500)
            s.update(t, 0.03, 0, (0, 0, 10, 10))
        names = [e[0] for e in s.take_events()]
        self.assertIn("click", names)
        self.assertIn("shake", names)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "settings.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_defaults_valid(self):
        values, problems = validate({})
        self.assertEqual(problems, [])
        for k, f in SCHEMA.items():
            self.assertEqual(values[k], f.default)

    def test_invalid_values_replaced_or_clamped(self):
        values, problems = validate({"scale": "huge", "gravity": 99, "personality": "evil",
                                     "follow": "yes please", "sit_after_min": 10,
                                     "sleep_after_min": 2, "unknown": 1})
        self.assertEqual(values["scale"], 0)
        self.assertEqual(values["gravity"], 2.5)
        self.assertEqual(values["personality"], "balanced")
        self.assertFalse(values["follow"])
        self.assertGreaterEqual(values["sleep_after_min"], values["sit_after_min"])
        self.assertNotIn("unknown", values)
        self.assertGreaterEqual(len(problems), 4)

    def test_roundtrip_and_listeners(self):
        s = Settings.load(self.path)
        seen = []
        s.on_change(lambda k, v: seen.append((k, v)))
        s.set("movement_speed", 1.5)
        s.set("follow", True)
        self.assertEqual(seen, [("movement_speed", 1.5), ("follow", True)])
        s2 = Settings.load(self.path)
        self.assertEqual(s2.movement_speed, 1.5)
        self.assertTrue(s2.follow)

    def test_set_rejects_bad_values(self):
        s = Settings.load(self.path)
        with self.assertRaises(ValueError):
            s.set("personality", "grumpy")
        with self.assertRaises(KeyError):
            s.set("nope", 1)

    def test_corrupt_file_recovered(self):
        with open(self.path, "w") as fh:
            fh.write("{broken json")
        s = Settings.load(self.path)
        self.assertEqual(s.scale, 0)
        self.assertTrue(s.problems)
        self.assertTrue(os.path.exists(self.path + ".corrupt"))

    def test_hand_edited_file_with_bom_is_accepted(self):
        # Notepad and PowerShell's Set-Content can write a UTF-8 byte-order mark.
        with open(self.path, "w", encoding="utf-8-sig") as fh:
            fh.write('{"follow": true, "gravity": 1.5}')
        s = Settings.load(self.path)
        self.assertEqual(s.problems, [])
        self.assertTrue(s.follow)
        self.assertEqual(s.gravity, 1.5)
        self.assertFalse(os.path.exists(self.path + ".corrupt"))

    def test_version_1_file_is_migrated(self):
        with open(self.path, "w") as fh:
            json.dump({"scale": 3, "chase": True, "bubbles": False, "breaks": False,
                       "affection": 43.7, "greeted_day": "2026-12-07"}, fh)
        s = Settings.load(self.path)
        self.assertEqual(s.scale, 3)
        self.assertFalse(s.speech)
        self.assertFalse(s.break_reminders)
        self.assertEqual(s.legacy, {"affection": 43.7, "greeted_day": "2026-12-07"})
        state = CharacterState(os.path.join(self.tmp, "state.json")).load()
        self.assertFalse(state.exists)
        state.adopt_legacy(s.legacy)
        self.assertAlmostEqual(state.personality.affection, 43.7)
        self.assertEqual(state.greeted_day, "2026-12-07")
        state.adopt_legacy({"affection": float("nan")})          # garbage is ignored
        self.assertAlmostEqual(state.personality.affection, 43.7)

    def test_reset(self):
        s = Settings.load(self.path)
        s.set("gravity", 2.0)
        s.reset()
        self.assertEqual(s.gravity, 1.0)

    def test_character_state_roundtrip(self):
        path = os.path.join(self.tmp, "state.json")
        cs = CharacterState(path)
        cs.personality = Personality(happiness=80, energy=40, affection=70, curiosity=20)
        cs.monitor_index, cs.x_frac = 1, 0.25
        cs.counters["pets"] = 12
        self.assertTrue(cs.save())
        back = CharacterState(path).load()
        self.assertEqual(back.personality.affection, 70)
        self.assertEqual(back.x_frac, 0.25)
        self.assertEqual(back.counters["pets"], 12)

    def test_character_state_garbage(self):
        path = os.path.join(self.tmp, "state.json")
        with open(path, "w") as fh:
            json.dump({"x_frac": 7, "monitor_index": "a", "counters": {"pets": -3}}, fh)
        back = CharacterState(path).load()
        self.assertIsNone(back.x_frac)
        self.assertIsNone(back.monitor_index)
        self.assertEqual(back.counters["pets"], 0)

    def test_atomic_save_leaves_no_temp_files(self):
        st = JsonStore(self.path)
        for i in range(5):
            st.save({"i": i})
        self.assertEqual(os.listdir(self.tmp), ["settings.json"])


if __name__ == "__main__":
    unittest.main()
