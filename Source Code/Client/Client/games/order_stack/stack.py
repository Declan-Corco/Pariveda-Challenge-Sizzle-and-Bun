# The burger being built on the plate
class Stack:
    def __init__(self):
        self.__layers = []

    def clear(self):
        self.__layers = []

    def add(self, layer):
        self.__layers.append(layer)

    def get_size(self):
        return len(self.__layers)

    def get_top(self):
        if self.__layers == []:
            return None
        return self.__layers[len(self.__layers) - 1]

    def get_bottom(self):
        if self.__layers == []:
            return None
        return self.__layers[0]

    # Average distance of each layer from the bottom bun
    def get_lean(self):
        if self.__layers == []:
            return 0
        bottom = self.__layers[0].get_offset()
        total = 0
        for layer in self.__layers:
            total += layer.get_offset() - bottom
        return total / len(self.__layers)
