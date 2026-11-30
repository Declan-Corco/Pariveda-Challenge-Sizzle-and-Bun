"""The walk up to the TV behind the restaurant's counter for the games, and back again.

    tv = TvGames(["Welcome!", "Let's play!"])
    tv.open(application, on_ready)      # hide the menu, step up to the counter and raise the TV (it says its lines
                                        # the first time only), then zoom in until its screen fills the window
                                        # and call on_ready() - show the games list then
    tv.close(application, on_done)      # zoom back out while the TV folds away behind the counter, then on_done()

`application` is the Engine's Application (its camera, animator, scene and UI). The scene has to be the restaurant,
which owns the TV (reveal_tv, rest_tv, lower_tv, fade_tv_face, show_tv_face, tv_screen_view).
"""

import glm

from effects import Wait, dolly_forward, move_and_turn_camera
from ui import TextBox

DOLLY_DISTANCE = 2.8        # metres the camera steps toward the counter
TALK_DELAY = 2.2            # seconds after the TV starts rising before it talks (the first time)
RISE_EXTRA = 0.35           # the rise starts a moment after it's asked for, and settles into its idle sway at the end
SETTLE_DELAY = 0.4          # seconds for the TV to come to rest before zooming in
ZOOM_TIME = 1.2             # seconds for the camera to zoom in to the screen, or back out
FACE_FADE_TIME = 0.5        # seconds for the TV's face to fade off its screen, or back on


class TvGames:
    def __init__(self, dialogue):
        self.dialogue = list(dialogue)
        self.introduced = False         # the TV only says its lines the first time
        self.lowering = None            # the TV folding away, if it's still going
        self.start_position = None      # where the camera was before walking up, to walk back to
        self.start_front = None
        self.on_ready = None

    def open(self, application, on_ready):
        self.on_ready = on_ready
        if application.ui is not None:
            application.ui.close(lambda: application.set_ui(None))
        self.start_position = glm.vec3(application.camera.position)
        self.start_front = glm.vec3(application.camera.front)
        # Opened again while the TV was still folding away: it rises from wherever it got to
        if self.lowering is not None:
            self.lowering.finished = True
            self.lowering = None
        application.animator.add(dolly_forward(application.camera, distance=DOLLY_DISTANCE))
        application.scene.reveal_tv(application.animator)
        if self.introduced:
            rise_time = application.scene.get_tv_rise_time() + RISE_EXTRA
            application.animator.add(Wait(rise_time, lambda: self.settle(application)))
        else:
            application.animator.add(Wait(TALK_DELAY, lambda: self.speak(application)))

    def speak(self, application):
        """The TV's lines in a text box, one letter at a time; once they're read it settles and zooms in."""
        box = TextBox(application.ctx, self.dialogue, speaker="TV",
                      on_finish=lambda: self.settle(application), on_done=lambda: application.set_ui(None))
        application.set_ui(box)

    def settle(self, application):
        application.scene.rest_tv(application.animator)
        self.introduced = True
        application.animator.add(Wait(SETTLE_DELAY, lambda: self.zoom_in(application)))

    def zoom_in(self, application):
        """Fade the face off the TV and move the camera until its screen fills the window."""
        application.scene.fade_tv_face(application.animator, FACE_FADE_TIME)
        position, front = application.scene.tv_screen_view(application.camera.aspect, application.camera.fov)
        application.animator.add(move_and_turn_camera(application.camera, position, front, ZOOM_TIME))
        application.animator.add(Wait(ZOOM_TIME, self.on_ready))

    def close(self, application, on_done):
        if application.ui is not None:
            application.ui.close(lambda: application.set_ui(None))
        application.scene.show_tv_face(application.animator, FACE_FADE_TIME)
        application.animator.add(move_and_turn_camera(application.camera, self.start_position, self.start_front,
                                                      ZOOM_TIME))
        self.lowering = application.scene.lower_tv(application.animator)
        application.animator.add(Wait(ZOOM_TIME, on_done))
