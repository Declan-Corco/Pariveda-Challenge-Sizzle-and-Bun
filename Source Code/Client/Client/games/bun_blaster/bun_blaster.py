import os
import random
import pygame
from game_views import BunBlasterView
from games.bun_blaster.burger_fleet import Burger_Fleet
from games.bun_blaster.level import Level
from games.bun_blaster.player import Player
from games.bun_blaster.power_ups import Coffee, Hot_Sauce, Ketchup, Milkshake, Pot_Lid
from games.games import Games
from ui import GAME_HEIGHT

GAME_FOLDER = os.path.dirname(__file__)
LEVEL_FILE = os.path.join(GAME_FOLDER, "levels.txt")

# What each kind of burger is worth
BURGER_POINTS = {
    "burger": 10,
    "double": 25,
    "spicy": 30,
    "deluxe": 40,
    "monster": 100,
}
# Each of these is its own class in power_ups.py
POWER_UPS = ["coffee", "ketchup", "hot_sauce", "milkshake", "pot_lid"]

# Power-ups
POWER_UP_CHANCE = 0.16
POWER_UP_SIZE = 24
POWER_UP_SPEED = 2.5
# Extra pixels around the gun that still catch a power-up
CATCH_REACH = 28
FROZEN_PACE = 0.5

# Timers, in updates
INTRO_TIME = 100
LEVEL_CLEAR_TIME = 100

# Rules
START_LIVES = 3
MAX_LIVES = 5
EXTRA_LIFE_POINTS = 1500


