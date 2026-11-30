"""One menu button: what it says and does, plus how it is painted.

    Button("Order", order)                                  # a plain list button
    Button("Back", back, layout=ButtonLayout(x=0.09, ...))  # pinned: own position, doesn't scroll
    Button("Burger  $5", click, image="burger.png", tags={"beef"})

Menus also accept the tuple form (label, action, *extras) where each extra is a ButtonLayout,
an image path (str / PathLike) or a collection of tag strings, in any order.
"""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Callable, Optional

import pygame

from .layout import ButtonLayout
from .style import BROWN, KETCHUP, MUSTARD, WHITE, draw_text, rounded_surface


@lru_cache(maxsize=None)
def _thumbnail(path, diameter):
    """The image at `path` cropped to a circle `diameter` wide; None if it can't be read."""
    try:
        image = pygame.image.load(path).convert_alpha()
    except (pygame.error, FileNotFoundError):
        return None
    side = min(image.get_size())
    square = image.subsurface(((image.get_width() - side) // 2, (image.get_height() - side) // 2, side, side))
    square = pygame.transform.smoothscale(square, (diameter, diameter))
    square.blit(rounded_surface((diameter, diameter), (255, 255, 255, 255)), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return square


@dataclass(eq=False)
class Button:
    label: str
    action: Callable
    layout: Optional[ButtonLayout] = None
    image: Optional[str] = None
    tags: frozenset = frozenset()
    base: Optional[pygame.Rect] = field(default=None, init=False)       # unscrolled rectangle, None while hidden
    screen: Optional[pygame.Rect] = field(default=None, init=False)     # where it is drawn after scrolling

    def __post_init__(self):
        self.tags = frozenset(self.tags)
        if self.image is not None:
            self.image = os.fspath(self.image)

    @property
    def pinned(self):
        return self.layout is not None

    @classmethod
    def from_spec(cls, spec):
        if isinstance(spec, cls):
            return spec
        label, action, *extras = spec
        options = {}
        for extra in extras:
            if isinstance(extra, ButtonLayout):
                options["layout"] = extra
            elif isinstance(extra, (str, os.PathLike)):
                options["image"] = extra
            else:
                options["tags"] = extra
        return cls(label, action, **options)

    def paint(self, size, active, scale, fnt):
        """The button as a surface (with room under it for its shadow)."""
        shadow_drop = int(9 * scale)
        w, h = size
        radius = h // 2
        sprite = pygame.Surface((w, h + shadow_drop), pygame.SRCALPHA)
        sprite.blit(rounded_surface(size, (120, 50, 30, 70)), (0, shadow_drop))
        sprite.blit(rounded_surface(size, MUSTARD if active else KETCHUP), (0, 0))
        gloss = pygame.Rect(radius // 2, int(8 * scale), w - radius, h // 3)
        sprite.blit(rounded_surface(gloss.size, (255, 255, 255, 60)), gloss)

        text_area = pygame.Rect(0, 0, w, h)
        thumb = _thumbnail(self.image, h - int(16 * scale)) if self.image else None
        if thumb is not None:
            pad = int(8 * scale)
            ring = thumb.get_width() // 2 + int(4 * scale)
            center = (pad + thumb.get_width() // 2, h // 2)
            pygame.draw.circle(sprite, WHITE, center, ring)
            sprite.blit(thumb, thumb.get_rect(center=center))
            text_area = pygame.Rect(center[0] + ring, 0, w - center[0] - ring - pad, h)
        draw_text(sprite, self.label, fnt, BROWN if active else WHITE, text_area.center,
                  max_width=int(text_area.w * 0.9))
        return sprite
