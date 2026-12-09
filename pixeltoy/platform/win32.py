"""Thin ctypes wrappers around the Win32 calls the pet needs."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    dwmapi = ctypes.WinDLL("dwmapi")
except OSError:  # pragma: no cover
    dwmapi = None
try:
    shcore = ctypes.WinDLL("shcore")
except OSError:  # pragma: no cover
    shcore = None

GWL_EXSTYLE = -20
GWL_STYLE = -16
WS_CAPTION = 0x00C00000          # title bar (border + dialog frame)
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
HWND_TOPMOST = wintypes.HWND(-1)

SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
MONITOR_DEFAULTTONEAREST = 2
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    def tuple(self):
        return (self.left, self.top, self.right, self.bottom)


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


LONG_PTR = ctypes.c_ssize_t
if ctypes.sizeof(ctypes.c_void_p) == 8:
    _GetWindowLong = user32.GetWindowLongPtrW
    _SetWindowLong = user32.SetWindowLongPtrW
else:
    _GetWindowLong = user32.GetWindowLongW
    _SetWindowLong = user32.SetWindowLongW
_GetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int]
_GetWindowLong.restype = LONG_PTR
_SetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
_SetWindowLong.restype = LONG_PTR

user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HMONITOR
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
kernel32.GetTickCount.restype = wintypes.DWORD
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]

if dwmapi is not None:
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                             ctypes.c_void_p, wintypes.DWORD]


class TimerResolution:
    """Asks Windows for 1 ms timer wake-ups while the toy needs smooth frames.

    The default timer ticks every 15.6 ms, so tkinter's `after(16)` really
    waits ~31 ms and "60 fps" becomes 30. Since Windows 10 2004 the request
    only affects this process, and it is released whenever the toy is calm.
    """

    def __init__(self):
        self.on = False
        try:
            self._winmm = ctypes.WinDLL("winmm")
        except OSError:
            self._winmm = None

    def set(self, on):
        if on == self.on or self._winmm is None:
            return
        try:
            if on:
                self.on = self._winmm.timeBeginPeriod(1) == 0
            else:
                self._winmm.timeEndPeriod(1)
                self.on = False
        except Exception:
            self.on = False


def set_dpi_aware():
    """Work in real screen pixels so the pixel art stays crisp."""
    try:
        ctx = ctypes.c_void_p(-4)  # PER_MONITOR_AWARE_V2
        if user32.SetProcessDpiAwarenessContext(ctx):
            return
    except Exception:
        pass
    try:
        if shcore is not None:
            shcore.SetProcessDpiAwareness(2)
            return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


PET_WINDOW_TITLE = "PixelToy"


def single_instance(name="Local\\PixelToy.SingleInstance"):
    """Returns a handle if no other toy is running, else None.

    Two checks: a named mutex (held for the life of the process), and a look
    for an existing toy window in case the mutex is unavailable.
    """
    if user32.FindWindowW(None, PET_WINDOW_TITLE):
        return None
    ctypes.set_last_error(0)
    h = kernel32.CreateMutexW(None, False, name)
    if not h or ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return h


def toplevel_hwnd(widget):
    return user32.GetParent(widget.winfo_id())


def make_overlay(hwnd):
    """Hide from taskbar / Alt-Tab and never take keyboard focus."""
    ex = _GetWindowLong(hwnd, GWL_EXSTYLE)
    ex = (ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST) & ~WS_EX_APPWINDOW
    _SetWindowLong(hwnd, GWL_EXSTYLE, ex)
    keep_on_top(hwnd)


def keep_on_top(hwnd):
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def move_window(hwnd, x, y):
    user32.SetWindowPos(hwnd, None, int(x), int(y), 0, 0,
                        SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


def show(hwnd, visible):
    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE if visible else SW_HIDE)


def cursor_pos():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def monitor_at(x, y):
    """(monitor_rect, work_rect, dpi) of the monitor nearest to a point."""
    hmon = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), MONITOR_DEFAULTTONEAREST)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
    dpi = 96
    if shcore is not None:
        dx, dy = wintypes.UINT(), wintypes.UINT()
        try:
            if shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
                dpi = dx.value
        except Exception:
            pass
    return mi.rcMonitor.tuple(), mi.rcWork.tuple(), dpi


def user_idle_seconds():
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def visible_rect(hwnd):
    """Window rect without the invisible resize borders of Windows 10/11."""
    r = RECT()
    if dwmapi is not None:
        if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS,
                                        ctypes.byref(r), ctypes.sizeof(r)) == 0:
            return r.tuple()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.tuple()


def is_cloaked(hwnd):
    if dwmapi is None:
        return False
    c = ctypes.c_int(0)
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(c), ctypes.sizeof(c)) == 0:
        return c.value != 0
    return False


_SHELL_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW",
                  "Windows.UI.Core.CoreWindow", "ApplicationManager_DesktopShellWindow",
                  "XamlExplorerHostIslandWindow", "TopLevelWindowForOverflowXamlIsland"}


def app_windows(exclude=()):
    """Visible application windows, front to back, as (hwnd, rect)."""
    out = []

    def cb(hwnd, _):
        try:
            if hwnd in exclude or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            if user32.GetWindowTextLengthW(hwnd) == 0:
                return True
            ex = _GetWindowLong(hwnd, GWL_EXSTYLE)
            if ex & WS_EX_TOOLWINDOW and not ex & WS_EX_APPWINDOW:
                return True
            if class_name(hwnd) in _SHELL_CLASSES or is_cloaked(hwnd):
                return True
            r = visible_rect(hwnd)
            if r[2] - r[0] < 120 or r[3] - r[1] < 60:
                return True
            out.append((hwnd, r))
        except Exception:
            pass
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


def foreground_is_fullscreen(mon_rect):
    """True while a game / video / slideshow covers the whole monitor."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    if class_name(hwnd) in _SHELL_CLASSES:
        return False
    # A maximised window covers the whole monitor when the taskbar auto-hides;
    # that is normal work, not a game or video.
    if user32.IsZoomed(hwnd):
        return False
    # Some apps (the Claude desktop app, for one) size themselves to fill the
    # screen without being "zoomed". Real fullscreen video, games and slideshows
    # drop the title bar, so a window that still has one is normal work.
    if _GetWindowLong(hwnd, GWL_STYLE) & WS_CAPTION == WS_CAPTION:
        return False
    r = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left <= mon_rect[0] and r.top <= mon_rect[1]
            and r.right >= mon_rect[2] and r.bottom >= mon_rect[3])


