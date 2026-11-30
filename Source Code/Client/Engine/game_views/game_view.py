"""The shared frontend half of a game: what every game's view needs to show itself.

A game is split in two. Its backend (in Client/games/) holds the rules: what's where, the score, what happens
when. Its view (here) makes that visible and audible: 3D models, animation, particles, sounds and the 2D text on
top. The backend owns the view, calls it when something happens ("a burger was destroyed") and passes draw()
through to it; the view reads the backend's getters to know what to show.

    view = MyView(game, game.get_screen(), folder)      # folder: the game's own folder (sounds/, pictures)
"""

import os

import pygame

from ui import GAME_WIDTH

from .particles import ParticleSystem

SHADOW = (30, 20, 10)


class GameView:
    def __init__(self, game, screen, folder):
        self.game = game
        self.screen = screen
        self.folder = folder
        self.particles = ParticleSystem()
        self._mixer_ok = None
        self.sounds = []            # every sound load_sound handed out, so stop_sounds can silence them

    # ---------------------------------------------------------- 3D field
    def to_screen(self, x, y, lift=None):
        return self.screen.to_screen(x, y, lift)

    def add_model(self, path, width, on_floor=False):
        return self.screen.add_model(path, width, on_floor)

    def move_model(self, model, x, y, spin=0.0, tilt=0.0, lift=0.0, roll=0.0):
        self.screen.move_model(model, x, y, spin, tilt, lift, roll)

    def remove_model(self, model):
        self.screen.remove_model(model)

    def get_model_height(self, model):
        return self.screen.get_model_height(model)

    def file(self, *parts):
        """A path inside the game's own folder."""
        return os.path.join(self.folder, *parts)

    # ------------------------------------------------------------- sound
    def load_sound(self, name, volume=1.0):
        """sounds/<name> from the game's folder, or None if this computer can't play sound."""
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            sound = pygame.mixer.Sound(self.file("sounds", name))
            sound.set_volume(volume)
            self.sounds.append(sound)
            return sound
        except (pygame.error, FileNotFoundError):
            return None

    @staticmethod
    def play(sound):
        if sound is not None:
            sound.play()

    def stop_sounds(self):
        """Stop every sound this view is playing (call it when leaving the game)."""
        for sound in self.sounds:
            sound.stop()

    # -------------------------------------------------------------- text
    @staticmethod
    def draw_text(surface, text, font, color, x, y, centered=True, shadow=True):
        """Text at (x, y) - its centre, or its top-left corner if not centered - with a dark drop shadow so it
        reads over the 3D scene."""
        words = font.render(text, True, color)
        rect = words.get_rect(center=(x, y)) if centered else words.get_rect(topleft=(x, y))
        if shadow:
            surface.blit(font.render(text, True, SHADOW), rect.move(2, 2))
        surface.blit(words, rect)

    @staticmethod
    def draw_text_right(surface, text, font, color, y, margin=20):
        """Text against the right-hand edge of the screen."""
        GameView.draw_text(surface, text, font, color, GAME_WIDTH - font.size(text)[0] - margin, y, centered=False)

    # ------------------------------------------------- what games override
    def update(self):
        self.particles.update()

    def draw(self, surface):
        self.particles.draw(surface, self)
