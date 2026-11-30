"""The Scene: owns the GL programs and object lists, and composes the feature mixins
(static/dynamic/skeletal objects, lighting, shadows, reflections, frame rendering)."""

from __future__ import annotations

import moderngl
import glm

from pathlib import Path
from Engine.audio.sound_manager import SoundManager
from Engine.physics.physics_world import PhysicsWorld
from Engine.rendering.pbr_shader import create_program, create_morph_program
from Engine.shadows.shadow_module import CascadedShadowMap
from Engine.lighting.lightmap_baker import (
    create_bake_program,
    create_dilate_program,
    create_dilate_quad_vao,
    create_blur_program,
    create_blur_quad_vao,
)
from Engine.rendering.skeletal_shader import create_skeletal_program, create_skeletal_shadow_program
from Engine.rendering.skybox import create_skybox_program, create_equirect_skybox_program
from .audio import AudioMixin
from .baking import BakingMixin
from .culling import CullingMixin
from .dynamic_objects import DynamicObjectsMixin
from .environment import EnvironmentMixin
from .frame_renderer import FrameRendererMixin
from .gl_utils import _release
from .lights import LightsMixin
from .map_markers import MapMarkersMixin
from .reflections import ReflectionsMixin
from .shadow_pass import ShadowPassMixin
from .shadow_programs import create_morph_shadow_program, create_shadow_program
from .simulation import SimulationMixin
from .skeletal_animation import SkeletalAnimationMixin
from .skeletal_objects import SkeletalObjectsMixin
from .static_objects import StaticObjectsMixin
from .viewmodels import ViewmodelsMixin