class Bun_Blaster(Games):
    def __init__(self):
        super().__init__("bun_blaster", "Bun Blaster")

    # Set everything up for a new game
    def start(self):
        self.clear_power_ups()
        self.__levels = self.load_levels()
        self.__player = Player()
        self.__fleet = Burger_Fleet()
        self.__power_ups = []
        self.__double_damage = False
        self.__frozen = False
        self.__shielded = False
        self.__lives = START_LIVES
        self.__score = 0
        self.__next_life_score = EXTRA_LIFE_POINTS
        self.__message = ""
        self.__view = BunBlasterView(self, self.get_screen(), GAME_FOLDER)
        self.start_level(0)

    # Each level line is followed by its rows of burgers
    def load_levels(self):
        levels = []
        with open(LEVEL_FILE, "r") as file:
            for line in file:
                split = line.strip().split("#")
                match split[0]:
                    case "level":
                        levels.append(Level(split[1], split[2], split[3], split[4], split[5]))
                    case "row":
                        levels[len(levels) - 1].add_row(split[1])
        return levels

    # New level, power-ups reset
    def start_level(self, number):
        self.__level_number = number
        self.__level = self.__levels[number]
        self.__fleet.fill(self.__level)
        self.__player.set_lasers([])
        self.clear_power_ups()
        self.__power_ups = []
        self.__state = "intro"
        self.__timer = INTRO_TIME
        self.__view.start_level()

    # Everything that happens in one update
    def update(self):
        match self.__state:
            case "intro":
                self.__player.move()
                self.__timer -= 1
                if self.__timer <= 0:
                    self.__state = "playing"
            case "playing":
                self.__player.move()
                if self.__player.hold_fire():
                    self.__view.shoot()
                self.count_power_ups()
                pace = self.burger_pace()
                if self.__fleet.move(self.__level, pace):
                    self.__view.burgers_drop()
                if self.__fleet.shoot(self.__level, self.__player.get_rect().centerx, pace):
                    self.__view.burger_shoot()
                self.__player.move_lasers()
                self.__fleet.move_lasers(pace)
                self.move_power_ups()
                self.check_laser_hits()
                self.check_burger_laser_hits()
                self.check_level_over()
            case "level_clear":
                self.__timer -= 1
                if self.__timer <= 0:
                    self.next_level()
        self.__view.update()

    def key_down(self, key):
        if key != pygame.K_SPACE:
            return
        match self.__state:
            case "playing":
                if self.__player.shoot():
                    self.__view.shoot()
            case "game_over":
                self.end()
            case "won":
                self.end()

    def draw(self, screen):
        self.__view.draw(screen)

    # Slower during a brain freeze
    def burger_pace(self):
        if self.__frozen:
            return FROZEN_PACE
        return 1

    # Hot sauce lasers do 2 damage and can go through one burger
    def check_laser_hits(self):
        lasers_left = []
        for laser in self.__player.get_lasers():
            burger = self.find_hit(laser.get_rect(), self.__fleet.get_burgers())
            if burger == None:
                lasers_left.append(laser)
                continue
            damage = 1
            if self.__double_damage and not laser.has_pierced():
                damage = 2
            if self.burger_hit(burger, damage) < damage:
                laser.set_pierced(True)
                lasers_left.append(laser)
        self.__player.set_lasers(lasers_left)

    # Burger lasers that hit the player cost a life
    def check_burger_laser_hits(self):
        lasers_left = []
        for laser in self.__fleet.get_lasers():
            if laser.get_rect().colliderect(self.__player.get_rect()):
                self.player_hit()
            else:
                lasers_left.append(laser)
        self.__fleet.set_lasers(lasers_left)

    # Returns how much of the damage was used
    def burger_hit(self, burger, damage):
        used = 0
        while used < damage and burger.get_hits() > 0:
            burger.hit()
            used += 1
        if burger.get_hits() > 0:
            self.__view.burger_hit(burger)
            return used
        self.__fleet.remove(burger)
        self.__view.burger_destroyed(burger)
        self.add_points(BURGER_POINTS[burger.get_kind()])
        if random.random() < POWER_UP_CHANCE:
            x, y = burger.get_center()
            self.__power_ups.append(self.make_power_up(x - POWER_UP_SIZE / 2, y))
        return used

    # Make a random power-up
    def make_power_up(self, x, y):
        match random.choice(POWER_UPS):
            case "coffee":
                return Coffee(x, y, POWER_UP_SIZE)
            case "ketchup":
                return Ketchup(x, y, POWER_UP_SIZE)
            case "hot_sauce":
                return Hot_Sauce(x, y, POWER_UP_SIZE)
            case "milkshake":
                return Milkshake(x, y, POWER_UP_SIZE)
            case _:
                return Pot_Lid(x, y, POWER_UP_SIZE)

    # Extra life every EXTRA_LIFE_POINTS points
    def add_points(self, points):
        self.__score += points
        if self.__score >= self.__next_life_score:
            self.__next_life_score += EXTRA_LIFE_POINTS
            if self.__lives < MAX_LIVES:
                self.__lives += 1
                self.__view.extra_life()

    # A pot lid blocks the hit
    def player_hit(self):
        if self.__shielded:
            self.end_power_up("pot_lid")
            self.__view.shield_broken()
            return
        self.__lives -= 1
        self.__view.player_hit()

    # Catch power-ups that touch the area around the gun
    def move_power_ups(self):
        power_ups_left = []
        catch_area = self.__player.get_rect().inflate(CATCH_REACH * 2, CATCH_REACH * 2)
        for power_up in self.__power_ups:
            power_up.fall(POWER_UP_SPEED)
            if catch_area.colliderect(power_up.get_rect()):
                self.activate_power_up(power_up)
                self.__view.power_up_caught(power_up.get_kind())
            elif power_up.get_rect().top < GAME_HEIGHT:
                power_ups_left.append(power_up)
        self.__power_ups = power_ups_left

    def check_level_over(self):
        if self.__lives <= 0:
            self.finish("game_over", "Game over!")
            return
        if self.__fleet.has_landed(self.__player.get_rect().top):
            self.finish("game_over", "The burgers landed!")
            return
        # Clear everything still flying
        if self.__fleet.get_burgers() == []:
            self.__player.set_lasers([])
            self.__fleet.set_lasers([])
            self.__power_ups = []
            self.__message = f"{self.__level.get_name()} cleared!"
            self.__state = "level_clear"
            self.__timer = LEVEL_CLEAR_TIME
            self.__view.level_clear()

    def next_level(self):
        if self.__level_number + 1 >= len(self.__levels):
            self.finish("won", "You saved the restaurant!")
        else:
            self.start_level(self.__level_number + 1)

    # state is "won" or "game_over"
    def finish(self, state, message):
        self.__state = state
        self.__message = message
        if state == "won":
            self.win_prize()
        self.__view.finish(state == "won")

    # The power-ups switch these on and off
    def set_double_damage(self, double_damage):
        self.__double_damage = double_damage

    def set_frozen(self, frozen):
        self.__frozen = frozen

    def set_shielded(self, shielded):
        self.__shielded = shielded

    # Getters for the view
    def get_state(self):
        return self.__state

    def get_message(self):
        return self.__message

    def get_level(self):
        return self.__level

    def get_level_number(self):
        return self.__level_number

    def get_level_count(self):
        return len(self.__levels)

    def get_player(self):
        return self.__player

    def get_burgers(self):
        return self.__fleet.get_burgers()

    def get_lasers(self):
        return self.__player.get_lasers()

    def get_burger_lasers(self):
        return self.__fleet.get_lasers()

    def get_power_ups(self):
        return self.__power_ups

    def get_score(self):
        return self.__score

    def get_lives(self):
        return self.__lives

    def get_next_life_score(self):
        return self.__next_life_score

    def get_play_area(self):
        return self.__fleet.get_play_area()
