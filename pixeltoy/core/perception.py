"""One tick's view of the world, filled in by the app (or a test)."""
from dataclasses import dataclass, field


@dataclass
class Perception:
    now: float = 0.0
    wall: float = 0.0
    cursor: tuple = (0, 0)
    cursor_speed: float = 0.0
    cursor_vx: float = 0.0
    cursor_still: float = 0.0
    mouse_down: bool = False
    typing: bool = False
    typing_quiet: float = 99.0
    typing_for: float = 0.0
    active_streak: float = 0.0
    music: bool = False
    audio_level: float = 0.0
    idle: float = 0.0                    # OS idle seconds
    activity: str = "active"             # active | idle | away
    hour: int = 12
    night: bool = False
    monitors: list = field(default_factory=list)
    fullscreen: bool = False             # a fullscreen app is in front (pet's monitor)
    ledges: list = field(default_factory=list)   # window-top surfaces (optional feature)
    battery: tuple = None
