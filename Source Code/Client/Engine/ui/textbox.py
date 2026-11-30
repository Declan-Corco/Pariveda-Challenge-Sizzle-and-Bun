"""A video-game style text box: the words appear one letter at a time, with short pauses at punctuation.

    box = TextBox(ctx, ["Hello there!", "Welcome in."], speaker="TV", on_done=after_talking)
    game.set_ui(box)                                        # it handles clicks / Space / Enter itself

A page is a string, or a (speaker, string) pair. Pressing a mouse button, Space or Enter first shows the
rest of the page at once, then moves on to the next page; after the last page the box fades out and calls
on_done(). Esc and closing the window are left alone.
"""

import bisect

import numpy as np
import pygame

from Engine.effects.animator import Animator

from .fade import Fade
from .quad import QuadRenderer
from .style import BROWN, CREAM_BOTTOM, CREAM_TOP, KETCHUP, MUSTARD, draw_text, font, rounded_surface

_ADVANCE_KEYS = (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER)
_PAUSES = {".": 0.28, "!": 0.28, "?": 0.28, ",": 0.14, ":": 0.14, ";": 0.14, "-": 0.1}   # extra seconds after a letter


def _make_blip():
    """A very short beep, played as letters appear. None if there is no usable audio device."""
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        rate, fmt, channels = pygame.mixer.get_init()
        if fmt != -16:
            return None
        t = np.linspace(0.0, 0.035, int(rate * 0.035), endpoint=False)
        wave = np.sin(2 * np.pi * 740 * t) * np.exp(-t * 70) * 0.35
        samples = (wave * 32767).astype(np.int16)
        sound = pygame.sndarray.make_sound(np.ascontiguousarray(np.column_stack([samples] * channels) if channels > 1 else samples))
        sound.set_volume(0.5)
        return sound
    except (pygame.error, NotImplementedError, ValueError):
        return None


