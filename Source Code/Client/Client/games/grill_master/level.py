class Level:
    def __init__(self, name="", target=10, spawn_min=150, spawn_max=220, raw_time=240, golden_time=120,
                 flare_chance=0.0, kinds="patty", max_patties=4, tip=""):
        self.__name = name
        self.__target = int(target)
        self.__spawn_min = int(spawn_min)
        self.__spawn_max = int(spawn_max)
        self.__raw_time = int(raw_time)
        self.__golden_time = int(golden_time)
        self.__flare_chance = float(flare_chance)
        self.__kinds = kinds.split(",")
        self.__max_patties = int(max_patties)
        self.__tip = tip

    def get_name(self):
        return self.__name

    def get_target(self):
        return self.__target

    # Wait between new patties, in updates
    def get_spawn_min(self):
        return self.__spawn_min

    def get_spawn_max(self):
        return self.__spawn_max

    # Times for a normal patty, in updates
    def get_raw_time(self):
        return self.__raw_time

    def get_golden_time(self):
        return self.__golden_time

    # Chance of a flare-up each second
    def get_flare_chance(self):
        return self.__flare_chance

    def get_kinds(self):
        return self.__kinds

    def get_max_patties(self):
        return self.__max_patties

    def get_tip(self):
        return self.__tip
