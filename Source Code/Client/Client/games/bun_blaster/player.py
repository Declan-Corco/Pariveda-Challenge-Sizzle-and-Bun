import pygame
from games.bun_blaster.laser import Laser
from ui import GAME_HEIGHT, GAME_WIDTH

# Sizes and positions, in pixels
PLAYER_WIDTH = 60
PLAYER_HEIGHT = 24
PLAYER_Y = GAME_HEIGHT - 50
LASER_WIDTH = 6
LASER_HEIGHT = 14

# Speeds, in pixels per update
PLAYER_SPEED = 7
LASER_SPEED = 10
TRIPLE_SPREAD = 2

# Wait between shots, and max lasers at once
SHOOT_DELAY = 15
MAX_LASERS = 3
RAPID_SHOOT_DELAY = 11
RAPID_MAX_LASERS = 4


class Player:
    def __init__(self):
        x = GAME_WIDTH // 2 - PLAYER_WIDTH // 2
        self.__rect = pygame.Rect(x, PLAYER_Y, PLAYER_WIDTH, PLAYER_HEIGHT)
        self.__lasers = []
        self.__shoot_timer = 0
        self.__rapid_fire = False
        self.__triple_shot = False

    def get_rect(self):
        return self.__rect

    def get_lasers(self):
        return self.__lasers

    def set_lasers(self, lasers):
        self.__lasers = lasers

    # Power-ups switch these on and off
    def set_rapid_fire(self, rapid_fire):
        self.__rapid_fire = rapid_fire

    def set_triple_shot(self, triple_shot):
        self.__triple_shot = triple_shot

    # With coffee, holding Space keeps firing
    def hold_fire(self):
        if not self.__rapid_fire:
            return False
        keys = pygame.key.get_pressed()
        if not keys[pygame.K_SPACE]:
            return False
        return self.shoot()

    def move(self):
        keys = pygame.key.get_pressed()
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            self.__rect.x -= PLAYER_SPEED
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            self.__rect.x += PLAYER_SPEED

        if self.__rect.left < 0:
            self.__rect.left = 0
        if self.__rect.right > GAME_WIDTH:
            self.__rect.right = GAME_WIDTH
        self.__shoot_timer -= 1

    # Returns True if it fired
    def shoot(self):
        shoot_delay = SHOOT_DELAY
        max_lasers = MAX_LASERS
        if self.__rapid_fire:
            shoot_delay = RAPID_SHOOT_DELAY
            max_lasers = RAPID_MAX_LASERS
        if self.__shoot_timer > 0 or len(self.__lasers) >= max_lasers:
            return False

        x = self.__rect.centerx - LASER_WIDTH // 2
        y = self.__rect.top - LASER_HEIGHT
        if self.__triple_shot:
            for x_speed in [-TRIPLE_SPREAD, 0, TRIPLE_SPREAD]:
                self.__lasers.append(Laser(x, y, LASER_WIDTH, LASER_HEIGHT, x_speed, -LASER_SPEED))
        else:
            self.__lasers.append(Laser(x, y, LASER_WIDTH, LASER_HEIGHT, 0, -LASER_SPEED))
        self.__shoot_timer = shoot_delay
        return True

    # Drop lasers that leave the screen
    def move_lasers(self):
        lasers_left = []
        for laser in self.__lasers:
            laser.move()
            if laser.get_rect().bottom > 0:
                lasers_left.append(laser)
        self.__lasers = lasers_left
