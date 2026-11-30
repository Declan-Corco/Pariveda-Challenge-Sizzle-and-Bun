"""Reveal a hidden skeletal object: show it, play an intro clip once, then loop an idle clip."""

from .animator import Timed
from .easing import linear


class RevealSkeletal(Timed):
    """Add to an Animator. `obj` is what Scene.add_skeletal returned, created with visible_in_color=False."""

    def __init__(self, scene, obj, intro_clip, idle_clip, delay=0.0, idle_loop_end=None, attached=()):
        super().__init__(obj["skeleton"].animations[intro_clip].duration, linear, delay)
        self.scene, self.obj = scene, obj
        self.intro_clip, self.idle_clip = intro_clip, idle_clip
        self.idle_loop_end = idle_loop_end      # seconds; the idle clip wraps here instead of at its own end
        self.attached = list(attached)          # objects glued to obj (see Scene.attach_skeletal), shown with it
        self.started = False

    def apply(self, progress):
        if not self.started and self.elapsed >= self.delay:
            self.obj["visible_in_color"] = True
            self.obj["cast_shadow"] = True
            for other in self.attached:
                other["visible_in_color"] = True
            self.scene.set_skeletal_animation(self.obj, self.intro_clip, blend_duration=0.0, loop=False)
            self.started = True
        if progress >= 1.0:
            self.scene.set_skeletal_animation(
                self.obj, self.idle_clip, blend_duration=0.0, loop_end=self.idle_loop_end
            )
