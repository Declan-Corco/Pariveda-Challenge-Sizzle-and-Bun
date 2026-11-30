"""The shared look: colours, fonts and the few drawing helpers every widget uses."""

from functools import lru_cache

import pygame

CREAM_TOP = (255, 246, 224)
CREAM_BOTTOM = (255, 217, 160)
KETCHUP = (232, 80, 58)
MUSTARD = (255, 190, 50)
BROWN = (74, 38, 24)
WHITE = (255, 255, 255)

FONTS = "arialroundedmtbold,nunito,quicksand,trebuchetms,segoeui,verdana,arial"


@lru_cache(maxsize=None)
def font(size):
    return pygame.font.SysFont(FONTS, max(int(size), 8), bold=True)


def rounded_surface(size, color, radius=None):
    """A transparent surface with one filled rounded rectangle (a pill when radius is None)."""
    surface = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.rect(surface, color, surface.get_rect(), border_radius=size[1] // 2 if radius is None else radius)
    return surface


def draw_text(surface, text, fnt, color, pos, scale=1.0, anchor="center", outline=None, shadow=None, max_width=None):
    """Draw text with its `anchor` point (a pygame Rect attribute such as "center" or "midleft") at `pos`.
    max_width shrinks it to fit; outline and shadow are optional colours."""
    glyphs = fnt.render(text, True, color)
    if max_width and glyphs.get_width() > max_width:
        glyphs = pygame.transform.smoothscale(
            glyphs, (max_width, int(glyphs.get_height() * max_width / glyphs.get_width())))
    rect = glyphs.get_rect(**{anchor: pos})
    if shadow is not None:
        surface.blit(fnt.render(text, True, shadow), rect.move(int(6 * scale), int(8 * scale)))
    if outline is not None:
        ring = fnt.render(text, True, outline)
        reach = max(int(7 * scale), 2)
        step = max(reach // 2, 1)
        for dx in range(-reach, reach + 1, step):
            for dy in range(-reach, reach + 1, step):
                if dx * dx + dy * dy <= reach * reach:
                    surface.blit(ring, rect.move(dx, dy))
    surface.blit(glyphs, rect)
