"""A drop-down panel of check boxes, one per option, for any list of choices.

    tags = CheckList(["beef", "spicy"], title="Filter by tag", on_change=refilter)
    tags.toggle()                                        # open / close it
    handled = tags.handle_event(event, anchor_rect)      # while open; True when it used the event
    tags.draw(quads, anchor_rect, scale)                 # under anchor_rect, right-aligned with it
    tags.selected                                        # the set of ticked options
"""

import math

import pygame

from .style import BROWN, CREAM_TOP, KETCHUP, MUSTARD, WHITE, draw_text, font, rounded_surface

HOVER = (240, 222, 186)     # a row under the mouse: a solid, slightly darker cream than the panel


class CheckList:
    def __init__(self, options, title="Filter", on_change=None, max_rows=12):
        self.options = list(options)
        self.title = title
        self.on_change = on_change      # called with the selected set after every change
        self.max_rows = max_rows        # more options than this flow into extra columns
        self.selected = set()
        self.open = False
        self.rect = None                # where the panel was last drawn
        self._rows = []                 # (option, rect) per check box
        self._clear = None              # rect of the "Clear all" button
        self._hover = None              # row index, -1 for "Clear all", None for nothing
        self._texture = None
        self._dirty = True

    # ------------------------------------------------------------- state
    def toggle(self):
        self.open = not self.open
        self._hover = None
        self._dirty = True

    def clear(self):
        self.selected.clear()
        self._changed()

    def invalidate(self):
        """Repaint on the next draw (after a resize, say)."""
        self._dirty = True

    def _changed(self):
        self._dirty = True
        if self.on_change is not None:
            self.on_change(self.selected)

    def _hit(self, pos):
        for index, (_, rect) in enumerate(self._rows):
            if rect.collidepoint(pos):
                return index
        return -1 if self._clear is not None and self._clear.collidepoint(pos) else None

    # ------------------------------------------------------------- input
    def handle_event(self, event, anchor=None):
        """True if the event was used; None to let the caller handle it. Clicks on `anchor` (the button
        that opens this) pass through so it can close the panel itself."""
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.toggle()
            return True
        if self.rect is None:
            return None
        inside = lambda pos: self.rect.collidepoint(pos)
        if event.type == pygame.MOUSEWHEEL:
            return True if inside(pygame.mouse.get_pos()) else None
        if event.type == pygame.MOUSEMOTION:
            hover = self._hit(event.pos) if inside(event.pos) else None
            if hover != self._hover:
                self._hover, self._dirty = hover, True
            return True if inside(event.pos) else None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if inside(event.pos):
                hit = self._hit(event.pos)
                if hit == -1:
                    self.clear()
                elif hit is not None:
                    self.selected.symmetric_difference_update({self._rows[hit][0]})
                    self._changed()
                return True
            if anchor is not None and anchor.collidepoint(event.pos):
                return None
            self.toggle()
            return True
        return None

    # ----------------------------------------------------------- drawing
    def draw(self, quads, anchor, scale):
        if self._dirty or self._texture is None:
            self._paint(quads, anchor, scale)
        quads.draw(self._texture, self.rect.x, self.rect.y)

    def release(self):
        if self._texture is not None:
            self._texture.release()
            self._texture = None

    def _paint(self, quads, anchor, scale):
        s = scale
        columns = max(1, math.ceil(len(self.options) / self.max_rows))
        per_column = math.ceil(len(self.options) / columns)
        row_h, col_w, pad = int(54 * s), int(400 * s), int(22 * s)
        head_h, foot_h = int(74 * s), int(76 * s)
        size = (columns * col_w + 2 * pad, head_h + per_column * row_h + foot_h + pad)
        self.rect = pygame.Rect(max(int(20 * s), anchor.right - size[0]), anchor.bottom + int(14 * s), *size)

        surf = rounded_surface(size, (*CREAM_TOP, 255), int(30 * s))
        pygame.draw.rect(surf, KETCHUP, surf.get_rect(), width=max(int(5 * s), 2), border_radius=int(30 * s))
        draw_text(surf, self.title, font(38 * s), KETCHUP, (pad, int(18 * s)), anchor="topleft")

        box = int(32 * s)
        self._rows = []
        for index, option in enumerate(self.options):
            row = pygame.Rect(pad + (index // per_column) * col_w, head_h + (index % per_column) * row_h, col_w, row_h)
            self._rows.append((option, row.move(self.rect.topleft)))
            if index == self._hover:
                pygame.draw.rect(surf, HOVER, row.inflate(-int(8 * s), -int(6 * s)), border_radius=int(14 * s))
            checked = option in self.selected
            tick = pygame.Rect(row.x + int(14 * s), row.centery - box // 2, box, box)
            pygame.draw.rect(surf, MUSTARD if checked else WHITE, tick, border_radius=int(8 * s))
            pygame.draw.rect(surf, BROWN, tick, width=max(int(4 * s), 2), border_radius=int(8 * s))
            if checked:
                points = [(tick.x + box * 0.22, tick.y + box * 0.52), (tick.x + box * 0.43, tick.y + box * 0.74),
                          (tick.x + box * 0.80, tick.y + box * 0.26)]
                pygame.draw.lines(surf, BROWN, False, points, max(int(5 * s), 2))
            label_x = tick.right + int(16 * s)
            draw_text(surf, str(option).replace("_", " ").title(), font(30 * s), BROWN, (label_x, row.centery),
                      anchor="midleft", max_width=row.right - label_x - int(8 * s))

        clear = pygame.Rect(0, 0, int(250 * s), int(54 * s))
        clear.center = (size[0] // 2, head_h + per_column * row_h + foot_h // 2)
        active = bool(self.selected)
        color = (MUSTARD if self._hover == -1 else KETCHUP) if active else (205, 175, 155)
        surf.blit(rounded_surface(clear.size, color), clear)
        draw_text(surf, "Clear all", font(30 * s), BROWN if color == MUSTARD else WHITE, clear.center)

        self.release()
        self._texture = quads.upload(surf)
        self._clear = clear.move(self.rect.topleft)
        self._dirty = False
