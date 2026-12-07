"""A tiny synchronous event bus (publish / subscribe), with a short history."""
from collections import defaultdict, deque


class EventBus:
    def __init__(self, history=30):
        self._subs = defaultdict(list)
        self.history = deque(maxlen=history)     # (time, name, data) for the debug view
        self.last = None

    def subscribe(self, name, fn):
        """fn(data: dict). name '*' receives every event as fn(name, data)."""
        self._subs[name].append(fn)

    def publish(self, name, now=0.0, **data):  # data keys must not be "name"/"now"
        self.last = (now, name, data)
        self.history.append(self.last)
        for fn in list(self._subs.get(name, ())):
            fn(data)
        for fn in list(self._subs.get("*", ())):
            fn(name, data)
