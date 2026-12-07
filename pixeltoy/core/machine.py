"""Hierarchical-priority state machine.

The machine only decides *whether* a transition is allowed and keeps the
bookkeeping (current state, layer, reason, timers, cooldowns, history,
transient-state stack, a pending request). What a state does is defined by
handlers registered from core/behaviors.py.
"""
from collections import deque

from .states import SPECS, IDLE

FINISHED = 99           # layer of a state that has completed: anything may replace it


class Transition:
    __slots__ = ("name", "layer", "reason", "data")

    def __init__(self, name, layer, reason, data):
        self.name, self.layer, self.reason, self.data = name, layer, reason, data


class StateMachine:
    def __init__(self, specs=None, now=0.0):
        self.specs = specs or SPECS
        self.state = IDLE
        self.layer = 7
        self.reason = "start"
        self.data = {}
        self.entered = now
        self.now = now
        self.finished = False
        self.cooldowns = {}
        self.history = deque(maxlen=40)       # (time, from, to, layer, reason)
        self.pending = None                   # blocked request worth retrying
        self._stack = None                    # state to return to after a transient one
        self.enter_hooks = {}
        self.exit_hooks = {}
        self.resume_hooks = {}
        self.listeners = []

    # ------------------------------------------------------------ queries
    @property
    def spec(self):
        return self.specs[self.state]

    @property
    def time_in_state(self):
        return self.now - self.entered

    def on_cooldown(self, name):
        return self.now < self.cooldowns.get(name, -1e9)

    def can_enter(self, name, layer):
        """(allowed, why)."""
        if name not in self.specs:
            return False, "unknown state"
        if layer >= 3 and self.on_cooldown(name):
            return False, "cooldown"
        cur = self.spec
        if self.finished:
            return True, "current state finished"
        if self.specs[name].transient and cur.interruptible and not cur.transient:
            return True, "small detail inside the current state"
        if not cur.interruptible:
            if layer <= 2:
                return True, "physical override"
            return False, f"{self.state} is not interruptible"
        if layer <= self.layer:
            return True, "priority"
        return False, f"{self.state} has higher priority ({self.layer} < {layer})"

    # ------------------------------------------------------------ changes
    def request(self, name, layer=None, reason="", restart=False, queue=False, **data):
        """Try to enter `name`. Returns True if entered.

        queue=True keeps a blocked request (layer <= 4) to retry as soon as the
        current state allows it (e.g. focus mode switched on mid-landing).
        """
        layer = self.specs[name].layer if layer is None else layer
        if name == self.state and not restart and not self.finished:
            self.layer = min(self.layer, layer)
            self.data.update(data)
            return True
        ok, why = self.can_enter(name, layer)
        if not ok:
            if queue and layer <= 4 and why != "cooldown":
                self.pending = Transition(name, layer, reason, data)
            return False
        self._enter(name, layer, reason, data)
        return True

    def force(self, name, layer=1, reason="", **data):
        self._enter(name, layer, reason, data)

    def complete(self, reason="done"):
        """The current state reached its exit condition."""
        if self.spec.transient and self._stack is not None:
            name, layer, reason0, data, entered = self._stack
            self._stack = None
            self._run_exit(name)
            prev = self.state
            self.state, self.layer, self.data = name, layer, data
            self.reason = reason0
            self.entered = entered + 0.0     # keep the old state's elapsed time
            self.finished = False
            self.history.append((self.now, prev, name, layer, "resume"))
            fn = self.resume_hooks.get(name)
            if fn is not None:
                fn(self.data)
            for fn in self.listeners:
                fn(prev, name, layer, "resume")
            return
        self.finished = True
        self.layer = FINISHED
        self.reason = reason

    def update(self, now):
        """Advance time; retries the pending request and runs the watchdog.
        Returns True when the watchdog fired."""
        self.now = now
        if self.pending is not None:
            p = self.pending
            ok, why = self.can_enter(p.name, p.layer)
            if ok:
                self.pending = None
                self._enter(p.name, p.layer, p.reason + " (queued)", p.data)
        if self.time_in_state > self.spec.max_time and not self.finished:
            self.complete("watchdog: exceeded max time")
            return True
        return False

    def _run_exit(self, to):
        fn = self.exit_hooks.get(self.state)
        if fn is not None:
            fn(to)

    def _enter(self, name, layer, reason, data):
        prev = self.state
        spec = self.specs[name]
        if spec.transient and not self.spec.transient and not self.finished:
            # remember where to come back to; the old state is paused, not exited
            self._stack = (self.state, self.layer, self.reason, self.data, self.entered)
        else:
            if self._stack is not None and not spec.transient:
                self._stack = None
            self._run_exit(name)
        if self.spec.cooldown and prev != name:
            self.cooldowns[prev] = self.now + self.spec.cooldown
        self.state, self.layer, self.reason, self.data = name, layer, reason, dict(data)
        self.entered = self.now
        self.finished = False
        self.history.append((self.now, prev, name, layer, reason))
        fn = self.enter_hooks.get(name)
        if fn is not None:
            fn(self.data)
        for fn in self.listeners:
            fn(prev, name, layer, reason)
