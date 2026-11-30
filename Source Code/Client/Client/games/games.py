from ui import GameScreen


class Games:
    def __init__(self, name="", title=""):
        self.__name = name
        self.__title = title
        self.__app = None
        self.__screen = None
        self.__active_power_ups = []
        self.__prize = ""

    def get_name(self):
        return self.__name

    def get_title(self):
        return self.__title

    def get_app(self):
        return self.__app

    # The screen the game draws on
    def get_screen(self):
        return self.__screen

    # Fade out the games list, then start the game
    def load(self, app):
        self.__app = app
        app.get_game().ui.close(lambda: self.open_game())

    def open_game(self):
        self.__prize = ""
        game = self.__app.get_game()
        self.__screen = GameScreen(game.ctx, self, game.camera.aspect)
        game.set_ui(self.__screen)
        self.start()

    # Each game writes its own start, update, draw and key_down
    def start(self):
        pass

    def update(self):
        pass

    def draw(self, screen):
        pass

    def key_down(self, key):
        pass

    # Win a discount, offline ones are picked here
    def win_prize(self):
        account_control = self.__app.get_account_control()
        file_handler = self.__app.get_file_handler()
        if account_control.is_offline():
            discounts = account_control.get_user_info().get_discounts()
            discount = file_handler.award_offline_discount(len(discounts))
            discounts.append(discount)
        else:
            discount = file_handler.award_discount(account_control.get_server_connection())
        if discount == None:
            self.__prize = ""
        else:
            self.__prize = discount.get_name()

    def get_prize(self):
        return self.__prize

    # First thing in the list the rect touches
    def find_hit(self, rect, things):
        for thing in things:
            if rect.colliderect(thing.get_rect()):
                return thing
        return None

    # Catching one that's already running restarts its time
    def activate_power_up(self, power_up):
        for active in self.__active_power_ups:
            if active.get_kind() == power_up.get_kind():
                active.start()
                return
        power_up.start()
        power_up.activate(self)
        if power_up.get_duration() > 0:
            self.__active_power_ups.append(power_up)

    # Wear off power-ups whose time is up
    def count_power_ups(self):
        still_active = []
        for power_up in self.__active_power_ups:
            if power_up.count_down():
                power_up.wear_off(self)
            else:
                still_active.append(power_up)
        self.__active_power_ups = still_active

    # End one power-up early
    def end_power_up(self, kind):
        for power_up in self.__active_power_ups:
            if power_up.get_kind() == kind:
                power_up.wear_off(self)
                self.__active_power_ups.remove(power_up)
                return

    # End every power-up, for a new level
    def clear_power_ups(self):
        for power_up in self.__active_power_ups:
            power_up.wear_off(self)
        self.__active_power_ups = []

    # 0 if it isn't running
    def get_time_left(self, kind):
        for power_up in self.__active_power_ups:
            if power_up.get_kind() == kind:
                return power_up.get_time_left()
        return 0

    # Back to the games list
    def end(self):
        self.__app.get_frontend_interface().open_menu(self.__app, "games_list")
