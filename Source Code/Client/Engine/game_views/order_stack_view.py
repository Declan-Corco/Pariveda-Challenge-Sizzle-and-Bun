"""Order Stack's frontend: the plate, the burger layers and toppings as 3D models, the falling and tumbling, the
stack's sway, the plate sliding in, swaying and leaving, particles, sounds, the order ticket and messages.

The backend (Client/games/order_stack/order_stack.py) decides everything that matters to the rules - which
ingredient is sliding and where, whether a drop lands, the score - and tells this view what happened. The one
thing the backend asks back is where the top of the stack is right now (get_top_x) and where the bottom bun's
middle line is at that height (get_base_x), because the stack sways and
the plate moves, and whether the falling piece has reached it yet (has_landed).
"""

import math
import random

import pygame

from .game_view import GameView

BURGER_FOLDER = "Assets/Models/Burger/"
TOPPINGS_FOLDER = "Assets/Models/Toppings/"
PLATE_MODEL = "Assets/Models/Kitchen/Plate.glb"
KETCHUP_MODEL = "Assets/Models/Kitchen/Ketchup.glb"
MUSTARD_MODEL = "Assets/Models/Kitchen/Mustard.glb"

# name -> (label on the ticket, model, colour of its crumbs)
INGREDIENTS = {
    "bottom_bun": ("Bottom Bun", BURGER_FOLDER + "BottomBun.glb", (235, 170, 80)),
    "patty": ("Patty", BURGER_FOLDER + "Patty.glb", (120, 60, 35)),
    "cheese": ("Cheese", BURGER_FOLDER + "Cheese.glb", (250, 205, 70)),
    "lettuce": ("Lettuce", TOPPINGS_FOLDER + "Lettuce.glb", (120, 200, 70)),
    "tomato": ("Tomato", TOPPINGS_FOLDER + "Tomato.glb", (220, 50, 40)),
    "pickles": ("Pickles", TOPPINGS_FOLDER + "Pickles.glb", (140, 170, 60)),
    "top_bun": ("Top Bun", BURGER_FOLDER + "TopBun.glb", (235, 170, 80)),
}

WHITE = (255, 255, 255)
GOLD = (255, 210, 70)
RED = (230, 60, 50)
GREEN = (90, 200, 90)
PAPER = (250, 246, 232)
INK = (50, 40, 30)
FADED_INK = (170, 160, 145)
HIGHLIGHT = (255, 222, 130)
CONFETTI = [(255, 90, 80), (255, 210, 70), (110, 200, 255), (130, 220, 110)]

# Layout, in game pixels
PLATE_Y = 300                   # how far into the field the plate sits
PLATE_SURFACE = 3               # how high the plate's flat middle is
PLATE_SWAY = 90                 # how far a moving plate slides either way
PLATE_START_SHIFT = -600        # a new order's plate slides in from this far left
HOVER_GAP = 90                  # how far above the stack the next ingredient slides
BOTTLE_WIDTH = 60
BOTTLE_GAP = 340
# The bottles stand this far behind the plate, out of the way of it sliding in and out
BOTTLE_BACK = 150
CAMERA_ANGLE = 28               # degrees down: low, so the stack is seen from the side

# Motion, per update (60 a second)
GRAVITY = 0.6
PLATE_EASE = 0.9                # the arriving plate covers 10% of the distance left each update
SERVE_SPEED = 9
SINK_DEPTH = -80                # flung food is dropped once it falls this far through the counter

# The whole stack rocks from side to side like one solid tower, tipping on the plate. It rocks further the
# more crooked and taller it is; every sloppy drop shakes it, and the shake settles. Angles are in degrees
WOBBLE_SPEED = 0.08             # radians of the rocking per update
WOBBLE_PER_LEAN = 0.1           # per pixel the stack leans
WOBBLE_PER_LAYER = 0.3
WOBBLE_KICK = 0.06              # per pixel a sloppy drop missed the middle by
WOBBLE_SETTLE = 0.97
MAX_WOBBLE = 7

# The dotted guide above the stack that shows where a perfect drop lands
GUIDE_STEP = 14                 # pixels between dots
GUIDE_COLOR = (255, 255, 255)

POPUP_TIME = 50


