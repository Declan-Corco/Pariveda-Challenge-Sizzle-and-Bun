"""A scrolling menu of buttons over the scene, with a friendly "Sizzle & Bun" look.

    menu = MainMenu(ctx, buttons=[("Order", order), Button("Back", back, layout=BACK_LAYOUT)])
    window.handle_events(camera, event_filter=menu.handle_event)
    menu.update(dt)
    menu.draw(ctx, window.width, window.height)             # after the scene, before the screen fade

Buttons are `Button` objects or (label, action, *extras) tuples (see button.py). The menu is built
from small parts: QuadRenderer (GPU drawing), Scroller (smooth scrolling), Button (paint + data) and
CheckList (the tag drop-down). When any button has tags, a Filter button opens a CheckList and only
buttons whose tags satisfy `matches(ticked_tags, button_tags)` stay in the list.
"""

import pygame

from Engine.effects.animator import Animator

from .button import Button
from .checklist import CheckList
from .fade import Fade
from .layout import ButtonLayout
from .quad import QuadRenderer
from .scroller import Scroller
from .style import BROWN, CREAM_BOTTOM, CREAM_TOP, KETCHUP, MUSTARD, draw_text, font, rounded_surface

TITLE = "Sizzle & Bun"
SUBTITLE = "Burger Joint"
TAGLINE = "Welcome in! What are you hungry for?"

FILTER_LAYOUT = ButtonLayout(x=0.76, y=0.04, width=240, height=72)     # leaves the top right corner for the cart
BACKDROP_ALPHA = 150        # the cream wash is see-through so the scene shows behind the menu
WHEEL_STEP = 110            # pixels per mouse-wheel notch, at 1080 tall


def all_tags_match(ticked, tags):
    """The default filter rule: a button stays only if it has every ticked tag."""
    return ticked <= tags


