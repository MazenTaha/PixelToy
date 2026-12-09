"""Pet status: the four personality bars, mood and what it is doing (live)."""
import tkinter as tk

from .. import config
from . import theme

ATTRS = ("happiness", "energy", "affection", "curiosity")


class StatusWindow:
    def __init__(self, root, pet, on_close=None):
        self.pet = pet
        self.on_close = on_close
        win = self.win = tk.Toplevel(root)
        win.title(f"{config.PET_NAME}'s status")
        win.configure(bg=theme.PAPER)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        try:
            win.iconbitmap(config.ICON_FILE)
        except tk.TclError:
            pass
        win.protocol("WM_DELETE_WINDOW", self.close)
        f = tk.Frame(win, bg=theme.PAPER, padx=16, pady=12)
        f.pack()
        self.mood = tk.Label(f, font=(theme.FONT, 13, "bold"), fg=theme.LEAF, bg=theme.PAPER)
        self.mood.grid(row=0, column=0, columnspan=3, sticky="w")
        self.doing = tk.Label(f, font=(theme.FONT, 9), fg=theme.INK_SOFT, bg=theme.PAPER,
                              wraplength=300, justify="left")
        self.doing.grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 8))
        self.bars = {}
        for i, a in enumerate(ATTRS):
            tk.Label(f, text=a.capitalize(), font=(theme.FONT, 9, "bold"), fg=theme.INK,
                     bg=theme.PAPER, width=10, anchor="w").grid(row=2 + i, column=0, sticky="w")
            c = tk.Canvas(f, width=204, height=16, bg=theme.PAPER, highlightthickness=0)
            c.grid(row=2 + i, column=1, pady=3)
            c.create_rectangle(0, 0, 204, 16, fill=theme.INK, outline="")
            c.create_rectangle(2, 2, 202, 14, fill=theme.CREAM, outline="")
            bar = c.create_rectangle(2, 2, 2, 14, fill=theme.BARS[a], outline="")
            ticks = [c.create_rectangle(2 + k * 20, 12, 3 + k * 20, 14, fill=theme.CREAM_DARK,
                                        outline="") for k in range(1, 10)]
            val = tk.Label(f, font=(theme.MONO, 9), fg=theme.INK, bg=theme.PAPER, width=4)
            val.grid(row=2 + i, column=2)
            self.bars[a] = (c, bar, val, ticks)
        self.counts = tk.Label(f, font=(theme.FONT, 8), fg=theme.INK_SOFT, bg=theme.PAPER)
        self.counts.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        win.update_idletasks()
        x = root.winfo_pointerx() - win.winfo_width() // 2
        y = root.winfo_pointery() - win.winfo_height() - 20
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.update()

    def update(self):
        if not self.is_open:
            return
        pet = self.pet
        p = pet.pers.p
        self.mood.config(text=f"{config.PET_NAME} is {pet.mind.emotion}")
        st = pet.machine.state.replace("_", " ")
        why = pet.machine.reason
        self.doing.config(text=(pet.games.cue or f"Now: {st} ({why})"))
        for a in ATTRS:
            c, bar, val, ticks = self.bars[a]
            v = getattr(p, a)
            c.coords(bar, 2, 2, 2 + round(2 * v), 14)
            for t in ticks:
                c.tag_raise(t)
            val.config(text=f"{v:3.0f}")
        k = pet.counters
        self.counts.config(text=f"Petted {k['pets']}x   Played {k['plays']}x   "
                                f"Clicked {k['clicks']}x" + ("\n"+pet.games.last_result if pet.games.last_result else ""))

    @property
    def is_open(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def focus(self):
        self.win.deiconify()
        self.win.lift()

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
