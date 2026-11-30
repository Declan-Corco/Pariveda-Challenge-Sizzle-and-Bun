from classes.cart_item import Cart_Item


class Cart:
    def __init__(self):
        self.__items = []
        self.__discount = None
        self.__free_item = ""

    def get_items(self):
        return self.__items

    def get_discount(self):
        return self.__discount

    def get_free_item(self):
        return self.__free_item

    def is_empty(self):
        return self.__items == []

    # Count every item, not just every line
    def get_item_count(self):
        count = 0
        for cart_item in self.__items:
            count += cart_item.get_quantity()
        return count

    # Adding the same item again adds one more
    def add_item(self, item_id, option, price):
        for cart_item in self.__items:
            if cart_item.get_item_id() == item_id and cart_item.get_option() == option:
                cart_item.set_quantity(cart_item.get_quantity() + 1)
                return
        self.__items.append(Cart_Item(item_id, option, price))

    # Remove the item when there's none left
    def remove_one(self, index):
        cart_item = self.__items[index]
        if cart_item.get_quantity() > 1:
            cart_item.set_quantity(cart_item.get_quantity() - 1)
        else:
            self.__items.pop(index)

    def set_discount(self, discount, free_item=""):
        self.__discount = discount
        self.__free_item = free_item

    def remove_discount(self):
        self.__discount = None
        self.__free_item = ""

    def get_subtotal(self):
        subtotal = 0
        for cart_item in self.__items:
            subtotal += cart_item.get_total()
        return round(subtotal, 2)

    def get_discount_amount(self):
        if self.__discount == None:
            return 0
        return self.__discount.get_amount_off(self.get_subtotal())

    def get_total(self):
        return round(self.get_subtotal() - self.get_discount_amount(), 2)

    def clear(self):
        self.__items = []
        self.remove_discount()
