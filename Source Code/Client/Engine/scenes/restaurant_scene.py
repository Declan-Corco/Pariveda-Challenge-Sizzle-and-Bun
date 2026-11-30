"""The restaurant interior (Assets/Models/Resturant.glb)."""

import math
import os

import glm
import numpy as np

from Engine.effects.skeletal_fade import FadeSkeletal
from Engine.effects.skeletal_lower import LowerSkeletal
from Engine.effects.skeletal_rest import RestSkeletal
from Engine.effects.skeletal_reveal import RevealSkeletal
from Engine.loading.gltf_camera import extract_camera_marker
from Engine.rendering import texture_filter
from Engine.scene import Scene

from . import primitives
from .registry import SceneSetup, register_scene

MODEL_PATH = "Assets/Models/Resturant.glb"

# A rigged TV on a long neck that stays hidden behind the counter until reveal_tv() raises it.
TV_PATH = "Assets/Models/TV/TV.glb"
TV_SCALE = 0.45
TV_FPS = 24                  # the TV clips were animated at 24 frames per second
TV_IDLE_LOOP_FRAMES = 48     # the Idle clip is 60 frames long but its loop repeats here: frame 48 is frame 0

# The TV's face is a plane glued to its Head bone, just in front of the recessed screen. Every .png in FACE_DIR is a
# face that set_tv_face can swap in by name. Sizes and offsets are in the TV model's own units (before TV_SCALE).
FACE_DIR = os.path.join("Assets", "TVFace")
DEFAULT_FACE = "Smile"
FACE_SIZE = 0.9                      # the screen is 1.15 wide and 1.01 tall
FACE_OFFSET = (0.0, 0.659, 0.566)    # screen centre above the Head joint, and a hair in front of the glass at z = 0.552
SCREEN_SIZE = (1.15, 1.01)           # width and height of the screen's glass
SCREEN_GLASS_Z = 0.552
SCREEN_FILL_MARGIN = 0.95            # zoom a little past the exact fit so no bezel shows at the edges
# Centred, about a metre behind the counter. The base is sunk below the floor so the folded-down start of
# the Rise clip is hidden, and the standing TV's screen (4.55 units up the model) ends up at the camera's
# eye height of 1.31 m: 1.31 - 4.55 * TV_SCALE.
TV_POSITION = (0.0, -0.74, -3.6)

# Props behind the counter. They're drawn as dynamic props, lit live by the room's point lights, so adding or
# moving one never needs the lightmaps re-baked. Each is (model, x, z, width in metres, turn in degrees, height of
# its base): turn 0 faces the camera (+z), 90 faces +x (stands against the left wall), -90 faces -x.
# The area behind the counter runs x -2.72..2.72 and z -2.65 (back of the counter) to -4.67 (the kitchen doorway);
# the kitchen runs back to its wall at z -8.28 under a 2.07 m ceiling. The counter top is 0.71 up.
DECOR = "Assets/Models/Decor/"
KITCHEN = "Assets/Models/Kitchen/"
DECORATIONS = [
    # Left back counter: three cabinets against the wall with the coffee machine, the shake blender and shakes
    (DECOR + "Cabinet.glb", -2.353, -3.05, 0.7, 90.0, 0.0),
    (DECOR + "Cabinet.glb", -2.353, -3.75, 0.7, 90.0, 0.0),
    (DECOR + "Cabinet.glb", -2.353, -4.45, 0.7, 90.0, 0.0),
    (DECOR + "CoffeeMachine.glb", -2.40, -3.05, 0.3, 90.0, 0.733),
    (DECOR + "CoffeeCup.glb", -2.22, -3.35, 0.09, 60.0, 0.733),
    (DECOR + "Blender.glb", -2.40, -3.75, 0.18, 90.0, 0.733),
    (KITCHEN + "Milkshake.glb", -2.42, -4.30, 0.09, 0.0, 0.733),
    (KITCHEN + "Milkshake.glb", -2.26, -4.55, 0.09, 40.0, 0.733),
    # Right back counter: a cabinet with the microwave on it, and the fridge
    (DECOR + "Cabinet.glb", 2.353, -3.05, 0.7, -90.0, 0.0),
    (DECOR + "Microwave.glb", 2.40, -3.05, 0.45, -90.0, 0.733),
    (DECOR + "Fridge.glb", 2.448, -4.20, 0.8, -90.0, 0.0),
    # On the front counter, clear of the middle where the TV rises: sauces and a takeout bag on the left, a
    # burger on a plate, a shake and a soda on the right
    (KITCHEN + "Ketchup.glb", -2.30, -1.90, 0.065, 0.0, 0.71),
    (KITCHEN + "Mustard.glb", -2.18, -2.02, 0.065, 0.0, 0.71),
    (DECOR + "TakeoutBag.glb", -1.75, -2.10, 0.14, 20.0, 0.71),
    (KITCHEN + "Plate.glb", 1.80, -1.95, 0.26, 0.0, 0.71),
    ("Assets/Models/Burger/Burger.glb", 1.80, -1.95, 0.14, -25.0, 0.725),
    (KITCHEN + "Milkshake.glb", 2.20, -2.05, 0.09, 0.0, 0.71),
    (DECOR + "Soda.glb", 2.40, -1.85, 0.1, 0.0, 0.71),
    # The kitchen line along the back wall, seen through the doorway: fridge, two stoves with a pot and a pan,
    # a cabinet with a cutting board, the sink, two more cabinets and wall cabinets over them
    (DECOR + "Fridge.glb", -2.32, -8.008, 0.8, 0.0, 0.0),
    (DECOR + "Stove.glb", -1.545, -7.887, 0.75, 0.0, 0.0),
    (DECOR + "Stove.glb", -0.795, -7.887, 0.75, 0.0, 0.0),
    (DECOR + "Cabinet.glb", -0.045, -7.887, 0.75, 0.0, 0.0),
    (DECOR + "Sink.glb", 0.705, -7.887, 0.75, 0.0, 0.0),
    (DECOR + "Cabinet.glb", 1.455, -7.887, 0.75, 0.0, 0.0),
    (DECOR + "Cabinet.glb", 2.205, -7.887, 0.75, 0.0, 0.0),
    (DECOR + "Pot.glb", -1.545, -7.85, 0.25, 0.0, 0.785),
    (DECOR + "FryingPan.glb", -0.795, -7.85, 0.25, 30.0, 0.785),
    (DECOR + "CuttingBoard.glb", -0.045, -7.85, 0.3, 90.0, 0.785),
    (DECOR + "WallCabinet.glb", 0.705, -8.05, 0.9, 0.0, 1.22),
    (DECOR + "WallCabinet.glb", 1.83, -8.05, 0.9, 0.0, 1.22),
]
# The chalkboard menu hangs on the strip of wall above the kitchen doorway (y 2.24..2.80), facing the camera
MENU_BOARD_IMAGE = "Assets/Images/menu_board.png"
MENU_BOARD_SIZE = (4.4, 0.5)
MENU_BOARD_POSITION = (0.0, 2.27, -4.655)          # the middle of its bottom edge

