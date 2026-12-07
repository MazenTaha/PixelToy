"""Builds assets/icons/pixeltoy.ico from the standing frame (nearest-neighbour)."""
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    im = Image.open(os.path.join(ROOT, "assets", "frames", "idle_0.png")).convert("RGBA")
    im = im.crop(im.getbbox())
    side = max(im.size) + 2
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.alpha_composite(im, ((side - im.width) // 2, side - im.height - 1))
    sizes = [16, 24, 32, 48, 64, 128, 256]
    big = sq.resize((256, 256), Image.NEAREST)
    out = os.path.join(ROOT, "assets", "icons", "pixeltoy.ico")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    big.save(out, sizes=[(s, s) for s in sizes])
    big.save(os.path.join(ROOT, "assets", "icons", "pixeltoy.png"))
    print("wrote", out)


if __name__ == "__main__":
    main()
