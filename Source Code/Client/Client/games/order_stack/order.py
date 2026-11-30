class Order:
    def __init__(self, name="", recipe=[], speed=3, patience=30, wrong_chance=0, plate_speed=0, jumpiness=0):
        self.__name = name
        self.__recipe = recipe
        self.__speed = float(speed)
        self.__patience = int(patience)
        self.__wrong_chance = float(wrong_chance)
        self.__plate_speed = float(plate_speed)
        self.__jumpiness = float(jumpiness)

    def get_name(self):
        return self.__name

    # The ingredients from the bottom of the burger up
    def get_recipe(self):
        return self.__recipe

    def get_speed(self):
        return self.__speed

    # Seconds before the customer gives up
    def get_patience(self):
        return self.__patience

    def get_wrong_chance(self):
        return self.__wrong_chance

    # 0 keeps the plate still
    def get_plate_speed(self):
        return self.__plate_speed

    def get_jumpiness(self):
        return self.__jumpiness
