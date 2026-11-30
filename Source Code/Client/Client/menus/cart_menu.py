import random
from menus.utilities import Utilities
from ui import Button


class Cart_Menu:
    def __init__(self):
        self.__utilities = Utilities()
        self.__receipt = []

    def get_cart(self, app):
        return app.get_account_control().get_user_info().get_cart()

    def get_receipt(self):
        return self.__receipt

    # Like Fries (Small)
    def item_name(self, item_id, option):
        name = self.__utilities.pretty_name(item_id)
        if option != "":
            name = f"{name} ({self.__utilities.pretty_name(option)})"
        return name

    # Free items can be written like fries:small
    def free_item_name(self, free_item):
        split = free_item.split(":")
        if len(split) == 2:
            return self.item_name(split[0], split[1])
        return self.item_name(split[0], "")

    def open_cart(self, app):
        app.get_frontend_interface().open_menu(app, "cart_menu")

    # Cart button label with the item count
    def get_cart_label(self, app):
        count = self.get_cart(app).get_item_count()
        if count == 0:
            return "Cart"
        return f"Cart ({count})"

    # A row for every item in the cart
    def cart_rows(self, app):
        rows = []
        cart_items = self.get_cart(app).get_items()
        for index in range(len(cart_items)):
            rows.append(self.cart_row(app, index, cart_items[index]))
        return rows

    def cart_row(self, app, index, cart_item):
        name = self.item_name(cart_item.get_item_id(), cart_item.get_option())
        left = f"{cart_item.get_quantity()} x {name}"
        right = f"${cart_item.get_total():.2f}"
        return [left, right, lambda: self.remove_item(app, index)]

    def cart_totals(self, app):
        cart = self.get_cart(app)
        if cart.is_empty():
            return []
        return self.totals_lines(cart)

    # Totals for the cart and the receipt
    def totals_lines(self, cart):
        lines = []
        discount = cart.get_discount()
        if discount != None and discount.is_free_item():
            lines.append([f"1 x {self.free_item_name(cart.get_free_item())}", "FREE"])
        lines.append(["Subtotal", f"${cart.get_subtotal():.2f}"])
        if discount != None and not discount.is_free_item():
            if discount.can_use(cart.get_subtotal()):
                lines.append([discount.get_name(), f"-${cart.get_discount_amount():.2f}"])
            else:
                lines.append([f"{discount.get_name()} (needs ${discount.get_minimum():.2f}+)", "$0.00"])
        lines.append(["Total", f"${cart.get_total():.2f}"])
        return lines

    def remove_item(self, app, index):
        self.get_cart(app).remove_one(index)
        self.open_cart(app)

    # Load discounts from the server, unless offline
    def choose_discount(self, app):
        account_control = app.get_account_control()
        user_info = account_control.get_user_info()
        if not account_control.is_offline():
            discounts = app.get_file_handler().load_discounts(account_control.get_server_connection())
            user_info.set_discounts(discounts)
        discounts = self.unused_discounts(user_info.get_discounts())
        frontend = app.get_frontend_interface()
        if discounts == []:
            frontend.set_menu_message("discount_menu", "No discounts yet, beat a game to win one!")
        frontend.open_menu(app, "discount_menu")

    def unused_discounts(self, discounts):
        unused = []
        for discount in discounts:
            if not discount.is_used():
                unused.append(discount)
        return unused

    # A button for every discount
    def discount_buttons(self, app):
        buttons = []
        for discount in self.unused_discounts(app.get_account_control().get_user_info().get_discounts()):
            if discount.is_free_item():
                for free_item in discount.get_items():
                    buttons.append(self.discount_button(app, discount, free_item))
            else:
                buttons.append(self.discount_button(app, discount, ""))
        return buttons

    def discount_button(self, app, discount, free_item):
        label = discount.get_name()
        if free_item != "":
            label = f"Free {self.free_item_name(free_item)}"
        elif discount.get_minimum() > 0:
            label = f"{label} (orders ${discount.get_minimum():.2f}+)"
        elif discount.get_cap() > 0:
            label = f"{label} (up to ${discount.get_cap():.2f})"
        return Button(label, lambda: self.use_discount(app, discount, free_item))

    def use_discount(self, app, discount, free_item):
        cart = self.get_cart(app)
        if not discount.can_use(cart.get_subtotal()):
            app.get_game().show_toast(f"Spend ${discount.get_minimum():.2f} or more to use {discount.get_name()}")
            return
        cart.set_discount(discount, free_item)
        self.open_cart(app)

    def remove_discount(self, app):
        self.get_cart(app).remove_discount()
        self.open_cart(app)

    # Make the receipt, use the discount and empty the cart
    def place_order(self, app):
        cart = self.get_cart(app)
        if cart.is_empty():
            app.get_game().show_toast("Your cart is empty, add something first")
            return
        self.__receipt = self.make_receipt(cart)

        discount = cart.get_discount()
        if discount != None and discount.can_use(cart.get_subtotal()):
            discount.set_used(True)
            account_control = app.get_account_control()
            if not account_control.is_offline():
                discounts = account_control.get_user_info().get_discounts()
                app.get_file_handler().save_discounts(account_control.get_server_connection(), discounts)

        cart.clear()
        order_number = random.randint(1000, 9999)
        app.get_frontend_interface().open_menu(app, "receipt_menu", str(order_number))

    # Two empty sides draw a line across
    def make_receipt(self, cart):
        lines = []
        for cart_item in cart.get_items():
            name = self.item_name(cart_item.get_item_id(), cart_item.get_option())
            lines.append([f"{cart_item.get_quantity()} x {name}", f"${cart_item.get_total():.2f}"])
        lines.append(["", ""])
        return lines + self.totals_lines(cart)
