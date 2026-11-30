"""A short message that pops up near the bottom of the window over everything else, then fades away.

    toast = Toast(ctx)
    toast.show("Sign in first!")            # shows for TOAST_SECONDS, replacing any toast already showing
    toast.update(dt)
    toast.draw(ctx, width, height)          # after the UI, so it's on top
"""

import pygame

from .quad import QuadRenderer
from .style import KETCHUP, WHITE, font, rounded_surface

TOAST_SECONDS = 2.8
FADE_SECONDS = 0.25
TOAST_Y = 0.86              # where its middle sits, as a fraction of the window height


class Toast:
    def __init__(self, ctx):
        self.ctx = ctx
        self.text = ""
        self.time_left = 0.0
        self._quads = QuadRenderer(ctx)
        self._texture = None
        self._texture_key = None

    def show(self, text, seconds=TOAST_SECONDS):
        self.text = text
        self.time_left = seconds
        self._shown_for = 0.0
        self._seconds = seconds

    def update(self, dt):
        if self.time_left > 0.0:
            self.time_left = max(0.0, self.time_left - dt)
            self._shown_for += dt

    def draw(self, ctx, width, height):
        if self.time_left <= 0.0 or not self.text:
            return
        # Fade in quickly, stay, then fade out
        alpha = min(1.0, self._shown_for / FADE_SECONDS, self.time_left / FADE_SECONDS)
        texture = self._sprite(height)
        w, h = texture.size
        self._quads.begin(width, height, alpha)
        self._quads.draw(texture, (width - w) // 2, int(height * TOAST_Y) - h // 2)
        self._quads.end()

    def _sprite(self, height):
        key = (self.text, height)
        if key == self._texture_key and self._texture is not None:
            return self._texture
        if self._texture is not None:
            self._texture.release()
        s = height / 1080.0
        words = font(34 * s).render(self.text, True, WHITE)
        pad_x, pad_y, drop = int(36 * s), int(18 * s), int(7 * s)
        size = (words.get_width() + pad_x * 2, words.get_height() + pad_y * 2)
        surf = pygame.Surface((size[0], size[1] + drop), pygame.SRCALPHA)
        surf.blit(rounded_surface(size, (120, 50, 30, 90)), (0, drop))
        surf.blit(rounded_surface(size, KETCHUP), (0, 0))
        surf.blit(words, (pad_x, pad_y))
        self._texture = self._quads.upload(surf)
        self._texture_key = key
        return self._texture

    def release(self):
        if self._texture is not None:
            self._texture.release()
            self._texture = None
        self._quads.release()
