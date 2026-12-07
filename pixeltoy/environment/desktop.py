"""The desktop as the toy sees it, behind a small interface.

`WindowsDesktop` reads the real system through platform/win32.py. The core
only talks to this interface, so tests and the headless simulator can swap in
tests/fakes.FakeDesktop.

Privacy: only the cursor position, mouse button state, the time of the last
input (never which key), window rectangles, battery status and the speaker
peak level are read.
"""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


@dataclass(frozen=True)
class Monitor:
    index: int
    rect: tuple          # (l, t, r, b) physical pixels
    work: tuple          # usable area (without the taskbar)
    dpi: int
    primary: bool

    @property
    def center(self):
        return ((self.work[0] + self.work[2]) / 2.0, (self.work[1] + self.work[3]) / 2.0)


class WindowsDesktop:
    def __init__(self):
        from ..platform import win32
        from .sound import AudioMeter
        self.w = win32
        self.audio = AudioMeter()

    # input
    def cursor(self):
        return self.w.cursor_pos()

    def button_down(self, which="left"):
        return self.w.button_down(0x01 if which == "left" else 0x02)

    def last_input_tick(self):
        """Millisecond tick of the most recent keyboard/mouse input."""
        lii = self.w.LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(lii)
        self.w.user32.GetLastInputInfo(ctypes.byref(lii))
        return lii.dwTime

    def idle_seconds(self):
        return self.w.user_idle_seconds()

    def double_click_time(self):
        return self.w.double_click_time()

    # screens and windows
    def monitors(self):
        mons = self.w.monitors()
        if not mons:                              # should not happen; be safe
            r, wk, dpi = self.w.monitor_at(0, 0)
            mons = [{"rect": r, "work": wk, "dpi": dpi, "primary": True}]
        # primary first, then left to right: stable indices for "preferred monitor"
        mons.sort(key=lambda m: (not m["primary"], m["rect"][0], m["rect"][1]))
        return [Monitor(i, m["rect"], m["work"], m["dpi"], m["primary"]) for i, m in enumerate(mons)]

    def windows(self, exclude=()):
        return self.w.app_windows(exclude=set(exclude))

    def fullscreen(self, monitor):
        return self.w.foreground_is_fullscreen(monitor.rect)

    def foreground(self, exclude=()):
        h = self.w.foreground_window()
        if not h or h in exclude:
            return None
        try:
            cls = self.w.class_name(h)
            if cls in self.w._SHELL_CLASSES:
                return None
            return h, self.w.visible_rect(h)
        except Exception:
            return None

    # system
    def battery(self):
        st = SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return None
        if st.BatteryFlag == 128 or st.BatteryLifePercent == 255:
            return None                            # desktop PC, no battery
        return st.BatteryLifePercent, st.ACLineStatus == 1

    def audio_peak(self, now):
        return self.audio.peak(now)
