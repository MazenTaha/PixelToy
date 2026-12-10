"""The rope and its grappling hook: a thin, click-through strip along the screen edge.

Drawn in whole art pixels like the sprite. It sits just under the pet window,
so Soso is always in front of the rope she climbs.
"""
import tkinter as tk

from ..platform import win32 as w
from . import theme

ROPE = ("#c08a4e", "#8a5a32")    # the two strands of the twist
METAL, METAL_DARK = "#b9bcc6", "#6d6f7a"
WIDE = 13                        # strip width in art px (room for the coil on the floor)

#      prongs point up so it catches the top edge; the eye hangs below
HOOK = ["M.....M",
        "M..D..M",
        ".MMMMM.",
        "...D...",
        "..D.D..",
        "...D..."]


class RopeWindow:
    def __init__(self, root):
        win = self.win = tk.Toplevel(root)
        win.title("PixelToy.Rope")
        win.overrideredirect(True)
        win.configure(bg=theme.KEY)
        win.wm_attributes("-transparentcolor", theme.KEY)
        win.wm_attributes("-topmost", True)
        self.canvas = tk.Canvas(win, bg=theme.KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        win.update_idletasks()
        self.hwnd = w.toplevel_hwnd(win)
        w.make_click_through(self.hwnd)
        w.show(self.hwnd, False)
        self.visible = False
        self.serial = None
        self.place = None
        self.built = None

    def show(self, on, pet_hwnd=None):
        if on != self.visible:
            self.visible = on
            w.show(self.hwnd, on)
            if on and pet_hwnd is not None:
                w.keep_on_top(self.hwnd)
                w.keep_on_top(pet_hwnd)          # the pet stays in front of the rope

    def render(self, pet, pet_hwnd):
        rope = pet.rope
        if not rope.active:
            self.show(False)
            return
        S = rope.scale
        width = WIDE * S
        place = (round(rope.x - width / 2), round(rope.top), width, round(rope.floor - rope.top))
        if place != self.place:
            self.place = place
            x, y, wd, ht = place
            self.win.geometry(f"{wd}x{max(1, ht)}")
            self.canvas.config(width=wd, height=max(1, ht))
            w.move_window(self.hwnd, x, y)
            self.serial = None
        if rope.serial != self.serial:
            self.serial = rope.serial
            self._update(rope, place)
        self.show(True, pet_hwnd)

    def _build(self, S, wd, ht):
        """Everything once per throw; afterwards only the hook and a cover move."""
        c = self.canvas
        c.delete("all")
        mid = wd // 2 - S // 2
        # two strands swapping every 2 art px: a twisted rope
        for i, y in enumerate(range(0, ht, S)):
            a, b = ROPE if (i // 2) % 2 == 0 else ROPE[::-1]
            c.create_rectangle(mid - S, y, mid, y + S, fill=a, outline="", tags="rope")
            c.create_rectangle(mid, y, mid + S, y + S, fill=b, outline="", tags="rope")
        # hides the rope above the hook while it flies
        self.cover = c.create_rectangle(0, 0, wd, 0, fill=theme.KEY, outline="")
        for tag, widths in (("coil_s", (3, 5)), ("coil", (5, 7, 9))):
            for r, n in enumerate(reversed(widths)):
                y = ht - (r + 1) * S
                x0 = mid - (n // 2) * S
                for k in range(n):
                    c.create_rectangle(x0 + k * S, y, x0 + (k + 1) * S, y + S, outline="",
                                       fill=ROPE[(k + r) % 2], tags=tag)
        x0 = mid - 3 * S
        for r, row in enumerate(HOOK):
            for col, ch in enumerate(row):
                if ch != ".":
                    x, y = x0 + col * S, r * S
                    c.create_rectangle(x, y, x + S, y + S, outline="", tags="hook",
                                       fill=METAL if ch == "M" else METAL_DARK)
        self.hook_at = 0

    def _update(self, rope, place):
        c = self.canvas
        S = rope.scale
        _, oy, wd, ht = place
        if self.built != place:
            self.built = place
            self._build(S, wd, ht)
        down = rope.phase in ("fallen", "coiled")
        hook_y = ht - len(HOOK) * S if down else round(rope.hook_y - oy)
        c.move("hook", 0, hook_y - self.hook_at)
        self.hook_at = hook_y
        c.coords(self.cover, 0, 0, wd, ht if down else hook_y + 4 * S)
        c.itemconfigure("coil", state="normal" if down else "hidden")
        c.itemconfigure("coil_s", state="normal" if rope.phase == "flying" else "hidden")
        c.tag_raise("coil")
        c.tag_raise("coil_s")
        c.tag_raise("hook")

    def destroy(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
