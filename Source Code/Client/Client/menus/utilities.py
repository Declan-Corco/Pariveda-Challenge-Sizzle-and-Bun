class Utilities:
    # Turn a name like with_bacon into With Bacon for the buttons
    def pretty_name(self, name):
        return name.replace("_", " ").title()
