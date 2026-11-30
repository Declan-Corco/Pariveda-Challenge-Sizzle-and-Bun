"""The game-start intro: fade in from black while the camera glides forward into place."""

from .camera_animation import dolly_in
from .easing import ease_out_quart
from .fade import fade_from_black


def play_intro(animator, camera, fade, fade_duration=0.8, dolly_distance=5.0, dolly_duration=2.0,
               dolly_easing=ease_out_quart):
    """Queue the intro on `animator`. Call after the camera is at its default pose."""
    animator.add(dolly_in(camera, dolly_distance, dolly_duration, dolly_easing))
    animator.add(fade_from_black(fade, fade_duration))
