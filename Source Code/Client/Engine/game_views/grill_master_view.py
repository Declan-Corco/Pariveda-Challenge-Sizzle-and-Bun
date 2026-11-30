"""Grill Master's frontend: the grill on a steel counter with a backsplash behind it, the patties (recoloured for how well they're cooked), flips, serves onto the
plate, burnt and ruined patties, steam, sizzle, smoke and flare-up flames, and on top a timing bar under every
patty, the key for every spot, popups for each tap, the score, the shift and the strikes.

The backend (Client/games/grill_master/grill_master.py) cooks the patties and judges every tap; it tells this view
what happened and the view reads each patty's progress for its bar.
"""

import math
import random

import pygame

from scenes.primitives import box
from ui import GAME_WIDTH
from ui.game_screen import FIELD_DEPTH_SCALE, FIELD_SCALE

from .game_view import GameView

GRILL_FOLDER = "Assets/Models/Grill/"
GRILL_MODEL = GRILL_FOLDER + "Grill.glb"
PLATE_MODEL = "Assets/Models/Kitchen/Plate.glb"
BUN_MODEL = "Assets/Models/Burger/BottomBun.glb"
TOP_BUN_MODEL = "Assets/Models/Burger/TopBun.glb"
KETCHUP_MODEL = "Assets/Models/Kitchen/Ketchup.glb"
MUSTARD_MODEL = "Assets/Models/Kitchen/Mustard.glb"

# Layout, in game pixels. The spots go back row then front row, the same order as the backend's
GRILL_X = 430
GRILL_Y = 270
GRILL_WIDTH = 480
GRILL_SURFACE = 54              # how high the cooking surface is
SPOT_SPOTS = [(280, 215), (430, 215), (580, 215), (280, 325), (430, 325), (580, 325)]
SPOT_KEYS = ["Q", "W", "E", "A", "S", "D"]
PLATE = (800, 320)
PLATE_WIDTH = 110
BUN_WIDTH = 64
KETCHUP = (760, 190)
MUSTARD = (835, 200)
BOTTLE_WIDTH = 44
# The steel wall behind the counter: left, top, right, bottom, and how tall
BACKSPLASH = (-300, 90, GAME_WIDTH + 300, 104)
BACKSPLASH_HEIGHT = 160
BACKSPLASH_COLOR = (0.32, 0.33, 0.35)

# How wide each kind of patty is drawn
PATTY_WIDTHS = {
    "smash": 56,
    "patty": 70,
    "thick": 84,
}
# How the top of a patty looks -> its model
TOPS = {
    "raw": GRILL_FOLDER + "Patty_Raw.glb",
    "pale": GRILL_FOLDER + "Patty_Pale.glb",
    "golden": GRILL_FOLDER + "Patty_Golden.glb",
    "dark": GRILL_FOLDER + "Patty_Dark.glb",
    "burnt": GRILL_FOLDER + "Patty_Burnt.glb",
}

# What goes on a served burger between the patty and the top bun: the better the serve, the better the burger.
# (model, width)
TOPPINGS = {
    "close": [],
    "good": [("Assets/Models/Burger/Cheese.glb", 70)],
    "perfect": [("Assets/Models/Burger/Cheese.glb", 70), ("Assets/Models/Toppings/Tomato.glb", 60),
                ("Assets/Models/Toppings/Lettuce.glb", 72)],
}

# Animation, in updates
DROP_HEIGHT = 140
DROP_SPEED = 10
FLIP_TIME = 16
FLIP_HOP = 45
SERVE_TIME = 26
BURNT_TIME = 50
TOSS_TIME = 32
GRAVITY = 1.2
STACK_DROP = 110                # how high above the burger each topping starts falling from
STACK_DELAY = 7                 # between one topping starting to fall and the next
STACK_OVERLAP = 0.75            # toppings settle into each other a little
BURGER_WAIT = 22                # how long the finished burger sits on the plate before it's taken away
BURGER_PICKUP = 0.5             # how fast it speeds up as it's whisked off
BUN_RESPAWN = 12                # how soon a new bun lands on the plate
SERVE_GAP = 24                  # the least time between two patties landing on the plate
PUSH_SPEED = 7                  # how fast a burger is shoved off the plate when the next patty lands
HIDDEN = -300                   # lift that puts a model out of sight under the floor