# Texels per lightmap side, per static object (the default of 256 is far too coarse here).
LIGHTMAP_RESOLUTION = 1024

# The start pose comes from this node in the GLB; the fallback is only used if it is missing.
CAMERA_MARKER = "CamDummy"
FALLBACK_POSE = ((0.0, 1.6, 6.5), -90.0, 0.0)      # position, yaw, pitch (degrees)


class RestaurantScene(Scene):
    def __init__(self, ctx):
        super().__init__(ctx, recalculate_shadows=False)
        texture_filter.use_nearest_mipmapped()      # nearest-neighbour texels, with mipmaps
        # Only the model's own point lights: no sun, no ambient, no skybox.
        self.light_intensity = 0.0
        self.set_ambient_intensity(0.0)
        # Every material fully rough and non-metallic (Blinn-Phong, no glossy highlights).
        self.add_static(MODEL_PATH, metallic=0.0, roughness=1.0)
        # Point lights light surfaces (and so show their textures) only through the baked
        # lightmaps, so they are added shadow-casting and baked. The bake is cached under
        # Assets/Lightmaps/RestaurantScene; delete it after changing lights or geometry.
        self.add_lights_from_glb(MODEL_PATH, cast_shadows=True)
        self.bake_static_lighting(lightmap_resolution=LIGHTMAP_RESOLUTION)
        # Invisible (and not casting a shadow) until it is revealed; same fully rough look as the room.
        self.tv = self.add_skeletal(
            TV_PATH, position=glm.vec3(TV_POSITION), scale=glm.vec3(TV_SCALE), metallic=0.0, roughness=1.0,
            visible_in_color=False, cast_shadow=False,
        )
        self.tv_face = self._make_tv_face()
        for path, x, z, width, turn, base in DECORATIONS:
            self.add_decoration(path, x, z, width, turn, base)
        width, height = MENU_BOARD_SIZE
        board = primitives.textured_plane(f"menu_board_{width:g}x{height:g}", MENU_BOARD_IMAGE, width, height)
        x, y, z = MENU_BOARD_POSITION
        self.add_decoration(board, x, z, width, 0.0, y)

    def add_decoration(self, path, x, z, width, turn=0.0, base=0.0):
        """Put a copy of the glb at `path` in the room as a still prop: `width` metres across, turned `turn`
        degrees about the vertical, centred on (x, z) with the bottom of it `base` metres up."""
        groups = self.load_prop_groups(path)
        boxes = [box for box in (self._get_local_aabb(group) for group in groups) if box is not None]
        low = np.min([box[0] for box in boxes], axis=0)
        high = np.max([box[1] for box in boxes], axis=0)
        pivot = glm.vec3((low[0] + high[0]) / 2.0, low[1], (low[2] + high[2]) / 2.0)
        scale = width / max(float(high[0] - low[0]), 1e-6)
        position = glm.vec3(x, base, z)
        matrix = (glm.translate(glm.mat4(1.0), position)
                  * glm.rotate(glm.mat4(1.0), glm.radians(turn), glm.vec3(0.0, 1.0, 0.0))
                  * glm.scale(glm.mat4(1.0), glm.vec3(scale))
                  * glm.translate(glm.mat4(1.0), -pivot))
        for group in groups:
            group["transform"] = matrix
            group["position"] = position
            self.add_prop_object(group)

    def reveal_tv(self, animator, delay=0.2):
        """Show the TV and play its Rise clip (then Idle), starting `delay` seconds from now."""
        loop_end = TV_IDLE_LOOP_FRAMES / TV_FPS
        animator.add(RevealSkeletal(self, self.tv, "Rise", "Idle", delay, idle_loop_end=loop_end, attached=[self.tv_face]))

    def lower_tv(self, animator, delay=0.0):
        """Play the TV's Rise clip backwards so it folds back down behind the counter, then hide it (undoes
        reveal_tv). Returns the animation, so it can be cut short if the TV is raised again before it's done."""
        return animator.add(LowerSkeletal(self, self.tv, "Rise", delay, attached=[self.tv_face]))

    def get_tv_rise_time(self):
        """How long the TV's Rise clip takes, in seconds."""
        return self.tv["skeleton"].animations["Rise"].duration

    def rest_tv(self, animator, blend_duration=0.25):
        """Stop the TV's Idle sway right now, lerp it quickly from the pose it was in to its skeleton's default
        pose, and leave it still."""
        animator.add(RestSkeletal(self, self.tv, blend_duration))

    def fade_tv_face(self, animator, duration=0.5):
        """Fade the face plane out over `duration` seconds so the bare screen shows; the TV itself stays."""
        animator.add(FadeSkeletal(self, self.tv_face, 1.0, 0.0, duration))

    def show_tv_face(self, animator, duration=0.5):
        """Fade the face plane back in over `duration` seconds (undoes fade_tv_face)."""
        animator.add(FadeSkeletal(self, self.tv_face, 0.0, 1.0, duration))

    def tv_screen_view(self, aspect, vertical_fov):
        """(position, front) for a camera with this aspect and vertical fov (degrees) to look straight at the
        TV's screen with the glass covering the whole picture. Read from the face plane's last drawn pose, so
        call it once the TV has settled (after rest_tv's blend)."""
        world = self.tv_face["transform"]
        normal = glm.normalize(glm.vec3(world[2]))      # the face plane faces its own +Z, out of the screen
        glass_centre = glm.vec3(world[3]) - normal * ((FACE_OFFSET[2] - SCREEN_GLASS_Z) * TV_SCALE)
        half_width = SCREEN_SIZE[0] * TV_SCALE / 2.0
        half_height = SCREEN_SIZE[1] * TV_SCALE / 2.0
        tan_half = math.tan(math.radians(vertical_fov) / 2.0)
        # Close enough that the glass reaches past both the sides and the top and bottom of the picture.
        distance = min(half_height / tan_half, half_width / (tan_half * aspect)) * SCREEN_FILL_MARGIN
        return glass_centre + normal * distance, -normal

    def _make_tv_face(self):
        """The face plane: hidden with the TV, glued to its Head bone, wearing the default face."""
        face = self.add_skeletal(
            primitives.skinned_plane("tv_face"), metallic=0.0, roughness=1.0,
            visible_in_color=False, cast_shadow=False,
        )
        self.set_skeletal_texture(face, self._face_path(DEFAULT_FACE))     # not texture_path: that drops the alpha
        placement = glm.translate(glm.mat4(1.0), glm.vec3(FACE_OFFSET)) * glm.scale(glm.mat4(1.0), glm.vec3(FACE_SIZE, FACE_SIZE, 1.0))
        self.attach_skeletal(face, self.tv, "Head", local_transform=placement)
        self.tv_face_name = DEFAULT_FACE
        return face

    @staticmethod
    def _face_path(name):
        return os.path.join(FACE_DIR, f"{name}.png")

    def get_tv_faces(self):
        """The names of the faces the TV can wear: every .png in Assets/TVFace, without the extension."""
        return sorted(os.path.splitext(f)[0] for f in os.listdir(FACE_DIR) if f.lower().endswith(".png"))

    def set_tv_face(self, name):
        """Swap the TV's face for the picture Assets/TVFace/<name>.png (see get_tv_faces for the names)."""
        if name not in self.get_tv_faces():
            raise ValueError(f"no TV face called {name!r}; available: {', '.join(self.get_tv_faces())}")
        self.set_skeletal_texture(self.tv_face, self._face_path(name))
        self.tv_face_name = name


def make_restaurant_scene(ctx):
    position, yaw, pitch = extract_camera_marker(MODEL_PATH, CAMERA_MARKER) or FALLBACK_POSE
    return SceneSetup(scene=RestaurantScene(ctx), camera_position=position,
                      camera_yaw=yaw, camera_pitch=pitch, clear_color=(0.0, 0.0, 0.0))


register_scene("restaurant", make_restaurant_scene)
