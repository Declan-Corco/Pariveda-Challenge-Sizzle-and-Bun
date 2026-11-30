"""The cart: a paper card on the left listing each item with a round minus button, and the totals under it.
The menu's buttons (Place Order...) sit in a column on the right, placed by the layout as usual.

    rows = [["2 x Cheeseburger", "$10.98", take_one_off]]      # left text, right text, what the minus does
    totals = [["Subtotal", "$10.98"], ["Total", "$10.98"]]
    screen = CartScreen(ctx, rows, totals, buttons=[("Place Order", place)], title="Your Cart",
                        layout=ButtonLayout(x=0.8, y=0.46, width=440, height=84))

Totals starting with "Total" are drawn bigger, in ketchup red. An empty cart shows empty_text instead of rows.
"""

import pygame

from .main_menu import MainMenu
from .style import BROWN, KETCHUP, MUSTARD, WHITE, font, rounded_surface

PAPER = (255, 253, 246, 245)
ROW = (255, 244, 222, 255)
CARD_LEFT = 0.06            # the card's edges, as fractions of the window
CARD_RIGHT = 0.62
CARD_TOP = 0.42
CARD_BOTTOM = 0.94
ROW_HEIGHT = 66             # at 1080 tall, before shrinking to fit


class CartScreen(MainMenu):
    def __init__(self, ctx, rows, totals, buttons, title="", subtitle="", tagline="", layout=None, button_size=40,
                 empty_text="Your cart is empty", **kwargs):
        super().__init__(ctx, buttons, title=title, subtitle=subtitle, tagline=tagline, layout=layout,
                         button_size=button_size, filterable=False, **kwargs)
        self.rows = list(rows)
        self.totals = list(totals)
        self.empty_text = empty_text
        self.hovered = None             # which row's minus button the mouse is over
        self._minus_buttons = []        # one screen rectangle per row
        self._card = None
        self._card_texture = None
        self._card_key = None

    # ------------------------------------------------------------- input
    def handle_event(self, event):
        if self.closing:
            return True
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self._minus_at(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            index = self._minus_at(event.pos)
            if index is not None:
                self.rows[index][2]()
                return True
        return super().handle_event(event)

    def _minus_at(self, pos):
        for index in range(len(self._minus_buttons)):
            if self._minus_buttons[index].collidepoint(pos):
                return index
        return None

    # ---------------------------------------------------------- layout
    def _layout(self):
        super()._layout()
        width, height = self._size
        s = self._scale
        self._card = pygame.Rect(int(width * CARD_LEFT), int(height * CARD_TOP),
                                 int(width * (CARD_RIGHT - CARD_LEFT)), int(height * (CARD_BOTTOM - CARD_TOP)))
        pad = int(26 * s)
        lines = len(self.rows) + len(self.totals) + 1
        self._row_height = min(int(ROW_HEIGHT * s), (self._card.h - pad * 2) // max(lines, 1))
        self._pad = pad
        self._minus_buttons = []
        size = int(self._row_height * 0.62)
        for index in range(len(self.rows)):
            row_top = self._card.y + pad + index * self._row_height
            centre = (self._card.right - pad - size // 2 - int(8 * s), row_top + self._row_height // 2)
            self._minus_buttons.append(pygame.Rect(centre[0] - size // 2, centre[1] - size // 2, size, size))

    # --------------------------------------------------------- painting
    def draw(self, ctx, width, height):
        super().draw(ctx, width, height)
        if self.alpha <= 0.0 or self._card is None:
            return
        key = (self.hovered, self._card.size)
        if key != self._card_key or self._card_texture is None:
            if self._card_texture is not None:
                self._card_texture.release()
            self._card_texture = self._quads.upload(self._paint_card())
            self._card_key = key
        self._quads.begin(width, height, min(self.alpha, 1.0))
        self._quads.draw(self._card_texture, self._card.x, self._card.y)
        self._quads.end()

    def _paint_card(self):
        s = self._scale
        w, h = self._card.size
        pad, row_height = self._pad, self._row_height
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        surf.blit(rounded_surface((w, h), PAPER, radius=int(20 * s)), (0, 0))
        if not self.rows:
            words = font(40 * s).render(self.empty_text, True, BROWN)
            surf.blit(words, words.get_rect(center=(w // 2, h // 2)))
            return surf

        text_font = font(row_height * 0.42)
        y = pad
        for index in range(len(self.rows)):
            left, right, _action = self.rows[index]
            row = pygame.Rect(pad // 2, y + int(4 * s), w - pad, row_height - int(8 * s))
            surf.blit(rounded_surface(row.size, ROW, radius=int(14 * s)), row)
            left_text = text_font.render(left, True, BROWN)
            right_text = text_font.render(right, True, BROWN)
            minus = self._minus_buttons[index].move(-self._card.x, -self._card.y)
            surf.blit(left_text, (pad, row.centery - left_text.get_height() // 2))
            surf.blit(right_text, (minus.left - int(18 * s) - right_text.get_width(),
                                   row.centery - right_text.get_height() // 2))
            color = MUSTARD if index == self.hovered else KETCHUP
            pygame.draw.circle(surf, color, minus.center, minus.w // 2)
            bar = int(minus.w * 0.26)
            pygame.draw.line(surf, WHITE, (minus.centerx - bar, minus.centery), (minus.centerx + bar, minus.centery),
                             max(int(5 * s), 2))
            y += row_height

        y += row_height // 2
        pygame.draw.line(surf, (200, 180, 160), (pad, y), (w - pad, y), max(int(2 * s), 1))
        y += row_height // 2
        for left, right in self.totals:
            is_total = left.startswith("Total")
            total_font = font(row_height * (0.52 if is_total else 0.40))
            color = KETCHUP if is_total else BROWN
            left_text = total_font.render(left, True, color)
            right_text = total_font.render(right, True, color)
            text_y = y + (row_height - left_text.get_height()) // 2
            surf.blit(left_text, (pad, text_y))
            surf.blit(right_text, (w - pad - right_text.get_width(), text_y))
            y += row_height
        return surf

    def release(self):
        if self._card_texture is not None:
            self._card_texture.release()
            self._card_texture = None
        super().release()
