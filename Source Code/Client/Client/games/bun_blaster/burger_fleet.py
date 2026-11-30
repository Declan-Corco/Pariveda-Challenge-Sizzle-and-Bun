import random
from games.bun_blaster.burger import Burger
from games.bun_blaster.laser import Laser
from ui import GAME_HEIGHT, GAME_WIDTH

# Letters in levels.txt, and hits for each burger
BURGERS = {
    "B": "burger",
    "D": "double",
    "S": "spicy",
    "L": "deluxe",
    "M": "monster",
}
BURGER_HITS = {
    "burger": 1,
    "double": 2,
    "spicy": 1,
    "deluxe": 2,
    "monster": 5,
}

# Sizes and positions, in pixels
EDGE = 10
BURGER_WIDTH = 44
BURGER_HEIGHT = 32
BURGER_START_X = 150
BURGER_START_Y = 70
BURGER_SPACING_X = 70
BURGER_SPACING_Y = 50
BURGER_DROP = 24
LASER_WIDTH = 6
LASER_HEIGHT = 14

# Speeds, in pixels per update
BURGER_DROP_SPEED = 1.5
BURGER_LASER_SPEED = 5.5
SPICY_LASER_SPEED = 7
SPICY_AIM = 1.5
SPREAD = 2


# All the burgers in a level, moving together
class Burger_Fleet:
    def __init__(self):
        self.__burgers = []
        self.__lasers = []
        self.__start_count = 0
        self.__direction = 1
        self.__drop_left = 0
        self.__shoot_timer = 60

    def get_burgers(self):
        return self.__burgers

    def get_lasers(self):
        return self.__lasers

    def set_lasers(self, lasers):
        self.__lasers = lasers

    def remove(self, burger):
        self.__burgers.remove(burger)

    # Lay out a level's rows of burgers
    def fill(self, level):
        self.__burgers = []
        y = BURGER_START_Y
        for row in level.get_rows():
            x = BURGER_START_X
            for letter in row:
                if letter in BURGERS:
                    kind = BURGERS[letter]
                    self.__burgers.append(Burger(x, y, BURGER_WIDTH, BURGER_HEIGHT, kind, BURGER_HITS[kind]))
                x += BURGER_SPACING_X
            y += BURGER_SPACING_Y
        self.__start_count = len(self.__burgers)
        self.__lasers = []
        self.__direction = 1
        self.__drop_left = 0
        self.__shoot_timer = 60

    # Glide sideways and sink a row at each edge, True at an edge
    def move(self, level, pace):
        if self.__drop_left > 0:
            for burger in self.__burgers:
                burger.move(0, BURGER_DROP_SPEED * pace)
            self.__drop_left -= BURGER_DROP_SPEED * pace
            return False

        start_speed = level.get_start_speed()
        end_speed = level.get_end_speed()
        burgers_gone = 1 - len(self.__burgers) / self.__start_count
        speed = start_speed + (end_speed - start_speed) * burgers_gone
        x_change = speed * self.__direction * pace

        hit_edge = False
        for burger in self.__burgers:
            next_x = burger.get_x() + x_change
            if next_x < EDGE or next_x + BURGER_WIDTH > GAME_WIDTH - EDGE:
                hit_edge = True

        if hit_edge:
            self.__direction = -self.__direction
            self.__drop_left = BURGER_DROP
            return True
        for burger in self.__burgers:
            burger.move(x_change, 0)
        return False

    # A random burger fires every so often, True if one did
    def shoot(self, level, player_x, pace):
        self.__shoot_timer -= pace
        if self.__shoot_timer > 0 or self.__burgers == []:
            return False
        self.__shoot_timer = random.randint(level.get_shoot_min(), level.get_shoot_max())
        burger = random.choice(self.__burgers)
        rect = burger.get_rect()
        x = rect.centerx - LASER_WIDTH // 2
        y = rect.bottom
        match burger.get_kind():
            case "spicy":
                self.fire(x, y, self.aim(rect.centerx, player_x), SPICY_LASER_SPEED)
            case "deluxe":
                self.fire_spread(x, y)
            case "monster":
                self.fire_spread(x, y)
                self.fire(x, y, self.aim(rect.centerx, player_x), SPICY_LASER_SPEED)
            case _:
                self.fire(x, y, 0, BURGER_LASER_SPEED)
        return True

    def fire(self, x, y, x_speed, y_speed):
        self.__lasers.append(Laser(x, y, LASER_WIDTH, LASER_HEIGHT, x_speed, y_speed))

    # Three lasers fanning out
    def fire_spread(self, x, y):
        for x_speed in [-SPREAD, 0, SPREAD]:
            self.fire(x, y, x_speed, BURGER_LASER_SPEED)

    # Aim toward the player
    def aim(self, burger_x, player_x):
        if player_x < burger_x:
            return -SPICY_AIM
        return SPICY_AIM

    # Drop lasers that leave the screen
    def move_lasers(self, pace):
        lasers_left = []
        for laser in self.__lasers:
            laser.move(pace)
            if laser.get_rect().top < GAME_HEIGHT:
                lasers_left.append(laser)
        self.__lasers = lasers_left

    # True if a burger reached the player
    def has_landed(self, player_top):
        for burger in self.__burgers:
            if burger.get_rect().bottom >= player_top:
                return True
        return False

    def get_play_area(self):
        return [EDGE, BURGER_START_Y - 10, GAME_WIDTH - EDGE, GAME_HEIGHT - 20]
