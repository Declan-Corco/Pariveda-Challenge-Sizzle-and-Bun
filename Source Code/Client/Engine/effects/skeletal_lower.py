"""Lower a revealed skeletal object: play its intro clip backwards, then hide it again (undoes RevealSkeletal)."""

from .animator import Timed
from .easing import linear


class LowerSkeletal(Timed):
    """Add to an Animator. `obj` is what Scene.add_skeletal returned. Blends from whatever pose it's in to the last
    frame of `clip` over `blend_duration` seconds, plays `clip` from its end back to its start, then hides `obj`
    and everything in `attached` (see Scene.attach_skeletal)."""

    def __init__(self, scene, obj, clip, delay=0.0, attached=(), blend_duration=0.25):
        self.clip_duration = obj["skeleton"].animations[clip].duration
        super().__init__(self.clip_duration + blend_duration, linear, delay)
        self.scene, self.obj, self.clip = scene, obj, clip
        self.attached = list(attached)
        self.blend_duration = blend_duration
        self.started = False

    def apply(self, progress):
        if self.elapsed < self.delay:
            return
        if not self.started:
            self.scene.set_skeletal_animation(self.obj, self.clip, blend_duration=self.blend_duration, loop=False,
                                              start_time=self.clip_duration)
            self.started = True
        # Scene.update moves the clip forward by a frame after this runs, so setting the time here each frame is
        # what makes it play backwards: hold the last frame while blending into it, then count down to 0
        played = self.elapsed - self.delay - self.blend_duration
        self.obj["anim_time"] = max(0.0, self.clip_duration - max(0.0, played))
        if progress >= 1.0:
            self.obj["visible_in_color"] = False
            self.obj["cast_shadow"] = False
            for other in self.attached:
                other["visible_in_color"] = False
            self.scene.set_skeletal_animation(self.obj, None, blend_duration=0.0)
