class Cart_Item:
    def __init__(self, item_id="", option="", price=0, quantity=1):
        self.__item_id = item_id
        self.__option = option
        self.__price = float(price)
        self.__quantity = int(quantity)

    def get_item_id(self):
        return self.__item_id

    def get_option(self):
        return self.__option

    def get_price(self):
        return self.__price

    def get_quantity(self):
        return self.__quantity

    def set_quantity(self, quantity):
        self.__quantity = int(quantity)

    def get_total(self):
        return round(self.__price * self.__quantity, 2)
