"""Fade a skeletal object's opacity in or out."""

from .animator import Timed
from .easing import linear


class FadeSkeletal(Timed):
    """Add to an Animator. Fades `obj` (what Scene.add_skeletal returned) from opacity `start` to `end` over
    `duration` seconds (1 solid, 0 gone; see Scene.set_skeletal_opacity). A fade in shows the object first;
    a fade out to 0 hides it at the end and sets it solid again, ready for the next time it is shown."""

    def __init__(self, scene, obj, start, end, duration, easing=linear, delay=0.0):
        super().__init__(duration, easing, delay)
        self.scene, self.obj = scene, obj
        self.start, self.end = float(start), float(end)

    def apply(self, progress):
        if self.elapsed < self.delay:
            return
        if self.end > 0.0:
            self.obj["visible_in_color"] = True
        if progress >= 1.0 and self.end <= 0.0:
            self.obj["visible_in_color"] = False
            self.scene.set_skeletal_opacity(self.obj, 1.0)
        else:
            self.scene.set_skeletal_opacity(self.obj, self.start + (self.end - self.start) * progress)
