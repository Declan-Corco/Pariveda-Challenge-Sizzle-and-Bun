"""2D user interface, drawn over the scene.

    MainMenu     a scrolling menu of buttons, with an optional tag filter
    Button       one menu button: label, action, optional pinned layout, image and tags
    ButtonLayout where a menu's buttons go (position, size, gap, columns)
    CartScreen   a MainMenu with the cart on a paper card, each item with a minus button
    GamesScreen  a MainMenu with a card for each game: a screenshot, its name, a line about it and Play
    CheckList    a drop-down of check boxes, reusable for any list of choices
    FormMenu     a MainMenu with text boxes to type in (TextField), for sign in and sign up
    ReceiptMenu  a MainMenu with a paper receipt of an order in the middle
    TextBox      a video-game style text box: letters appear one at a time, click to continue
    Toast        a short message that pops up near the bottom over everything, then fades
    GameScreen   shows a game drawn with plain pygame, scaled to fill the window, updated 60 times a second
    Scroller     smooth scrolling;  QuadRenderer  draws pygame surfaces on the GPU;  style  colours and text
"""

from .button import Button
from .cart_screen import CartScreen
from .games_screen import GamesScreen
from .checklist import CheckList
from .form_menu import FormMenu, TextField
from .game_screen import GAME_HEIGHT, GAME_WIDTH, GameScreen
from .layout import ButtonLayout
from .main_menu import MainMenu
from .quad import QuadRenderer
from .receipt_menu import ReceiptMenu
from .scroller import Scroller
from .textbox import TextBox
from .toast import Toast
