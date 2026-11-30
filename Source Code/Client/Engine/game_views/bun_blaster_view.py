"""Bun Blaster's frontend: the floor, the diner tables, the gun and burgers as 3D models (the burgers spin, tough
ones shrink as they take hits, spicy ones are tinted red), falling power-ups, laser trails (frosty during a brain
freeze) and bursts as particles, sounds, and the score, lives, level, power-up timers and messages on top.

The backend (Client/games/bun_blaster/bun_blaster.py) moves everything and decides what hits what; it tells this
view when something happens, and the view reads its getters to put the models where things are.
"""

import math

import pygame

from scenes.primitives import box
from ui import GAME_HEIGHT, GAME_WIDTH

from .game_view import GameView

BURGERS = "Assets/Models/Burger/"
TABLE_MODEL = "Assets/Models/Table/DinerTable.glb"

# kind -> (model, width in pixels, colour of its crumbs)
BURGER_LOOKS = {
    "burger": (BURGERS + "Burger.glb", 44, (235, 170, 80)),
    "double": (BURGERS + "DoubleBurger.glb", 44, (250, 205, 70)),
    "spicy": (BURGERS + "SpicyBurger.glb", 44, (230, 90, 50)),
    "deluxe": (BURGERS + "DeluxeBurger.glb", 46, (120, 200, 70)),
    "monster": (BURGERS + "MonsterBurger.glb", 54, (220, 50, 40)),
}
# kind -> (model, width in pixels, colour, what the popup says, name in the corner while it lasts)
POWER_UPS = {
    "coffee": ("Assets/Models/Dishes/Mug.glb", 26, (200, 140, 90), "Coffee! Hold Space to keep firing", "Hold to fire"),
    "ketchup": ("Assets/Models/Kitchen/Ketchup.glb", 16, (230, 50, 40), "Ketchup! Triple shot", "Triple shot"),
    "hot_sauce": ("Assets/Models/Dishes/HotSauce.glb", 12, (255, 120, 30), "Hot sauce! Double damage",
                  "Double damage"),
    "milkshake": ("Assets/Models/Kitchen/Milkshake.glb", 20, (170, 220, 255), "Milkshake! Brain freeze",
                  "Brain freeze"),
    "pot_lid": ("Assets/Models/Kitchen/PotLid.glb", 30, (215, 225, 235), "Pot lid! Blocks the next hit", "Shield"),
}
SHIELD_MODEL = "Assets/Models/Kitchen/PotLid.glb"
SHIELD_WIDTH = 70
SHIELD_LIFT = 26                # how far above the gun the lid hovers
SHIELD_COLOR = (200, 225, 255)

WHITE = (255, 255, 255)
GOLD = (255, 210, 70)
LASER_COLOR = (255, 220, 80)
HOT_LASER_COLOR = (255, 110, 30)
BURGER_LASER_COLOR = (255, 70, 50)
FROZEN_LASER_COLOR = (170, 220, 255)
PATTY_COLOR = (120, 60, 35)
# The burgers' lasers are drawn as glowing bolts on top of their trail
BOLT_GLOW_RADIUS = 11
BOLT_LENGTH = 9

# Diner tables line both sides of the floor, just outside where the burgers fly
TABLE_WIDTH = 80
TABLE_ROWS = (60, 170, 280, 390)
TABLE_SIDE_GAP = 40

BURGER_SPIN_SPEED = 2           # degrees per update
HURT_SIZE = 0.75                # a tough burger one hit from going down is drawn this much of its full size
POPUP_TIME = 80


