"""A menu that shows a paper receipt in the middle, in the same "Sizzle & Bun" look as MainMenu.

    lines = [["2 x Cheeseburger", "$10.98"], ["", ""], ["Total", "$10.98"]]
    receipt = ReceiptMenu(ctx, lines, buttons=[("Back to the Menu", back)], title="Order #1042")

Each line is [left text, right text]; a line of two empty strings leaves a gap. Lines starting with "Total" are
drawn bold and bigger. The receipt sits between the header and the buttons, and shrinks its text to fit.
"""

import pygame

from .main_menu import MainMenu
from .style import BROWN, KETCHUP, font, rounded_surface

PAPER = (255, 253, 246, 245)
LINE_HEIGHT = 40            # at 1080 tall, before shrinking to fit
RECEIPT_WIDTH = 720
RECEIPT_TOP = 0.42          # fraction of the window height


class ReceiptMenu(MainMenu):
    def __init__(self, ctx, lines, buttons, title="", subtitle="", tagline="", layout=None, button_size=40, **kwargs):
        super().__init__(ctx, buttons, title=title, subtitle=subtitle, tagline=tagline, layout=layout,
                         button_size=button_size, filterable=False, **kwargs)
        self.lines = list(lines)
        self._receipt_texture = None

    def _resize(self, width, height):
        if self._receipt_texture is not None:
            self._receipt_texture.release()
            self._receipt_texture = None
        super()._resize(width, height)

    def draw(self, ctx, width, height):
        super().draw(ctx, width, height)
        if self.alpha <= 0.0 or not self.lines:
            return
        if self._receipt_texture is None:
            self._receipt_texture = self._quads.upload(self._paint_receipt(width, height))
        w, h = self._receipt_texture.size
        self._quads.begin(width, height, min(self.alpha, 1.0))
        self._quads.draw(self._receipt_texture, (width - w) // 2, int(height * RECEIPT_TOP))
        self._quads.end()

    def _buttons_top(self, height):
        for button in self.buttons:
            if not button.pinned and button.screen is not None:
                return button.screen.top
        return int(height * 0.9)

    def _paint_receipt(self, width, height):
        s = self._scale
        pad = int(30 * s)
        room = self._buttons_top(height) - int(height * RECEIPT_TOP) - int(30 * s)
        line_height = min(int(LINE_HEIGHT * s), (room - pad * 2) // max(len(self.lines), 1))
        w = int(RECEIPT_WIDTH * s)
        h = line_height * len(self.lines) + pad * 2
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        surf.blit(rounded_surface((w, h), PAPER, radius=int(16 * s)), (0, 0))

        y = pad
        for left, right in self.lines:
            is_total = left.startswith("Total")
            size = line_height * (0.78 if is_total else 0.66)
            text_font = font(size)
            color = KETCHUP if is_total else BROWN
            if left == "" and right == "":
                pygame.draw.line(surf, (200, 180, 160), (pad, y + line_height // 2), (w - pad, y + line_height // 2),
                                 max(int(2 * s), 1))
            else:
                left_text = text_font.render(left, True, color)
                right_text = text_font.render(right, True, color)
                text_y = y + (line_height - left_text.get_height()) // 2
                surf.blit(left_text, (pad, text_y))
                surf.blit(right_text, (w - pad - right_text.get_width(), text_y))
            y += line_height
        return surf

    def release(self):
        if self._receipt_texture is not None:
            self._receipt_texture.release()
            self._receipt_texture = None
        super().release()