# The timing bar under each patty
BAR_WIDTH = 100
BAR_HEIGHT = 12
RAW_COLOR = (170, 70, 70)
CLOSE_COLOR = (225, 150, 80)
GOOD_COLOR = (80, 180, 80)
PERFECT_COLOR = (190, 255, 120)

WHITE = (255, 255, 255)
GOLD = (255, 210, 70)
RED = (235, 70, 55)
GREY = (150, 150, 160)
PANEL = (15, 15, 30, 185)
INTRO_PANEL = (15, 15, 30, 238)
KEY_BOX = (30, 30, 40, 210)
STEAM = (235, 235, 240)
SMOKE = (70, 65, 60)
SIZZLE = (255, 220, 120)
FLAMES = [(255, 120, 30), (255, 180, 40), (255, 80, 20)]
RATING_TEXT = {
    "close": ("Close", CLOSE_COLOR),
    "good": ("Good", GOOD_COLOR),
    "perfect": ("Perfect!", PERFECT_COLOR),
}

FLOAT_TIME = 50


class PattyLook:
    """A patty on the grill as the view sees it: its model and how it's moving."""

    def __init__(self, model, kind, top):
        self.model = model
        self.kind = kind
        self.top = top
        self.lift = DROP_HEIGHT
        self.flip_clock = 0
        self.next_top = top


class FlyingPatty:
    """A patty that's left its spot: flying to the plate, tossed away, or burnt and smoking."""

    def __init__(self, model, x, y, lift, life):
        self.model = model
        self.x = x
        self.y = y
        self.lift = lift
        self.life = life
        self.x_speed = self.y_speed = self.lift_speed = 0.0
        self.spin = 0.0
        self.spin_speed = 0.0
        self.smoking = False
        self.serve = ""             # how well it was served, if it's on its way to the plate


class BurgerPart:
    """One layer of a served burger, dropping onto the stack (after waiting its turn) and bouncing to a stop."""

    def __init__(self, model, target, lift, delay=0):
        self.model = model
        self.target = target
        self.lift = lift
        self.speed = 0.0
        self.delay = delay
        self.landed = False


class ServedBurger:
    """A burger being put together on the plate, then whisked away."""

    def __init__(self, parts, x, y, wait):
        self.parts = parts
        self.x = x
        self.y = y
        self.wait = wait
        self.rise = 0.0
        self.speed = 0.0