class BunBlasterView(GameView):
    def __init__(self, game, screen, folder):
        super().__init__(game, screen, folder)
        self.font = pygame.font.Font(None, 40)
        self.big_font = pygame.font.Font(None, 60)
        self.small_font = pygame.font.Font(None, 26)
        self.laser_sound = self.load_sound("laser.ogg", 0.8)
        self.burger_laser_sound = self.load_sound("burger_laser.ogg", 0.3)
        self.burger_hit_sound = self.load_sound("burger_hit.ogg", 0.7)
        self.pop_sound = self.load_sound("burger_pop.ogg")
        self.hit_sound = self.load_sound("player_hit.ogg")
        self.drop_sound = self.load_sound("burger_drop.ogg", 0.5)
        self.power_up_sound = self.load_sound("power_up.ogg")
        self.level_sound = self.load_sound("level_clear.ogg")
        self.extra_life_sound = self.load_sound("extra_life.ogg")
        self.shield_break_sound = self.load_sound("shield_break.ogg", 0.8)
        self.win_sound = self.load_sound("win.ogg")
        self.lose_sound = self.load_sound("game_over.ogg")

        screen.add_background(self.file("background.jpg"))
        for y in TABLE_ROWS:
            self.move_model(self.add_model(TABLE_MODEL, TABLE_WIDTH, True), -TABLE_SIDE_GAP, y)
            self.move_model(self.add_model(TABLE_MODEL, TABLE_WIDTH, True), GAME_WIDTH + TABLE_SIDE_GAP, y)
        # Frame the camera on where the burgers can go, from their top row down to the player
        left, top, right, bottom = game.get_play_area()
        screen.set_camera_bounds(left, top, right, bottom)

        # A plain box stands in for the gun until it has a real model
        gun_path = box("bun_blaster_gun", (1.0, 0.4, 0.4), color=(0.8, 0.15, 0.1))
        self.gun = self.add_model(gun_path, game.get_player().get_rect().width)
        self.burger_models = {}         # burger -> (model, hits it started with)
        self.shield = None              # the lid hovering over the gun while the shield lasts
        self.power_up_models = {}
        self.spin = 0.0
        self.popup = ""
        self.popup_timer = 0

    # ------------------------------------------------- the backend tells it
    def start_level(self):
        self.particles.clear()
        for model, _hits in self.burger_models.values():
            self.remove_model(model)
        self.burger_models = {}
        for burger in self.game.get_burgers():
            self.add_burger(burger, burger.get_hits())

    def add_burger(self, burger, start_hits):
        """A tough burger is drawn smaller the closer it is to being knocked out."""
        path, width, _color = BURGER_LOOKS[burger.get_kind()]
        if start_hits > 1:
            width *= HURT_SIZE + (1.0 - HURT_SIZE) * (burger.get_hits() - 1) / (start_hits - 1)
        self.burger_models[burger] = (self.add_model(path, width), start_hits)

    def shoot(self):
        self.play(self.laser_sound)

    def burger_shoot(self):
        self.play(self.burger_laser_sound)

    def burgers_drop(self):
        self.play(self.drop_sound)

    def burger_hit(self, burger):
        model, start_hits = self.burger_models.pop(burger)
        self.remove_model(model)
        self.add_burger(burger, start_hits)
        x, y = burger.get_center()
        self.particles.emit(x, y, 12, 2.5, 20, 4, BURGER_LOOKS[burger.get_kind()][2])
        self.play(self.burger_hit_sound)

    def burger_destroyed(self, burger):
        """A knocked out burger bursts into crumbs."""
        model, _hits = self.burger_models.pop(burger)
        self.remove_model(model)
        x, y = burger.get_center()
        self.particles.emit(x, y, 30, 4, 30, 5, BURGER_LOOKS[burger.get_kind()][2])
        self.particles.emit(x, y, 12, 3, 25, 4, PATTY_COLOR)
        self.play(self.pop_sound)

    def player_hit(self):
        player = self.game.get_player().get_rect()
        self.particles.emit(player.centerx, player.centery, 25, 3, 25, 5, BURGER_LASER_COLOR)
        self.play(self.hit_sound)

    def power_up_caught(self, kind):
        player = self.game.get_player().get_rect()
        self.particles.emit(player.centerx, player.centery, 30, 3.5, 30, 4, POWER_UPS[kind][2])
        self.show_popup(POWER_UPS[kind][3])
        self.play(self.power_up_sound)

    def shield_broken(self):
        """The lid takes the hit and flies apart."""
        player = self.game.get_player().get_rect()
        self.particles.emit(player.centerx, player.centery, 35, 4, 30, 5, SHIELD_COLOR)
        self.show_popup("Blocked!")
        self.play(self.shield_break_sound)

    def extra_life(self):
        player = self.game.get_player().get_rect()
        self.particles.emit(player.centerx, player.centery, 30, 3.5, 35, 4, GOLD)
        self.show_popup("Extra life!")
        self.play(self.extra_life_sound)

    def level_clear(self):
        self.particles.clear()
        self.play(self.level_sound)

    def finish(self, won):
        self.play(self.win_sound if won else self.lose_sound)

    # ---------------------------------------------------------- motion
    def update(self):
        super().update()
        if self.popup_timer > 0:
            self.popup_timer -= 1
        game = self.game
        state = game.get_state()
        if state == "game_over" or state == "won":
            return
        # Every laser leaves a trail of sparks behind it while the level is being played: the player's turn
        # orange with hot sauce, the burgers' turn frosty blue during a brain freeze
        if state == "playing":
            laser_color = HOT_LASER_COLOR if game.get_time_left("hot_sauce") > 0 else LASER_COLOR
            burger_laser_color = FROZEN_LASER_COLOR if game.get_time_left("milkshake") > 0 else BURGER_LASER_COLOR
            for laser in game.get_lasers():
                rect = laser.get_rect()
                self.particles.emit(rect.centerx, rect.centery, 3, 0.6, 12, 4, laser_color)
            for laser in game.get_burger_lasers():
                rect = laser.get_rect()
                self.particles.emit(rect.centerx, rect.centery, 3, 0.7, 16, 5, burger_laser_color)

        self.spin += BURGER_SPIN_SPEED
        player = game.get_player().get_rect()
        self.move_model(self.gun, player.centerx, player.centery)
        for burger, (model, _hits) in self.burger_models.items():
            x, y = burger.get_center()
            self.move_model(model, x, y, self.spin)

        self.sync_power_ups()
        self.sync_shield(player)
        for power_up, model in self.power_up_models.items():
            x, y = power_up.get_center()
            self.move_model(model, x, y, self.spin * 3, 20.0)

    def sync_power_ups(self):
        """Keep one model for every falling power-up the backend has."""
        power_ups = self.game.get_power_ups()
        for power_up in power_ups:
            if power_up not in self.power_up_models:
                path, width = POWER_UPS[power_up.get_kind()][:2]
                self.power_up_models[power_up] = self.add_model(path, width)
        for power_up in [p for p in self.power_up_models if p not in power_ups]:
            self.remove_model(self.power_up_models.pop(power_up))

    def sync_shield(self, player):
        """A pot lid hovers over the gun, slowly turning, for as long as the shield lasts."""
        shielded = self.game.get_time_left("pot_lid") > 0
        if shielded and self.shield == None:
            self.shield = self.add_model(SHIELD_MODEL, SHIELD_WIDTH)
        if not shielded and self.shield != None:
            self.remove_model(self.shield)
            self.shield = None
        if self.shield != None:
            self.move_model(self.shield, player.centerx, player.centery, self.spin, 0.0, SHIELD_LIFT)

    def show_popup(self, text):
        self.popup = text
        self.popup_timer = POPUP_TIME

    # ------------------------------------------------------------ 2D layer
    def draw(self, surface):
        super().draw(surface)
        game = self.game
        self.draw_burger_lasers(surface)
        self.draw_shield(surface)
        middle = surface.get_width() // 2
        self.draw_text(surface, f"Score: {game.get_score()}", self.font, WHITE, 20, 15, centered=False)
        self.draw_text_right(surface, f"Lives: {game.get_lives()}", self.font, WHITE, 15)
        self.draw_text_right(surface, f"Extra life at {game.get_next_life_score()}", self.small_font, WHITE, 48)
        self.draw_text(surface, f"Level {game.get_level_number() + 1}", self.font, WHITE, middle, 28)
        self.draw_power_up_times(surface)
        if self.popup_timer > 0:
            rise = (POPUP_TIME - self.popup_timer) * 0.5
            self.draw_text(surface, self.popup, self.big_font, GOLD, middle, 440 - rise)

        state = game.get_state()
        if state == "intro":
            self.draw_text(surface, f"Level {game.get_level_number() + 1} of {game.get_level_count()}", self.font,
                           WHITE, middle, 380)
            self.draw_text(surface, game.get_level().get_name(), self.big_font, GOLD, middle, 420)
        elif state == "level_clear":
            self.draw_text(surface, game.get_message(), self.big_font, GOLD, middle, 380)
        elif state == "game_over" or state == "won":
            self.draw_text(surface, game.get_message(), self.big_font, GOLD, middle, 240)
            self.draw_text(surface, f"Score: {game.get_score()}", self.font, WHITE, middle, 290)
            self.draw_text(surface, "Press Space to go back", self.font, WHITE, middle, 330)
            if state == "won" and game.get_prize() != "":
                self.draw_text(surface, f"You won a discount: {game.get_prize()}!", self.font, GOLD, middle, 380)

    def draw_burger_lasers(self, surface):
        """Each burger laser as a bright bolt with a red glow around it (icy blue during a brain freeze)."""
        if self.game.get_state() != "playing":
            return
        glow = (255, 60, 40, 110)
        core = (255, 235, 210)
        if self.game.get_time_left("milkshake") > 0:
            glow = (150, 210, 255, 110)
            core = (235, 250, 255)
        bolt = pygame.Surface((BOLT_GLOW_RADIUS * 2, BOLT_GLOW_RADIUS * 2 + BOLT_LENGTH * 2), pygame.SRCALPHA)
        middle_x = BOLT_GLOW_RADIUS
        middle_y = BOLT_GLOW_RADIUS + BOLT_LENGTH
        pygame.draw.ellipse(bolt, glow, bolt.get_rect())
        pygame.draw.line(bolt, glow[:3], (middle_x, middle_y - BOLT_LENGTH), (middle_x, middle_y + BOLT_LENGTH), 7)
        pygame.draw.line(bolt, core, (middle_x, middle_y - BOLT_LENGTH), (middle_x, middle_y + BOLT_LENGTH), 3)
        for laser in self.game.get_burger_lasers():
            rect = laser.get_rect()
            x, y = self.to_screen(rect.centerx, rect.centery)
            surface.blit(bolt, (int(x) - middle_x, int(y) - middle_y))

    def draw_shield(self, surface):
        """A shimmering bubble round the gun while the pot lid's shield lasts; it flickers in its last 2 seconds."""
        time_left = self.game.get_time_left("pot_lid")
        if time_left <= 0 or (time_left < 120 and time_left // 8 % 2 == 0):
            return
        player = self.game.get_player().get_rect()
        x, y = self.to_screen(player.centerx, player.centery)
        radius = 46 + int(math.sin(self.spin * 0.1) * 3)
        bubble = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(bubble, SHIELD_COLOR + (45,), (radius + 2, radius + 2), radius)
        pygame.draw.circle(bubble, SHIELD_COLOR + (200,), (radius + 2, radius + 2), radius, 3)
        surface.blit(bubble, (int(x) - radius - 2, int(y) - radius - 2))

    def draw_power_up_times(self, surface):
        """Each timed power-up that's running, and how many seconds it has left, in the bottom left corner."""
        game = self.game
        y = GAME_HEIGHT - 30
        for kind in POWER_UPS:
            time_left = game.get_time_left(kind)
            if time_left > 0:
                label = f"{POWER_UPS[kind][4]} {time_left // 60 + 1}"
                self.draw_text(surface, label, self.small_font, POWER_UPS[kind][2], 20, y, centered=False)
                y -= 24
