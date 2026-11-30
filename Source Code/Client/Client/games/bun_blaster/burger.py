import pygame


class Burger:
    def __init__(self, x=0.0, y=0.0, width=44, height=32, kind="burger", hits=1):
        self.__x = x
        self.__y = y
        self.__rect = pygame.Rect(int(x), int(y), width, height)
        self.__kind = kind
        self.__hits = hits

    def get_x(self):
        return self.__x

    def get_y(self):
        return self.__y

    def get_rect(self):
        return self.__rect

    def get_kind(self):
        return self.__kind

    def get_hits(self):
        return self.__hits

    def hit(self):
        self.__hits -= 1

    # Keep x as a decimal so it can move less than a pixel
    def move(self, x_change, y_change):
        self.__x += x_change
        self.__y += y_change
        self.__rect.x = int(self.__x)
        self.__rect.y = int(self.__y)

    def get_center(self):
        return self.__x + self.__rect.width / 2, self.__y + self.__rect.height / 2