class TextBox:
    def __init__(self, ctx, pages, speaker="", on_done=None, on_finish=None, chars_per_second=38.0,
                 fade_duration=0.35, blip=True):
        """pages: strings or (speaker, string) pairs shown one after another. `speaker` is the default name
        tab. on_finish runs the moment the last page is dismissed (the box starts fading out); on_done runs
        once the fade is over."""
        self._pages = [page if isinstance(page, tuple) else (speaker, page) for page in pages]
        if not self._pages:
            raise ValueError("TextBox needs at least one page")
        self._on_done = on_done
        self._on_finish = on_finish
        self._seconds_per_char = 1.0 / chars_per_second
        self._blip = _make_blip() if blip else None
        self.alpha = 0.0
        self.closing = False
        self.finished = False       # faded out completely; it no longer takes any input

        self._quads = QuadRenderer(ctx)
        self._animator = Animator()
        self._animator.add(Fade(self, 0.0, 1.0, fade_duration))

        self._index = 0
        self._size = (0, 0)
        self._scale = 1.0
        self._box = pygame.Rect(0, 0, 0, 0)
        self._lift = 0              # headroom above the box in the panel image, for the name tab sticking out
        self._lines = []            # the current page, word-wrapped
        self._letters = ""          # the same, as one string
        self._times = []            # when (seconds into the page) each letter appears
        self._elapsed = 0.0
        self._shown = 0             # letters showing now
        self._clock = 0.0           # for the blinking arrow
        self._text_tex = None
        self._text_dirty = True

    # ------------------------------------------------------------- input
    def handle_event(self, event):
        """Offer every pygame event; returns True when the box used it (use as an event_filter)."""
        if self.finished:
            return False
        if self.closing:
            return True
        if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1) or (
                event.type == pygame.KEYDOWN and event.key in _ADVANCE_KEYS):
            self._advance()
            return True
        return False

    def _advance(self):
        """Show the rest of the page, or go to the next page, or finish."""
        if self._shown < len(self._times):
            self._elapsed = self._times[-1] if self._times else 0.0
        elif self._index + 1 < len(self._pages):
            self._index += 1
            self._begin_page()
        else:
            self.close(self._on_done)

    def close(self, on_done=None, duration=0.35):
        """Start fading out (calling on_finish now), then call on_done() once it is gone - typically to
        remove this box with game.set_ui(None)."""
        if not self.closing:
            self.closing = True
            if self._on_finish is not None:
                self._on_finish()
            self._animator = Animator()
            self._animator.add(Fade(self, self.alpha, 0.0, duration, on_done=lambda: self._faded_out(on_done)))

    def _faded_out(self, on_done):
        self.finished = True
        if on_done is not None:
            on_done()

    # ------------------------------------------------------------ frame
    def update(self, dt):
        self._animator.update(dt)
        if self.closing:
            return
        self._clock += dt
        self._elapsed += dt
        shown = bisect.bisect_right(self._times, self._elapsed)
        if shown != self._shown:
            if self._blip is not None and shown > self._shown and shown % 2 == 0 and self._letters[shown - 1] != " ":
                self._blip.play()
            self._shown = shown
            self._text_dirty = True

    def draw(self, ctx, width, height):
        if self.alpha <= 0.0:
            return
        if (width, height) != self._size:
            self._resize(width, height)
        quads, s = self._quads, self._scale
        quads.begin(width, height, min(self.alpha, 1.0))
        speaker = self._pages[self._index][0]
        panel = quads.cached(("panel", self._box.size, speaker), lambda: self._paint_panel(speaker))
        quads.draw(panel, self._box.x, self._box.y - self._lift)

        if self._text_dirty:
            self._render_text()
        if self._text_tex is not None:
            quads.draw(self._text_tex, self._box.x + int(64 * s), self._box.y + int(46 * s))

        if self._shown >= len(self._times) and int(self._clock * 2) % 2 == 0:     # the "more" arrow, blinking
            arrow = quads.cached(("arrow", s), self._paint_arrow)
            quads.draw(arrow, self._box.right - int(90 * s), self._box.bottom - int(66 * s))
        quads.end()

    def release(self):
        if self._text_tex is not None:
            self._text_tex.release()
        self._quads.release()

    # ---------------------------------------------------------- layout
    def _resize(self, width, height):
        """Laid out for a 1080-tall window and scaled from there."""
        self._size = (width, height)
        self._scale = s = height / 1080.0
        self._quads.clear_cache()
        box_w = min(width - int(120 * s), int(1500 * s))
        box_h = int(280 * s)
        self._box = pygame.Rect((width - box_w) // 2, height - box_h - int(50 * s), box_w, box_h)
        self._lift = int(52 * s)        # the tab is 76 tall, centred on the box's top edge, plus its outline
        self._begin_page()

    def _begin_page(self):
        """Word-wrap the current page and work out when each letter appears."""
        if self._size == (0, 0):
            return
        s = self._scale
        fnt = font(44 * s)
        max_width = self._box.w - int(128 * s)
        lines, line = [], ""
        for word in self._pages[self._index][1].split():
            trial = f"{line} {word}".strip()
            if line and fnt.size(trial)[0] > max_width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
        self._lines = lines
        self._letters = "".join(lines)

        self._times, clock = [], 0.0
        for letter in self._letters:
            clock += self._seconds_per_char
            self._times.append(clock)
            clock += _PAUSES.get(letter, 0.0)
        self._elapsed, self._shown, self._text_dirty = 0.0, 0, True

    # --------------------------------------------------------- painting
    def _render_text(self):
        """Paint the letters shown so far."""
        s = self._scale
        fnt = font(44 * s)
        step = int(fnt.get_height() * 1.3)
        if self._text_tex is not None:
            self._text_tex.release()
            self._text_tex = None
        remaining = self._shown
        surf = pygame.Surface((self._box.w - int(128 * s), step * len(self._lines)), pygame.SRCALPHA)
        for row, line in enumerate(self._lines):
            part = line[:remaining]
            remaining -= len(part)
            if part:
                draw_text(surf, part, fnt, BROWN, (0, row * step), anchor="topleft")
            if remaining <= 0:
                break
        self._text_tex = self._quads.upload(surf)
        self._text_dirty = False

    def _paint_panel(self, speaker):
        """The box itself, with a name tab on top when there is a speaker."""
        s = self._scale
        w, h = self._box.size
        lift, drop, radius, tab_h = self._lift, int(10 * s), int(34 * s), int(76 * s)
        surf = pygame.Surface((w, h + lift + drop), pygame.SRCALPHA)
        surf.blit(rounded_surface((w, h), (120, 50, 30, 70), radius), (0, lift + drop))     # drop shadow

        body = pygame.Surface((w, h), pygame.SRCALPHA)
        for y in range(h):          # cream, a touch darker toward the bottom
            t = y / max(h - 1, 1)
            pygame.draw.line(body, (*(int(a + (b - a) * t) for a, b in zip(CREAM_TOP, CREAM_BOTTOM)), 255), (0, y), (w, y))
        body.blit(rounded_surface((w, h), (255, 255, 255, 255), radius), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        surf.blit(body, (0, lift))
        pygame.draw.rect(surf, KETCHUP, (0, lift, w, h), width=max(int(6 * s), 2), border_radius=radius)

        if speaker:
            fnt = font(40 * s)
            tab = pygame.Rect(int(56 * s), lift - tab_h // 2, fnt.size(speaker)[0] + int(70 * s), tab_h)
            pygame.draw.rect(surf, KETCHUP, tab.inflate(int(10 * s), int(10 * s)), border_radius=tab_h // 2)
            pygame.draw.rect(surf, MUSTARD, tab, border_radius=tab_h // 2)
            draw_text(surf, speaker, fnt, BROWN, tab.center)
        return surf

    def _paint_arrow(self):
        s = self._scale
        size = int(36 * s)
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.polygon(surf, KETCHUP, [(0, size * 0.15), (size, size * 0.15), (size / 2, size * 0.9)])
        return surf
