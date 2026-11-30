"""Time-based visual effects, independent of any particular scene.

    easing            easing curves, t in [0, 1] -> [0, 1]
    animator          Animator: runs animations (anything with update(dt) -> finished?)
    glow              Glow: a soft bloom over the whole picture
    skeletal_reveal   RevealSkeletal: show a hidden rigged model and play its intro clip
    skeletal_rest     RestSkeletal: lerp a rigged model to its default pose, then stop animating it
    skeletal_fade     FadeSkeletal: fade a rigged model's opacity in or out
    wait              Wait: call a function after some seconds
    fade              ScreenFade + fade_from_black / fade_to_black
    camera_animation  CameraMove + dolly_in / move_camera, CameraMoveTurn + move_and_turn_camera
    intro             play_intro: fade from black + dolly in, composed from the above
"""

from .animator import Animator
from .camera_animation import (
    CameraMove,
    CameraMoveTurn,
    dolly_forward,
    dolly_in,
    move_and_turn_camera,
    move_camera,
)
from .glow import Glow
from .skeletal_fade import FadeSkeletal
from .skeletal_rest import RestSkeletal
from .skeletal_reveal import RevealSkeletal
from .wait import Wait
from .fade import ScreenFade, fade_from_black, fade_to_black
from .intro import play_intro
