# Taps this early still count as close
CLOSE_TIME = 30
# The part of the golden window that counts as perfect
PERFECT_START = 0.3
PERFECT_END = 0.7


# Flip when the bottom is golden, serve when the other side is
class Patty:
    def __init__(self, kind="patty", raw_time=240, golden_time=120):
        self.__kind = kind
        self.__raw_time = raw_time
        self.__golden_time = golden_time
        self.__progress = 0
        self.__flipped = False
        self.__top = "raw"

    def get_kind(self):
        return self.__kind

    def is_flipped(self):
        return self.__flipped

    # How the top looks once it's flipped
    def get_top(self):
        return self.__top

    # 0 to 1, it burns at 1
    def get_progress(self):
        return self.__progress / (self.__raw_time + self.__golden_time)

    # Where each part of the bar starts, from 0 to 1
    def get_golden_start(self):
        return self.__raw_time / (self.__raw_time + self.__golden_time)

    def get_close_start(self):
        return (self.__raw_time - CLOSE_TIME) / (self.__raw_time + self.__golden_time)

    def get_perfect_start(self):
        return (self.__raw_time + self.__golden_time * PERFECT_START) / (self.__raw_time + self.__golden_time)

    def get_perfect_end(self):
        return (self.__raw_time + self.__golden_time * PERFECT_END) / (self.__raw_time + self.__golden_time)

    # Returns True if it burned
    def cook(self, heat):
        self.__progress += heat
        return self.__progress >= self.__raw_time + self.__golden_time

    # too_early, close, good or perfect
    def rate_tap(self):
        if self.__progress < self.__raw_time - CLOSE_TIME:
            return "too_early"
        if self.__progress < self.__raw_time:
            return "close"
        golden = (self.__progress - self.__raw_time) / self.__golden_time
        if golden >= PERFECT_START and golden <= PERFECT_END:
            return "perfect"
        return "good"

    # Flip it, the cooked side shows how it went
    def flip(self, rating):
        match rating:
            case "close":
                self.__top = "pale"
            case "perfect":
                self.__top = "golden"
            case _:
                golden = (self.__progress - self.__raw_time) / self.__golden_time
                if golden > PERFECT_END:
                    self.__top = "dark"
                else:
                    self.__top = "golden"
        self.__flipped = True
        self.__progress = 0
