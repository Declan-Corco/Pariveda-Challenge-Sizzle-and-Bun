"""Fades a UI's opacity (its `alpha` attribute) in or out; shared by every screen."""

from Engine.effects.animator import Timed
from Engine.effects.easing import ease_in_out


class Fade(Timed):
    """Moves ui.alpha from `start` to `end`, then calls on_done once."""

    def __init__(self, ui, start, end, duration, delay=0.0, on_done=None):
        super().__init__(duration, ease_in_out, delay)
        self.ui, self.start, self.end, self.on_done = ui, start, end, on_done

    def apply(self, progress):
        self.ui.alpha = self.start + (self.end - self.start) * progress

    def update(self, dt):
        done = super().update(dt)
        if done and self.on_done is not None:
            callback, self.on_done = self.on_done, None
            callback()
        return done
