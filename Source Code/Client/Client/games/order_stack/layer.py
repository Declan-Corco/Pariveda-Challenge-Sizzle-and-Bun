class Layer:
    def __init__(self, name="", x=0):
        self.__name = name
        self.__x = x
        self.__offset = 0

    def get_name(self):
        return self.__name

    def set_name(self, name):
        self.__name = name

    def get_x(self):
        return self.__x

    def set_x(self, x):
        self.__x = x

    # How far from the middle of the plate it sits
    def get_offset(self):
        return self.__offset

    def set_offset(self, offset):
        self.__offset = offset
