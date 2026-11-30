"""A menu with text boxes to type in (sign in, sign up...), in the same "Sizzle & Bun" look as MainMenu.

    fields = [TextField("email", "Email"), TextField("password", "Password", secret=True)]
    form = FormMenu(ctx, fields, buttons=[("Sign In", sign_in)], title="Account",
                    field_layout=ButtonLayout(y=0.42, width=620, height=64, gap=56))
    form.get_value("email")                 # what's been typed
    form.set_message("Wrong password", error=True)

Click a box (or press Tab) to type in it. Enter moves to the next box, and on the last box presses the first
button. Secret boxes show dots. The message line sits between the boxes and the buttons; it's for errors (red)
or news (brown). Everything else (header, buttons, back button, fading) is MainMenu's.
"""

import time

import pygame

from .layout import ButtonLayout
from .main_menu import MainMenu
from .style import BROWN, KETCHUP, WHITE, font, rounded_surface

MAX_LENGTH = 120
GREY = (150, 120, 100)
BOX_COLOR = (255, 255, 255, 235)
FOCUS_RING = (255, 190, 50, 255)
CARET_BLINK = 0.5           # seconds the caret stays on, then off


class TextField:
    """One text box: the name the code reads it by, the label shown above it, and what's been typed."""

    def __init__(self, name, label, secret=False, text=""):
        self.name = name
        self.label = label
        self.secret = secret
        self.text = text
        self.screen = None          # where it's drawn, set when the menu lays out


