"""Plays animations from definitions.py: timing, modes, chaining, callbacks."""
from .definitions import ANIMATIONS


class AnimationController:
    def __init__(self, defs=None):
        self.defs = defs or ANIMATIONS
        self.speed_setting = 1.0        # Settings > Animation speed
        self.name = None
        self.anim = None
        self.index = 0
        self.t = 0.0
        self.done = False
        self.rate = 1.0                 # per-play multiplier (e.g. matched to walking speed)
        self._on_complete = None
        self._fired = []                # callbacks to run after update()
        self.play("idle")

    # ---------------------------------------------------------------- control
    def play(self, name, restart=False, on_complete=None, force=False, rate=1.0):
        """Start `name`. Returns False when the current animation may not be
        interrupted (and `force` is not set)."""
        if name not in self.defs:
            raise KeyError(f"unknown animation {name!r}")
        if self.anim is not None and not force and not self.anim.interruptible and not self.done:
            return False
        if name == self.name and not restart and not self.done:
            if on_complete is not None:
                self._on_complete = on_complete
            self.rate = rate
            return True
        self.name = name
        self.anim = self.defs[name]
        self.index = 0
        self.t = 0.0
        self.done = False
        self.rate = rate
        self._on_complete = on_complete
        return True

    @property
    def frame(self):
        return self.anim.frames[self.index]

    @property
    def busy(self):
        """A non-interruptible animation is still running."""
        return not self.anim.interruptible and not self.done

    def update(self, dt):
        """Advance by dt seconds; returns the current Frame."""
        self.t += dt * self.speed_setting * self.rate
        frames = self.anim.frames
        guard = 0
        while not self.done and self.t >= frames[self.index].dur:
            guard += 1
            if guard > 64:                         # huge dt: don't spin
                self.t = 0.0
                break
            self.t -= frames[self.index].dur
            if self.index + 1 < len(frames):
                self.index += 1
            elif self.anim.mode == "loop":
                self.index = 0
            else:
                self._finish()
                if self.anim.mode == "once" and self.anim.next and self.done:
                    nxt = self.anim.next
                    cb = self._on_complete
                    self._on_complete = None
                    self.play(nxt, restart=True, force=True)
                    if cb is not None:
                        self._fired.append(cb)
                    frames = self.anim.frames
                break
        self._flush()
        return self.frame

    def _finish(self):
        self.done = True
        self.t = 0.0
        if self.anim.mode != "once" or not self.anim.next:
            cb = self._on_complete
            self._on_complete = None
            if cb is not None:
                self._fired.append(cb)

    def _flush(self):
        while self._fired:
            self._fired.pop(0)()
