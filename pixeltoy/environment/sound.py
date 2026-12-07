"""Speaker output level via Core Audio (plain ctypes, no extra packages).

Only the peak meter is read: a number between 0 and 1. No sound is recorded.
"""
import ctypes
from ctypes import wintypes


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


