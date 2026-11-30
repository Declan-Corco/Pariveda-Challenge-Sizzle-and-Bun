"""The Games screen: one big card per game in a row, each with a screenshot of the game, its name, a line about it
and a Play button. Hovering a card lifts it and lights it up; clicking it (or Enter on the highlighted one, with
Left and Right to move between them) plays that game. The menu's other buttons (Back) are pinned as usual.

    cards = [["Bun Blaster", "Blast the burger fleet...", "Assets/Images/Games/bun_blaster.png", play_bun_blaster]]
    screen = GamesScreen(ctx, cards, buttons=[back_button], title="Games", tagline="Pick a game")

A card whose picture is missing shows a plain coloured panel with the game's name instead.
"""

import os

import pygame

from .main_menu import MainMenu
from .style import BROWN, CREAM_TOP, KETCHUP, MUSTARD, WHITE, font, rounded_surface

CARD_TOP = 0.43             # the row of cards, as fractions of the window
CARD_BOTTOM = 0.90
CARD_WIDTH = 0.27
CARD_GAP = 0.035
LIFT = 14                   # how far a hovered card rises, at 1080 tall
CARD_COLOR = (255, 252, 242, 250)
SHADOW = (90, 40, 20, 70)
PLACEHOLDERS = [(232, 80, 58), (255, 190, 50), (120, 180, 90), (110, 160, 220)]


def wrap(text, fnt, width):
    """Split text into lines that each fit `width` pixels."""
    lines = []
    line = ""
    for word in text.split():
        attempt = word if line == "" else line + " " + word
        if fnt.size(attempt)[0] <= width:
            line = attempt
        else:
            if line != "":
                lines.append(line)
            line = word
    if line != "":
        lines.append(line)
    return lines


class GamesScreen(MainMenu):
    def __init__(self, ctx, cards, buttons, title="", subtitle="", tagline="", layout=None, button_size=40,
                 **kwargs):
        super().__init__(ctx, buttons, title=title, subtitle=subtitle, tagline=tagline, layout=layout,
                         button_size=button_size, filterable=False, **kwargs)
        self.cards = [list(card) for card in cards]
        self.hovered = None             # which card the mouse (or the arrow keys) is on
        self._card_rects = []
        self._pictures = {}

    # ------------------------------------------------------------- input
    def handle_event(self, event):
        if self.closing:
            return True
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self._card_at(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            index = self._card_at(event.pos)
            if index is not None:
                self.cards[index][3]()
                return True
        if event.type == pygame.KEYDOWN and self.cards:
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self.hovered = (len(self.cards) - 1) if self.hovered is None else max(self.hovered - 1, 0)
                return True
            if event.key in (pygame.K_RIGHT, pygame.K_d):
                self.hovered = 0 if self.hovered is None else min(self.hovered + 1, len(self.cards) - 1)
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and self.hovered is not None:
                self.cards[self.hovered][3]()
                return True
        return super().handle_event(event)

    def _card_at(self, pos):
        for index in range(len(self._card_rects)):
            if self._card_rects[index].collidepoint(pos):
                return index
        return None

    # ---------------------------------------------------------- layout
    def _layout(self):
        super()._layout()
        width, height = self._size
        count = max(len(self.cards), 1)
        card_width = int(width * CARD_WIDTH)
        gap = int(width * CARD_GAP)
        row_width = count * card_width + (count - 1) * gap
        left = (width - row_width) // 2
        top = int(height * CARD_TOP)
        card_height = int(height * (CARD_BOTTOM - CARD_TOP))
        self._card_rects = []
        for index in range(len(self.cards)):
            self._card_rects.append(pygame.Rect(left + index * (card_width + gap), top, card_width, card_height))

    # --------------------------------------------------------- painting
    def draw(self, ctx, width, height):
        super().draw(ctx, width, height)
        if self.alpha <= 0.0 or not self._card_rects:
            return
        s = self._scale
        self._quads.begin(width, height, min(self.alpha, 1.0))
        for index, rect in enumerate(self._card_rects):
            hovered = index == self.hovered
            texture = self._quads.cached(("card", index, rect.size, hovered), lambda: self._paint_card(index, rect.size, hovered))
            lift = int(LIFT * s) if hovered else 0
            self._quads.draw(texture, rect.x - int(12 * s), rect.y - lift - int(12 * s))
        self._quads.end()

    def _picture(self, path, size):
        """The game's screenshot scaled to `size` with rounded top corners, or None if it can't be loaded."""
        key = (path, size)
        if key not in self._pictures:
            picture = None
            if path and os.path.exists(path):
                try:
                    picture = pygame.transform.smoothscale(pygame.image.load(path), size).convert_alpha()
                except pygame.error:
                    picture = pygame.transform.smoothscale(pygame.image.load(path), size)
            self._pictures[key] = picture
        return self._pictures[key]

    def _paint_card(self, index, size, hovered):
        """The card with a soft shadow round it (12 pixels of room on each side, at 1080 tall)."""
        title, description, image, _action = self.cards[index]
        s = self._scale
        margin = int(12 * s)
        w, h = size
        surf = pygame.Surface((w + margin * 2, h + margin * 2), pygame.SRCALPHA)
        radius = int(26 * s)
        shadow_drop = int((14 if hovered else 8) * s)
        surf.blit(rounded_surface((w, h), SHADOW, radius=radius), (margin, margin + shadow_drop))
        card = rounded_surface((w, h), CARD_COLOR, radius=radius)
        if hovered:
            pygame.draw.rect(card, MUSTARD, card.get_rect(), width=max(int(6 * s), 2), border_radius=radius)

        # The screenshot fills the top of the card, inset a little, with rounded corners
        inset = int(16 * s)
        picture_w = w - inset * 2
        picture_h = int(picture_w * 9 / 16)
        frame = pygame.Surface((picture_w, picture_h), pygame.SRCALPHA)
        picture = self._picture(image, (picture_w, picture_h))
        if picture is None:
            frame.fill(PLACEHOLDERS[index % len(PLACEHOLDERS)])
            words = font(48 * s).render(title, True, WHITE)
            frame.blit(words, words.get_rect(center=(picture_w // 2, picture_h // 2)))
        else:
            frame.blit(picture, (0, 0))
        mask = rounded_surface((picture_w, picture_h), (255, 255, 255, 255), radius=int(18 * s))
        frame.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        card.blit(frame, (inset, inset))

        # The name, a line or two about the game, and a Play button along the bottom
        y = inset + picture_h + int(18 * s)
        name = font(46 * s).render(title, True, KETCHUP)
        card.blit(name, name.get_rect(midtop=(w // 2, y)))
        y += name.get_height() + int(8 * s)
        text_font = font(26 * s)
        for line in wrap(description, text_font, w - inset * 3):
            words = text_font.render(line, True, BROWN)
            card.blit(words, words.get_rect(midtop=(w // 2, y)))
            y += words.get_height() + int(2 * s)

        pill_w, pill_h = int(w * 0.5), int(60 * s)
        pill_color = MUSTARD if hovered else KETCHUP
        pill = rounded_surface((pill_w, pill_h), pill_color)
        label = font(34 * s).render("Play", True, BROWN if hovered else CREAM_TOP)
        pill.blit(label, label.get_rect(center=(pill_w // 2, pill_h // 2)))
        card.blit(pill, ((w - pill_w) // 2, h - pill_h - inset))

        surf.blit(card, (margin, margin))
        return surf
