class Level:
    def __init__(self, name="", start_speed=0.5, end_speed=3, shoot_min=30, shoot_max=70):
        self.__name = name
        self.__start_speed = float(start_speed)
        self.__end_speed = float(end_speed)
        self.__shoot_min = int(shoot_min)
        self.__shoot_max = int(shoot_max)
        self.__rows = []

    def get_name(self):
        return self.__name

    # Speed at the start, and when one burger is left
    def get_start_speed(self):
        return self.__start_speed

    def get_end_speed(self):
        return self.__end_speed

    # Wait between burger shots, in updates
    def get_shoot_min(self):
        return self.__shoot_min

    def get_shoot_max(self):
        return self.__shoot_max

    # One letter per burger, a dot is a gap
    def get_rows(self):
        return self.__rows

    def add_row(self, row):
        self.__rows.append(row)
