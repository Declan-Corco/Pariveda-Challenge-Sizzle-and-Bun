"""Puts a game on screen: its own small 3D scene, seen through an angled camera, with a 2D pygame layer on top.

    game.set_ui(GameScreen(ctx, my_game, aspect))

`my_game` offers:
    update()        called exactly TICKS_PER_SECOND times a second, however fast the window draws, so a game
                    can move things a fixed number of pixels per update without any timing maths
    draw(surface)   paint the 2D layer (score, particles...) onto a see-through GAME_WIDTH x GAME_HEIGHT
                    surface, cleared every frame; anything not painted shows the 3D scene behind
    key_down(key)   a key was pressed (a pygame key code); Esc is left to the window, which quits

The game itself still thinks in flat GAME_WIDTH x GAME_HEIGHT pixel coordinates. The 3D scene lays those out on
the ground (x across at FIELD_SCALE metres per pixel, y toward the camera at FIELD_DEPTH_SCALE), and the camera looks down on
that field from behind the player's end at an angle. A model moved to (x, y) floats MODEL_HEIGHT above that spot
and casts a real-time shadow from the scene's sun onto the floor; to_screen(x, y) gives where that same spot is
on the 2D layer, so particles and other 2D effects line up with the models.

The scene is drawn over whatever the main scene drew this frame (the TV, which fills the window by now), fading
in from black when the screen opens and out again on close(on_done), like the menus. release() destroys it.
"""

import math
import os

import glm
import moderngl
import numpy as np
import pygame

from Engine.camera import Camera
from Engine.effects.animator import Animator
from Engine.scene import Scene
from scenes import primitives       # the same module the engine's scenes already loaded

from .fade import Fade
from .quad import QuadRenderer

GAME_WIDTH = 960
GAME_HEIGHT = 540
TICKS_PER_SECOND = 60
_TICK = 1.0 / TICKS_PER_SECOND
_MAX_TICKS_PER_FRAME = 5        # after a stall (loading, dragging the window) skip ahead instead of racing

FIELD_SCALE = 0.01              # metres per game pixel across (models are sized by this too)
FIELD_DEPTH_SCALE = 0.013       # metres per game pixel toward the camera: stretched so the angled view fills the screen
MODEL_HEIGHT = 0.35             # metres above the floor that models float, so their shadows show beside them
FLOOR_SIZE = 40.0               # metres; much bigger than the field so its edge never shows
# The camera looks down at CAMERA_PITCH degrees through a narrow lens from far back, so the far rows of the
# field are nearly as big as the near ones, and is moved in as close as it can while the camera bounds (see
# set_camera_bounds) still fit on screen - so whatever area the game says matters fills the picture.
CAMERA_PITCH = -55.0
CAMERA_FOV = 15.0               # vertical, degrees: narrow, so near and far look almost the same size
FRAME_MARGIN = 0.96             # the bounds fill this much of the screen, leaving a sliver of edge

# Lit like the dining room: a soft, warm overhead light (shadows land almost straight under things) and a
# strong warm fill, so shadows are gentle rather than dark.
SUN_DIRECTION = (0.25, 1.0, 0.3)
SUN_COLOR = (1.0, 0.86, 0.68)
SUN_INTENSITY = 0.8
AMBIENT_ABOVE = (0.62, 0.5, 0.38)       # light on surfaces facing up
AMBIENT_BELOW = (0.32, 0.25, 0.18)      # ...and facing down
CLEAR_COLOR = (0.05, 0.04, 0.07)


