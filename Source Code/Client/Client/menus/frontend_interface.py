from menus.account_menu import Account_Menu
from menus.cart_menu import Cart_Menu
from menus.games_menu import Games_Menu
from menus.order_menu import Order_Menu
from menus.utilities import Utilities
from ui import Button, ButtonLayout, CartScreen, FormMenu, GamesScreen, MainMenu, ReceiptMenu, TextField

# The back button stays put while the list scrolls
BACK_LAYOUT = ButtonLayout(x=0.09, y=0.04, width=210, height=72)
# The cart button sits in the top right corner of the order menus
CART_LAYOUT = ButtonLayout(x=0.91, y=0.04, width=260, height=72)
CART_ICON = "Assets/Images/cart_icon.png"


class Frontend_Interface:
    def __init__(self):
        self.__utilities = Utilities()
        self.__order_menu = Order_Menu()
        self.__account_menu = Account_Menu()
        self.__cart_menu = Cart_Menu()
        self.__games_menu = Games_Menu()
        # What was picked to open each menu
        self.__selected = {}
        # Messages to show the next time a menu opens
        self.__messages = {}
        self.__cart_button = None

    def main_menu(self, app):
        self.open_menu(app, "main_menu")

    def set_menu_message(self, name, message):
        self.__messages[name] = message

    # Fade out whatever is on screen first
    def open_menu(self, app, name, selected=None):
        game = app.get_game()
        if selected != None:
            self.__selected[name] = selected
        if game.ui == None:
            self.show_menu(app, name)
        else:
            game.ui.close(lambda: self.show_menu(app, name))

    # Read a menu's layout file and show it
    def show_menu(self, app, name):
        game = app.get_game()
        selected = self.__selected.get(name, "")

        # Left blank unless the layout file sets them
        title = ""
        subtitle = ""
        tagline = ""
        layout = None
        button_size = 46
        back = None
        buttons = []
        fields = []
        field_layout = None
        show_messages = False
        receipt = []
        show_cart = False
        game_cards = []

        for split in app.get_file_handler().read_layout(name):
            match split[0]:
                case "title":
                    title = split[1].replace(
                        "{selected}", self.__utilities.pretty_name(selected)
                    )
                case "subtitle":
                    subtitle = split[1]
                case "tagline":
                    tagline = split[1]
                case "layout":
                    # The fields are y, width, height, gap, columns, and x if it isn't the middle
                    x = 0.5
                    if len(split) > 6:
                        x = float(split[6])
                    layout = ButtonLayout(
                        x=x,
                        y=float(split[1]),
                        width=int(split[2]),
                        height=int(split[3]),
                        gap=int(split[4]),
                        columns=int(split[5]),
                    )
                case "button_size":
                    button_size = int(split[1])
                case "back":
                    back = split
                case "button":
                    buttons.append(self.make_button(app, split))
                case "fill":
                    buttons += self.fill(app, split[1], selected)
                case "field":
                    fields.append(self.make_field(split))
                case "fields":
                    # Same fields as a layout line
                    field_layout = ButtonLayout(
                        y=float(split[1]),
                        width=int(split[2]),
                        height=int(split[3]),
                        gap=int(split[4]),
                        columns=int(split[5]),
                    )
                case "fill_fields":
                    fields += self.fill_fields(app, split[1])
                case "messages":
                    show_messages = True
                case "receipt":
                    receipt = self.__cart_menu.get_receipt()
                case "cart_button":
                    buttons.append(self.make_cart_button(app))
                case "cart_list":
                    show_cart = True
                case "game":
                    game_cards.append(self.make_game_card(app, split))

        if back != None:
            buttons.append(self.make_back_button(app, back))

        # Menus with text boxes or messages are forms
        if game_cards != []:
            menu = GamesScreen(
                game.ctx,
                game_cards,
                buttons=buttons,
                title=title,
                subtitle=subtitle,
                tagline=tagline,
                layout=layout,
                button_size=button_size,
            )
        elif show_cart:
            menu = CartScreen(
                game.ctx,
                self.__cart_menu.cart_rows(app),
                self.__cart_menu.cart_totals(app),
                buttons=buttons,
                title=title,
                subtitle=subtitle,
                tagline=tagline,
                layout=layout,
                button_size=button_size,
            )
        elif receipt != []:
            menu = ReceiptMenu(
                game.ctx,
                receipt,
                buttons=buttons,
                title=title,
                subtitle=subtitle,
                tagline=tagline,
                layout=layout,
                button_size=button_size,
            )
        elif fields != [] or show_messages:
            menu = FormMenu(
                game.ctx,
                fields,
                buttons=buttons,
                title=title,
                subtitle=subtitle,
                tagline=tagline,
                layout=layout,
                field_layout=field_layout,
                message=self.__messages.pop(name, ""),
                button_size=button_size,
            )
        else:
            menu = MainMenu(
                game.ctx,
                buttons=buttons,
                title=title,
                subtitle=subtitle,
                tagline=tagline,
                layout=layout,
                button_size=button_size,
            )
        game.set_ui(menu)

    # Add #secret on the end for a password box
    def make_field(self, split):
        secret = False
        if len(split) > 3 and split[3] == "secret":
            secret = True
        return TextField(split[1], split[2], secret)

    # Opens a menu or runs an action, a picture can go on the end
    def make_button(self, app, split):
        label = split[1]
        target = split[3]
        image = None
        if len(split) > 5 and split[5] != "":
            image = split[5]
        if split[2] == "menu":
            return Button(label, lambda: self.open_menu(app, target), image=image)

        # Action buttons can pass a value, like which game to play
        value = ""
        if len(split) > 4:
            value = split[4]
        return Button(label, lambda: self.run_action(app, target, value), image=image)

    # game#name#game_id#description
    def make_game_card(self, app, split):
        game_id = split[2]
        image = f"Assets/Images/Games/{game_id}.png"
        return [split[1], split[3], image, lambda: self.run_action(app, "play_game", game_id)]

    # The cart in the corner shows how many items are in it
    def make_cart_button(self, app):
        label = self.__cart_menu.get_cart_label(app)
        self.__cart_button = Button(label, lambda: self.run_action(app, "cart", ""), CART_LAYOUT, CART_ICON)
        return self.__cart_button

    # Update the count on the cart button that's showing
    def refresh_cart_button(self, app):
        if self.__cart_button != None:
            self.__cart_button.label = self.__cart_menu.get_cart_label(app)

    # back#menu_name or back#action#action_name
    def make_back_button(self, app, split):
        if split[1] == "action":
            action = split[2]
            return Button("Back", lambda: self.run_action(app, action, ""), BACK_LAYOUT)
        menu_name = split[1]
        return Button("Back", lambda: self.open_menu(app, menu_name), BACK_LAYOUT)

    # Show a toast if nobody is logged in
    def check_logged_in(self, app):
        if app.get_account_control().is_logged_in():
            return True
        app.get_game().show_toast("Sign in first! Head to Account to sign in or make an account")
        return False

    # Run what an action button asks for
    def run_action(self, app, action, value):
        match action:
            case "account":
                self.__account_menu.account_menu(app)
            case "order":
                if self.check_logged_in(app):
                    self.open_menu(app, "order_menu")
            case "cart":
                if self.check_logged_in(app):
                    self.__cart_menu.open_cart(app)
            case "choose_discount":
                self.__cart_menu.choose_discount(app)
            case "remove_discount":
                self.__cart_menu.remove_discount(app)
            case "place_order":
                self.__cart_menu.place_order(app)
            case "games":
                if self.check_logged_in(app):
                    self.__games_menu.games_menu(app)
            case "play_game":
                self.__games_menu.game_clicked(app, value)
            case "leave_games":
                self.__games_menu.leave_games(app)
            case "sign_in":
                self.__account_menu.sign_in(app)
            case "sign_up":
                self.__account_menu.sign_up(app)
            case "verify_email":
                self.__account_menu.verify_email(app)
            case "resend_code":
                self.__account_menu.resend_code(app)
            case "forgot_password":
                self.__account_menu.forgot_password(app)
            case "reset_password":
                self.__account_menu.reset_password(app)
            case "sign_out":
                self.__account_menu.sign_out(app)
            case "google_sign_in":
                self.__account_menu.google_sign_in(app)
            case "offline_sign_in":
                self.__account_menu.offline_sign_in(app)
            case _:
                print(f"There is no action called {action}!")

    # Make the buttons for a fill line
    def fill(self, app, fill_name, selected):
        match fill_name:
            case "categories":
                return self.__order_menu.category_buttons(app)
            case "items":
                return self.__order_menu.item_buttons(app, selected)
            case "options":
                return self.__order_menu.option_buttons(app, selected)
            case "discounts":
                return self.__cart_menu.discount_buttons(app)
            case _:
                print(f"There is no fill called {fill_name}!")
                return []

    # Make the text boxes for a fill_fields line
    def fill_fields(self, app, fill_name):
        match fill_name:
            case "server":
                return self.__account_menu.extra_fields(app)
            case _:
                print(f"There is no fill_fields called {fill_name}!")
                return []
