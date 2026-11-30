import pygame


# Each power-up inherits from this
class Power_Up:
    def __init__(self, kind="", x=0.0, y=0.0, size=24, duration=0):
        self.__kind = kind
        self.__y = y
        self.__rect = pygame.Rect(int(x), int(y), size, size)
        self.__duration = duration
        self.__time_left = 0

    def get_kind(self):
        return self.__kind

    def get_rect(self):
        return self.__rect

    def fall(self, speed):
        self.__y += speed
        self.__rect.y = int(self.__y)

    def get_center(self):
        return self.__rect.centerx, self.__rect.centery

    # 0 for power-ups that happen once
    def get_duration(self):
        return self.__duration

    def get_time_left(self):
        return self.__time_left

    def start(self):
        self.__time_left = self.__duration

    # Returns True once its time is up
    def count_down(self):
        self.__time_left -= 1
        return self.__time_left <= 0

    # Each power-up writes its own activate and wear_off
    def activate(self, game):
        pass

    def wear_off(self, game):
        pass