# ------------------------------------------------------------------ extras
HWND_NOTOPMOST = wintypes.HWND(-2)
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020

MonitorEnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                     ctypes.POINTER(RECT), wintypes.LPARAM)
user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(RECT), MonitorEnumProc,
                                       wintypes.LPARAM]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetDoubleClickTime.restype = wintypes.UINT
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
MONITORINFOF_PRIMARY = 1


def _dpi_of(hmon):
    if shcore is not None:
        dx, dy = wintypes.UINT(), wintypes.UINT()
        try:
            if shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
                return dx.value
        except Exception:
            pass
    return 96


def monitors():
    """All monitors as dicts: rect, work, dpi, primary (in EnumDisplayMonitors order)."""
    out = []

    def cb(hmon, hdc, lprc, data):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            out.append({"rect": mi.rcMonitor.tuple(), "work": mi.rcWork.tuple(),
                        "dpi": _dpi_of(hmon), "primary": bool(mi.dwFlags & MONITORINFOF_PRIMARY)})
        return True

    user32.EnumDisplayMonitors(None, None, MonitorEnumProc(cb), 0)
    return out


def set_topmost(hwnd, on):
    user32.SetWindowPos(hwnd, HWND_TOPMOST if on else HWND_NOTOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def make_click_through(hwnd):
    """For overlays that must never catch the mouse (debug panel)."""
    ex = _GetWindowLong(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_LAYERED | WS_EX_TRANSPARENT
    _SetWindowLong(hwnd, GWL_EXSTYLE, ex & ~WS_EX_APPWINDOW)
    keep_on_top(hwnd)


def button_down(vk=0x01):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def double_click_time():
    try:
        return user32.GetDoubleClickTime() / 1000.0
    except Exception:
        return 0.5


def foreground_window():
    return user32.GetForegroundWindow()
