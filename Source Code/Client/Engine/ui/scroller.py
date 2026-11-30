"""A scroll position that eases toward a target, for anything that scrolls."""

import math


class Scroller:
    def __init__(self, speed=14.0):
        self.speed = speed          # higher = snappier
        self.position = 0.0         # where things are drawn
        self.target = 0.0           # where the position is heading
        self.limit = 0.0            # the furthest it can scroll

    @property
    def offset(self):
        return int(round(self.position))

    @property
    def fraction(self):
        return self.position / self.limit if self.limit else 0.0

    def set_limit(self, limit):
        self.limit = float(max(limit, 0))
        self.target = min(self.target, self.limit)
        self.position = min(self.position, self.limit)

    def scroll_to(self, value):
        self.target = max(0.0, min(float(value), self.limit))

    def scroll_by(self, delta):
        self.scroll_to(self.target + delta)

    def jump_to_top(self):
        self.position = self.target = 0.0

    def update(self, dt):
        """Ease toward the target; True if the position moved."""
        gap = self.target - self.position
        if gap == 0.0:
            return False
        if abs(gap) < 0.4:
            self.position = self.target
        else:
            self.position += gap * (1.0 - math.exp(-self.speed * dt))
        return True
