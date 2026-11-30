from games.power_up import Power_Up

# How long each power-up lasts, in updates
POWER_UP_TIME = 600
# Pot lid lasts until it blocks a hit
SHIELD_TIME = 900


# Coffee: hold Space to keep firing
class Coffee(Power_Up):
    def __init__(self, x=0.0, y=0.0, size=24):
        super().__init__("coffee", x, y, size, POWER_UP_TIME)

    def activate(self, game):
        game.get_player().set_rapid_fire(True)

    def wear_off(self, game):
        game.get_player().set_rapid_fire(False)


# Ketchup: three lasers with every shot
class Ketchup(Power_Up):
    def __init__(self, x=0.0, y=0.0, size=24):
        super().__init__("ketchup", x, y, size, POWER_UP_TIME)

    def activate(self, game):
        game.get_player().set_triple_shot(True)

    def wear_off(self, game):
        game.get_player().set_triple_shot(False)


# Hot sauce: every hit counts twice
class Hot_Sauce(Power_Up):
    def __init__(self, x=0.0, y=0.0, size=24):
        super().__init__("hot_sauce", x, y, size, POWER_UP_TIME)

    def activate(self, game):
        game.set_double_damage(True)

    def wear_off(self, game):
        game.set_double_damage(False)


# Milkshake: slows the burgers down
class Milkshake(Power_Up):
    def __init__(self, x=0.0, y=0.0, size=24):
        super().__init__("milkshake", x, y, size, POWER_UP_TIME)

    def activate(self, game):
        game.set_frozen(True)

    def wear_off(self, game):
        game.set_frozen(False)


# Pot lid: blocks the next hit
class Pot_Lid(Power_Up):
    def __init__(self, x=0.0, y=0.0, size=24):
        super().__init__("pot_lid", x, y, size, SHIELD_TIME)

    def activate(self, game):
        game.set_shielded(True)

    def wear_off(self, game):
        game.set_shielded(False)
