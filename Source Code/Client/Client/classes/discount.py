class Discount:
    def __init__(self, id=-1, type="", name="", kind="", value=0, items="", minimum=0, cap=0, used=False):
        self.__id = int(id)
        self.__type = type
        self.__name = name
        self.__kind = kind
        self.__value = float(value)
        self.__items = items
        self.__minimum = float(minimum)
        self.__cap = float(cap)
        self.__used = used

    def get_id(self):
        return self.__id

    def get_type(self):
        return self.__type

    def get_name(self):
        return self.__name

    # free_item, amount_off or percent
    def get_kind(self):
        return self.__kind

    def get_value(self):
        return self.__value

    def get_minimum(self):
        return self.__minimum

    def get_cap(self):
        return self.__cap

    def is_used(self):
        return self.__used

    def set_used(self, used):
        self.__used = used

    def is_free_item(self):
        return self.__kind == "free_item"

    def get_items(self):
        if self.__items == "":
            return []
        return self.__items.split(",")

    def can_use(self, subtotal):
        return subtotal >= self.__minimum

    # Free items are added for free instead of taking money off
    def get_amount_off(self, subtotal):
        if not self.can_use(subtotal):
            return 0
        amount_off = 0
        match self.__kind:
            case "percent":
                amount_off = subtotal * self.__value / 100
                if self.__cap > 0 and amount_off > self.__cap:
                    amount_off = self.__cap
            case "amount_off":
                amount_off = self.__value
                if amount_off > subtotal:
                    amount_off = subtotal
        return round(amount_off, 2)
