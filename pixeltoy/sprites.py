"""Loads the extracted frames and the small particle sprites at a pixel scale."""
import json
import os

from PIL import Image, ImageTk

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

# Palette taken from the sprite sheet.
CREAM = (250, 234, 216)
PINK = (236, 104, 134)
PINK_LIGHT = (255, 176, 190)
YELLOW = (244, 214, 84)
YELLOW_DARK = (196, 150, 40)
LIME = (168, 190, 60)
OUTLINE = (58, 38, 34)
LAVENDER = (214, 206, 255)
DUST = (232, 220, 204)
DUST_DARK = (190, 172, 156)

# Tiny pixel-art particles: one char per art pixel.
PARTICLES = {
    "heart": ([
        ".oo.oo.",
        "opPoPPo",
        "oPPPPPo",
        ".oPPPo.",
        "..oPo..",
        "...o...",
    ], {"o": OUTLINE, "P": PINK, "p": PINK_LIGHT}),
    "heart_s": ([
        "P.P",
        "PPP",
        ".P.",
    ], {"P": PINK}),
    "z_big": ([
        "ZZZZZ",
        "...Z.",
        "..Z..",
        ".Z...",
        "ZZZZZ",
    ], {"Z": LAVENDER}),
    "z_small": ([
        "ZZZ",
        ".Z.",
        "ZZZ",
    ], {"Z": LAVENDER}),
    "dust": ([
        ".dd.",
        "dDDd",
        ".dd.",
    ], {"d": DUST_DARK, "D": DUST}),
    "dust_s": ([
        "DD",
        "DD",
    ], {"D": DUST}),
    "spark": ([
        "..Y..",
        "..Y..",
        "YYWYY",
        "..Y..",
        "..Y..",
    ], {"Y": YELLOW, "W": (255, 250, 220)}),
    "spark_s": ([
        ".Y.",
        "YWY",
        ".Y.",
    ], {"Y": YELLOW, "W": (255, 250, 220)}),
    "exclaim": ([
        "oYo",
        "oYo",
        "oYo",
        "oYo",
        ".o.",
        "oYo",
        ".o.",
    ], {"o": OUTLINE, "Y": YELLOW}),
    "question": ([
        ".ooo.",
        "oYYYo",
        "o..Yo",
        "..oYo",
        "..Yo.",
        "..o..",
        "..Y..",
    ], {"o": OUTLINE, "Y": YELLOW}),
    "note": ([
        "..ooo",
        "..oYo",
        "..o..",
        "..o..",
        "ooo..",
        "oYo..",
        "ooo..",
    ], {"o": OUTLINE, "Y": LIME}),
    "star": ([
        "..Y..",
        ".YYY.",
        "YYYYY",
        ".Y.Y.",
    ], {"Y": YELLOW}),
}


def _particle_image(rows, colors):
    w, h = len(rows[0]), len(rows)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in colors:
                im.putpixel((x, y), colors[ch] + (255,))
    return im


class SpriteBank:
    def __init__(self):
        with open(os.path.join(ASSETS, "frames.json")) as fh:
            meta = json.load(fh)
        self.art_w, self.art_h = meta["frame_size"]
        self.raw = {}
        for anim, files in meta["anims"].items():
            for f in files:
                key = os.path.splitext(f)[0]
                self.raw[key] = Image.open(os.path.join(ASSETS, "frames", f)).convert("RGBA")
        self.raw_particles = {k: _particle_image(*v) for k, v in PARTICLES.items()}
        # Body box of a standing frame, in art pixels: used for hit tests.
        bbox = self.raw["idle_0"].getbbox()
        self.body_w = bbox[2] - bbox[0]
        self.body_h = bbox[3] - bbox[1]
        self.scale = None
        self.frames = {}
        self.particles = {}

    def build(self, scale):
        """Make Tk images at an integer pixel scale (both facing directions)."""
        self.scale = scale
        self.frames = {}
        for key, im in self.raw.items():
            big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
            self.frames[(key, 1)] = ImageTk.PhotoImage(big)
            self.frames[(key, -1)] = ImageTk.PhotoImage(big.transpose(Image.FLIP_LEFT_RIGHT))
        self.particles = {}
        for key, im in self.raw_particles.items():
            big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
            self.particles[key] = ImageTk.PhotoImage(big)

    def frame(self, key, facing):
        return self.frames[(key, 1 if facing >= 0 else -1)]
