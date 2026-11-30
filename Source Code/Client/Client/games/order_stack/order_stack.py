import os
import pygame
from game_views import OrderStackView
from games.games import Games
from games.order_stack.order import Order
from games.order_stack.slider import Slider
from games.order_stack.stack import Stack
from ui import GAME_WIDTH

GAME_FOLDER = os.path.dirname(__file__)
ORDER_FILE = os.path.join(GAME_FOLDER, "orders.txt")

# How wide each ingredient is, in pixels
INGREDIENT_WIDTHS = {
    "bottom_bun": 152,
    "patty": 135,
    "cheese": 134,
    "lettuce": 160,
    "tomato": 122,
    "pickles": 88,
    "top_bun": 136,
}

# Sizes and positions, in pixels
PLATE_WIDTH = 220
SLIDE_LEFT = GAME_WIDTH // 2 - 230
SLIDE_RIGHT = GAME_WIDTH // 2 + 230

# Speeds, in pixels per update
SPEED_PER_LAYER = 0.2

# Timers, in updates
READY_TIME = 110
RUINED_TIME = 100
SERVED_TIME = 100
WARNING_TIME = 300

# Rules
START_HEARTS = 3
PERFECT_DISTANCE = 6
# How far off the bottom bun a layer can land, 1 is the edge
LAND_REACH = 0.3
TOPPLE_LEAN = 34
LAYER_POINTS = 10
PERFECT_POINTS = 25
ORDER_POINTS = 100
SECOND_POINTS = 5


