"""Settle a skeletal object into its skeleton's default pose, then stop animating it."""

from .animator import Timed
from .easing import linear


class RestSkeletal(Timed):
    """Add to an Animator. Lerps `obj` (what Scene.add_skeletal returned) from its current pose to the
    skeleton's default pose over `blend_duration` seconds, then clears its clip so nothing animates any more."""

    def __init__(self, scene, obj, blend_duration=0.8, delay=0.0):
        super().__init__(blend_duration + 0.1, linear, delay)       # a little past the blend so it finishes first
        self.scene, self.obj, self.blend_duration = scene, obj, blend_duration
        self.started = False

    def apply(self, progress):
        if not self.started and self.elapsed >= self.delay:
            self.scene.set_skeletal_rest_pose(self.obj, self.blend_duration)
            self.started = True
        if progress >= 1.0:
            self.scene.set_skeletal_animation(self.obj, None, blend_duration=0.0)