class Scene(
    StaticObjectsMixin,
    DynamicObjectsMixin,
    SkeletalObjectsMixin,
    SkeletalAnimationMixin,
    ViewmodelsMixin,
    EnvironmentMixin,
    ReflectionsMixin,
    LightsMixin,
    MapMarkersMixin,
    AudioMixin,
    BakingMixin,
    ShadowPassMixin,
    CullingMixin,
    SimulationMixin,
    FrameRendererMixin,
):
    def __init__(self, ctx, recalculate_shadows=True):
        self.ctx = ctx

        # If True, bake_static_lighting() recomputes lighting from scratch
        # and saves it to disk. If False, it loads the previously-saved
        # lightmaps instead of re-baking, which is much faster - useful
        # once you're happy with the lighting and don't want to pay the
        # bake cost on every launch. Falls back to baking automatically if
        # the cached files aren't there yet (e.g. first run).
        self.recalculate_shadows = recalculate_shadows
        self.lightmap_dir = Path("Assets/Lightmaps") / self.__class__.__name__

        # World-space Y below which the local player dies instantly (falling out of the
        # map, off a cliff into the void, etc.) - checked once per frame in app.py's main
        # loop against the player capsule's own feet/centre height. None (the default)
        # means no kill plane at all for this scene - a scene has to opt in by setting this
        # in its own __init__ (see MainMapScene for a real value), since a scene with no
        # real bounds yet (or one that's deliberately open, like a space/sky map) shouldn't
        # suddenly start killing players who've simply wandered somewhere low.
        self.min_height = None

        self.static_objects = []
        self._static_cull = None      # see _visible_statics
        self._static_render_cache = None      # see _static_render_arrays
        self.dynamic_objects = []
        self.skeletal_objects = []
        # Spawned by add_actors_from_glb - see Modules/Actors/actor_base.py's
        # own module docstring. Generic on purpose: update() below just calls
        # .update(dt) on every entry, with no notion of which actor TYPE any
        # of them are - exactly like dynamic_objects' own loop already treats
        # every prop generically regardless of what kind it is.
        self.actors = []
        self.viewmodel_objects = []   # see add_viewmodel
        self.gibs = None              # Modules/Gore GibManager, made by the game when it wants one
        self._light_cells = {}        # see _mover_lighting
        self._pose_clocks = {}        # see update(): one clock per skeletal update rate
        self._model_cache = None      # see _get_model_matrix: id(obj) -> matrix, only during render()
        # Optional callable run just before the viewmodels are drawn, so it can
        # put something behind the first-person gun and arms (a muzzle flash).
        self.before_viewmodels = None
        self._attachments = []        # see attach_skeletal
        self._skeletal_view_proj = None
        self.point_lights = []
        # Built by _build_light_probe_grid (called from bake_static_
        # lighting) - see light_probes.py's own docstring for what this
        # is and why _nearest_point_lights samples it instead of doing a
        # live physics raycast per light per frame. None until then, and
        # None permanently for a scene with no point lights.
        self.light_probe_grid = None
        self.sound_manager = SoundManager()
        self.physics = PhysicsWorld()


        self.light_dir = glm.vec3(0.5, 1.0, 0.8)

        # The directional (sun) light's own color and brightness -
        # separate from light_dir, which only ever controlled its
        # direction (its vector's magnitude does nothing; the shader
        # normalizes it). Defaults match the shader's old hardcoded
        # behavior exactly (implicitly white at a fixed 2.0 multiplier)
        # so existing scenes look unchanged unless a scene overrides
        # these, same pattern as light_dir itself.
        self.light_color = glm.vec3(1.0, 1.0, 1.0)
        self.light_intensity = 2.0

        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<"
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"

        self.pbr_program = create_program(self.ctx)
        self.morph_program = create_morph_program(self.ctx)

        self.shadow_program = create_shadow_program(self.ctx)
        self.morph_shadow_program = create_morph_shadow_program(self.ctx)

        # This cascade set holds ONLY dynamic/skeletal (movable) casters
        # - static geometry's own shadow contribution comes from self.
        # _static_shadow_texture instead (see _ensure_static_shadow_map/
        # _render_shadows), a single fixed map built once rather than
        # redrawn into a cascade every frame. Cheap to render every
        # frame: only however many dynamic/skeletal objects the scene
        # actually has - a handful of low-poly meshes, nothing like the
        # full static map.
        #
        # Passed once to bind_frame_uniforms' own shadow_manager param at
        # every call site - the fragment shader's calculate_shadow AND
        # calculate_movable_shadow both read straight off the resulting
        # u_shadow_maps/u_light_mvps (see calculate_cascade_shadow's own
        # comment), so there's only ever one binding of this cascade's
        # textures/matrices per bind_frame_uniforms call now. A second,
        # separately-fit "movable_shadow_manager" cascade set (and a
        # second GLSL uniform set/binding function to match) used to
        # exist here, rendering and binding this exact same content a
        # second time for no actual difference - confirmed as pure
        # redundant GPU work, and disproportionately expensive for
        # _render_transparent_objects specifically (a pass with few
        # objects, where this per-call fixed cost dominated far more
        # than it did in the main scene loop's many-objects case) - once
        # static casters were moved out of the main cascade set and into
        # the fixed static map instead (see git history if the old two-
        # manager split is ever needed again for some new reason).
        self.shadow_manager = CascadedShadowMap(self.ctx)
        # Built lazily, once, the first time _render_shadows runs (see
        # _ensure_static_shadow_map) - not here, since a Scene
        # subclass's own static objects haven't been added yet at this
        # point in __init__.
        self._static_shadow_texture = None
        self._static_shadow_light_vp = None
        # Deliberately higher than shadow_manager's own 2048
        # (CascadedShadowMap's default) - this single fixed map covers
        # the WHOLE static scene at once rather than
        # being tightly re-fit to just the camera's near cascade slice
        # the way the old per-frame static redraw was, so it needs more
        # texels to make up for that lost precision.
        self.static_shadow_resolution = 4096
        self.bake_program = create_bake_program(self.ctx)
        # See lightmap_baker.py's own dilate_lightmap - fills the empty
        # padding gap generate_lightmap_uvs leaves around each chart
        # with a plausible extension of that chart's own nearby baked
        # color, so bilinear sampling at a chart's own edge doesn't
        # blend toward the gap's cleared-black default (visible as a
        # dark seam/border around every lightmapped surface). Created
        # once here, same as self.bake_program - the geometry (a plain
        # fullscreen quad) and compiled program never change between
        # Scene.bake_static_lighting calls or objects.
        self.dilate_program = create_dilate_program(self.ctx)
        self.dilate_quad_vao, self.dilate_quad_vbo = create_dilate_quad_vao(self.ctx, self.dilate_program)
        self.blur_program = create_blur_program(self.ctx)
        self.blur_quad_vao, self.blur_quad_vbo = create_blur_quad_vao(self.ctx, self.blur_program)
        self.skeletal_program = create_skeletal_program(self.ctx)
        self.skeletal_shadow_program = create_skeletal_shadow_program(self.ctx)

        self.skybox_program = create_skybox_program(self.ctx)
        self.skybox_textures = None
        self.skybox_average_colors = None
        self.skybox_vao = None
        self.skybox_vbo = None
        self.skybox_edge_fade = 0.05

        self.equirect_skybox_program = create_equirect_skybox_program(self.ctx)
        self.equirect_skybox_texture = None
        self.equirect_skybox_vao = None
        self.equirect_skybox_vbo = None
        self.equirect_exposure = 1.0
        self.equirect_is_hdr = True

        # Hemisphere ("skylight"-style) ambient term derived from
        # whichever skybox is loaded (see add_skybox/add_equirect_skybox
        # and pbr_shader.py's u_sky_color/u_ground_color) - dim neutral
        # gray until a skybox actually sets these, close to the flat
        # ambient constant this replaced.
        self.environment_sky_color = (0.025, 0.025, 0.025)
        self.environment_ground_color = (0.025, 0.025, 0.025)
        # The RAW (pre-ambient_intensity, pre-exposure-for-equirect)
        # average colors add_skybox/add_equirect_skybox actually derived
        # from the loaded texture - kept around so set_ambient_intensity
        # below can be called at any time afterward (even repeatedly, to
        # re-tune) and recompute environment_sky_color/ground_color from
        # the real base values, rather than needing the skybox reloaded
        # from disk just to change this one multiplier.
        self._base_sky_color = self.environment_sky_color
        self._base_ground_color = self.environment_ground_color
        # 1.0 = neutral (today's existing brightness, unchanged) - see
        # set_ambient_intensity's own docstring.
        self.ambient_intensity = 1.0

        # See update()'s own comment - drives pbr_shader.py's u_time.
        self._elapsed_time = 0.0
        # Plain incrementing frame counter - drives pbr_shader.py's
        # u_frame_offset, which only exists to vary ssr_reflect's dither
        # pattern frame to frame (see that uniform's own comment).
        self._frame_count = 0

        # Set up by enable_screen_space_reflections() - None (the
        # feature's default-off state) until then. See that method's
        # own docstring.
        self._ssr_fbo = None
        self._ssr_depth_fbo = None
        self._ssr_color_texture = None
        self._ssr_depth_texture = None
        self._ssr_resolution = None
        # The offscreen target a scene with SSR renders into instead of the screen (see
        # Modules/Graphics/scene_target.py): its colour + depth ARE the SSR inputs, so no depth redraw or
        # screen copy is needed. None = the older grab-and-redraw path (or no SSR). _screen_override is
        # the framebuffer this frame's passes draw into while the target is in use.
        self._target = None
        self._screen_override = None

    def destroy(self):
        # Actors first, before their own objs/body are ripped out from
        # under them by the static_objects/dynamic_objects/physics teardown
        # below - ActorBase.destroy() is what actually calls remove_static_
        # object/remove_dynamic_object/physics.remove_body for each one, so
        # running it after those would double-release (or release nothing,
        # if iterating an already-cleared list).
        for actor in self.actors:
            actor.destroy()
        self.actors = []
        if self.gibs is not None:
            self.gibs.destroy()
            self.gibs = None
        for obj in self.static_objects:
            self._release_object(obj)
        for obj in self.dynamic_objects:
            self._release_object(obj)
        for obj in self.skeletal_objects:
            self._release_skeletal_object(obj)
        # viewmodel_objects is its own separate list (see add_viewmodel),
        # not a subset of skeletal_objects above, but uses the exact same
        # GL resource shape/release helper (remove_viewmodel's own
        # remove_skeletal call already relies on this) - skipping it here
        # would leak every weapon viewmodel's VAO/texture on scene teardown.
        for obj in self.viewmodel_objects:
            self._release_skeletal_object(obj)

        self.point_lights.clear()
        self.sound_manager.destroy()
        self.physics.destroy()

        if self.shadow_manager is not None:
            try:
                self.shadow_manager.destroy()
            except Exception:
                pass
            self.shadow_manager = None

        # Every other GL program/VAO/VBO/texture the Scene itself owns
        # (as opposed to per-object resources, released above) follows
        # the same release-then-clear pattern, so it's just a loop.
        program_and_buffer_attrs = (
            "pbr_program", "morph_program", "shadow_program", "morph_shadow_program", "bake_program",
            "dilate_program", "dilate_quad_vao", "dilate_quad_vbo",
            "blur_program", "blur_quad_vao", "blur_quad_vbo",
            "skeletal_program", "skeletal_shadow_program",
            "skybox_program", "skybox_vao", "skybox_vbo",
            "equirect_skybox_program", "equirect_skybox_texture",
            "equirect_skybox_vao", "equirect_skybox_vbo",
            "_ssr_fbo", "_ssr_depth_fbo", "_ssr_color_texture", "_ssr_depth_texture",
            "_static_shadow_texture",
        )
        for attr in program_and_buffer_attrs:
            _release(getattr(self, attr))
            setattr(self, attr, None)

        if self.skybox_textures is not None:
            for tex in self.skybox_textures:
                _release(tex)
            self.skybox_textures = None
            self.skybox_average_colors = None

        self.static_objects.clear()
        self.dynamic_objects.clear()
        self.skeletal_objects.clear()
        self.viewmodel_objects.clear()
