from games.bun_blaster.bun_blaster import Bun_Blaster
from games.grill_master.grill_master import Grill_Master
from games.order_stack.order_stack import Order_Stack
from scenes.tv_games import TvGames


class Games_Menu:
    def __init__(self):
        self.__dialogue = [
            "Well hello there, and welcome to Sizzle & Bun!",
            "I'm your friendly neighborhood TV. I like to keep things fun around here.",
            "Here's how it works: play a game on me while you wait, and you get a shot at winning prizes.",
            "Win big and you could score discounts on your order, or even awards you can show off.",
            "The better you play, the bigger the rewards. So limber up those fingers!",
            "Ready when you are. Let's play!",
        ]
        self.__games = [Bun_Blaster(), Order_Stack(), Grill_Master()]
        self.__tv = TvGames(self.__dialogue)

    # Walk up to the TV behind the counter, then show the games list on it
    def games_menu(self, app):
        frontend = app.get_frontend_interface()
        self.__tv.open(app.get_game(), lambda: frontend.open_menu(app, "games_list"))

    # Walk back from the TV to the main menu
    def leave_games(self, app):
        frontend = app.get_frontend_interface()
        self.__tv.close(app.get_game(), lambda: frontend.open_menu(app, "main_menu"))

    # Find the game that was picked and load it
    def game_clicked(self, app, game_name):
        for game in self.__games:
            if game.get_name() == game_name:
                game.load(app)
                return
        print(f"There is no game called {game_name}!")
