import random
from games.order_stack.layer import Layer


# The ingredient sliding above the stack
class Slider:
    def __init__(self, left=0, right=0):
        self.__left = left
        self.__right = right
        self.__piece = None
        self.__direction = 1
        self.__speed = 0
        self.__was_wrong = False

    def get_piece(self):
        return self.__piece

    def clear(self):
        self.__piece = None

    def reset(self):
        self.__piece = None
        self.__was_wrong = False

    # Start from a random side
    def start(self, name):
        self.__direction = random.choice([-1, 1])
        x = self.__left
        if self.__direction == -1:
            x = self.__right
        self.__piece = Layer(name, x)

    # Sometimes a wrong one, never twice in a row
    def pick_ingredient(self, needed, wrong_chance, ingredients):
        if self.__was_wrong or random.random() >= wrong_chance:
            self.__was_wrong = False
            return needed
        wrong_ones = []
        for name in ingredients:
            if name != needed:
                wrong_ones.append(name)
        self.__was_wrong = True
        return random.choice(wrong_ones)

    # jumpiness makes the speed change a bit
    def change_speed(self, speed, jumpiness):
        self.__speed = speed * random.uniform(1 - jumpiness, 1 + jumpiness)

    # Returns True when it turns around
    def slide(self):
        x = self.__piece.get_x() + self.__speed * self.__direction
        turned = False
        if x < self.__left:
            x = self.__left
            self.__direction = 1
            turned = True
        if x > self.__right:
            x = self.__right
            self.__direction = -1
            turned = True
        self.__piece.set_x(x)
        return turned
