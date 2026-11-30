"""Little 2D sparks and crumbs for games, drawn on the game's 2D layer but placed in the 3D field, so they line up
with the models. A particle flies off in a random direction, shrinking and fading as it goes."""

import random

import pygame


class Particle:
    def __init__(self, x, y, x_speed, y_speed, life, size, color, lift=None, lift_speed=0.0):
        self.x = x
        self.y = y
        self.x_speed = x_speed
        self.y_speed = y_speed
        self.life = life
        self.start_life = life
        self.size = size
        self.color = color
        self.lift = lift                # pixels up off the floor, or None for the height models float at
        self.lift_speed = lift_speed

    def update(self):
        self.x += self.x_speed
        self.y += self.y_speed
        if self.lift is not None:
            self.lift += self.lift_speed
        self.life -= 1

    def draw(self, surface, view):
        fade = self.life / self.start_life
        size = max(1, int(self.size * fade))
        red, green, blue = self.color
        screen_x, screen_y = view.to_screen(self.x, self.y, self.lift)
        pygame.draw.circle(surface, (red, green, blue, int(255 * fade)), (int(screen_x), int(screen_y)), size)


class ParticleSystem:
    def __init__(self):
        self.particles = []

    def emit(self, x, y, count, speed, life, size, color, lift=None):
        """`count` particles at game pixel (x, y) (and `lift` pixels up, if given) flying off at up to `speed`
        pixels per update, lasting `life` updates."""
        for _ in range(count):
            self.particles.append(Particle(x, y, random.uniform(-speed, speed), random.uniform(-speed, speed),
                                           life, size, color, lift, random.uniform(-speed, speed)))

    def clear(self):
        """Remove every particle at once."""
        self.particles = []

    def update(self):
        for particle in self.particles:
            particle.update()
        self.particles = [particle for particle in self.particles if particle.life > 0]

    def draw(self, surface, view):
        for particle in self.particles:
            particle.draw(surface, view)
