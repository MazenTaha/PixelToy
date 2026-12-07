"""Loads, validates and caches the character frames.

- Frames come from assets/frames.json + assets/frames/*.png (cut from the
  sprite sheet by tools/extract_frames.py).
- Every file is checked. A missing or corrupt frame is replaced by the nearest
  frame of the same animation, else by the standing frame; only a missing
  standing frame (idle_0) is fatal (AssetError).
- Procedural variants (animation/procedural.py) and scaled, flipped copies are
  built on first use and cached.
"""
import json
import logging
import os

from PIL import Image

from .. import config
from .procedural import NO_FX, Anatomy, apply_fx, to_grid

log = logging.getLogger(__name__)

REQUIRED = "idle_0"


class AssetError(RuntimeError):
    pass


class SpriteManager:
    def __init__(self, frames_dir=None, meta_path=None):
        self.frames_dir = frames_dir or config.FRAMES_DIR
        self.meta_path = meta_path or config.FRAMES_META
        self.problems = []
        self.raw = {}
        self.anatomy = {}
        self._fx_cache = {}
        self._scaled = {}
        self._load()
        bbox = self.raw[REQUIRED].getbbox()
        self.body_w = bbox[2] - bbox[0]          # art px
        self.body_h = bbox[3] - bbox[1]
        self.art_w, self.art_h = self.raw[REQUIRED].size

    # ------------------------------------------------------------- loading
    def _load(self):
        try:
            with open(self.meta_path, encoding="utf-8") as fh:
                meta = json.load(fh)
            anims = meta["anims"]
            size = tuple(meta["frame_size"])
            if not isinstance(anims, dict) or len(size) != 2:
                raise ValueError("bad layout")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # no usable metadata: fall back to whatever frame files exist
            self.problems.append(f"frames.json unusable ({exc}); scanning folder")
            anims, size = self._scan_folder(), None
        for anim, files in anims.items():
            for f in files:
                key = os.path.splitext(os.path.basename(f))[0]
                im = self._open(os.path.join(self.frames_dir, f), size)
                if im is not None:
                    self.raw[key] = im
        if REQUIRED not in self.raw:
            raise AssetError(f"the standing frame {REQUIRED}.png is missing or damaged "
                             f"in {self.frames_dir}")
        self.declared = {os.path.splitext(f)[0] for files in anims.values() for f in files}

    def _scan_folder(self):
        anims = {}
        try:
            for f in sorted(os.listdir(self.frames_dir)):
                if f.endswith(".png") and "_" in f:
                    anims.setdefault(f.rsplit("_", 1)[0], []).append(f)
        except OSError:
            pass
        return anims

    def _open(self, path, size):
        try:
            with Image.open(path) as im:
                im.load()
                im = im.convert("RGBA")
            if size and im.size != size:
                raise ValueError(f"size {im.size} != {size}")
            if im.getbbox() is None:
                raise ValueError("empty image")
            return im
        except (OSError, ValueError) as exc:
            self.problems.append(f"{os.path.basename(path)}: {exc}")
            log.warning("frame %s unusable: %s", path, exc)
            return None

    def resolve(self, key):
        """The frame actually used for `key` (fallback for missing ones)."""
        if key in self.raw:
            return key
        prefix, _, idx = key.rpartition("_")
        try:
            i = int(idx)
        except ValueError:
            return REQUIRED
        for d in range(1, 9):                    # nearest frame of the same animation
            for k in (f"{prefix}_{i - d}", f"{prefix}_{i + d}"):
                if k in self.raw:
                    return k
        return REQUIRED

    def has(self, key):
        return key in self.raw

    # --------------------------------------------------------------- images
    def anat(self, key):
        key = self.resolve(key)
        a = self.anatomy.get(key)
        if a is None:
            a = self.anatomy[key] = Anatomy(*to_grid(self.raw[key]))
        return a

    def art(self, key, fx=NO_FX):
        """Unscaled frame with procedural transforms applied (cached)."""
        key = self.resolve(key)
        ck = (key, fx)
        im = self._fx_cache.get(ck)
        if im is None:
            im = self.raw[key] if fx == NO_FX else apply_fx(self.raw[key], fx, self.anat(key))
            self._fx_cache[ck] = im
        return im

    def image(self, key, fx, facing, scale):
        """Scaled (nearest neighbour) and flipped frame, cached."""
        ck = (self.resolve(key), fx, facing < 0, scale)
        im = self._scaled.get(ck)
        if im is None:
            im = self.art(key, fx)
            im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
            if facing < 0:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            self._scaled[ck] = im
        return im

    def clear_scaled(self):
        self._scaled.clear()

    def cache_size(self):
        return len(self._fx_cache), len(self._scaled)
