"""Speech bubble drawn on the pet window's canvas.

Hard-edged rectangles only: anti-aliased edges against the colour key would
leave pink fringes.
"""
from . import theme


class Bubble:
    def __init__(self, canvas, scale, win_w):
        self.canvas = canvas
        self.S = scale
        self.win_w = win_w
        self.items = []

    def clear(self):
        for it in self.items:
            self.canvas.delete(it)
        self.items = []

    def show(self, text, head_local, facing):
        """head_local: y of the top of the head inside the window."""
        self.clear()
        c, S = self.canvas, self.S
        size = max(11, int(round(4.2 * S)))
        cx = self.win_w // 2
        txt = c.create_text(cx, 2 * S, text=text, anchor="n",
                            font=(theme.FONT, -size, "bold"), fill=theme.INK)
        x0, y0, x1, y1 = c.bbox(txt)
        x0, x1 = x0 - 2 * S, x1 + 2 * S
        y0, y1 = y0 - S, y1 + S
        dy = max((head_local - 5 * S) - y1, S - y0)        # just above the leaves
        c.move(txt, 0, dy)
        y0, y1 = y0 + dy, y1 + dy
        if x0 < 0:
            c.move(txt, -x0, 0)
            x1 -= x0
            x0 = 0
        if x1 > self.win_w:
            shift = x1 - self.win_w
            c.move(txt, -shift, 0)
            x0 -= shift
            x1 = self.win_w
        bw = max(1, S // 2)
        R = c.create_rectangle
        items = [R(x0 + S, y0, x1 - S, y1, fill=theme.PAPER, outline=""),
                 R(x0, y0 + S, x1, y1 - S, fill=theme.PAPER, outline="")]
        for a in ((x0 + S, y0 - bw, x1 - S, y0), (x0 + S, y1, x1 - S, y1 + bw),
                  (x0 - bw, y0 + S, x0, y1 - S), (x1, y0 + S, x1 + bw, y1 - S),
                  (x0, y0, x0 + S, y0 + S), (x1 - S, y0, x1, y0 + S),
                  (x0, y1 - S, x0 + S, y1), (x1 - S, y1 - S, x1, y1)):
            items.append(R(*a, fill=theme.INK, outline=""))
        tx = cx + facing * 3 * S
        for i in range(3):                                   # stepped tail
            w = (3 - i) * S
            items.append(R(tx - w // 2, y1 + i * S, tx + w // 2, y1 + (i + 1) * S,
                           fill=theme.PAPER, outline=""))
        c.tag_raise(txt)
        self.items = items + [txt]
