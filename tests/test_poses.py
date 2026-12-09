"""Anatomy of every companion pose: the routines may only re-pose the original
character, never redraw it. Each pose keeps the sheet's palette (plus leg
colours when lifted), keeps both feet planted, keeps the eyes and mouth, and
keeps two legs and two feet."""
import pytest

from pixeltoy.animation.procedural import OUTLINE, LEG_BROWN, pixels, Anatomy, to_grid
from pixeltoy.core.companion import BRANCHES, POSES, ROUTINES
from tests.fakes import sprites

SM = sprites()


def face(im):
    """Eyes and mouth: the dark pixels enclosed by the pot."""
    return len(Anatomy(*to_grid(im)).features)


def bottom(im):
    w, h = im.size
    return [im.getpixel((x, h - 1)) for x in range(w)]


@pytest.mark.parametrize("name", sorted(POSES))
def test_pose_keeps_the_character(name):
    f = POSES[name]
    base = SM.raw[SM.resolve(f.key)]
    im = SM.art(f.key, f.fx)
    allowed = {c for c in pixels(base) if c[3]} | {OUTLINE, LEG_BROWN}
    assert {c for c in pixels(im) if c[3]} <= allowed, "new colours"
    assert bottom(im) == bottom(base), "feet moved"
    assert face(im) == face(base), "eyes or mouth changed"
    grid, w, h = to_grid(im)
    feet = Anatomy(grid, w, h).feet_x
    if Anatomy(*to_grid(base)).feet_x is not None:
        assert feet is not None and len(feet) == 2, "two feet"


def test_every_routine_step_is_a_known_pose():
    steps = {s for group in ROUTINES.values() for recipe in group.values() for s in recipe}
    assert steps <= set(POSES) | set(BRANCHES)
    assert {s for pair in BRANCHES.values() for s in pair} <= set(POSES)
