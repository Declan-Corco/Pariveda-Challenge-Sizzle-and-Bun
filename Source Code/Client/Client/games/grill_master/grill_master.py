import os
import random
import pygame
from game_views import GrillMasterView
from games.games import Games
from games.grill_master.level import Level
from games.grill_master.patty import Patty

GAME_FOLDER = os.path.dirname(__file__)
LEVEL_FILE = os.path.join(GAME_FOLDER, "levels.txt")

# Keys for the six spots, back row then front row
SPOT_KEYS = [pygame.K_q, pygame.K_w, pygame.K_e, pygame.K_a, pygame.K_s, pygame.K_d]
SPOTS = 6
# Cook time of each kind compared to a normal patty
KIND_TIMES = {
    "patty": 1.0,
    "smash": 0.65,
    "thick": 1.5,
}
# Points for each well-timed flip or serve
POINTS = {
    "close": 5,
    "good": 20,
    "perfect": 50,
}

# Flare-ups cook faster for a while
FLARE_HEAT = 2
FLARE_TIME = 150

# Rules
MAX_STRIKES = 3

# Timers, in updates
LEVEL_CLEAR_TIME = 150
FIRST_PATTY_TIME = 40


class Grill_Master(Games):
    def __init__(self):
        super().__init__("grill_master", "Grill Master")

    # Set everything up for a new game
    def start(self):
        self.__levels = self.load_levels()
        self.__score = 0
        self.__strikes = 0
        self.__message = ""
        self.__view = GrillMasterView(self, self.get_screen(), GAME_FOLDER)
        self.start_level(0)

    # One level per line
    def load_levels(self):
        levels = []
        with open(LEVEL_FILE, "r") as file:
            for line in file:
                split = line.strip().split("#")
                if split[0] == "level":
                    levels.append(Level(split[1], split[2], split[3], split[4], split[5], split[6], split[7],
                                        split[8], split[9], split[10]))
        return levels

    # Clear the grill and wait for Space
    def start_level(self, number):
        self.__level_number = number
        self.__level = self.__levels[number]
        self.__spots = [None] * SPOTS
        self.__flares = [0] * SPOTS
        self.__served = 0
        self.__spawn_timer = FIRST_PATTY_TIME
        self.__flare_clock = 0
        self.__state = "intro"
        self.__view.start_level()

    # Everything that happens in one update
    def update(self):
        match self.__state:
            case "playing":
                self.spawn_patties()
                self.start_flares()
                self.cook()
            case "level_clear":
                self.__timer -= 1
                if self.__timer <= 0:
                    self.next_level()
        self.__view.update()

    def key_down(self, key):
        match self.__state:
            case "intro":
                if key == pygame.K_SPACE:
                    self.__state = "playing"
            case "playing":
                if key in SPOT_KEYS:
                    self.tap(SPOT_KEYS.index(key))
            case "game_over":
                if key == pygame.K_SPACE:
                    self.leave()
            case "won":
                if key == pygame.K_SPACE:
                    self.leave()

    def draw(self, screen):
        self.__view.draw(screen)

    # Stop the sounds before leaving
    def leave(self):
        self.__view.stop_sounds()
        self.end()

    # Drop a new patty on a free spot every so often
    def spawn_patties(self):
        self.__spawn_timer -= 1
        if self.__spawn_timer > 0:
            return
        empty = []
        for spot in range(SPOTS):
            if self.__spots[spot] == None:
                empty.append(spot)
        if empty == [] or self.count_patties() >= self.__level.get_max_patties():
            return
        if self.__served + self.count_patties() >= self.__level.get_target():
            return
        spot = random.choice(empty)
        kind = random.choice(self.__level.get_kinds())
        raw_time = int(self.__level.get_raw_time() * KIND_TIMES[kind])
        golden_time = int(self.__level.get_golden_time() * KIND_TIMES[kind])
        self.__spots[spot] = Patty(kind, raw_time, golden_time)
        self.__spawn_timer = random.randint(self.__level.get_spawn_min(), self.__level.get_spawn_max())
        self.__view.patty_dropped(spot)

    def count_patties(self):
        count = 0
        for patty in self.__spots:
            if patty != None:
                count += 1
        return count

    # Chance of a flare-up once a second
    def start_flares(self):
        self.__flare_clock += 1
        if self.__flare_clock < 60:
            return
        self.__flare_clock = 0
        if random.random() >= self.__level.get_flare_chance():
            return
        spots = []
        for spot in range(SPOTS):
            if self.__spots[spot] != None and self.__flares[spot] == 0:
                spots.append(spot)
        if spots != []:
            spot = random.choice(spots)
            self.__flares[spot] = FLARE_TIME
            self.__view.flare_up(spot)

    # Cook every patty, faster over a flare-up
    def cook(self):
        for spot in range(SPOTS):
            heat = 1
            if self.__flares[spot] > 0:
                self.__flares[spot] -= 1
                heat = FLARE_HEAT
            patty = self.__spots[spot]
            if patty != None and patty.cook(heat):
                self.__spots[spot] = None
                self.__view.patty_burnt(spot, patty)
                self.add_strike()
                if self.__state != "playing":
                    return

    # Flip or serve, tapping too early ruins it
    def tap(self, spot):
        patty = self.__spots[spot]
        if patty == None:
            return
        rating = patty.rate_tap()
        if rating == "too_early":
            self.__spots[spot] = None
            self.__view.patty_ruined(spot, patty)
            self.add_strike()
            return
        self.__score += POINTS[rating]
        if not patty.is_flipped():
            patty.flip(rating)
            self.__view.patty_flipped(spot, patty, rating)
            return
        self.__spots[spot] = None
        self.__served += 1
        self.__view.patty_served(spot, patty, rating)
        if self.__served >= self.__level.get_target():
            self.level_clear()

    def add_strike(self):
        self.__strikes += 1
        if self.__strikes >= MAX_STRIKES:
            self.finish("game_over", "Three strikes! You're off the grill")

    # A finished shift takes one strike away
    def level_clear(self):
        if self.__strikes > 0:
            self.__strikes -= 1
        self.__message = f"{self.__level.get_name()} done!"
        self.__state = "level_clear"
        self.__timer = LEVEL_CLEAR_TIME
        self.__view.level_clear()

    def next_level(self):
        if self.__level_number + 1 >= len(self.__levels):
            self.finish("won", "You're the Grill Master!")
        else:
            self.start_level(self.__level_number + 1)

    # state is "won" or "game_over"
    def finish(self, state, message):
        self.__state = state
        self.__message = message
        if state == "won":
            self.win_prize()
        self.__view.finish(state == "won")

    # Getters the view reads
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

    # A Patty or None for each spot
    def get_spots(self):
        return self.__spots

    def is_flaring(self, spot):
        return self.__flares[spot] > 0

    def get_served(self):
        return self.__served

    def get_score(self):
        return self.__score

    def get_strikes(self):
        return self.__strikes

    def get_max_strikes(self):
        return MAX_STRIKES
