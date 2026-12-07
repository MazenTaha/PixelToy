"""A small pixel-art popup menu (used for right-click and the tray icon).

Drawn on a canvas with hard pixel edges in the sprite's palette. The window
never takes keyboard focus; it closes when you pick an item, click anywhere
else, or press the mouse outside it.
"""
import tkinter as tk

from PIL import ImageTk

from ..animation.particles import particle_image
from ..platform import win32 as w
from . import theme


class MenuItem:
    def __init__(self, label, action=None, icon=None, enabled=True, checked=None, sep=False):
        self.label, self.action, self.icon = label, action, icon
        self.enabled, self.checked, self.sep = enabled, checked, sep


SEP = MenuItem("", sep=True)


class PixelMenu:
    def __init__(self, root):
        self.root = root
        self.win = None
        self.rect = None
        self.items = []
        self.hover = None
        self._icons = {}
        self.opened_at = 0.0

    @property
    def is_open(self):
        return self.win is not None

    def _unit(self, dpi):
        return max(2, round(2 * dpi / 96))

    def open(self, x, y, items, title, subtitle, work, dpi, now):
        self.close()
        u = self._unit(dpi)
        self.u = u
        self.items = items
        self.opened_at = now
        win = self.win = tk.Toplevel(self.root)
        win.title("PixelToy.Menu")
        win.overrideredirect(True)
        win.configure(bg=theme.KEY)
        win.wm_attributes("-transparentcolor", theme.KEY)
        win.wm_attributes("-topmost", True)
        c = self.c = tk.Canvas(win, bg=theme.KEY, highlightthickness=0, bd=0)
        c.pack()
        font = (theme.FONT, -7 * u, "bold")
        small = (theme.FONT, -6 * u)
        self.row_h = 13 * u
        pad = 6 * u
        icon_w = 10 * u
        # measure
        widths = [c.bbox(c.create_text(0, 0, text=i.label, font=font, anchor="nw"))[2]
                  for i in items if not i.sep]
        tw = c.bbox(c.create_text(0, 0, text=title, font=font, anchor="nw"))[2]
        sw = c.bbox(c.create_text(0, 0, text=subtitle, font=small, anchor="nw"))[2]
        c.delete("all")
        width = max([tw, sw] + widths) + pad * 2 + icon_w + 8 * u
        head_h = 20 * u
        height = head_h + sum(4 * u if i.sep else self.row_h for i in items) + 4 * u
        # frame with stepped corners
        R = c.create_rectangle
        b = u
        R(b * 2, 0, width - b * 2, height, fill=theme.INK, outline="")
        R(b, b, width - b, height - b, fill=theme.INK, outline="")
        R(0, b * 2, width, height - b * 2, fill=theme.INK, outline="")
        R(b * 2, b, width - b * 2, height - b, fill=theme.PAPER, outline="")
        R(b, b * 2, width - b, height - b * 2, fill=theme.PAPER, outline="")
        # header
        R(b * 2, b * 2, width - b * 2, head_h - b, fill=theme.CREAM, outline="")
        R(b * 2, head_h - b, width - b * 2, head_h, fill=theme.CREAM_DARK, outline="")
        c.create_text(pad, 3 * u, text=title, font=font, fill=theme.LEAF, anchor="nw")
        c.create_text(pad, 11 * u, text=subtitle, font=small, fill=theme.INK_SOFT, anchor="nw")
        # rows
        self.rows = []
        yy = head_h + 2 * u
        for it in items:
            if it.sep:
                for xx in range(pad, width - pad, 3 * u):
                    R(xx, yy + u, xx + u, yy + 2 * u, fill=theme.CREAM_DARK, outline="")
                yy += 4 * u
                continue
            hl = R(b * 3, yy, width - b * 3, yy + self.row_h, fill="", outline="")
            col = theme.INK if it.enabled else theme.DISABLED
            if it.icon:
                ph = self._icon(it.icon, u)
                c.create_image(pad + icon_w // 2 - u, yy + self.row_h // 2, image=ph)
            if it.checked is not None:
                self._check(pad + icon_w // 2 - u, yy + self.row_h // 2, it.checked, u, col)
            c.create_text(pad + icon_w + 2 * u, yy + self.row_h // 2, text=it.label, font=font,
                          fill=col, anchor="w")
            self.rows.append((yy, yy + self.row_h, it, hl))
            yy += self.row_h
        c.config(width=width, height=height)
        # place inside the work area
        x = min(max(x, work[0]), work[2] - width)
        y = y - height if y + height > work[3] else y
        y = max(work[1], y)
        win.geometry(f"{width}x{height}+{int(x)}+{int(y)}")
        win.update_idletasks()
        hwnd = w.toplevel_hwnd(win)
        w.make_overlay(hwnd)
        self.rect = (x, y, x + width, y + height)
        c.bind("<Motion>", self._motion)
        c.bind("<Leave>", lambda e: self._set_hover(None))
        c.bind("<ButtonRelease-1>", self._click)

    def _icon(self, kind, u):
        key = (kind, u)
        if key not in self._icons:
            im = particle_image(kind)
            k = max(1, u)
            self._icons[key] = ImageTk.PhotoImage(im.resize((im.width * k, im.height * k), 0))
        return self._icons[key]

    def _check(self, x, y, on, u, col):
        R = self.c.create_rectangle
        R(x - 3 * u, y - 3 * u, x + 3 * u, y + 3 * u, outline=col, width=u)
        if on:
            for dx, dy in ((-2, 0), (-1, 1), (0, 2), (1, 1), (2, 0), (3, -1)):
                R(x + (dx - 0.5) * u, y + (dy - 1) * u, x + (dx + 0.5) * u, y + dy * u,
                  fill=theme.LEAF, outline="")

    def _row_at(self, y):
        for top, bot, it, hl in self.rows:
            if top <= y < bot:
                return it, hl
        return None, None

    def _set_hover(self, hl):
        if self.hover is not None and self.c:
            self.c.itemconfig(self.hover, fill="")
        self.hover = hl
        if hl is not None:
            self.c.itemconfig(hl, fill=theme.LEAF_LIGHT)

    def _motion(self, e):
        it, hl = self._row_at(e.y)
        self._set_hover(hl if it is not None and it.enabled else None)

    def _click(self, e):
        it, _ = self._row_at(e.y)
        if it is None or not it.enabled:
            return
        self.close()
        if it.action:
            self.root.after(1, it.action)

    def poll(self, cursor, button_down, now):
        """Close when a button is pressed outside the menu."""
        if not self.is_open or now - self.opened_at < 0.25:
            return
        x, y = cursor
        x0, y0, x1, y1 = self.rect
        if button_down and not (x0 <= x < x1 and y0 <= y < y1):
            self.close()

    def close(self):
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = None
        self.rows = []
        self.hover = None