class Order_Stack(Games):
    def __init__(self):
        super().__init__("order_stack", "Order Stack")

    # Set everything up for a new game
    def start(self):
        self.__orders = self.load_orders()
        self.__stack = Stack()
        self.__slider = Slider(SLIDE_LEFT, SLIDE_RIGHT)
        self.__hearts = START_HEARTS
        self.__score = 0
        self.__message = ""
        self.__view = OrderStackView(self, self.get_screen(), GAME_FOLDER)
        self.start_order(0)

    # One order per line, harder further down
    def load_orders(self):
        orders = []
        with open(ORDER_FILE, "r") as file:
            for line in file:
                split = line.strip().split("#")
                if split[0] == "order":
                    recipe = split[7].split(",")
                    orders.append(Order(split[1], recipe, split[2], split[3], split[4], split[5], split[6]))
        return orders

    # A new ticket comes in
    def start_order(self, number):
        self.__order_number = number
        self.__order = self.__orders[number]
        self.__mistakes = 0
        self.__view.start_order()
        self.begin_attempt()

    # Start the order on an empty plate
    def begin_attempt(self):
        self.__stack.clear()
        self.__slider.reset()
        self.__combo = 0
        self.__patience = self.__order.get_patience() * 60
        self.__state = "ready"
        self.__timer = READY_TIME
        self.__view.clear_stack()

    # Everything that happens in one update
    def update(self):
        match self.__state:
            case "ready":
                self.__timer -= 1
                if self.__timer <= 0:
                    self.new_piece()
            case "sliding":
                self.slide_piece()
                self.count_patience()
            case "falling":
                self.count_patience()
                if self.__state == "falling" and self.__view.has_landed():
                    self.land()
            case "ruined":
                self.__timer -= 1
                if self.__timer <= 0:
                    self.begin_attempt()
            case "served":
                self.__timer -= 1
                if self.__timer <= 0:
                    self.next_order()
        self.__view.update()

    def key_down(self, key):
        if key != pygame.K_SPACE:
            return
        match self.__state:
            case "sliding":
                self.drop()
            case "game_over":
                self.end()
            case "won":
                self.end()

    def draw(self, screen):
        self.__view.draw(screen)

    def needed_ingredient(self):
        return self.__order.get_recipe()[self.__stack.get_size()]

    def pick_ingredient(self):
        return self.__slider.pick_ingredient(self.needed_ingredient(), self.__order.get_wrong_chance(),
                                             INGREDIENT_WIDTHS)

    # Faster the higher the stack
    def change_speed(self):
        speed = self.__order.get_speed() + self.__stack.get_size() * SPEED_PER_LAYER
        self.__slider.change_speed(speed, self.__order.get_jumpiness())

    # Slide in the next ingredient
    def new_piece(self):
        name = self.pick_ingredient()
        self.__slider.start(name)
        self.change_speed()
        self.__state = "sliding"
        self.__view.new_piece(name)

    # It can change speed or ingredient when it turns around
    def slide_piece(self):
        if self.__slider.slide():
            self.change_speed()
            name = self.pick_ingredient()
            piece = self.__slider.get_piece()
            if name != piece.get_name():
                piece.set_name(name)
                self.__view.swap_piece(name)

    def drop(self):
        self.__state = "falling"
        self.__view.drop_piece()

    # The piece lands on the stack
    def land(self):
        piece = self.__slider.get_piece()
        self.__slider.clear()
        if piece.get_name() != self.needed_ingredient():
            self.__view.wrong_ingredient()
            self.lose_heart()
            if self.__hearts > 0:
                self.new_piece()
            return

        # Distance from the top layer and from the bottom bun
        distance = piece.get_x() - self.__view.get_top_x()
        straightness = piece.get_x() - self.__view.get_base_x()
        on_top = abs(distance) <= self.top_width() / 2
        if not on_top or abs(straightness) > self.base_width() / 2 * LAND_REACH:
            self.__view.drop_off(distance)
            self.lose_heart()
            if self.__hearts > 0:
                self.new_piece()
            return

        # Perfect drops snap in line and build a combo
        perfect = abs(straightness) <= PERFECT_DISTANCE
        if perfect:
            self.__combo += 1
            self.__score += PERFECT_POINTS * self.__combo
            piece.set_offset(self.base_offset())
        else:
            self.__combo = 0
            piece.set_offset(self.top_offset() + distance)
        self.__stack.add(piece)
        self.__score += LAYER_POINTS
        self.__view.land_piece(piece.get_offset(), perfect)

        if abs(self.__stack.get_lean()) > TOPPLE_LEAN:
            self.topple("It toppled over!")
        elif self.__stack.get_size() == len(self.__order.get_recipe()):
            self.serve()
        else:
            self.new_piece()

    # Width of the top layer, or the plate
    def top_width(self):
        top = self.__stack.get_top()
        if top == None:
            return PLATE_WIDTH
        return INGREDIENT_WIDTHS[top.get_name()]

    # Drops are measured against the bottom bun
    def base_width(self):
        if self.__stack.get_size() == 0:
            return PLATE_WIDTH
        return INGREDIENT_WIDTHS["bottom_bun"]

    def base_offset(self):
        if self.__stack.get_size() == 0:
            return 0
        return self.__stack.get_bottom().get_offset()

    def top_offset(self):
        top = self.__stack.get_top()
        if top == None:
            return 0
        return top.get_offset()

    # The stack falls and the order starts again
    def topple(self, message):
        self.__view.topple()
        self.__stack.clear()
        self.__slider.clear()
        self.__state = "ruined"
        self.__timer = RUINED_TIME
        self.__message = message
        self.lose_heart()

    def lose_heart(self):
        self.__hearts -= 1
        self.__mistakes += 1
        self.__combo = 0
        if self.__hearts <= 0:
            self.finish("game_over", "The kitchen is closed!")

    # The customer only waits so long
    def count_patience(self):
        self.__patience -= 1
        if self.__patience <= WARNING_TIME and self.__patience % 60 == 0:
            self.__view.clock_tick()
        if self.__patience <= 0:
            self.topple("Too slow, they walked out!")

    # Order up! A clean order gets a heart back
    def serve(self):
        seconds_left = self.__patience // 60
        points = ORDER_POINTS + seconds_left * SECOND_POINTS
        self.__score += points
        self.__message = f"Order up! +{points}"
        if self.__mistakes == 0 and self.__hearts < START_HEARTS:
            self.__hearts += 1
            self.__message = f"Clean order! +{points} and a heart back"
        self.__state = "served"
        self.__timer = SERVED_TIME
        self.__view.serve()

    def next_order(self):
        if self.__order_number + 1 >= len(self.__orders):
            self.finish("won", "You're an Order Stack legend!")
        else:
            self.start_order(self.__order_number + 1)

    # state is "won" or "game_over"
    def finish(self, state, message):
        self.__state = state
        self.__message = message
        if state == "won":
            self.win_prize()
        self.__view.finish(state == "won")

    # Getters for the view
    def get_state(self):
        return self.__state

    def get_message(self):
        return self.__message

    def get_order(self):
        return self.__order

    def get_order_number(self):
        return self.__order_number

    def get_order_count(self):
        return len(self.__orders)

    def get_stack_size(self):
        return self.__stack.get_size()

    def get_lean(self):
        return self.__stack.get_lean()

    def get_piece_x(self):
        return self.__slider.get_piece().get_x()

    def get_score(self):
        return self.__score

    def get_hearts(self):
        return self.__hearts

    def get_start_hearts(self):
        return START_HEARTS

    def get_combo(self):
        return self.__combo

    def get_patience(self):
        return self.__patience

    def get_ingredient_width(self, name):
        return INGREDIENT_WIDTHS[name]

    def get_plate_width(self):
        return PLATE_WIDTH

    def get_perfect_distance(self):
        return PERFECT_DISTANCE

    def get_slide_left(self):
        return SLIDE_LEFT

    def get_slide_right(self):
        return SLIDE_RIGHT
