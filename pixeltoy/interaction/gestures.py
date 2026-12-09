"""Turns raw mouse input into gestures. Pure logic, no Tk.

Inputs
  press(x, y, t) / release(x, y, t)  - left button on the toy
  update(t, cursor, inside, button_down) - every tick: cursor position,
      whether it is over the toy's body, and the polled button state

Gestures (name, data)
  click, double_click, rapid_clicks, hold, drag_start, release,
  hover_start, hover_end, pet

Rules that keep one action from causing two reactions
  - a single click is only reported once the double-click time has passed
    without a second press; a double click never also reports a click
  - moving past the drag threshold cancels the click; holding still past the
    hold time turns the press into "hold" (picked up) instead of a click
  - hover and petting are ignored while the button is down
  - five or more presses within two seconds report one rapid_clicks and then
    ignore clicks for a moment (debounce)
"""
import math
from collections import namedtuple

Gesture = namedtuple("Gesture", "name data")


class GestureRecognizer:
    def __init__(self, scale=4, sensitivity=1.0, double_click_time=0.5):
        self.set_params(scale, sensitivity, double_click_time)
        self.state = "idle"            # idle | pressed | holding | dragging
        self.press_t = 0.0
        self.press_pos = (0, 0)
        self.second_press = False
        self.pending_click = None      # time of an unconfirmed single click
        self.presses = []
        self.mute_until = 0.0
        self.hovering = False
        self.inside_since = None
        self.outside_since = None
        self.path = []                 # (t, x, y) samples while over the body
        self.last_stroke = -1e9
        self.stroking = False
        self.long_hover = False
        self.entry = None
        self.orbited = False
        self.up_since = None
        self.out = []

    def set_params(self, scale, sensitivity, double_click_time=None):
        sens = max(0.5, min(2.0, sensitivity))
        self.drag_px = max(4, 2 * scale)
        self.hold_time = 0.42 / math.sqrt(sens)
        self.hover_delay = 0.3 / sens
        self.pet_dist = 110 * scale / 3 / sens          # cursor travel per stroke
        if double_click_time is not None:
            self.dbl = max(0.22, min(0.4, double_click_time))

    def _emit(self, name, **data):
        self.out.append(Gesture(name, data))

    def take(self):
        out, self.out = self.out, []
        return out

    # ------------------------------------------------------------ buttons
    def press(self, x, y, t):
        self.presses = [p for p in self.presses if t - p < 2.0] + [t]
        if len(self.presses) >= 5 and t >= self.mute_until:
            self.presses = []
            self.pending_click = None
            self.mute_until = t + 1.5
            self.state = "idle"
            self._emit("rapid_clicks")
            return
        self.second_press = self.pending_click is not None and t - self.pending_click <= self.dbl
        self.state = "pressed"
        self.press_t = t
        self.press_pos = (x, y)
        self.up_since = None
        if self.hovering:
            self.hovering = False
            self._emit("hover_end")

    def release(self, x, y, t):
        st = self.state
        self.state = "idle"
        if st in ("holding", "dragging"):
            self._emit("release", dragged=st == "dragging")
            return
        if st != "pressed" or t < self.mute_until:
            return
        if self.second_press:
            self.pending_click = None
            self.second_press = False
            self._emit("double_click")
        else:
            self.pending_click = t

    # ---------------------------------------------------------------- tick
    def update(self, t, cursor, inside, button_down):
        x, y = cursor
        st = self.state
        if st != "idle":
            # lost release (e.g. released over another window): synthesize it
            if not button_down:
                if self.up_since is None:
                    self.up_since = t
                elif t - self.up_since > 0.15:
                    self.release(x, y, t)
                    return self.take()
            else:
                self.up_since = None
            moved = math.hypot(x - self.press_pos[0], y - self.press_pos[1])
            if st in ("pressed", "holding") and moved > self.drag_px:
                self.state = "dragging"
                self.pending_click = None
                self._emit("drag_start", fast=moved/max(.016,t-self.press_t)>self.drag_px*18)
            elif st == "pressed" and t - self.press_t >= self.hold_time:
                self.state = "holding"
                self.pending_click = None
                self._emit("hold")
            return self.take()

        if self.pending_click is not None and t - self.pending_click > self.dbl:
            self.pending_click = None
            if t >= self.mute_until:
                self._emit("click", pressed_at=self.press_t)

        self._hover(t, x, y, inside)
        return self.take()

    def _hover(self, t, x, y, inside):
        if inside:
            self.outside_since = None
            if self.inside_since is None:
                self.inside_since = t
                self.long_hover = self.orbited = False
                self.entry = (x,y)
            if not self.hovering and t - self.inside_since >= self.hover_delay:
                self.hovering = True
                self._emit("hover_start")
            if self.hovering and not self.long_hover and t-self.inside_since>3:
                self.long_hover=True
                self._emit("hover_long")
            if len(self.path)>5 and not self.orbited and self.entry and t-self.inside_since>.6:
                xs=[p[1] for p in self.path]; ys=[p[2] for p in self.path]
                if (max(xs)-min(xs)>self.drag_px*2 and max(ys)-min(ys)>self.drag_px*2
                        and math.dist((x,y),self.entry)<self.drag_px):
                    self.orbited=True
                    self._emit("orbit")
            # petting = rubbing back and forth over the body
            self.path.append((t, x, y))
            self.path = [p for p in self.path if t - p[0] < 1.5]
            dist, flips, last_sign = 0.0, 0, 0
            for (t0, x0, y0), (t1, x1, y1) in zip(self.path, self.path[1:]):
                dist += math.hypot(x1 - x0, y1 - y0)
                dx = x1 - x0
                if abs(dx) >= 2:
                    s = 1 if dx > 0 else -1
                    if last_sign and s != last_sign:
                        flips += 1
                    last_sign = s
            need_flips = 1 if self.stroking else 2
            if dist >= self.pet_dist and flips >= need_flips and t - self.last_stroke > 0.35:
                self.last_stroke = t
                self.stroking = True
                self.path = self.path[-1:]
                self._emit("pet")
            if self.stroking and t - self.last_stroke > 1.0:
                self.stroking = False
        else:
            self.inside_since = None
            self.path = []
            self.stroking = False
            if self.outside_since is None:
                self.outside_since = t
            if self.hovering and t - self.outside_since >= 0.25:
                self.hovering = False
                self._emit("hover_end")
