"""Settings window. Every control applies immediately (validated by the schema)."""
import tkinter as tk
from tkinter import messagebox, ttk

from .. import config
from ..core.companion import KNOBS, PRESETS
from ..persistence.settings import SCHEMA
from . import theme


class SettingsWindow:
    def __init__(self, root, settings, monitors, on_reset_personality, on_close=None, on_clear=None):
        self.root = root
        self.settings = settings
        self.on_reset_personality = on_reset_personality
        self.on_close = on_close
        self.vars = {}
        self.updating = False
        win = self.win = tk.Toplevel(root)
        win.title("PixelToy Settings")
        win.configure(bg=theme.PAPER)
        win.resizable(False, False)
        try:
            win.iconbitmap(config.ICON_FILE)
        except tk.TclError:
            pass
        win.protocol("WM_DELETE_WINDOW", self.close)
        self._style()
        self.monitors = monitors
        tabs = ttk.Notebook(win)
        tabs.pack(fill="both",expand=True)
        body = tk.Frame(tabs, bg=theme.PAPER, padx=14, pady=10)
        tabs.add(body,text="Desktop")
        companion=tk.Frame(tabs,bg=theme.PAPER,padx=14,pady=10)
        tabs.add(companion,text="Companion")
        tk.Label(body, text=f"{config.PET_NAME}'s settings", font=(theme.FONT, 14, "bold"), fg=theme.LEAF,
                 bg=theme.PAPER).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        left = tk.Frame(body, bg=theme.PAPER)
        right = tk.Frame(body, bg=theme.PAPER)
        left.grid(row=1, column=0, sticky="nw", padx=(0, 14))
        right.grid(row=1, column=1, sticky="nw")

        g = self._group(left, "Character")
        self._choice(g, "scale", "Size", [("Automatic", 0)] + [(f"{k}x", k) for k in range(2, 9)])
        self._slider(g, "movement_speed", "Movement speed")
        self._slider(g, "animation_speed", "Animation speed")
        self._slider(g, "gravity", "Gravity strength")

        g = self._group(left, "Interaction")
        self._slider(g, "sensitivity", "Interaction sensitivity")
        self._check(g, "follow", "Follow my cursor")
        self._check(g, "speech", "Speech bubbles")

        g = self._group(left, "Personality")
        self._choice(g, "personality", "Personality",
                     [("Calm", "calm"), ("Balanced", "balanced"), ("Playful", "playful")])
        self._check(g, "autonomous", "Do things on its own")
        tk.Button(g, text="Reset personality...", command=self._reset_personality,
                  **self._button()).pack(anchor="w", pady=(6, 2))

        g = self._group(right, "Activity")
        self._check(g, "focus_mode", "Focus mode (quiet, stays still)")
        self._number(g, "sit_after_min", "Sit down after inactivity (minutes)")
        self._number(g, "sleep_after_min", "Sleep after inactivity (minutes)")
        self._check(g, "react_to_music", "Dance when music plays")
        self._check(g, "observe_typing", "Keep me company while I type")
        self._check(g, "break_reminders", "Break reminders (after 50 min)")

        g = self._group(right, "Desktop")
        self._check(g, "always_on_top", "Always on top")
        self._choice(g, "fullscreen", "During fullscreen apps",
                     [("Hide", "hide"), ("Stay quiet", "quiet"), ("Ignore", "ignore")])
        self._check(g, "walk_on_windows", "Walk on window tops")
        self._check(g, "rope_climb", "Climb a rope in the corners")
        mons = [("Automatic", -1)] + [
            (f"{m.index + 1}: {m.rect[2] - m.rect[0]}x{m.rect[3] - m.rect[1]}"
             f"{' (main)' if m.primary else ''}", m.index) for m in monitors]
        self._choice(g, "monitor", "Preferred monitor", mons)
        self._check(g, "start_with_windows", "Start with Windows")

        g = self._group(right, "Developer")
        self._check(g, "debug", "Show debug overlay")

        g=self._group(companion,"Interaction style")
        self._choice(g,"companion_preset","Preset",[(x.title(),x) for x in ("quiet","balanced","playful","custom")])
        cols=[tk.Frame(g,bg=theme.PAPER) for _ in range(2)]
        for col in cols:
            col.pack(side="left",anchor="n",padx=3)
        for i,(key,label) in enumerate((("dialogue_frequency","Dialogue"),("roaming","Exploration"),
                ("playfulness","Playfulness"),("interest","Curiosity"),("expression","Expression"),("rarity","Rare reactions"))):
            self._slider(cols[i%2],key,label)
        g=self._group(companion,"Bubbles and memory")
        self._slider(g,"bubble_duration","Reading time")
        self._check(g,"typewriter","Reveal text gradually")
        self._check(g,"time_behaviors","Use local time and calendar")
        self._check(g,"adaptation","Learn interaction preferences")
        self._label(g,"Birthday (MM-DD, optional)")
        birth=tk.StringVar(value=settings.birthday)
        entry=tk.Entry(g,textvariable=birth,width=10)
        entry.pack(anchor="w")
        feedback=tk.Label(g,text="",bg=theme.PAPER,fg=theme.INK)
        feedback.pack(anchor="w")
        def save_birthday(*_):
            try:
                settings.set("birthday",birth.get().strip())
                feedback.configure(text="")
            except ValueError:
                feedback.configure(text="Enter a valid month and day, such as 02-14.")
        entry.bind("<Return>",save_birthday)
        entry.bind("<FocusOut>",save_birthday)
        self.vars["birthday"]=birth
        if on_clear:
            tk.Button(g,text="Clear learned preferences",command=lambda: on_clear()
                      if messagebox.askyesno("Clear memory","Clear learned preferences and recent dialogue?",parent=win) else None,
                      **self._button()).pack(anchor="w")
        bar = tk.Frame(body, bg=theme.PAPER)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        tk.Button(bar, text="Reset all settings", command=self._reset_settings,
                  **self._button()).pack(side="left")
        tk.Button(bar, text="Close", command=self.close, **self._button(primary=True)).pack(
            side="right")
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"+{(sw - win.winfo_width()) // 2}+{(sh - win.winfo_height()) // 3}")
        win.lift()
        win.focus_force()

    # ---------------------------------------------------------------- style
    def _style(self):
        st = ttk.Style(self.win)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("TCombobox", fieldbackground=theme.CREAM, background=theme.CREAM_DARK,
                     foreground=theme.INK, arrowcolor=theme.INK, bordercolor=theme.INK)

    def _button(self, primary=False):
        return dict(bg=theme.LEAF if primary else theme.CREAM,
                    fg=theme.PAPER if primary else theme.INK,
                    activebackground=theme.LEAF_LIGHT, activeforeground=theme.INK,
                    relief="flat", bd=0, padx=12, pady=4, font=(theme.FONT, 9, "bold"),
                    highlightthickness=2, highlightbackground=theme.INK, cursor="hand2")

    def _group(self, parent, title):
        f = tk.LabelFrame(parent, text=f" {title} ", bg=theme.PAPER, fg=theme.LEAF,
                          font=(theme.FONT, 10, "bold"), bd=2, relief="groove",
                          padx=10, pady=6, labelanchor="nw")
        f.pack(fill="x", pady=4)
        return f

    def _label(self, parent, text):
        tk.Label(parent, text=text, bg=theme.PAPER, fg=theme.INK,
                 font=(theme.FONT, 9)).pack(anchor="w")

    # ------------------------------------------------------------- controls
    def _slider(self, parent, key, text):
        f = SCHEMA[key]
        self._label(parent, text)
        var = tk.DoubleVar(value=self.settings.get(key))
        s = tk.Scale(parent, from_=f.lo, to=f.hi, resolution=0.1, orient="horizontal",
                     variable=var, length=220, bg=theme.PAPER, fg=theme.INK,
                     troughcolor=theme.CREAM_DARK, highlightthickness=0, bd=0,
                     activebackground=theme.LEAF_LIGHT, font=(theme.FONT, 8),
                     command=lambda v, k=key: self._apply(k, float(v)))
        s.pack(anchor="w")
        self.vars[key] = var

    def _check(self, parent, key, text):
        var = tk.BooleanVar(value=self.settings.get(key))
        tk.Checkbutton(parent, text=text, variable=var, bg=theme.PAPER, fg=theme.INK,
                       activebackground=theme.PAPER, selectcolor=theme.CREAM,
                       font=(theme.FONT, 9), anchor="w",
                       command=lambda k=key, v=var: self._apply(k, v.get())).pack(anchor="w")
        self.vars[key] = var

    def _choice(self, parent, key, text, options):
        self._label(parent, text)
        labels = [o[0] for o in options]
        values = [o[1] for o in options]
        cur = self.settings.get(key)
        var = tk.StringVar(value=labels[values.index(cur)] if cur in values else labels[0])
        cb = ttk.Combobox(parent, textvariable=var, values=labels, state="readonly", width=24)
        cb.pack(anchor="w", pady=(0, 4))
        cb.bind("<<ComboboxSelected>>",
                lambda e, k=key: self._apply(k, values[labels.index(var.get())]))
        self.vars[key] = (var, labels, values)

    def _number(self, parent, key, text):
        f = SCHEMA[key]
        self._label(parent, text)
        var = tk.StringVar(value=f"{self.settings.get(key):g}")
        sb = tk.Spinbox(parent, from_=f.lo, to=f.hi, increment=0.5, textvariable=var, width=8,
                        bg=theme.CREAM, fg=theme.INK, buttonbackground=theme.CREAM_DARK,
                        relief="flat", font=(theme.FONT, 9))
        sb.pack(anchor="w", pady=(0, 4))

        def commit(*_):
            try:
                self._apply(key, float(var.get()))
            except ValueError:
                pass
            var.set(f"{self.settings.get(key):g}")
        sb.configure(command=commit)
        sb.bind("<Return>", commit)
        sb.bind("<FocusOut>", commit)
        self.vars[key] = var

    # --------------------------------------------------------------- logic
    def _apply(self, key, value):
        if self.updating or value == self.settings.get(key):
            return
        try:
            if key in KNOBS and self.settings.companion_preset != "custom":
                # start Custom from the preset in use, not from the defaults
                for k, v in zip(KNOBS, PRESETS[self.settings.companion_preset]):
                    if k != key:
                        self.settings.set(k, float(v))
                        self.refresh(k, float(v))
                self.settings.set("companion_preset", "custom")
                self.refresh("companion_preset", "custom")
            self.settings.set(key, value)
        except (ValueError, KeyError):
            self.refresh(key, self.settings.get(key))

    def refresh(self, key, value):
        """A setting changed elsewhere (menu, reset): show it."""
        v = self.vars.get(key)
        if v is None or not self.is_open:
            return
        self.updating = True
        try:
            if isinstance(v, tuple):
                var, labels, values = v
                if value in values:
                    var.set(labels[values.index(value)])
            elif isinstance(v, tk.StringVar):
                v.set(value if isinstance(value,str) else f"{value:g}")
            else:
                v.set(value)
        finally:
            self.updating = False

    def _reset_personality(self):
        if messagebox.askyesno("Reset personality",
                               "Reset happiness, energy, affection and curiosity to their "
                               "starting values?", parent=self.win):
            self.on_reset_personality()

    def _reset_settings(self):
        if messagebox.askyesno("Reset settings", "Put every setting back to its default?",
                               parent=self.win):
            self.settings.reset()
            for key in SCHEMA:
                self.refresh(key, self.settings.get(key))

    @property
    def is_open(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def focus(self):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
