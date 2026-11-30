from classes.cart import Cart


class User_Info:
    def __init__(self, email="", first_name="", last_name="", fields={}, user_cash=15):
        self.__email = email
        self.__first_name = first_name
        self.__last_name = last_name
        self.__fields = dict(fields)
        self.__user_cash = float(user_cash)
        self.__cart = Cart()
        self.__discounts = []

    def get_email(self):
        return self.__email

    def set_email(self, email):
        self.__email = email

    def get_first_name(self):
        return self.__first_name

    def set_first_name(self, first_name):
        self.__first_name = first_name

    def get_last_name(self):
        return self.__last_name

    def set_last_name(self, last_name):
        self.__last_name = last_name

    def get_fields(self):
        return self.__fields

    def set_fields(self, fields):
        self.__fields = dict(fields)

    def get_user_cash(self):
        return self.__user_cash

    def set_user_cash(self, user_cash):
        self.__user_cash = float(user_cash)

    def get_cart(self):
        return self.__cart

    def set_cart(self, cart):
        self.__cart = cart

    def get_discounts(self):
        return self.__discounts

    def set_discounts(self, discounts):
        self.__discounts = discounts
