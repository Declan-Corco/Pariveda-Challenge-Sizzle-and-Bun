"""How material textures (base colour, normal, ...) are sampled.

One shared setting so every loader agrees. Set it *before* loading models:

    from Engine.rendering import texture_filter
    texture_filter.use_nearest()      # crisp, unfiltered texels, no mipmaps
    texture_filter.use_nearest_mipmapped()   # crisp texels up close, mipmaps (no blending) at range
    texture_filter.use_smooth()       # default: trilinear mipmaps
"""

import moderngl

_SMOOTH = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
_NEAREST = (moderngl.NEAREST, moderngl.NEAREST)

_NEAREST_MIPMAPPED = (moderngl.NEAREST_MIPMAP_NEAREST, moderngl.NEAREST)

_filter = _SMOOTH
_mipmaps = True


def use_nearest_mipmapped():
    global _filter, _mipmaps
    _filter, _mipmaps = _NEAREST_MIPMAPPED, True


def use_nearest():
    global _filter, _mipmaps
    _filter, _mipmaps = _NEAREST, False


def use_smooth():
    global _filter, _mipmaps
    _filter, _mipmaps = _SMOOTH, True


def apply(tex):
    """Give a freshly created texture the current filter (and mipmaps if it uses them)."""
    if _mipmaps:
        tex.build_mipmaps()
    tex.filter = _filter
