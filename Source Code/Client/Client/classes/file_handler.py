import os
import random
from classes.base_menu_item import Menu_Item
from classes.discount import Discount

MENU_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "menu.csv")
LAYOUT_FOLDER = os.path.join(os.path.dirname(__file__), "..", "menus", "layouts")
OFFLINE_DISCOUNT_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "offline_discounts.txt")


class File_Handler:
    def __init__(self, filename=MENU_FILE):
        self.__filename = filename
        self.__object_list = []
        self.read_file()

    # Make the menu item list from the menu file
    def read_file(
        self,
        delimit="#",
        fields=["id", "price", "category", "tags", "image", "options"],
    ):
        self.__object_list = []
        with open(self.__filename, "r") as file:
            for line in file:
                split = line.strip().split(delimit)
                if split != [""]:
                    self.__object_list.append(Menu_Item(**dict(zip(fields, split))))

    # Read a menu's layout file
    def read_layout(self, name, delimit="#"):
        layout_lines = []
        with open(os.path.join(LAYOUT_FOLDER, f"{name}.txt"), "r") as file:
            for line in file:
                split = line.strip().split(delimit)
                if split != [""]:
                    layout_lines.append(split)
        return layout_lines

    # Load the account's discounts from the server
    def load_discounts(self, server_connection):
        reply = server_connection.get_discounts()
        if "error" in reply:
            return []
        discounts = []
        for details in reply["discounts"]:
            discounts.append(self.make_discount(details))
        return discounts

    # Only used discounts get saved
    def save_discounts(self, server_connection, discounts):
        used = []
        for discount in discounts:
            if discount.is_used():
                used.append(discount.get_id())
        reply = server_connection.save_discounts(used)
        return "error" not in reply

    # Ask the server for a new discount
    def award_discount(self, server_connection):
        reply = server_connection.award_discount()
        if "error" in reply:
            return None
        return self.make_discount(reply["discount"])

    # Pick an offline discount, rarer ones less often
    def award_offline_discount(self, id):
        discount_types = []
        total = 0
        with open(OFFLINE_DISCOUNT_FILE, "r") as file:
            for line in file:
                split = line.strip().split("#")
                if split[0] == "discount":
                    discount_types.append(split)
                    total += float(split[8])
        roll = random.uniform(0, total)
        for split in discount_types:
            roll -= float(split[8])
            if roll <= 0:
                break
        items = split[5]
        if items == "none":
            items = ""
        return Discount(id, split[1], split[2], split[3], split[4], items, split[6], split[7])

    def make_discount(self, details):
        return Discount(details["id"], details["type"], details["name"], details["kind"], details["value"],
                        details["items"], details["minimum"], details["cap"])

    def get_object_list(self):
        return self.__object_list

    # Group menu items by category
    def get_categories(self):
        categories = {}
        for item in sorted(self.__object_list, key=lambda item: item.get_id()):
            if item.get_category() not in categories:
                categories[item.get_category()] = []
            categories[item.get_category()].append(item)
        return categories

    def get_category_names(self):
        return list(self.get_categories())

    def get_items(self, category):
        return self.get_categories().get(category, [])

    # Find a menu item by its id
    def get_item(self, item_id):
        for item in self.__object_list:
            if item.get_id() == item_id:
                return item
        return None
