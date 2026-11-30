class Menu_Item:
    def __init__(self, id="", price=0.0, category="", tags=[], image="", options=""):
        self.set_id(id)
        self.set_price(price)
        self.set_category(category)
        self.set_tags(tags)
        self.set_image(image)
        self.set_options(options)

    def get_id(self):
        return self.__id

    def set_id(self, id):
        self.__id = str(id)

    def get_price(self):
        return self.__price

    def set_price(self, price):
        price = float(price)
        if price < 0:
            price = 0.0
        self.__price = price

    def get_category(self):
        return self.__category

    def set_category(self, category):
        self.__category = str(category)

    def get_tags(self):
        return list(self.__tags)

    def set_tags(self, tags):
        if isinstance(tags, str):
            tags = tags.split(",")
        self.__tags = list(tags)

    def get_image(self):
        return self.__image

    def set_image(self, image):
        self.__image = str(image)

    def get_options(self):
        return dict(self.__options)

    def set_options(self, options):
        if not options:
            options = {}
        elif isinstance(options, str):
            option_dict = {}
            for part in options.split(","):
                name, price = part.split(":")
                option_dict[name] = price
            options = option_dict

        self.__options = {}
        for name, price in options.items():
            self.__options[str(name)] = float(price)
