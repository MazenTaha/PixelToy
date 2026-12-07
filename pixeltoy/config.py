"""Paths and app-wide constants."""
import os
import sys

APP_NAME = "PixelToy"
PET_NAME = "Soso"
VERSION = "2.0.0"


def resource_dir():
    """Folder holding `assets/`: the project root, or PyInstaller's unpack dir."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


ASSETS = os.path.join(resource_dir(), "assets")
FRAMES_DIR = os.path.join(ASSETS, "frames")
FRAMES_META = os.path.join(ASSETS, "frames.json")
ICON_FILE = os.path.join(ASSETS, "icons", "pixeltoy.ico")


def data_dir():
    """Where settings, character state and the log live.

    PIXELTOY_DATA overrides it (used by the tests and the test harnesses).
    """
    base = os.environ.get("PIXELTOY_DATA")
    if base:
        return base
    return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)


def launch_command():
    """Command line that starts the app (for 'Start with Windows')."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw
    entry = os.path.join(resource_dir(), "PixelToy.pyw")
    return f'"{exe}" "{entry}"'
