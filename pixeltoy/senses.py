"""What the toy notices about you and your computer.

Everything here is polled (no hooks, nothing recorded): mouse position and
buttons, whether there was keyboard/scroll input (never which keys), the
foreground window, the speaker output level, battery and the clock.
"""
import ctypes
import time
from ctypes import wintypes

from . import winapi as w

user32 = w.user32
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


# ----------------------------------------------------------- audio level
class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, s):
        super().__init__()
        ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(self))


def _method(ptr, index, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
    return proto(vtbl[index])


class AudioMeter:
    """Peak level of the default speakers (0..1) via Core Audio, plain ctypes."""

    def __init__(self):
        self.meter = None
        self.next_try = 0.0
        try:
            ctypes.oledll.ole32.CoInitialize(None)
        except OSError:
            pass  # already initialised on this thread

    def _connect(self):
        self._release()
        ole32 = ctypes.oledll.ole32
        enum = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None,
                               23, ctypes.byref(GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")),
                               ctypes.byref(enum))
        try:
            dev = ctypes.c_void_p()
            # IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender, eMultimedia)
            _method(enum, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
                enum, 0, 1, ctypes.byref(dev))
            try:
                meter = ctypes.c_void_p()
                # IMMDevice::Activate(IID_IAudioMeterInformation)
                _method(dev, 3, ctypes.POINTER(GUID), wintypes.DWORD, ctypes.c_void_p,
                        ctypes.POINTER(ctypes.c_void_p))(
                    dev, ctypes.byref(GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")), 23, None,
                    ctypes.byref(meter))
                self.meter = meter
            finally:
                _method(dev, 2)(dev)       # Release
        finally:
            _method(enum, 2)(enum)

    def _release(self):
        if self.meter:
            try:
                _method(self.meter, 2)(self.meter)
            except Exception:
                pass
        self.meter = None

    def peak(self, now):
        if not self.meter:
            if now < self.next_try:
                return 0.0
            try:
                self._connect()
            except Exception:
                self.meter = None
                self.next_try = now + 30
                return 0.0
        v = ctypes.c_float()
        try:
            _method(self.meter, 3, ctypes.POINTER(ctypes.c_float))(self.meter, ctypes.byref(v))
        except Exception:
            self._release()        # device changed (headphones etc): reconnect later
            self.next_try = now + 3
            return 0.0
        return max(0.0, min(1.0, v.value))


class Senses:
    def __init__(self):
        now = time.perf_counter()
        self.events = []            # (name, data) since the pet last looked
        self.cursor = w.cursor_pos()
        self.cursor_speed = 0.0
        self.cursor_still = 0.0
        self.mouse_down = False
        # keyboard / scroll activity (input without the cursor moving)
        self._last_input_tick = None
        self.key_rate = 0.0         # input bursts per second, smoothed
        self.typing = False
        self.typing_for = 0.0       # length of the current typing stretch
        self.typing_quiet = 0.0     # how long since the last typing
        # whole-session activity
        self.user_idle = 0.0
        self.active_streak = 0.0    # minutes-long work stretch, seconds
        # mouse shake (back-and-forth wiggle) invites play
        self._last_vx_sign = 0
        self._reversals = []
        self._prev_cursor = self.cursor
        # windows
        self.fg_hwnd = None
        self.fg_rect = None
        self._fg_since = now
        # audio
        self.audio = AudioMeter()
        self.audio_level = 0.0
        self.audio_avg = 0.0
        self.music_for = 0.0
        self.music_quiet = 99.0
        self.music = False
        self._beat_cool = 0.0
        self._t_audio = 0.0
        # battery
        self.battery = None         # (percent, plugged)
        self._t_power = 0.0
        self._low_said = False

    def emit(self, name, **data):
        self.events.append((name, data))

    def take_events(self):
        ev, self.events = self.events, []
        return ev

    @property
    def hour(self):
        return time.localtime().tm_hour

    def update(self, now, dt, own_hwnd, pet_box):
        self._mouse(now, dt, pet_box)
        self._keys(now, dt)
        self._foreground(now, own_hwnd)
        if now - self._t_audio > 0.05:
            self._sound(now, now - self._t_audio if self._t_audio else 0.05)
            self._t_audio = now
        if now - self._t_power > 20:
            self._t_power = now
            self._power()

    # ---------------------------------------------------------------- mouse
    def _mouse(self, now, dt, pet_box):
        cx, cy = w.cursor_pos()
        px, py = self._prev_cursor
        dx, dy = cx - px, cy - py
        d = (dx * dx + dy * dy) ** 0.5
        self.cursor_speed += (d / max(dt, 1e-3) - self.cursor_speed) * min(1.0, dt * 8)
        self.cursor_still = self.cursor_still + dt if d < 1 else 0.0
        self.cursor = (cx, cy)
        self._prev_cursor = (cx, cy)

        # wiggle detection: quick left-right reversals
        vx = dx / max(dt, 1e-3)
        if abs(vx) > 700:
            sign = 1 if vx > 0 else -1
            if self._last_vx_sign and sign != self._last_vx_sign:
                self._reversals.append(now)
            self._last_vx_sign = sign
        self._reversals = [t for t in self._reversals if now - t < 1.2]
        if len(self._reversals) >= 4:
            self._reversals = []
            self.emit("shake", x=cx, y=cy)

        # clicks anywhere (not on the toy itself)
        down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        if down and not self.mouse_down:
            x0, y0, x1, y1 = pet_box
            if not (x0 <= cx <= x1 and y0 <= cy <= y1):
                self.emit("click", x=cx, y=cy)
        self.mouse_down = down

    # ------------------------------------------------------------- keyboard
    def _keys(self, now, dt):
        lii = w.LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(lii)
        w.user32.GetLastInputInfo(ctypes.byref(lii))
        tick = lii.dwTime
        self.user_idle = ((w.kernel32.GetTickCount() - tick) & 0xFFFFFFFF) / 1000.0
        burst = 0.0
        if self._last_input_tick is not None and tick != self._last_input_tick:
            # input happened but the mouse didn't move or click: keyboard / wheel
            if self.cursor_still > 0 and not self.mouse_down:
                burst = 1.0
        self._last_input_tick = tick
        self.key_rate += (burst / max(dt, 1e-3) - self.key_rate) * min(1.0, dt * 1.5)
        was = self.typing
        self.typing = self.key_rate > 2.5 or (was and self.key_rate > 0.8)
        if self.typing:
            self.typing_for += dt
            self.typing_quiet = 0.0
        else:
            self.typing_quiet += dt
            if was:
                self.emit("typing_stopped", lasted=self.typing_for)
            if self.typing_quiet > 4:
                self.typing_for = 0.0
        # long work stretches (for break reminders)
        if self.user_idle < 120:
            self.active_streak += dt
        elif self.user_idle > 300:
            self.active_streak = 0.0

    # -------------------------------------------------------------- windows
    def _foreground(self, now, own_hwnd):
        h = w.user32.GetForegroundWindow()
        if h == own_hwnd or not h:
            return
        if h != self.fg_hwnd:
            self.fg_hwnd = h
            try:
                cls = w.class_name(h)
                self.fg_rect = w.visible_rect(h)
            except Exception:
                cls, self.fg_rect = "", None
            if cls not in w._SHELL_CLASSES and self.fg_rect and now - self._fg_since > 0.5:
                self.emit("focus", hwnd=h, rect=self.fg_rect)
            self._fg_since = now

    # ---------------------------------------------------------------- sound
    def _sound(self, now, dt):
        lvl = self.audio.peak(now)
        self.audio_level = lvl
        self.audio_avg += (lvl - self.audio_avg) * min(1.0, dt * 1.5)
        if lvl > 0.03:
            self.music_for += dt
            self.music_quiet = 0.0
        else:
            self.music_quiet += dt
            if self.music_quiet > 2.5:
                self.music_for = 0.0
        was = self.music
        self.music = self.music_for > 4.0
        if self.music and not was:
            self.emit("music_start")
        elif was and not self.music:
            self.emit("music_stop")
        if self.music and now > self._beat_cool and lvl > max(0.08, self.audio_avg * 1.5):
            self._beat_cool = now + 0.28
            self.emit("beat", level=lvl)

    # -------------------------------------------------------------- battery
    def _power(self):
        st = SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return
        if st.BatteryFlag == 128 or st.BatteryLifePercent == 255:
            self.battery = None      # desktop PC, no battery
            return
        pct, plugged = st.BatteryLifePercent, st.ACLineStatus == 1
        prev = self.battery
        self.battery = (pct, plugged)
        if prev is not None:
            if plugged and not prev[1]:
                self.emit("plugged_in")
                self._low_said = False
            elif not plugged and pct <= 15 and not self._low_said:
                self._low_said = True
                self.emit("battery_low", pct=pct)