class FormMenu(MainMenu):
    def __init__(self, ctx, fields, buttons, title="", subtitle="", tagline="", layout=None, field_layout=None,
                 message="", button_size=40, **kwargs):
        """field_layout places the boxes like a ButtonLayout places buttons (its height is the box; the gap leaves
        room for each label). layout places the buttons, which should start below the boxes."""
        super().__init__(ctx, buttons, title=title, subtitle=subtitle, tagline=tagline, layout=layout,
                         button_size=button_size, filterable=False, **kwargs)
        self.fields = list(fields)
        self.field_layout = field_layout or ButtonLayout(y=0.42, width=620, height=64, gap=56)
        self.focused = self.fields[0] if self.fields else None
        self.message = message
        self.message_error = False
        self._field_textures = {}       # field name -> (what it was painted from, texture)
        self._message_texture = None
        self._message_key = None
        pygame.key.start_text_input()
        pygame.key.set_repeat(400, 35)  # holding Backspace keeps deleting

    # ---------------------------------------------------------- reading and writing
    def get_value(self, name):
        """What's typed in the box called `name` ("" if there's no such box)."""
        for field in self.fields:
            if field.name == name:
                return field.text.strip() if not field.secret else field.text
        return ""

    def get_values(self):
        values = {}
        for field in self.fields:
            values[field.name] = self.get_value(field.name)
        return values

    def set_message(self, text, error=False):
        self.message = text
        self.message_error = error

    # ------------------------------------------------------------- input
    def handle_event(self, event):
        if self.closing:
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            field = self._field_at(event.pos)
            if field is not None:
                self.focused = field
                return True
        if self.focused is not None:
            if event.type == pygame.TEXTINPUT:
                if len(self.focused.text) < MAX_LENGTH:
                    self.focused.text += "".join(ch for ch in event.text if ch.isprintable())
                return True
            if event.type == pygame.KEYDOWN:
                return self._typing_key(event)
        return super().handle_event(event)

    def _typing_key(self, event):
        """Keys while a box has focus. Letters arrive as TEXTINPUT, so every other key is swallowed here, so
        typing "s" or a space doesn't also move or press a button."""
        if event.key == pygame.K_BACKSPACE:
            self.focused.text = self.focused.text[:-1]
        elif event.key == pygame.K_TAB:
            self._focus_step(-1 if event.mod & pygame.KMOD_SHIFT else 1)
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            index = self.fields.index(self.focused)
            if index < len(self.fields) - 1:
                self.focused = self.fields[index + 1]
            else:
                self._press_first_button()
        elif event.key == pygame.K_ESCAPE:
            self.focused = None             # the next Esc reaches the window as usual
        elif event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
            self._paste()
        return True

    def _focus_step(self, direction):
        if not self.fields:
            return
        index = self.fields.index(self.focused) if self.focused in self.fields else -1
        self.focused = self.fields[(index + direction) % len(self.fields)]

    def _press_first_button(self):
        for button in self.buttons:
            if not button.pinned:
                button.action()
                return

    def _paste(self):
        try:
            text = pygame.scrap.get_text() if hasattr(pygame.scrap, "get_text") else ""
        except pygame.error:
            text = ""
        if text:
            text = "".join(ch for ch in text if ch.isprintable())
            self.focused.text = (self.focused.text + text)[:MAX_LENGTH]

    def _field_at(self, pos):
        for field in self.fields:
            if field.screen is not None and field.screen.collidepoint(pos):
                return field
        return None

    # ---------------------------------------------------------- layout
    def _layout(self):
        super()._layout()
        width, height = self._size
        rects = self.field_layout.rects(len(self.fields), width, height)
        for field, rect in zip(self.fields, rects):
            field.screen = rect

    def _resize(self, width, height):
        self._release_field_textures()
        super()._resize(width, height)

    # --------------------------------------------------------- painting
    def draw(self, ctx, width, height):
        super().draw(ctx, width, height)
        if self.alpha <= 0.0 or (not self.fields and not self.message):
            return
        quads, s = self._quads, self._scale
        quads.begin(width, height, min(self.alpha, 1.0))
        caret = self.focused is not None and (time.perf_counter() % (CARET_BLINK * 2)) < CARET_BLINK
        for field in self.fields:
            texture = self._field_texture(field, field is self.focused, caret and field is self.focused)
            label_room = int(34 * s)
            quads.draw(texture, field.screen.x, field.screen.y - label_room)
        if self.message:
            texture = self._message_sprite()
            first = self._first_button_top()
            quads.draw(texture, (width - texture.size[0]) // 2, first - int(18 * s) - texture.size[1])
        quads.end()

    def _first_button_top(self):
        for button in self.buttons:
            if not button.pinned and button.screen is not None:
                return button.screen.top
        return int(self._size[1] * 0.9)

    def _field_texture(self, field, focused, caret):
        """The label and box for one field, repainted only when its text or focus changes."""
        shown = "•" * len(field.text) if field.secret else field.text
        key = (shown, focused, caret, field.screen.size)
        old = self._field_textures.get(field.name)
        if old is not None and old[0] == key:
            return old[1]
        if old is not None:
            old[1].release()
        texture = self._quads.upload(self._paint_field(field, shown, focused, caret))
        self._field_textures[field.name] = (key, texture)
        return texture

    def _paint_field(self, field, shown, focused, caret):
        s = self._scale
        w, h = field.screen.size
        label_room = int(34 * s)
        surf = pygame.Surface((w, h + label_room), pygame.SRCALPHA)
        label = font(26 * s).render(field.label, True, BROWN)
        surf.blit(label, (int(10 * s), 0))
        ring = int(4 * s)
        box = pygame.Rect(0, label_room, w, h)
        if focused:
            surf.blit(rounded_surface(box.size, FOCUS_RING, radius=int(18 * s)), box)
        inner = box.inflate(-ring * 2, -ring * 2)
        surf.blit(rounded_surface(inner.size, BOX_COLOR, radius=int(14 * s)), inner)

        text_font = font(30 * s)
        text = text_font.render(shown, True, BROWN)
        room = inner.w - int(36 * s)
        # Long text scrolls so the end (where you're typing) stays in view
        offset = max(0, text.get_width() - room)
        text_x = inner.x + int(18 * s)
        text_y = inner.centery - text.get_height() // 2
        surf.set_clip(inner.inflate(-int(12 * s), 0))
        surf.blit(text, (text_x - offset, text_y))
        if caret:
            caret_x = text_x + text.get_width() - offset + int(2 * s)
            pygame.draw.line(surf, KETCHUP, (caret_x, inner.y + int(12 * s)), (caret_x, inner.bottom - int(12 * s)),
                             max(int(3 * s), 2))
        surf.set_clip(None)
        return surf

    def _message_sprite(self):
        key = (self.message, self.message_error, self._size)
        if self._message_key == key and self._message_texture is not None:
            return self._message_texture
        if self._message_texture is not None:
            self._message_texture.release()
        s = self._scale
        color = KETCHUP if self.message_error else BROWN
        text = font(30 * s).render(self.message, True, color)
        pad_x, pad_y = int(24 * s), int(10 * s)
        surf = pygame.Surface((text.get_width() + pad_x * 2, text.get_height() + pad_y * 2), pygame.SRCALPHA)
        surf.blit(rounded_surface(surf.get_size(), (*WHITE, 200)), (0, 0))
        surf.blit(text, (pad_x, pad_y))
        self._message_texture = self._quads.upload(surf)
        self._message_key = key
        return self._message_texture

    def _release_field_textures(self):
        for _key, texture in self._field_textures.values():
            texture.release()
        self._field_textures.clear()
        if self._message_texture is not None:
            self._message_texture.release()
            self._message_texture = None
            self._message_key = None

    def release(self):
        self._release_field_textures()
        pygame.key.set_repeat()             # back to no key repeat for the rest of the app
        super().release()
