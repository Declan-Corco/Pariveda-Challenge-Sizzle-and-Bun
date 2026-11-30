import os
from menus.utilities import Utilities
from ui import Button


class Order_Menu:
    def __init__(self):
        self.__utilities = Utilities()

    # Add the item to the cart
    def item_clicked(self, app, item, option=""):
        price = item.get_price()
        if option != "":
            price = item.get_options()[option]
        cart = app.get_account_control().get_user_info().get_cart()
        cart.add_item(item.get_id(), option, price)
        app.get_frontend_interface().refresh_cart_button(app)
        name = self.__utilities.pretty_name(item.get_id())
        app.get_game().show_toast(f"Added {name} to your cart")

    # A button for every category
    def category_buttons(self, app):
        buttons = []
        for category in app.get_file_handler().get_category_names():
            buttons.append(self.category_button(app, category))
        return buttons

    # Opens the item menu for that category
    def category_button(self, app, category):
        frontend = app.get_frontend_interface()
        label = self.__utilities.pretty_name(category)
        return Button(label, lambda: frontend.open_menu(app, "item_menu", category))

    # A button for every item in one category
    def item_buttons(self, app, category):
        buttons = []
        for item in app.get_file_handler().get_items(category):
            buttons.append(self.item_button(app, item))
        return buttons

    # Items with options open the option menu
    def item_button(self, app, item):
        frontend = app.get_frontend_interface()
        name = self.__utilities.pretty_name(item.get_id())
        price = item.get_price()
        image = os.path.join("Assets", "Images", item.get_image())

        if item.get_options():
            label = f"{name}  from ${price:.2f}"
            action = lambda: frontend.open_menu(app, "option_menu", item.get_id())
        else:
            label = f"{name}  ${price:.2f}"
            action = lambda: self.item_clicked(app, item)
        return Button(label, action, image=image, tags=item.get_tags())

    # A button for every option, like sizes
    def option_buttons(self, app, item_id):
        buttons = []
        item = app.get_file_handler().get_item(item_id)
        if item == None:
            return buttons
        for option in item.get_options():
            buttons.append(self.option_button(app, item, option))
        return buttons

    def option_button(self, app, item, option):
        price = item.get_options()[option]
        label = f"{self.__utilities.pretty_name(option)}  ${price:.2f}"
        return Button(label, lambda: self.item_clicked(app, item, option))
