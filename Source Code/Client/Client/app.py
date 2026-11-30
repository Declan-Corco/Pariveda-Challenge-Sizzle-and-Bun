import os, sys

# Let the client import from the Engine folder
sys.path.append(os.path.join(os.path.dirname(__file__), "..", "Engine"))
from engine import Application
from classes.account_control import Account_Control
from classes.file_handler import File_Handler
from menus.frontend_interface import Frontend_Interface


class App:
    def __init__(self):
        self.__game = Application()
        self.__file_handler = File_Handler()
        self.__account_control = Account_Control()
        self.__frontend_interface = Frontend_Interface()

    def get_game(self):
        return self.__game

    def get_file_handler(self):
        return self.__file_handler

    def get_account_control(self):
        return self.__account_control

    def get_frontend_interface(self):
        return self.__frontend_interface

    # Show the main menu then start the game loop
    def run(self):
        self.__frontend_interface.main_menu(self)
        self.__game.run()


# Main flow
app = App()
app.run()