class Food:
    """One piece of food as the view sees it: a model, where it is and how it's tumbling."""

    def __init__(self, name, model, lift, offset=0.0):
        self.name = name
        self.model = model
        self.x = 0.0
        self.lift = lift
        self.offset = offset            # from the middle of the plate, once it's on the stack
        self.spin = random.uniform(0.0, 360.0)
        self.tilt = 0.0
        self.x_speed = self.lift_speed = self.spin_speed = self.tilt_speed = 0.0

    def throw(self, x_speed, lift_speed):
        self.x_speed, self.lift_speed = x_speed, lift_speed
        self.spin_speed = random.uniform(-8.0, 8.0)
        self.tilt_speed = random.choice((-1.0, 1.0)) * random.uniform(4.0, 10.0)

    def fly(self):
        self.x += self.x_speed
        self.lift += self.lift_speed
        self.lift_speed -= GRAVITY
        self.spin += self.spin_speed
        self.tilt += self.tilt_speed


class OrderStackView(GameView):
    def __init__(self, game, screen, folder):
        super().__init__(game, screen, folder)
        self.big_font = pygame.font.Font(None, 60)
        self.font = pygame.font.Font(None, 38)
        self.small_font = pygame.font.Font(None, 26)
        self.load_sounds()

        self.plate_centre = (game.get_slide_left() + game.get_slide_right()) / 2.0
        screen.add_background(self.file("background.jpg"), 3)
        screen.set_camera_angle(CAMERA_ANGLE)
        self.heights = self.measure_ingredients()
        ketchup = self.add_model(KETCHUP_MODEL, BOTTLE_WIDTH, True)
        self.move_model(ketchup, self.plate_centre - BOTTLE_GAP, PLATE_Y - BOTTLE_BACK)
        mustard = self.add_model(MUSTARD_MODEL, BOTTLE_WIDTH, True)
        self.move_model(mustard, self.plate_centre + BOTTLE_GAP, PLATE_Y - BOTTLE_BACK - 15)
        self.plate = self.add_model(PLATE_MODEL, game.get_plate_width(), True)

        self.stack = []
        self.piece = None
        self.flying = []
        self.stack_top = PLATE_SURFACE
        self.falling = False
        self.landed = False
        self.plate_x = self.plate_centre
        self.plate_shift = 0.0
        self.plate_clock = 0
        self.wobble = 0.0
        self.wobble_kick = 0.0
        self.wobble_clock = 0.0
        self.popup = ""
        self.popup_timer = 0

    def load_sounds(self):
        self.drop_sound = self.load_sound("drop.ogg")
        self.plop_sound = self.load_sound("plop.ogg")
        self.splat_sound = self.load_sound("splat.ogg")
        self.topple_sound = self.load_sound("topple.ogg")
        self.wrong_sound = self.load_sound("wrong.ogg")
        self.order_up_sound = self.load_sound("order_up.ogg")
        self.tick_sound = self.load_sound("tick.ogg")
        self.win_sound = self.load_sound("win.ogg")
        self.lose_sound = self.load_sound("game_over.ogg")
        # A perfect drop dings, a note higher for every perfect in a row
        self.perfect_sounds = [self.load_sound(f"perfect_{number}.wav") for number in range(1, 7)]

    def measure_ingredients(self):
        """How tall each ingredient's model is at its size in the game, in pixels."""
        heights = {}
        for name, (_label, path, _color) in INGREDIENTS.items():
            model = self.add_model(path, self.game.get_ingredient_width(name), True)
            heights[name] = self.screen.get_model_height(model)
            self.remove_model(model)
        return heights

    def new_model(self, name):
        return self.add_model(INGREDIENTS[name][1], self.game.get_ingredient_width(name), True)

    # ------------------------------------------------- the backend tells it
    def start_order(self):
        """A new ticket: frame the camera on the finished burger and slide an empty plate in from the side."""
        recipe = self.game.get_order().get_recipe()
        height = PLATE_SURFACE + HOVER_GAP + sum(self.heights[name] for name in recipe)
        height += max(self.heights[name] for name in recipe)
        self.screen.set_camera_bounds(self.game.get_slide_left() - 80, PLATE_Y - 90,
                                      self.game.get_slide_right() + 80, PLATE_Y + 90, height)
        self.plate_shift = PLATE_START_SHIFT

    def clear_stack(self):
        """Start the order again on an empty plate."""
        for food in self.stack:
            self.remove_model(food.model)
        self.stack = []
        self.stack_top = PLATE_SURFACE
        self.plate_clock = 0
        self.wobble = self.wobble_kick = self.wobble_clock = 0.0

    def new_piece(self, name):
        self.plate_shift = 0.0
        self.piece = Food(name, self.new_model(name), self.stack_top + HOVER_GAP)
        self.falling = self.landed = False

    def swap_piece(self, name):
        self.remove_model(self.piece.model)
        self.piece.model = self.new_model(name)
        self.piece.name = name

    def drop_piece(self):
        self.falling = True
        self.piece.lift_speed = 0.0
        self.play(self.drop_sound)

    def has_landed(self):
        """True once the dropped piece has fallen onto the top of the stack."""
        return self.landed

    def get_top_x(self):
        """Where the middle of the top of the stack (or the empty plate) is right now, swaying and all."""
        if not self.stack:
            return self.plate_x
        x, _lift = self.tipped(self.stack[-1].offset, self.stack_top)
        return x

    def get_base_x(self):
        """Where the bottom bun's middle is, carried straight up to the top of the stack (swaying and all): the line
        a straight burger is built along. The plate's middle before the bottom bun is down."""
        if not self.stack:
            return self.plate_x
        x, _lift = self.tipped(self.stack[0].offset, self.stack_top)
        return x

    def land_piece(self, offset, perfect):
        """The piece stays on the stack, `offset` pixels from the middle of the plate."""
        below = self.stack[-1].offset if self.stack else 0.0
        food = self.piece
        self.piece = None
        food.offset = offset
        food.lift = self.stack_top
        self.stack.append(food)
        self.stack_top += self.heights[food.name]
        if perfect:
            self.wobble_kick *= 0.5             # a perfect drop steadies the stack
            combo = self.game.get_combo()
            self.play(self.perfect_sounds[min(combo, len(self.perfect_sounds)) - 1])
            self.show_popup("Perfect!" if combo < 2 else f"Perfect x{combo}!")
            self.particles.emit(self.plate_x, PLATE_Y, 24, 3, 30, 4, GOLD, self.stack_top)
        else:
            self.wobble_kick += abs(offset - below) * WOBBLE_KICK
            self.play(self.plop_sound)

    def wrong_ingredient(self):
        self.throw(self.piece, random.choice((-1, 1)), 6)
        self.piece = None
        self.play(self.wrong_sound)
        self.show_popup("Wrong ingredient!")

    def drop_off(self, distance):
        """The piece missed the stack by `distance` pixels (negative: to the left) and falls off that side."""
        self.throw(self.piece, 1 if distance > 0 else -1, 2)
        self.piece = None
        self.play(self.splat_sound)
        self.show_popup("Dropped it!")

    def topple(self):
        """The whole stack falls over the way it was leaning."""
        direction = -1 if self.game.get_lean() < 0 else 1
        for index, food in enumerate(self.stack):
            food.x, food.lift = self.tipped(food.offset, food.lift)
            self.throw(food, direction, 1 + index * 0.4)
        self.stack = []
        if self.piece is not None:
            self.throw(self.piece, direction, 2)
            self.piece = None
        self.play(self.topple_sound)

    def clock_tick(self):
        self.play(self.tick_sound)

    def serve(self):
        for color in CONFETTI:
            self.particles.emit(self.plate_x, PLATE_Y, 15, 4, 45, 5, color, self.stack_top)
        self.play(self.order_up_sound)

    def finish(self, won):
        self.play(self.win_sound if won else self.lose_sound)

    # ---------------------------------------------------------- motion
    def throw(self, food, direction, hop):
        """Fling food off the stack, crumbs and all."""
        food.throw(direction * random.uniform(2.5, 4.5), random.uniform(hop, hop + 2))
        self.flying.append(food)
        self.particles.emit(food.x, PLATE_Y, 18, 3, 28, 4, INGREDIENTS[food.name][2], food.lift)

    def lean_angle(self):
        """How far the whole stack is tipped right now, in degrees (positive tips it to the right)."""
        return self.wobble * math.sin(self.wobble_clock)

    def tipped(self, offset, height):
        """Where a point of the stack `offset` pixels across from the middle of the plate and `height` pixels up
        is once the stack has tipped by lean_angle(), pivoting on the plate like one solid tower. Returns
        (x, lift)."""
        angle = math.radians(self.lean_angle())
        up = height - PLATE_SURFACE
        x = self.plate_x + offset * math.cos(angle) + up * math.sin(angle)
        lift = PLATE_SURFACE - offset * math.sin(angle) + up * math.cos(angle)
        return x, lift

    def update(self):
        super().update()
        if self.popup_timer > 0:
            self.popup_timer -= 1
        state = self.game.get_state()
        playing = state == "sliding" or state == "falling"

        # The plate: eases in for a new order, sways on later orders while you play, slides away when served
        if state == "ready":
            self.plate_shift *= PLATE_EASE
        elif state == "served":
            self.plate_shift += SERVE_SPEED
        if playing:
            self.plate_clock += 1
        sway = PLATE_SWAY * math.sin(self.plate_clock / 60.0 * self.game.get_order().get_plate_speed())
        self.plate_x = self.plate_centre + sway + self.plate_shift

        if playing:
            self.wobble_clock += WOBBLE_SPEED
            self.wobble_kick *= WOBBLE_SETTLE
            wobble = abs(self.game.get_lean()) * WOBBLE_PER_LEAN + len(self.stack) * WOBBLE_PER_LAYER
            self.wobble = min(wobble + self.wobble_kick, MAX_WOBBLE)

        if self.piece is not None:
            self.piece.x = self.game.get_piece_x()
        if self.falling and self.piece is not None:
            self.piece.lift_speed += GRAVITY
            self.piece.lift -= self.piece.lift_speed
            if self.piece.lift <= self.stack_top:
                self.piece.lift = self.stack_top
                self.falling = False
                self.landed = True

        for food in self.flying:
            food.fly()
        for food in [food for food in self.flying if food.lift < SINK_DEPTH]:
            self.remove_model(food.model)
            self.flying.remove(food)
        self.place_models()

    def place_models(self):
        self.move_model(self.plate, self.plate_x, PLATE_Y)
        # Every layer tips by the same angle about the plate, so the stack rocks as one piece
        roll = self.lean_angle()
        for food in self.stack:
            x, lift = self.tipped(food.offset, food.lift)
            self.move_model(food.model, x, PLATE_Y, food.spin, 0.0, lift, roll)
        if self.piece is not None:
            self.move_model(self.piece.model, self.piece.x, PLATE_Y, self.piece.spin, 0.0, self.piece.lift)
        for food in self.flying:
            self.move_model(food.model, food.x, PLATE_Y, food.spin, food.tilt, food.lift)

    def show_popup(self, text):
        self.popup = text
        self.popup_timer = POPUP_TIME

    # ------------------------------------------------------------ 2D layer
    def draw(self, surface):
        super().draw(surface)
        self.draw_perfect_guide(surface)
        self.draw_ticket(surface)
        self.draw_score(surface)
        self.draw_popup(surface)
        self.draw_message(surface)

    def draw_perfect_guide(self, surface):
        """A column of dots rising from the top of the stack, in line with the middle of the bottom bun, up to the
        sliding ingredient: drop it when it's lined up with them. They turn gold while a drop would be perfect."""
        if self.game.get_state() != "sliding" or self.piece is None:
            return
        target = self.get_base_x()
        color = GUIDE_COLOR
        if abs(self.piece.x - target) <= self.game.get_perfect_distance():
            color = GOLD
        lift = self.stack_top + GUIDE_STEP
        while lift < self.piece.lift - 4:
            x, y = self.to_screen(target, PLATE_Y, lift)
            pygame.draw.circle(surface, color, (int(x), int(y)), 3)
            lift += GUIDE_STEP

    def draw_ticket(self, surface):
        """The order ticket reads from the top bun down, like the finished burger: done ingredients crossed off,
        the next one highlighted, and the customer's patience running down along the bottom."""
        order = self.game.get_order()
        recipe = order.get_recipe()
        done = self.game.get_stack_size()
        row_height = 22
        pygame.draw.rect(surface, PAPER, (16, 16, 250, 70 + len(recipe) * row_height), border_radius=4)
        title = f"#{self.game.get_order_number() + 1} {order.get_name()}"
        surface.blit(self.small_font.render(title, True, INK), (28, 26))
        pygame.draw.line(surface, INK, (28, 48), (254, 48), 1)

        y = 56
        for index in reversed(range(len(recipe))):
            label = INGREDIENTS[recipe[index]][0]
            if index < done:
                words = self.small_font.render(label, True, FADED_INK)
                surface.blit(words, (40, y))
                pygame.draw.line(surface, FADED_INK, (38, y + 8), (44 + words.get_width(), y + 8), 2)
            elif index == done:
                pygame.draw.rect(surface, HIGHLIGHT, (24, y - 2, 234, row_height))
                surface.blit(self.small_font.render("> " + label, True, INK), (28, y))
            else:
                surface.blit(self.small_font.render(label, True, INK), (40, y))
            y += row_height

        fraction = max(0.0, self.game.get_patience() / (order.get_patience() * 60))
        color = RED if fraction < 0.25 else GOLD if fraction < 0.5 else GREEN
        pygame.draw.rect(surface, FADED_INK, (28, y + 4, 226, 8))
        pygame.draw.rect(surface, color, (28, y + 4, int(226 * fraction), 8))

    def draw_score(self, surface):
        self.draw_text_right(surface, f"Score: {self.game.get_score()}", self.font, WHITE, 18)
        for number in range(self.game.get_start_hearts()):
            color = RED if number < self.game.get_hearts() else FADED_INK
            self.draw_heart(surface, surface.get_width() - 36 - number * 34, 70, color)
        if self.game.get_combo() > 1:
            self.draw_text(surface, f"Combo x{self.game.get_combo()}", self.font, GOLD, surface.get_width() // 2, 30)

    @staticmethod
    def draw_heart(surface, x, y, color):
        pygame.draw.circle(surface, color, (x - 6, y - 4), 7)
        pygame.draw.circle(surface, color, (x + 6, y - 4), 7)
        pygame.draw.polygon(surface, color, [(x - 13, y - 1), (x + 13, y - 1), (x, y + 13)])

    def draw_popup(self, surface):
        """Short messages like "Perfect!" float up off the top of the stack."""
        if self.popup_timer <= 0:
            return
        rise = POPUP_TIME - self.popup_timer
        x, y = self.to_screen(self.plate_x, PLATE_Y, self.stack_top + 60 + rise)
        self.draw_text(surface, self.popup, self.font, GOLD, x, y)

    def draw_message(self, surface):
        game = self.game
        state = game.get_state()
        middle = surface.get_width() // 2
        first_order = game.get_order_number() == 0
        if state == "ready":
            self.draw_text(surface, f"Order {game.get_order_number() + 1} of {game.get_order_count()}", self.font,
                           WHITE, middle, 200)
            self.draw_text(surface, game.get_order().get_name(), self.big_font, GOLD, middle, 245)
            if first_order:
                self.draw_text(surface, "Press Space to drop each ingredient onto the stack", self.small_font,
                               WHITE, middle, 290)
        elif state == "ruined":
            self.draw_text(surface, game.get_message(), self.big_font, RED, middle, 230)
        elif state == "served":
            self.draw_text(surface, game.get_message(), self.big_font, GOLD, middle, 230)
        elif state == "game_over" or state == "won":
            served = game.get_order_count() if state == "won" else game.get_order_number()
            self.draw_text(surface, game.get_message(), self.big_font, GOLD, middle, 210)
            self.draw_text(surface, f"Orders served: {served} of {game.get_order_count()}", self.font, WHITE,
                           middle, 260)
            self.draw_text(surface, f"Score: {game.get_score()}", self.font, WHITE, middle, 295)
            self.draw_text(surface, "Press Space to go back", self.small_font, WHITE, middle, 335)
            if state == "won" and game.get_prize() != "":
                self.draw_text(surface, f"You won a discount: {game.get_prize()}!", self.font, GOLD, middle, 380)
        elif first_order:
            self.draw_text(surface, "Space: drop", self.small_font, WHITE, middle, 515)
