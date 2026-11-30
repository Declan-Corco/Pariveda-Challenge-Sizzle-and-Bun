import pygame


# Used for player and burger lasers
class Laser:
    def __init__(self, x=0.0, y=0.0, width=6, height=14, x_speed=0, y_speed=5):
        self.__x = x
        self.__y = y
        self.__rect = pygame.Rect(int(x), int(y), width, height)
        self.__x_speed = x_speed
        self.__y_speed = y_speed
        self.__pierced = False

    def get_rect(self):
        return self.__rect

    # Hot sauce lasers can go through one burger
    def has_pierced(self):
        return self.__pierced

    def set_pierced(self, pierced):
        self.__pierced = pierced

    # pace 1 is full speed, 0.5 is half speed
    def move(self, pace=1):
        self.__x += self.__x_speed * pace
        self.__y += self.__y_speed * pace
        self.__rect.x = int(self.__x)
        self.__rect.y = int(self.__y)
