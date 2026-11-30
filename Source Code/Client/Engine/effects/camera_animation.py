"""Camera animations: CameraMove changes only the position, CameraMoveTurn also turns the camera."""

import math

import glm

from .animator import Timed
from .easing import ease_in_out, ease_out_cubic, ease_out_quart


class CameraMove(Timed):
    """Moves `camera.position` from `start` to `end`. The camera jumps to `start` immediately."""

    def __init__(self, camera, start, end, duration, easing=ease_out_cubic, delay=0.0):
        super().__init__(duration, easing, delay)
        self.camera = camera
        self.start, self.end = glm.vec3(start), glm.vec3(end)
        camera.position = glm.vec3(self.start)

    def apply(self, progress):
        self.camera.position = glm.mix(self.start, self.end, progress)


class CameraMoveTurn(Timed):
    """Moves the camera from where it is now to `end` while turning it to look along `front`, by lerping its
    yaw and pitch (the short way round). Start values are taken when this is created, so create it when the
    move should begin."""

    def __init__(self, camera, end, front, duration, easing=ease_in_out, delay=0.0):
        super().__init__(duration, easing, delay)
        self.camera = camera
        self.start, self.end = glm.vec3(camera.position), glm.vec3(end)
        self.start_yaw, self.start_pitch = camera.yaw, camera.pitch
        front = glm.normalize(glm.vec3(front))
        end_yaw = math.degrees(math.atan2(front.z, front.x))         # the inverse of Camera.update_vectors
        end_pitch = math.degrees(math.asin(max(-1.0, min(1.0, front.y))))
        self.yaw_change = (end_yaw - self.start_yaw + 180.0) % 360.0 - 180.0
        self.pitch_change = end_pitch - self.start_pitch

    def apply(self, progress):
        self.camera.position = glm.mix(self.start, self.end, progress)
        self.camera.yaw = self.start_yaw + self.yaw_change * progress
        self.camera.pitch = self.start_pitch + self.pitch_change * progress
        self.camera.update_vectors()


def move_and_turn_camera(camera, end, front, duration=1.2, easing=ease_in_out, delay=0.0):
    return CameraMoveTurn(camera, end, front, duration, easing, delay)


def move_camera(camera, start, end, duration=3.0, easing=ease_out_cubic, delay=0.0):
    return CameraMove(camera, start, end, duration, easing, delay)


def dolly_in(camera, distance=2.0, duration=3.0, easing=ease_out_cubic, delay=0.0):
    """Starts `distance` metres behind the camera's current position (opposite its facing
    direction) and glides forward into the current position."""
    end = glm.vec3(camera.position)
    return CameraMove(camera, end - glm.vec3(camera.front) * distance, end, duration, easing, delay)


def dolly_forward(camera, distance=5.0, duration=2.0, easing=ease_out_quart, delay=0.0):
    """Glides the camera `distance` metres further along its facing direction from where it is now."""
    start = glm.vec3(camera.position)
    return CameraMove(camera, start, start + glm.vec3(camera.front) * distance, duration, easing, delay)