class GameScreen:
    def __init__(self, ctx, game, aspect=16.0 / 9.0, fade_duration=0.4):
        self.ctx = ctx
        self.game = game
        self.alpha = 0.0
        self.closing = False

        self.scene = Scene(ctx, recalculate_shadows=False)
        self.scene.light_dir = glm.normalize(glm.vec3(SUN_DIRECTION))
        self.scene.light_color = glm.vec3(SUN_COLOR)
        self.scene.light_intensity = SUN_INTENSITY
        self.scene.environment_sky_color = AMBIENT_ABOVE
        self.scene.environment_ground_color = AMBIENT_BELOW
        self.camera = Camera(fov=CAMERA_FOV, aspect=aspect, near=0.1, far=100.0)
        self.camera.yaw, self.camera.pitch = -90.0, CAMERA_PITCH       # looking down the field, away from the player
        self.camera.update_vectors()
        self._bounds = (0.0, 0.0, float(GAME_WIDTH), float(GAME_HEIGHT))
        self._bounds_height = MODEL_HEIGHT * 2.0
        self._fitted_aspect = None

        self._quads = QuadRenderer(ctx)
        self._surface = pygame.Surface((GAME_WIDTH, GAME_HEIGHT), pygame.SRCALPHA)
        self._texture = self._quads.upload(self._surface)
        self._texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        black = pygame.Surface((1, 1), pygame.SRCALPHA)
        black.fill((0, 0, 0, 255))
        self._black = self._quads.upload(black)
        self._clock = 0.0
        self._originals = {}        # model path -> (material groups, local centre, local bottom, local width, local height)
        self._models = []           # every model handed out by add_model and not removed yet
        self._animator = Animator()
        self._animator.add(Fade(self, 0.0, 1.0, fade_duration))

    # ------------------------------------------------------------- input
    def handle_event(self, event):
        """Keys go to the game (except Esc); mouse clicks are swallowed so nothing behind reacts."""
        if self.closing:
            return True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return False
            self.game.key_down(event.key)
            return True
        return event.type in (pygame.KEYUP, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)

    def close(self, on_done=None, duration=0.4):
        """Fade out (the game stops updating at once), then call on_done()."""
        if not self.closing:
            self.closing = True
            self._animator = Animator()
            self._animator.add(Fade(self, self.alpha, 0.0, duration, on_done=on_done))

    # -------------------------------------------------------- the field
    def to_world(self, x, y, height=MODEL_HEIGHT):
        """The 3D point `height` metres above game pixel (x, y) on the field."""
        return glm.vec3((x - GAME_WIDTH / 2.0) * FIELD_SCALE, height, (y - GAME_HEIGHT / 2.0) * FIELD_DEPTH_SCALE)

    def to_screen(self, x, y, lift=None):
        """Where the 3D point above game pixel (x, y) shows on the 2D layer, as (x, y) pixels of it: at the height
        floating models fly at, or `lift` game pixels up off the floor if given."""
        height = MODEL_HEIGHT if lift is None else lift * FIELD_SCALE
        clip = self.camera.get_projection_matrix() * self.camera.get_view_matrix() * glm.vec4(self.to_world(x, y, height), 1.0)
        if clip.w <= 1e-6:
            return -1000.0, -1000.0         # behind the camera: off the layer
        fraction_x, fraction_y = self._picture_fraction(self.camera.aspect)
        screen_x = (clip.x / clip.w / fraction_x * 0.5 + 0.5) * GAME_WIDTH
        screen_y = (-clip.y / clip.w / fraction_y * 0.5 + 0.5) * GAME_HEIGHT
        return screen_x, screen_y

    def set_camera_bounds(self, left, top, right, bottom, height=0.0):
        """The part of the field (game pixels) the camera keeps in view - where things actually move. The camera
        moves in until this area, from the floor up to the top of the floating models (or `height` game pixels
        up, if that's higher - for things stacked tall), fills the screen."""
        self._bounds = (float(left), float(top), float(right), float(bottom))
        self._bounds_height = max(MODEL_HEIGHT * 2.0, float(height) * FIELD_SCALE)
        self._fitted_aspect = None          # refit on the next frame

    def set_camera_angle(self, pitch):
        """How steeply the camera looks down, in degrees below level: about 55 looks down on the field, about 25
        looks at it more from the side (for seeing things stacked up)."""
        self.camera.pitch = -abs(float(pitch))
        self.camera.update_vectors()
        self._fitted_aspect = None

    def _fit_camera(self, aspect):
        """Put the camera as close as it can be, at its fixed angle, with every corner of the bounds on screen."""
        camera = self.camera
        camera.aspect = aspect
        left, top, right, bottom = self._bounds
        corners = []
        for x in (left, right):
            for y in (top, bottom):
                for height in (0.0, self._bounds_height):
                    corners.append(self.to_world(x, y, height))
        target = sum(corners, glm.vec3(0.0)) / len(corners)
        front = glm.vec3(camera.front)
        right_axis = glm.normalize(glm.cross(front, glm.vec3(camera.up)))
        up_axis = glm.cross(right_axis, front)
        tan_half = math.tan(math.radians(camera.fov) / 2.0)
        camera.near, camera.far = 0.1, 1000.0

        distance = 1.0
        for _ in range(4):          # fit the distance, then re-centre (perspective shrinks the far side) and refit
            low, high = 0.1, 500.0
            for _ in range(40):
                middle = (low + high) / 2.0
                camera.position = target - front * middle
                if self._corners_fit(corners, FRAME_MARGIN):
                    high = middle
                else:
                    low = middle
            distance = high
            camera.position = target - front * distance
            xs, ys = self._projected(corners)
            shift_x = (min(xs) + max(xs)) / 2.0
            shift_y = (min(ys) + max(ys)) / 2.0
            target = (target + right_axis * (shift_x * distance * tan_half * aspect)
                      + up_axis * (shift_y * distance * tan_half))
        camera.position = target - front * distance

        # A tight near/far range keeps the sun's shadow maps sharp (they're spread across it); far reaches the
        # floor at the top edge of the picture so the floor never visibly ends.
        camera.near = max(0.1, distance * 0.5)
        top_ray_angle = math.radians(-camera.pitch - camera.fov / 2.0)
        floor_reach = camera.position.y / math.sin(top_ray_angle) if top_ray_angle > 0.05 else distance * 4.0
        camera.far = max(floor_reach * 1.2, distance * 2.0) + 1.0
        self._fitted_aspect = aspect

    def _projected(self, points):
        view_proj = self.camera.get_projection_matrix() * self.camera.get_view_matrix()
        xs, ys = [], []
        for point in points:
            clip = view_proj * glm.vec4(point, 1.0)
            w = max(clip.w, 1e-6)
            xs.append(clip.x / w)
            ys.append(clip.y / w)
        return xs, ys

    def _corners_fit(self, corners, margin):
        view_proj = self.camera.get_projection_matrix() * self.camera.get_view_matrix()
        for point in corners:
            clip = view_proj * glm.vec4(point, 1.0)
            if clip.w <= 1e-6 or abs(clip.x / clip.w) > margin or abs(clip.y / clip.w) > margin:
                return False
        return True

    def add_background(self, image_path, tiles_across=4.0):
        """Cover the floor with the picture at `image_path`, tiled `tiles_across` times across the field's width
        (use a seamless one). It catches the models' shadows."""
        tile_size = GAME_WIDTH * FIELD_SCALE / tiles_across
        repeat = FLOOR_SIZE / tile_size
        # Cached by folder and file name: every game calls its picture background.jpg, so the name alone would
        # hand one game another game's floor
        folder = os.path.basename(os.path.dirname(os.path.abspath(image_path)))
        name = f"game_floor_{folder}_{os.path.splitext(os.path.basename(image_path))[0]}_{tiles_across:g}"
        plane = primitives.textured_plane(name, image_path, FLOOR_SIZE, FLOOR_SIZE, (repeat, repeat))
        self.scene.add_static(plane, position=glm.vec3(0.0), rotation=glm.radians(glm.vec3(-90.0, 0.0, 0.0)))

    # ---------------------------------------------------------- models
    def add_model(self, path, width, on_floor=False):
        """A copy of the glb at `path` (every material kept), sized `width` game pixels across. Returns a handle
        for move_model / remove_model; it isn't drawn until move_model first places it. Each path is loaded
        once and its GPU data shared by every copy. A model floats MODEL_HEIGHT above the floor, centred there,
        unless on_floor: then it stands on the floor (furniture)."""
        if path not in self._originals:
            groups = self.scene.load_prop_groups(path)
            boxes = [self.scene._get_local_aabb(group) for group in groups]
            boxes = [box for box in boxes if box is not None]
            mins = np.min([box[0] for box in boxes], axis=0) if boxes else np.zeros(3)
            maxs = np.max([box[1] for box in boxes], axis=0) if boxes else np.ones(3)
            centre = glm.vec3(*((mins + maxs) / 2.0))
            self._originals[path] = (groups, centre, float(mins[1]), max(float(maxs[0] - mins[0]), 1e-6),
                                     float(maxs[1] - mins[1]))
        groups, centre, bottom, model_width, model_height = self._originals[path]
        pivot = glm.vec3(centre.x, bottom, centre.z) if on_floor else centre
        scale = width * FIELD_SCALE / model_width
        model = {"copies": [dict(group) for group in groups], "pivot": pivot,
                 "height": 0.0 if on_floor else MODEL_HEIGHT,
                 "scale": scale, "tall": model_height * scale / FIELD_SCALE, "shown": False}
        self._models.append(model)
        return model

    def get_model_height(self, model):
        """How tall `model` is, in game pixels (at the size add_model gave it)."""
        return model["tall"]

    def move_model(self, model, x, y, spin=0.0, tilt=0.0, lift=0.0, roll=0.0):
        """Put `model` at game pixel (x, y) (floating, or standing on the floor - see add_model), raised `lift`
        game pixels higher, turned `spin` degrees about its up axis, tipped `tilt` degrees toward the camera and
        leaned `roll` degrees sideways (positive leans its top to the right), about its pivot."""
        position = self.to_world(x, y, model["height"] + lift * FIELD_SCALE)
        matrix = (glm.translate(glm.mat4(1.0), position)
                  * glm.rotate(glm.mat4(1.0), glm.radians(-roll), glm.vec3(0.0, 0.0, 1.0))
                  * glm.rotate(glm.mat4(1.0), glm.radians(spin), glm.vec3(0.0, 1.0, 0.0))
                  * glm.rotate(glm.mat4(1.0), glm.radians(tilt), glm.vec3(1.0, 0.0, 0.0))
                  * glm.scale(glm.mat4(1.0), glm.vec3(model["scale"]))
                  * glm.translate(glm.mat4(1.0), -model["pivot"]))
        for copy in model["copies"]:
            copy["transform"] = matrix
            copy["position"] = position
        if not model["shown"]:
            for copy in model["copies"]:
                self.scene.add_prop_object(copy)
            model["shown"] = True

    def remove_model(self, model):
        """Take `model` out of the scene for good."""
        for copy in model["copies"]:
            self.scene.remove_prop_object(copy)
            for key in ("_material_ubo", "_material_ubo_untinted"):     # the only GPU data a copy owns itself
                ubo = copy.pop(key, None)
                if ubo is not None:
                    ubo.release()
        if model in self._models:
            self._models.remove(model)

    def _picture_fraction(self, aspect):
        """How much of the window's width and height the letterboxed 2D layer covers."""
        game_aspect = GAME_WIDTH / GAME_HEIGHT
        if aspect >= game_aspect:
            return game_aspect / aspect, 1.0
        return 1.0, aspect / game_aspect

    # ------------------------------------------------------------ frame
    def update(self, dt):
        self._animator.update(dt)
        if not self.closing:
            self._clock = min(self._clock + dt, _TICK * _MAX_TICKS_PER_FRAME)
            while self._clock >= _TICK:
                self.game.update()
                self._clock -= _TICK
        self.scene.update(dt)

    def draw(self, ctx, width, height):
        if self.alpha <= 0.0:
            return
        if self._fitted_aspect != width / height:
            self._fit_camera(width / height)
        self.ctx.screen.use()
        self.ctx.viewport = (0, 0, width, height)
        self.ctx.clear(*CLEAR_COLOR)
        self.scene.render(self.camera)
        self.scene.present()

        self._surface.fill((0, 0, 0, 0))
        self.game.draw(self._surface)
        self._texture.write(pygame.image.tobytes(self._surface, "RGBA", False))
        scale = min(width / GAME_WIDTH, height / GAME_HEIGHT)
        w, h = int(GAME_WIDTH * scale), int(GAME_HEIGHT * scale)
        if self.alpha < 1.0:            # fading: the 3D scene comes up out of black
            self._quads.begin(width, height, 1.0 - self.alpha)
            self._quads.draw(self._black, 0, 0, width, height)
            self._quads.end()
        self._quads.begin(width, height, min(self.alpha, 1.0))
        self._quads.draw(self._texture, (width - w) // 2, (height - h) // 2, w, h)
        self._quads.end()

    def release(self):
        # The models' copies share their GPU data with the originals: take them out (and free the originals
        # once) before the scene releases everything else it holds.
        for model in list(self._models):
            self.remove_model(model)
        for groups, _centre, _bottom, _width, _height in self._originals.values():
            for group in groups:
                self.scene.release_prop_object(group)
        self._originals.clear()
        self.scene.destroy()
        self._black.release()
        self._texture.release()
        self._quads.release()