class GrillMasterView(GameView):
    def __init__(self, game, screen, folder):
        super().__init__(game, screen, folder)
        self.big_font = pygame.font.Font(None, 60)
        self.font = pygame.font.Font(None, 38)
        self.small_font = pygame.font.Font(None, 26)
        self.load_sounds()

        screen.add_background(self.file("background.jpg"), 3)
        screen.set_camera_bounds(170, 130, 880, 410, 90)
        self.add_backsplash()
        self.move_model(self.add_model(GRILL_MODEL, GRILL_WIDTH, True), GRILL_X, GRILL_Y)
        plate = self.add_model(PLATE_MODEL, PLATE_WIDTH, True)
        self.move_model(plate, PLATE[0], PLATE[1])
        self.plate_top = self.get_model_height(plate)
        self.waiting_bun = self.add_model(BUN_MODEL, BUN_WIDTH, True)
        self.bun_lift = self.plate_top
        self.bun_speed = 0.0
        self.bun_timer = 0
        self.move_model(self.waiting_bun, PLATE[0], PLATE[1], 0.0, 0.0, self.plate_top)
        self.bun_top = self.plate_top + self.get_model_height(self.waiting_bun)
        self.burgers = []
        self.plate_free_at = 0          # the clock time the next patty can land on the plate
        self.move_model(self.add_model(KETCHUP_MODEL, BOTTLE_WIDTH, True), KETCHUP[0], KETCHUP[1])
        self.move_model(self.add_model(MUSTARD_MODEL, BOTTLE_WIDTH, True), MUSTARD[0], MUSTARD[1])

        self.looks = [None] * len(SPOT_SPOTS)
        self.flying = []
        self.floats = []                # [text, x, y, colour, updates left]
        self.clock = 0

    def load_sounds(self):
        self.drop_sound = self.load_sound("drop.ogg", 0.5)
        self.flip_sound = self.load_sound("flip.ogg")
        self.perfect_sound = self.load_sound("perfect.ogg", 0.6)
        self.serve_sound = self.load_sound("serve.ogg")
        self.too_early_sound = self.load_sound("too_early.ogg")
        self.burnt_sound = self.load_sound("burnt.ogg")
        self.flare_sound = self.load_sound("flare.ogg", 0.5)
        self.level_sound = self.load_sound("level_clear.ogg")
        self.win_sound = self.load_sound("win.ogg")
        self.lose_sound = self.load_sound("game_over.ogg")

    # ------------------------------------------------------------- helpers
    def add_backsplash(self):
        left, top, right, bottom = BACKSPLASH
        size = ((right - left) * FIELD_SCALE, BACKSPLASH_HEIGHT * FIELD_SCALE, (bottom - top) * FIELD_DEPTH_SCALE)
        path = box(f"grill_master_backsplash_{right - left}x{bottom - top}x{BACKSPLASH_HEIGHT}", size,
                   BACKSPLASH_COLOR, metallic=0.5, roughness=0.45)
        self.move_model(self.add_model(path, right - left, True), (left + right) / 2.0, (top + bottom) / 2.0)

    def make_patty(self, kind, top):
        return self.add_model(TOPS[top], PATTY_WIDTHS[kind], True)

    def spot_screen(self, spot, lift):
        x, y = SPOT_SPOTS[spot]
        return self.to_screen(x, y, lift)

    def add_float(self, text, x, y, color):
        self.floats.append([text, x, y, color, FLOAT_TIME])

    def float_at_spot(self, spot, text, color):
        x, y = self.spot_screen(spot, GRILL_SURFACE + 40)
        self.add_float(text, x, y, color)

    def take_off_spot(self, spot, life):
        """The patty on this spot leaves it: it becomes a flying one the spot no longer owns."""
        look = self.looks[spot]
        self.looks[spot] = None
        x, y = SPOT_SPOTS[spot]
        flying = FlyingPatty(look.model, x, y, GRILL_SURFACE, life)
        self.flying.append(flying)
        return flying

    # ------------------------------------------------- the backend tells it
    def start_level(self):
        self.particles.clear()
        for look in self.looks:
            if look != None:
                self.remove_model(look.model)
        self.looks = [None] * len(SPOT_SPOTS)
        for flying in self.flying:
            self.remove_model(flying.model)
        self.flying = []
        for burger in self.burgers:
            for part in burger.parts:
                self.remove_model(part.model)
        self.burgers = []
        if self.waiting_bun == None:
            self.new_bun()
        self.plate_free_at = 0
        self.floats = []

    def patty_dropped(self, spot):
        patty = self.game.get_spots()[spot]
        self.looks[spot] = PattyLook(self.make_patty(patty.get_kind(), "raw"), patty.get_kind(), "raw")

    def patty_flipped(self, spot, patty, rating):
        look = self.looks[spot]
        look.flip_clock = FLIP_TIME
        look.next_top = patty.get_top()
        text, color = RATING_TEXT[rating]
        self.float_at_spot(spot, text, color)
        self.play(self.flip_sound)
        if rating == "perfect":
            self.play(self.perfect_sound)

    def patty_served(self, spot, patty, rating):
        """It's flipped up off the grill and turns over once as it arcs onto the bun on the plate. If another
        patty is about to land there, this one takes a higher, slower arc so they land one after the other."""
        flight = max(SERVE_TIME, self.plate_free_at - self.clock)
        self.plate_free_at = self.clock + flight + SERVE_GAP
        flying = self.take_off_spot(spot, flight)
        flying.x_speed = (PLATE[0] - flying.x) / flight
        flying.y_speed = (PLATE[1] - flying.y) / flight
        flying.lift_speed = (self.bun_top - GRILL_SURFACE) / flight + GRAVITY * (flight - 1) / 2.0
        flying.spin_speed = 360.0 / flight
        flying.serve = rating
        text, color = RATING_TEXT[rating]
        self.float_at_spot(spot, text, color)
        self.play(self.flip_sound)
        if rating == "perfect":
            self.play(self.perfect_sound)

    def land_on_plate(self, flying):
        """The patty lands on the bun with a little bounce, the toppings its serve earned drop on one by one,
        then the top bun, and a fresh bun is put out on the plate."""
        # A burger still sitting on the plate is shoved along to make room
        for burger in self.burgers:
            if burger.wait > 0:
                burger.wait = 0
                burger.speed = PUSH_SPEED
        if self.waiting_bun == None:
            self.new_bun()
            self.bun_lift = self.plate_top
        bun = BurgerPart(self.waiting_bun, self.plate_top, self.plate_top)
        bun.landed = True
        patty = BurgerPart(flying.model, self.bun_top, self.bun_top)
        patty.speed = 4.0
        parts = [bun, patty]
        stack_top = self.bun_top + self.get_model_height(flying.model) * STACK_OVERLAP
        layers = TOPPINGS[flying.serve] + [(TOP_BUN_MODEL, BUN_WIDTH)]
        for index, (path, width) in enumerate(layers):
            model = self.add_model(path, width, True)
            parts.append(BurgerPart(model, stack_top, stack_top + STACK_DROP, (index + 1) * STACK_DELAY))
            stack_top += self.get_model_height(model) * STACK_OVERLAP
        self.burgers.append(ServedBurger(parts, PLATE[0], PLATE[1], len(layers) * STACK_DELAY + BURGER_WAIT))
        self.waiting_bun = None
        self.bun_timer = BUN_RESPAWN
        self.particles.emit(PLATE[0], PLATE[1], 10, 1.5, 18, 3, STEAM, self.bun_top + 10)
        self.play(self.serve_sound)

    def new_bun(self):
        """A bottom bun drops onto the empty plate."""
        self.waiting_bun = self.add_model(BUN_MODEL, BUN_WIDTH, True)
        self.bun_lift = self.plate_top + STACK_DROP
        self.bun_speed = 0.0

    def patty_burnt(self, spot, patty):
        """It turns black and smokes for a moment where it is."""
        look = self.looks[spot]
        self.remove_model(look.model)
        look.model = self.make_patty(look.kind, "burnt")
        flying = self.take_off_spot(spot, BURNT_TIME)
        flying.smoking = True
        x, y = SPOT_SPOTS[spot]
        self.particles.emit(x, y, 30, 2.5, 40, 6, SMOKE, GRILL_SURFACE + 10)
        self.float_at_spot(spot, "Burnt!", RED)
        self.play(self.burnt_sound)

    def patty_ruined(self, spot, patty):
        """Flipped while still raw: it's tossed off the back of the grill."""
        flying = self.take_off_spot(spot, TOSS_TIME)
        flying.y_speed = -5.0
        flying.lift_speed = 14.0
        flying.spin_speed = random.choice((-1.0, 1.0)) * 15.0
        self.float_at_spot(spot, "Too early!", RED)
        self.play(self.too_early_sound)

    def flare_up(self, spot):
        x, y = SPOT_SPOTS[spot]
        self.particles.emit(x, y, 30, 3, 30, 6, random.choice(FLAMES), GRILL_SURFACE)
        self.play(self.flare_sound)

    def level_clear(self):
        self.particles.clear()
        self.stop_flare_sound()
        self.play(self.level_sound)

    def stop_flare_sound(self):
        if self.flare_sound != None:
            self.flare_sound.fadeout(300)

    def finish(self, won):
        self.stop_flare_sound()
        if won:
            self.play(self.win_sound)
        else:
            self.play(self.lose_sound)

    # ---------------------------------------------------------- motion
    def update(self):
        super().update()
        self.clock += 1
        for floating in self.floats:
            floating[2] -= 0.7
            floating[4] -= 1
        self.floats = [floating for floating in self.floats if floating[4] > 0]
        for spot in range(len(SPOT_SPOTS)):
            if self.looks[spot] != None:
                self.move_look(spot, self.looks[spot])
        self.move_flying()
        self.move_burgers()
        self.move_waiting_bun()
        self.grill_effects()
        # The fire sound is longer than a flare-up, so it fades out once the last flames die down
        flaring = False
        for spot in range(len(SPOT_SPOTS)):
            if self.game.is_flaring(spot):
                flaring = True
        if not flaring and self.flare_sound != None and self.flare_sound.get_num_channels() > 0:
            self.stop_flare_sound()

    def move_look(self, spot, look):
        """Drop onto the grill, or flip over: up, turning, and the cooked side comes up halfway through."""
        x, y = SPOT_SPOTS[spot]
        if look.lift > GRILL_SURFACE:
            look.lift = max(GRILL_SURFACE, look.lift - DROP_SPEED)
            if look.lift == GRILL_SURFACE:
                self.particles.emit(x, y, 10, 1.5, 15, 3, STEAM, GRILL_SURFACE)
                self.play(self.drop_sound)
        tilt = 0.0
        hop = 0.0
        if look.flip_clock > 0:
            look.flip_clock -= 1
            done = 1.0 - look.flip_clock / FLIP_TIME
            hop = math.sin(done * math.pi) * FLIP_HOP
            if done < 0.5:
                tilt = done * 180.0
            else:
                if look.top != look.next_top:
                    self.remove_model(look.model)
                    look.model = self.make_patty(look.kind, look.next_top)
                    look.top = look.next_top
                tilt = (done - 1.0) * 180.0
        self.move_model(look.model, x, y, 0.0, tilt, look.lift + hop)

    def move_flying(self):
        still_flying = []
        for flying in self.flying:
            flying.life -= 1
            flying.x += flying.x_speed
            flying.y += flying.y_speed
            flying.lift += flying.lift_speed
            if flying.x_speed != 0.0 or flying.lift_speed != 0.0:
                flying.lift_speed -= GRAVITY
            flying.spin += flying.spin_speed
            if flying.smoking and flying.life % 4 == 0:
                self.particles.emit(flying.x, flying.y, 2, 1.0, 35, 5, SMOKE, flying.lift + 10)
            if flying.life <= 0:
                if flying.serve != "":
                    self.land_on_plate(flying)
                else:
                    self.remove_model(flying.model)
                continue
            self.move_model(flying.model, flying.x, flying.y, 0.0, flying.spin, flying.lift)
            still_flying.append(flying)
        self.flying = still_flying

    def move_burgers(self):
        """Each layer falls into place and bounces; once it's all together the burger is lifted and carried off."""
        still_here = []
        for burger in self.burgers:
            if burger.wait > 0:
                burger.wait -= 1
                if burger.wait == 0:
                    self.particles.emit(burger.x, burger.y, 18, 2.2, 24, 4, GOLD, self.bun_top + 30)
            else:
                burger.speed += BURGER_PICKUP
                burger.x += burger.speed
                burger.rise += 1.5
            for part in burger.parts:
                if part.delay > 0:
                    part.delay -= 1
                    self.move_model(part.model, burger.x, burger.y, 0.0, 0.0, HIDDEN)
                    continue
                if not part.landed:
                    part.speed -= GRAVITY
                    part.lift += part.speed
                    if part.lift <= part.target:
                        part.lift = part.target
                        if part.speed < -4.0:
                            part.speed = -part.speed * 0.3          # one small bounce
                        else:
                            part.landed = True
                self.move_model(part.model, burger.x, burger.y, 0.0, 0.0, part.lift + burger.rise)
            if burger.x > GAME_WIDTH + 150:
                for part in burger.parts:
                    self.remove_model(part.model)
            else:
                still_here.append(burger)
        self.burgers = still_here

    def move_waiting_bun(self):
        """A new bun is put out a moment after the last burger left the plate, and drops into place."""
        if self.waiting_bun == None:
            if self.bun_timer > 0:
                self.bun_timer -= 1
                if self.bun_timer == 0:
                    self.new_bun()
            return
        if self.bun_lift > self.plate_top:
            self.bun_speed -= GRAVITY
            self.bun_lift = max(self.plate_top, self.bun_lift + self.bun_speed)
        self.move_model(self.waiting_bun, PLATE[0], PLATE[1], 0.0, 0.0, self.bun_lift)

    def grill_effects(self):
        """Steam off every patty, sparks of sizzle while one is golden, smoke as it starts to burn, and flames
        over a flare-up."""
        if self.game.get_state() != "playing":
            return
        for spot, patty in enumerate(self.game.get_spots()):
            x, y = SPOT_SPOTS[spot]
            if self.game.is_flaring(spot) and self.clock % 2 == 0:
                self.particles.emit(x + random.uniform(-30, 30), y, 2, 1.5, 22, 5, random.choice(FLAMES),
                                    GRILL_SURFACE)
            if patty == None or self.clock % 6 != spot % 6:
                continue
            progress = patty.get_progress()
            if progress >= patty.get_perfect_end():
                self.particles.emit(x, y, 3, 1.0, 35, 5, SMOKE, GRILL_SURFACE + 10)
            elif progress >= patty.get_golden_start():
                self.particles.emit(x, y, 4, 2.0, 14, 3, SIZZLE, GRILL_SURFACE + 5)
            else:
                self.particles.emit(x, y, 1, 0.5, 30, 4, STEAM, GRILL_SURFACE + 10)

    # ------------------------------------------------------------ 2D layer
    def draw(self, surface):
        super().draw(surface)
        game = self.game
        middle = GAME_WIDTH // 2
        for spot in range(len(SPOT_SPOTS)):
            self.draw_spot(surface, spot)
        for text, x, y, color, time_left in self.floats:
            self.draw_text(surface, text, self.font, color, x, y)

        self.draw_text(surface, f"Score: {game.get_score()}", self.font, WHITE, 20, 15, centered=False)
        level = game.get_level()
        self.draw_text(surface, level.get_name(), self.font, WHITE, middle, 25)
        self.draw_text(surface, f"Served {game.get_served()} / {level.get_target()}", self.small_font, GOLD, middle,
                       55)
        self.draw_strikes(surface)

        state = game.get_state()
        if state == "intro":
            self.draw_intro(surface)
        elif state == "level_clear":
            self.draw_panel(surface, 230, 230, 500, 70)
            self.draw_text(surface, game.get_message(), self.big_font, GOLD, middle, 265)
        elif state == "game_over" or state == "won":
            self.draw_panel(surface, 180, 190, 600, 230)
            self.draw_text(surface, game.get_message(), self.font, GOLD, middle, 225)
            self.draw_text(surface, f"Score: {game.get_score()}", self.font, WHITE, middle, 275)
            self.draw_text(surface, "Press Space to go back", self.font, WHITE, middle, 320)
            if state == "won" and game.get_prize() != "":
                self.draw_text(surface, f"You won a discount: {game.get_prize()}!", self.font, GOLD, middle, 375)

    def draw_panel(self, surface, x, y, width, height, color=PANEL):
        panel = pygame.Surface((width, height), pygame.SRCALPHA)
        panel.fill(color)
        surface.blit(panel, (x, y))

    def draw_spot(self, surface, spot):
        """The spot's key, what tapping it will do, and the patty's timing bar: raw, close, good, perfect,
        good, then it burns at the end."""
        patty = self.game.get_spots()[spot]
        key_x, key_y = self.spot_screen(spot, GRILL_SURFACE)
        key_y -= 44
        self.draw_panel(surface, int(key_x) - 15, int(key_y) - 15, 30, 30, KEY_BOX)
        self.draw_text(surface, SPOT_KEYS[spot], self.small_font, WHITE, key_x, key_y)
        if patty == None:
            return
        progress = patty.get_progress()
        golden = progress >= patty.get_golden_start()
        action = "flip"
        if patty.is_flipped():
            action = "serve"
        color = GREY
        if golden:
            color = PERFECT_COLOR
        self.draw_text(surface, action, self.small_font, color, key_x + 42, key_y)

        x, y = SPOT_SPOTS[spot]
        bar_x, bar_y = self.to_screen(x, y + 46, GRILL_SURFACE)
        left = int(bar_x - BAR_WIDTH / 2)
        top = int(bar_y)
        zones = [
            (0.0, patty.get_close_start(), RAW_COLOR),
            (patty.get_close_start(), patty.get_golden_start(), CLOSE_COLOR),
            (patty.get_golden_start(), patty.get_perfect_start(), GOOD_COLOR),
            (patty.get_perfect_start(), patty.get_perfect_end(), PERFECT_COLOR),
            (patty.get_perfect_end(), 1.0, GOOD_COLOR),
        ]
        for start, end, zone_color in zones:
            zone_left = left + int(BAR_WIDTH * start)
            zone_right = left + int(BAR_WIDTH * end)
            pygame.draw.rect(surface, zone_color, (zone_left, top, zone_right - zone_left, BAR_HEIGHT))
        pygame.draw.rect(surface, WHITE, (left - 1, top - 1, BAR_WIDTH + 2, BAR_HEIGHT + 2), 1)
        needle = left + int(BAR_WIDTH * min(progress, 1.0))
        pygame.draw.rect(surface, (20, 20, 20), (needle - 2, top - 4, 5, BAR_HEIGHT + 8))
        pygame.draw.rect(surface, WHITE, (needle - 1, top - 3, 3, BAR_HEIGHT + 6))

    def draw_strikes(self, surface):
        game = self.game
        self.draw_text_right(surface, "Strikes", self.small_font, WHITE, 15)
        for i in range(game.get_max_strikes()):
            x = GAME_WIDTH - 20 - (game.get_max_strikes() - i) * 30
            color = GREY
            if i < game.get_strikes():
                color = RED
            pygame.draw.rect(surface, color, (x, 42, 24, 24), border_radius=4)

    def draw_intro(self, surface):
        """The first shift explains how to play, with an example of the timing bar; later shifts just say
        what's new."""
        game = self.game
        middle = GAME_WIDTH // 2
        level = game.get_level()
        if game.get_level_number() > 0:
            self.draw_panel(surface, 60, 150, GAME_WIDTH - 120, 190, INTRO_PANEL)
            self.draw_text(surface, f"Shift {game.get_level_number() + 1} of {game.get_level_count()}", self.font,
                           WHITE, middle, 180)
            self.draw_text(surface, level.get_name(), self.big_font, GOLD, middle, 222)
            self.draw_text(surface, level.get_tip(), self.small_font, WHITE, middle, 266)
            self.draw_text(surface, "Press Space to start", self.font, GOLD, middle, 312)
            return

        self.draw_panel(surface, 60, 110, GAME_WIDTH - 120, 300, INTRO_PANEL)
        self.draw_text(surface, f"Shift 1 of {game.get_level_count()}:  {level.get_name()}", self.font, GOLD,
                       middle, 140)
        self.draw_text(surface, "Press a patty's key (Q W E / A S D) when its bar hits green to flip it, then again "
                       "to serve", self.small_font, WHITE, middle, 182)
        self.draw_example_bar(surface, middle, 228)
        self.draw_text(surface, "Burn one or press too early and it's a strike. Three strikes and you're out",
                       self.small_font, RED, middle, 302)
        self.draw_text(surface, level.get_tip(), self.small_font, WHITE, middle, 330)
        self.draw_text(surface, "Press Space to start", self.font, GOLD, middle, 378)

    def draw_example_bar(self, surface, x, y):
        """A big timing bar with each part labelled, for the first shift's instructions."""
        width = 560
        height = 18
        left = x - width // 2
        zones = [
            (0.0, 0.45, RAW_COLOR, "raw"),
            (0.45, 0.55, CLOSE_COLOR, "close"),
            (0.55, 0.68, GOOD_COLOR, "good"),
            (0.68, 0.84, PERFECT_COLOR, "perfect"),
            (0.84, 1.0, GOOD_COLOR, "good"),
        ]
        for start, end, color, label in zones:
            zone_left = left + int(width * start)
            zone_width = int(width * end) - int(width * start)
            pygame.draw.rect(surface, color, (zone_left, y, zone_width, height))
            if label != "":
                self.draw_text(surface, label, self.small_font, color, zone_left + zone_width // 2, y + height + 16)
        pygame.draw.rect(surface, WHITE, (left - 1, y - 1, width + 2, height + 2), 1)
        self.draw_text(surface, "burnt!", self.small_font, GREY, left + width + 40, y + height // 2)
        needle = left + int(width * 0.76)
        pygame.draw.rect(surface, (20, 20, 20), (needle - 2, y - 5, 5, height + 10))
        pygame.draw.rect(surface, WHITE, (needle - 1, y - 4, 3, height + 8))
        self.draw_text(surface, "press here!", self.small_font, PERFECT_COLOR, needle, y - 20)
