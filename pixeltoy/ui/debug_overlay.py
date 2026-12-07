"""Developer overlay: why the toy is doing what it does (off by default).

A small, semi-transparent, click-through window that follows the toy.
"""
import tkinter as tk

from ..platform import win32 as w
from . import theme


class DebugOverlay:
    def __init__(self, root):
        win = self.win = tk.Toplevel(root)
        win.title("PixelToy.Debug")
        win.overrideredirect(True)
        win.configure(bg=theme.INK)
        win.wm_attributes("-topmost", True)
        win.wm_attributes("-alpha", 0.88)
        self.text = tk.Label(win, font=(theme.MONO, 8), fg=theme.PAPER, bg=theme.INK,
                             justify="left", anchor="nw", padx=6, pady=4)
        self.text.pack()
        win.update_idletasks()
        w.make_click_through(w.toplevel_hwnd(win))
        self.fps = 0.0

    def update(self, pet, fps, tick_ms, extra=None):
        info = pet.debug_info()
        info["fps / tick"] = f"{fps:4.1f} / {tick_ms} ms"
        sc = pet.decider.last_scores
        if sc:
            info["top choices"] = ", ".join(f"{n} {s}" for n, s in sc[:3])
        if extra:
            info.update(extra)
        lines = []
        for k, v in info.items():
            v = str(v)
            if len(v) > 58:
                v = v[:55] + "..."
            lines.append(f"{k:>14}: {v}")
        self.text.config(text="\n".join(lines))
        self.win.update_idletasks()
        b = pet.body
        x = int(b.x + pet.half_w + 12)
        y = int(b.y - pet.body_h - self.win.winfo_height())
        mon = pet.monitor.work
        if x + self.win.winfo_width() > mon[2]:
            x = int(b.x - pet.half_w - 12 - self.win.winfo_width())
        y = max(mon[1], y)
        self.win.geometry(f"+{x}+{y}")

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
