"""Is the user here? Uses only the OS idle time (GetLastInputInfo).

Levels
  active  - recent input
  idle    - no input for `sit_after` seconds   (the toy sits down)
  away    - no input for `sleep_after` seconds (the toy goes to sleep)

Events (name, data): ("user_idle", {}), ("user_away", {}),
("user_returned", {"away": seconds}), ("system_resumed", {"gap": seconds}). A resume is detected when the wall clock
jumps far more than the time between two updates (the PC slept); the app can
also report it directly from WM_POWERBROADCAST via `notify_resume()`.
"""


class ActivityMonitor:
    RESUME_GAP = 20.0             # seconds without an update = the PC was asleep

    def __init__(self, sit_after=120.0, sleep_after=300.0):
        self.sit_after = sit_after
        self.sleep_after = sleep_after
        self.level = "active"
        self.idle = 0.0
        self._away_since_idle = 0.0
        self._last_wall = None
        self._resume_pending = None

    def set_thresholds(self, sit_after, sleep_after):
        self.sit_after = max(10.0, float(sit_after))
        self.sleep_after = max(self.sit_after, float(sleep_after))

    def notify_resume(self, gap=0.0):
        self._resume_pending = gap

    def update(self, idle_seconds, wall_time):
        events = []
        if self._last_wall is not None and wall_time - self._last_wall > self.RESUME_GAP:
            self._resume_pending = max(self._resume_pending or 0.0, wall_time - self._last_wall)
        self._last_wall = wall_time
        if self._resume_pending is not None:
            events.append(("system_resumed", {"gap": self._resume_pending}))
            self._resume_pending = None

        self.idle = max(0.0, idle_seconds)
        if self.idle >= self.sleep_after:
            new = "away"
        elif self.idle >= self.sit_after:
            new = "idle"
        else:
            new = "active"
        if new != self.level:
            if new == "active":
                events.append(("user_returned", {"away": self._away_since_idle}))
            elif new == "idle" and self.level == "active":
                events.append(("user_idle", {}))
            elif new == "away":
                if self.level == "active":
                    events.append(("user_idle", {}))
                events.append(("user_away", {}))
            self.level = new
        if new != "active":
            self._away_since_idle = self.idle
        return events

    @property
    def present(self):
        return self.level == "active"