class MainMenu:
    def __init__(self, ctx, buttons, title=TITLE, subtitle=SUBTITLE, tagline=TAGLINE, layout=None,
                 button_size=46, fade_duration=0.8, fade_delay=0.0, filterable=True, matches=all_tags_match):
        """layout places the list buttons (a grid anchored on the window); pinned buttons (those with their
        own layout) stay put. Empty subtitle/tagline are not drawn. filterable=False never shows Filter."""
        self.layout = layout or ButtonLayout()
        self.title, self.subtitle, self.tagline = title, subtitle, tagline
        self.buttons = [Button.from_spec(b) for b in buttons]
        self.selected = None            # the highlighted Button, or None
        self.alpha = 0.0
        self.closing = False
        self._button_size = button_size
        self._matches = matches
        self._scroller = Scroller()
        self._quads = QuadRenderer(ctx)
        self._size = (0, 0)
        self._scale = 1.0
        self._clip = None               # the area the list scrolls within

        tags = sorted(set().union(*(b.tags for b in self.buttons)))
        self._checklist = self._filter_button = None
        if filterable and tags:
            self._checklist = CheckList(tags, title="Filter by tag", on_change=self._refilter)
            self._filter_button = Button("Filter", self._checklist.toggle, layout=FILTER_LAYOUT)
            self.buttons.append(self._filter_button)
        self._visible = [b for b in self.buttons if not b.pinned]       # list buttons passing the filter

        self._animator = Animator()
        self._animator.add(Fade(self, 0.0, 1.0, fade_duration, fade_delay))

    # ------------------------------------------------------------- input
    def handle_event(self, event):
        """Offer every pygame event; returns True when the menu used it (use as an event_filter)."""
        if self.closing:
            return True
        if self._checklist is not None and self._checklist.open and                 self._checklist.handle_event(event, self._filter_button.screen):
            if event.type == pygame.MOUSEMOTION:
                self.selected = None
            return True
        if event.type == pygame.MOUSEWHEEL:
            self._scroller.scroll_by(-event.y * int(WHEEL_STEP * self._scale))
            return True
        if event.type == pygame.MOUSEMOTION:
            self.selected = self._button_at(event.pos)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.selected = self._button_at(event.pos)
            if self.selected is not None:
                self.selected.action()
            return True
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_DOWN, pygame.K_s, pygame.K_TAB):
                self._step(1)
                return True
            if event.key in (pygame.K_UP, pygame.K_w):
                self._step(-1)
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                if self.selected is not None:
                    self.selected.action()
                return True
        return False

    def _button_at(self, pos):
        for button in self.buttons:
            if button.pinned and button.screen is not None and button.screen.collidepoint(pos):
                return button
        if self._clip is not None and self._clip.collidepoint(pos):
            for button in self._visible:
                if button.screen.collidepoint(pos):
                    return button
        return None

    def _step(self, direction):
        """Move the highlight to the next/previous visible button, scrolling it into view."""
        shown = [b for b in self.buttons if b.screen is not None]
        if not shown:
            return
        if self.selected in shown:
            self.selected = shown[(shown.index(self.selected) + direction) % len(shown)]
        else:
            self.selected = shown[0] if direction > 0 else shown[-1]
        if self.selected.pinned:
            return
        rect, pad = self.selected.base.move(0, -self._scroller.target), int(20 * self._scale)
        if rect.top < self._clip.top + pad:
            self._scroller.scroll_by(rect.top - self._clip.top - pad)
        elif rect.bottom > self._clip.bottom - pad:
            self._scroller.scroll_by(rect.bottom - self._clip.bottom + pad)

    def _refilter(self, ticked):
        """Keep only the list buttons that satisfy the filter, laid out again from the top."""
        self._visible = [b for b in self.buttons if not b.pinned and self._matches(ticked, b.tags)]
        self._filter_button.label = f"Filter ({len(ticked)})" if ticked else "Filter"
        self._scroller.jump_to_top()
        if self._size != (0, 0):
            self._layout()
            self.selected = self._button_at(pygame.mouse.get_pos())

    def close(self, on_done=None, duration=0.4):
        """Fade out, then call on_done() (typically to show the next menu). Input is ignored meanwhile."""
        if not self.closing:
            self.closing = True
            self._animator = Animator()
            self._animator.add(Fade(self, self.alpha, 0.0, duration, on_done=on_done))

    # ------------------------------------------------------------ frame
    def update(self, dt):
        self._animator.update(dt)
        if self._scroller.update(dt):
            self._place()
            self.selected = self._button_at(pygame.mouse.get_pos())

    def draw(self, ctx, width, height):
        """Each part is its own texture drawn at its position, so scrolling and hovering repaint nothing."""
        if self.alpha <= 0.0:
            return
        if (width, height) != self._size:
            self._resize(width, height)
        quads, s = self._quads, self._scale
        quads.begin(width, height, min(self.alpha, 1.0))
        quads.draw(quads.cached("header", self._paint_header), 0, 0)

        quads.clip(pygame.Rect(0, self._clip.top, width, height - self._clip.top))
        for button in self._visible:
            if button.screen.bottom > self._clip.top and button.screen.top < height:
                self._draw_button(button)
        quads.clip(None)
        if not self._visible and any(not b.pinned for b in self.buttons):
            message = quads.cached("empty", lambda: font(38 * s).render("No items match those tags", True, BROWN))
            quads.draw(message, (width - message.size[0]) // 2, int(height * 0.58))

        if self._scroller.limit:
            track = pygame.Rect(width - int(28 * s), self._clip.top, int(10 * s), height - self._clip.top - int(20 * s))
            thumb_h = int(track.h * self._clip.h / (self._clip.h + self._scroller.limit))
            quads.draw(quads.cached(("track", track.size), lambda: rounded_surface(track.size, (120, 50, 30, 50))),
                       track.x, track.y)
            quads.draw(quads.cached(("thumb", track.w, thumb_h), lambda: rounded_surface((track.w, thumb_h), KETCHUP)),
                       track.x, track.y + int((track.h - thumb_h) * self._scroller.fraction))

        for button in self.buttons:
            if button.pinned:
                self._draw_button(button)
        if self._checklist is not None and self._checklist.open:
            self._checklist.draw(quads, self._filter_button.screen, s)
        quads.end()

    def release(self):
        self._quads.release()
        if self._checklist is not None:
            self._checklist.release()

    # ---------------------------------------------------------- layout
    def _resize(self, width, height):
        """Everything is laid out for a 1080-tall window and scaled from there."""
        self._size = (width, height)
        self._scale = height / 1080.0
        self._quads.clear_cache()
        if self._checklist is not None:
            self._checklist.invalidate()
        self._layout()
        for button in self.buttons:         # paint every button once, up front
            self._sprite(button, (button.layout or self.layout).rects(1, width, height)[0].size, False)

    def _layout(self):
        """Give each shown button its rectangle (hidden ones get none) and size the scrolling."""
        width, height = self._size
        s = self._scale
        rects = self.layout.rects(len(self._visible), width, height)
        for button in self.buttons:
            button.base = button.layout.rects(1, width, height)[0] if button.pinned else None
        for button, rect in zip(self._visible, rects):
            button.base = rect
        self._clip = pygame.Rect(0, int(self.layout.y * height) - int(self.layout.gap * s) // 2, width, height)
        self._scroller.set_limit(rects[-1].bottom + int(40 * s) - height if rects else 0)
        self._place()

    def _place(self):
        """Shift the list buttons by the scroll; pinned buttons stay where they are."""
        offset = self._scroller.offset
        for button in self.buttons:
            if button.base is None:
                button.screen = None
            else:
                button.screen = button.base if button.pinned else button.base.move(0, -offset)

    # --------------------------------------------------------- painting
    def _sprite(self, button, size, active):
        key = (button.label, size, active, button.image)
        return self._quads.cached(key, lambda: button.paint(size, active, self._scale, font(self._button_size * self._scale)))

    def _draw_button(self, button):
        active = button is self.selected
        rect = button.screen.inflate(int(button.screen.w * 0.06), int(button.screen.h * 0.12)) if active else button.screen
        self._quads.draw(self._sprite(button, rect.size, active), rect.x, rect.y)

    def _paint_header(self):
        """The background wash, bubbles and title text."""
        width, height = self._size
        s = self._scale
        surf = pygame.Surface((width, height), pygame.SRCALPHA)
        for y in range(height):
            t = y / max(height - 1, 1)
            pygame.draw.line(surf, (*(int(a + (b - a) * t) for a, b in zip(CREAM_TOP, CREAM_BOTTOM)), BACKDROP_ALPHA),
                             (0, y), (width, y))
        for cx, cy, r, color in ((0.08, 0.18, 220, (255, 190, 50, 60)), (0.93, 0.12, 160, (232, 80, 58, 45)),
                                 (0.88, 0.85, 260, (255, 190, 50, 60)), (0.06, 0.88, 180, (232, 80, 58, 45))):
            surf.blit(rounded_surface((int(r * 2 * s),) * 2, color), (int(cx * width - r * s), int(cy * height - r * s)))
        draw_text(surf, self.title, font(170 * s), MUSTARD, (width // 2, int(height * 0.16)), s,
                  outline=KETCHUP, shadow=(120, 50, 30, 90))
        if self.subtitle:
            draw_text(surf, self.subtitle, font(84 * s), KETCHUP, (width // 2, int(height * 0.285)), s,
                      shadow=(120, 50, 30, 60))
        if self.tagline:
            draw_text(surf, self.tagline, font(38 * s), BROWN, (width // 2, int(height * 0.375)), s)
        return surf
