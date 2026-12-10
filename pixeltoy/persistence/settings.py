"""User settings: a typed schema with validation, defaults and change listeners."""
import os
from dataclasses import dataclass, field

from .. import config
from .store import JsonStore


@dataclass(frozen=True)
class Field:
    kind: type                      # bool, int, float or str
    default: object
    lo: float = None
    hi: float = None
    choices: tuple = ()
    label: str = ""

    def clean(self, value):
        """Coerce and validate one value; raises ValueError when unusable."""
        if self.kind is bool:
            if isinstance(value, bool):
                return value
            if isinstance(value, (int, float)) and value in (0, 1):
                return bool(value)
            if isinstance(value, str) and value.lower() in ("true", "false", "1", "0"):
                return value.lower() in ("true", "1")
            raise ValueError(f"not a boolean: {value!r}")
        if self.kind in (int, float):
            if isinstance(value, bool):
                raise ValueError(f"not a number: {value!r}")
            v = self.kind(float(value))
            if v != v:                                  # NaN
                raise ValueError("NaN")
            if self.lo is not None:
                v = max(self.kind(self.lo), v)
            if self.hi is not None:
                v = min(self.kind(self.hi), v)
            return v
        v = str(value)
        if self.label=="Birthday" and v:
            from datetime import datetime
            return datetime.strptime("2000-"+v,"%Y-%m-%d").strftime("%m-%d")
        if self.choices and v not in self.choices:
            raise ValueError(f"{v!r} is not one of {self.choices}")
        return v


SCHEMA = {
    # character
    "scale": Field(int, 0, 0, 8, label="Size (0 = automatic)"),
    "animation_speed": Field(float, 1.0, 0.5, 2.0, label="Animation speed"),
    "movement_speed": Field(float, 1.0, 0.5, 2.0, label="Movement speed"),
    "gravity": Field(float, 1.0, 0.4, 2.5, label="Gravity strength"),
    # interaction
    "sensitivity": Field(float, 1.0, 0.5, 2.0, label="Interaction sensitivity"),
    "follow": Field(bool, False, label="Follow mode"),
    "speech": Field(bool, True, label="Speech bubbles"),
    # behavior
    "personality": Field(str, "balanced", choices=("calm", "balanced", "playful"),
                         label="Personality"),
    "autonomous": Field(bool, True, label="Autonomous behavior"),
    "focus_mode": Field(bool, False, label="Focus mode"),
    "sit_after_min": Field(float, 2.0, 0.5, 60.0, label="Sit after inactivity (min)"),
    "sleep_after_min": Field(float, 5.0, 1.0, 120.0, label="Sleep after inactivity (min)"),
    "react_to_music": Field(bool, True, label="Dance to music"),
    "observe_typing": Field(bool, True, label="Keep me company while I type"),
    "break_reminders": Field(bool, True, label="Break reminders"),
    # desktop
    "always_on_top": Field(bool, True, label="Always on top"),
    "fullscreen": Field(str, "hide", choices=("hide", "quiet", "ignore"),
                        label="During fullscreen apps"),
    "walk_on_windows": Field(bool, False, label="Walk on window tops"),
    "rope_climb": Field(bool, True, label="Climb a rope in the corners"),
    "monitor": Field(int, -1, -1, 15, label="Preferred monitor (-1 = automatic)"),
    "start_with_windows": Field(bool, False, label="Start with Windows"),
    "companion_preset": Field(str, "balanced", choices=("quiet","balanced","playful","custom")),
    **{key: Field(float, 1., 0., 2.) for key in ("dialogue_frequency","roaming","playfulness",
                                                  "interest","expression","rarity")},
    "adaptation": Field(bool, True),
    "time_behaviors": Field(bool, True),
    "typewriter": Field(bool, False),
    "bubble_duration": Field(float, 1., .5, 2.),
    "birthday": Field(str, "",label="Birthday"),
    # developer
    "debug": Field(bool, False, label="Developer debug overlay"),
}


# Version 1 kept a few switches under other names, and the toy's affection
# in the settings file. They are carried over once, then dropped.
LEGACY_RENAMES = {"bubbles": "speech", "breaks": "break_reminders"}
LEGACY_STATE_KEYS = ("affection", "greeted_day")


def migrate_legacy(data):
    """Returns (data with v1 keys renamed, {legacy state values})."""
    data = dict(data)
    for old, new in LEGACY_RENAMES.items():
        if old in data and new not in data:
            data[new] = data[old]
    legacy = {k: data[k] for k in LEGACY_STATE_KEYS if k in data}
    return data, legacy


def validate(data):
    """Clean a raw dict: returns (values, problems). Unknown keys are dropped."""
    values, problems = {}, []
    for key, f in SCHEMA.items():
        if key not in data:
            values[key] = f.default
            continue
        try:
            values[key] = f.clean(data[key])
        except (TypeError, ValueError) as exc:
            values[key] = f.default
            problems.append(f"{key}: {exc}")
    # cross-field rule: sleeping comes after sitting
    if values["sleep_after_min"] < values["sit_after_min"]:
        values["sleep_after_min"] = values["sit_after_min"]
        problems.append("sleep_after_min raised to sit_after_min")
    return values, problems


@dataclass
class Settings:
    values: dict = field(default_factory=lambda: {k: f.default for k, f in SCHEMA.items()})
    store: JsonStore = None
    problems: list = field(default_factory=list)
    _listeners: list = field(default_factory=list)
    legacy: dict = field(default_factory=dict)     # v1 values that belong in the state file

    @classmethod
    def load(cls, path=None):
        store = JsonStore(path or os.path.join(config.data_dir(), "settings.json"))
        raw, legacy = migrate_legacy(store.load())
        values, problems = validate(raw)
        s = cls(values=values, store=store, problems=problems, legacy=legacy)
        if store.recovered:
            s.problems.append("settings file was corrupt and has been reset")
        return s

    def __getattr__(self, key):
        values = self.__dict__.get("values")
        if values is not None and key in values:
            return values[key]
        raise AttributeError(key)

    def get(self, key):
        return self.values[key]

    def set(self, key, value, save=True):
        """Validate and apply one setting. Returns the stored value."""
        if key not in SCHEMA:
            raise KeyError(key)
        new = SCHEMA[key].clean(value)
        old = self.values[key]
        self.values[key] = new
        if key in ("sit_after_min", "sleep_after_min"):
            if self.values["sleep_after_min"] < self.values["sit_after_min"]:
                if key == "sit_after_min":
                    self.values["sleep_after_min"] = new
                else:
                    self.values["sit_after_min"] = new
        if new != old:
            if save:
                self.save()
            for fn in list(self._listeners):
                fn(key, new)
        return new

    def reset(self):
        for key, f in SCHEMA.items():
            self.set(key, f.default, save=False)
        self.save()

    def on_change(self, fn):
        self._listeners.append(fn)

    def save(self):
        if self.store is not None:
            return self.store.save(dict(self.values))
        return False
