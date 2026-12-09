"""Speech bubble drawn on the pet window's canvas.

Hard-edged rectangles only: anti-aliased edges against the colour key would
leave pink fringes.
"""
import re
import tkinter.font as tkfont

from . import theme

ARABIC = re.compile("[\u0600-\u06ff]")
TRAILING = re.compile("^(.*?)([.!?\u061f\u060c,:\u2026]+)$")   # also ؟ ، and …


def right_to_left(text, font, width):
    """Lay Arabic out for Tk on Windows.

    Each line is drawn as a left-to-right paragraph: Arabic words come out in the
    right order, but punctuation at the end of a line lands on its right, where
    the sentence starts. So wrap the text here, then move each line's closing
    punctuation to the front, which puts it on the left. Bidi control marks
    would be simpler, but Tk draws them as boxes.
    """
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}" if line else word
        if line and font.measure(trial) > width:
            lines.append(line)
            trial = word
        line = trial
    lines.append(line)
    out = []
    for line in lines:
        m = TRAILING.match(line)
        out.append(m.group(2) + m.group(1) if m and ARABIC.search(line) else line)
    return "\n".join(out)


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

    def hit(self,x,y):
        return bool(self.items and self.bounds[0]<=x<=self.bounds[2] and self.bounds[1]<=y<=self.bounds[3])

    def show(self, text, head_local, facing, px, feet, kind):
        """head_local: y of the top of the head inside the window."""
        self.clear()
        c, S = self.canvas, self.S
        size = max(11, int(round(4.2 * S)))
        cx = self.win_w // 2
        paper = {"thought":theme.CREAM,"status":theme.LEAF_LIGHT,"emotion":theme.LAVENDER}.get(kind,theme.PAPER)
        font=(theme.FONT, -size, "bold")
        if ARABIC.search(text):
            text=right_to_left(text, tkfont.Font(root=c, font=font), self.win_w-10*S)
        self.text=text
        self.offset=0
        self.shown=len(text)
        txt = c.create_text(cx, 2 * S, text=text, anchor="n",
                            font=font, fill=theme.INK, width=self.win_w-10*S,justify="center")
        x0, y0, x1, y1 = c.bbox(txt)
        x0, x1 = x0 - 2 * S, x1 + 2 * S
        y0, y1 = y0 - S, y1 + S
        above=head_local-6*S >= y1-y0
        dy = head_local-6*S-y1 if above else feet+4*S-y0
        dx = max(S-x0,min(px-cx,self.win_w-S-x1))
        x0,x1=x0+dx,x1+dx
        c.move(txt, dx, dy)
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
        items = [R(x0 + S, y0, x1 - S, y1, fill=paper, outline=""),
                 R(x0, y0 + S, x1, y1 - S, fill=paper, outline="")]
        for a in ((x0 + S, y0 - bw, x1 - S, y0), (x0 + S, y1, x1 - S, y1 + bw),
                  (x0 - bw, y0 + S, x0, y1 - S), (x1, y0 + S, x1 + bw, y1 - S),
                  (x0, y0, x0 + S, y0 + S), (x1 - S, y0, x1, y0 + S),
                  (x0, y1 - S, x0 + S, y1), (x1 - S, y1 - S, x1, y1)):
            items.append(R(*a, fill=theme.INK, outline=""))
        tx = max(x0+2*S,min(px+facing*3*S,x1-2*S))
        for i in range(3):                                   # stepped tail
            w = (3 - i) * S
            y=y1+i*S if above else y0-(i+1)*S
            if kind=="status" or (kind=="thought" and i==1):
                continue
            items.append(R(tx-w//2,y,tx+w//2,y+S,fill=paper,outline=""))
        c.tag_raise(txt)
        self.items = items + [txt]
        self.bounds=(x0,y0,x1,y1)

    def animate(self, now, start, end, typewriter, pinned):
        if not self.items:
            return
        age=max(0.,now-start)
        count=min(len(self.text),int(age*32)+1) if typewriter else len(self.text)
        if count!=self.shown:
            self.canvas.itemconfigure(self.items[-1],text=self.text[:count])
            self.shown=count
        offset=0 if pinned else round(2*self.S*max(0.,1-min(age,max(0,end-now))/.16))
        if offset!=self.offset:
            for it in self.items:
                self.canvas.move(it,0,offset-self.offset)
            self.offset=offset
