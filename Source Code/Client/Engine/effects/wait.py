"""Do something later: add a Wait to an Animator and its callback runs once the time is up."""

from .animator import Timed
from .easing import linear


class Wait(Timed):
    def __init__(self, seconds, callback):
        super().__init__(seconds, linear)
        self.callback = callback

    def apply(self, progress):
        if progress >= 1.0 and self.callback is not None:
            callback, self.callback = self.callback, None
            callback()
