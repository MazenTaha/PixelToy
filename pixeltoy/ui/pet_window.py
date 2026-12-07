"""The toy's own window: borderless, colour-keyed (transparent + click-through
outside the visible pixels), never takes focus, hidden from taskbar/Alt-Tab.

It only draws what the Pet model says and forwards raw mouse buttons.
"""
import tkinter as tk

from PIL import ImageTk

from ..animation.particles import particle_image
from ..platform import win32 as w
from . import theme
from .bubble import Bubble

WIN_ART_W, WIN_ART_H = 96, 64          # window size in art pixels (room for effects + bubble)


class PetWindow:
    def __init__(self, root, sprites, on_press, on_release, on_menu):
        self.root = root
        self.sprites = sprites
        root.overrideredirect(True)
        root.configure(bg=theme.KEY)
        root.wm_attributes("-transparentcolor", theme.KEY)
        root.wm_attributes("-topmost", True)
        self.canvas = tk.Canvas(root, bg=theme.KEY, highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True)
        root.update_idletasks()
        self.hwnd = w.toplevel_hwnd(root)
        w.make_overlay(self.hwnd)
        self.canvas.bind("<ButtonPress-1>", lambda e: on_press(e.x_root, e.y_root))
        self.canvas.bind("<ButtonRelease-1>", lambda e: on_release(e.x_root, e.y_root))
        self.canvas.bind("<Button-3>", lambda e: on_menu(e.x_root, e.y_root))
        self.scale = None
        self.photos = {}
        self.part_photos = {}
        self.part_items = {}
        self.shown = None
        self.origin = None
        self.bubble_serial = -1
        self.visible = False
        self.topmost = True

    def set_scale(self, scale):
        if scale == self.scale:
            return
        self.scale = scale
        self.photos.clear()
        self.sprites.clear_scaled()
        self.part_photos = {}
        for kind in ("heart", "heart_s", "z_big", "z_small", "dust", "dust_s", "spark",
                     "spark_s", "exclaim", "question", "note", "star"):
            im = particle_image(kind)
            self.part_photos[kind] = ImageTk.PhotoImage(
                im.resize((im.width * scale, im.height * scale), 0))
        self.win_w, self.win_h = WIN_ART_W * scale, WIN_ART_H * scale
        self.root.geometry(f"{self.win_w}x{self.win_h}")
        self.canvas.config(width=self.win_w, height=self.win_h)
        self.canvas.delete("all")
        self.part_items = {}
        self.sprite = self.canvas.create_image(self.win_w // 2, self.win_h, anchor="s")
        self.bubble = Bubble(self.canvas, scale, self.win_w)
        self.bubble_serial = -1
        self.shown = None
        self.origin = None

    def photo(self, key, fx, facing):
        ck = (key, fx, facing)
        ph = self.photos.get(ck)
        if ph is None:
            if len(self.photos) > 400:          # bounded cache
                self.photos.clear()
            ph = self.photos[ck] = ImageTk.PhotoImage(
                self.sprites.image(key, fx, facing, self.scale))
        return ph

    def show(self, on):
        if on != self.visible:
            self.visible = on
            w.show(self.hwnd, on)

    def set_topmost(self, on):
        self.topmost = on
        self.root.wm_attributes("-topmost", on)
        w.set_topmost(self.hwnd, on)

    def keep_on_top(self):
        if self.topmost:
            w.keep_on_top(self.hwnd)

    def render(self, pet):
        self.set_scale(pet.scale)
        b = pet.body
        ox = round(b.x - self.win_w / 2)
        oy = round(b.y - self.win_h)
        if (ox, oy) != self.origin:
            self.origin = (ox, oy)
            w.move_window(self.hwnd, ox, oy)
        key = pet.render_frame()
        if key != self.shown:
            self.shown = key
            self.canvas.itemconfig(self.sprite, image=self.photo(*key))
        # particles
        alive = set()
        for p in pet.particles.items:
            alive.add(p.id)
            kind = p.shown_kind
            x, y = p.draw_pos()
            item = self.part_items.get(p.id)
            if item is None:
                item = self.canvas.create_image(0, 0, anchor="c", image=self.part_photos[kind])
                self.part_items[p.id] = [item, kind]
            elif item[1] != kind:
                self.canvas.itemconfig(item[0], image=self.part_photos[kind])
                item[1] = kind
            self.canvas.coords(self.part_items[p.id][0], round(x - ox), round(y - oy))
        for pid in [k for k in self.part_items if k not in alive]:
            self.canvas.delete(self.part_items.pop(pid)[0])
        # speech
        sp = pet.speech
        if sp.serial != self.bubble_serial:
            self.bubble_serial = sp.serial
            if sp.text:
                self.bubble.show(sp.text, self.win_h - pet.body_h, pet.facing)
            else:
                self.bubble.clear()

    def destroy(self):
        self.photos.clear()
        self.part_photos.clear()
