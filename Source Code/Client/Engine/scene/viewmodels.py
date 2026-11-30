"""First-person viewmodels: creation, removal and the depth-squashed draw pass."""

from __future__ import annotations

from Engine.rendering import texture_filter

import moderngl
import glm

from Engine.rendering.pbr_shader import bind_material, bind_packed_lighting
from Engine.rendering.skeletal_shader import bind_bone_matrices, bind_dissolve
from .constants import _VIEWMODEL_DEPTH_SCALE, _VIEWMODEL_NEAR


class ViewmodelsMixin:
    def _load_tint_mask(self, path):
        """Uploads a player-color mask image (see add_skeletal's
        tint_mask_path); None for no path."""
        if path is None:
            return None
        from PIL import Image
        img = Image.open(path).convert("RGBA")
        texture = self.ctx.texture(img.size, 4, img.tobytes())
        texture_filter.apply(texture)
        texture.repeat_x = texture.repeat_y = True
        return texture

    def add_viewmodel(self, model_path, tint_mask_path=None, animation=None, skin_index=0, node_names=None,
                      alpha_mode_overrides=None, roughness_overrides=None):
        """Loads a first-person "viewmodel" part (arms, a gun...) glued to
        the camera: an ordinary skinned model - so Scene.update animates it
        (`animation` is the clip to start on) - that only _render_viewmodels
        ever draws (visible_in_color/cast_shadow are off, so shadows, SSR and
        the main skeletal pass all skip it). A glb holding several rigs (arms
        AND gun) loads as one part per skin_index. The caller positions it
        each frame by setting obj["transform"] (a world matrix) and obj
        ["position"] (used to pick nearby lights), and shows/hides it with
        obj["viewmodel_visible"] - a hidden part isn't even animated.
        tint_mask_path: see set_skeletal_tint. None on load failure."""
        model = self.add_skeletal(
            model_path, animation=animation, visible_in_color=False, cast_shadow=False,
            tint_mask_path=tint_mask_path, skin_index=skin_index, node_names=node_names,
        )
        if model is None:
            return None
        # Per-material overrides, same idea (and material-name keys) as
        # add_static's: alpha_mode_overrides {name: "OPAQUE"|"MASK"|"BLEND"}
        # and roughness_overrides {name: float} replace what the glb authored.
        name = model.get("material_name")
        if alpha_mode_overrides and name in alpha_mode_overrides:
            model["alpha_mode"] = alpha_mode_overrides[name]
        if roughness_overrides and name in roughness_overrides:
            model["roughness"] = float(roughness_overrides[name])
        model["viewmodel"] = True
        model["viewmodel_visible"] = False
        # Distinct from viewmodel_visible (see that flag's own docstring just above) -
        # this one ONLY affects _render_viewmodels' own draw filter, set per frame by
        # ViewModel.update once a scoped-in weapon has fully eased into its sight
        # picture (WeaponsBase.scoped) and the scope overlay takes over the screen.
        # viewmodel_visible stays True the whole time, so animation keeps updating and
        # muzzle_position()/scope_point() keep reading this object's REAL current pose
        # (still needed - firing while fully scoped should still trace from the gun's
        # actual current muzzle bone, not a frozen stale one) even while nothing is
        # actually drawn on screen.
        model["hidden_while_scoped"] = False
        model["specular_strength"] = 0
        model["transform"] = glm.mat4(1.0)
        model["position"] = glm.vec3(0.0)
        self.viewmodel_objects.append(model)
        return model

    def remove_viewmodel(self, obj):
        """Takes a viewmodel part (from add_viewmodel) out of the scene and
        frees its GPU resources."""
        if obj in self.viewmodel_objects:
            self.viewmodel_objects.remove(obj)
        self.remove_skeletal(obj)

    def _render_viewmodels(self, camera):
        """Draws the first-person viewmodels (see add_viewmodel) last, over
        everything else. They must never poke into a wall they're standing
        right against, and the usual fix (clear the depth buffer first)
        isn't available here: moderngl's Framebuffer.clear always clears
        colour too, and re-filling depth with a fullscreen pass would cost
        a whole extra draw. Instead the projection's depth output is
        squashed into the nearest 5% of the depth range - so a viewmodel
        always passes the depth test against the scene - at zero cost: it's
        just a different matrix. Everything else (lights, shadows, sky
        colours) is already bound frame-wide by _bind_pbr_frame_uniforms/
        _render_scene, so a visible part adds a couple of uniform writes and
        one draw call, and with nothing visible (the third-person/no-arms
        case) this returns before touching any GL state."""
        # hidden_while_scoped (see add_viewmodel's own docstring) is checked ONLY here -
        # everywhere else (animation updates, muzzle_position/scope_point) still goes by
        # viewmodel_visible alone, so a fully-scoped weapon's gun keeps posing/tracking
        # live even though nothing from it actually reaches the screen this way.
        visible = [o for o in self.viewmodel_objects
                   if o.get("viewmodel_visible") and not o.get("hidden_while_scoped")]
        if not visible:
            return

        # z_ndc -> z_ndc * s + (s - 1): [-1, 1] maps onto [-1, -1 + 2s].
        squash = glm.mat4(1.0)
        squash[2][2] = _VIEWMODEL_DEPTH_SCALE
        squash[3][2] = _VIEWMODEL_DEPTH_SCALE - 1.0
        # A SEPARATE projection from the main camera.get_projection_matrix() (only the
        # near plane actually differs - same fov/aspect/far) - see _VIEWMODEL_NEAR's own
        # docstring for why this needs its own much-closer near clip instead of reusing
        # self._skeletal_view_proj (built from camera.near, shared with every other
        # skeletal object this frame - lowering THAT globally would cost the whole
        # scene's depth precision for a problem that's only ever about the viewmodel).
        viewmodel_proj = glm.perspective(glm.radians(camera.fov), camera.aspect, _VIEWMODEL_NEAR, camera.far)
        view_proj = squash * viewmodel_proj * camera.get_view_matrix()

        prog = self.skeletal_program
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<"
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"
        # Opaque parts first, then alpha-BLEND parts (a gun's glass) over
        # them, blending without writing depth.
        ordered = ([o for o in visible if o.get("alpha_mode") != "BLEND"]
                   + [o for o in visible if o.get("alpha_mode") == "BLEND"])
        blending = False
        lights_bound = None
        for obj in ordered:
            is_blend = obj.get("alpha_mode") == "BLEND"
            if is_blend != blending:
                blending = is_blend
                if blending:
                    self.ctx.enable(moderngl.BLEND)
                    # Explicit, not inherited: particle_system.py's own render() (drawn via
                    # before_viewmodels, right before this method, every frame an overlay
                    # effect like a muzzle flash is alive) sets blend_func to its OWN additive
                    # or premultiplied mode for its own draws, then disables BLEND afterward
                    # without ever resetting blend_func back - disabling BLEND doesn't reset
                    # it, it's a separate persistent GL value. Without setting it HERE too,
                    # a gun's glass/text (this is exactly the alpha_mode this branch is for)
                    # would silently inherit whatever the last live muzzle flash left behind
                    # instead of normal straight-alpha blending - confirmed as the actual
                    # cause of a real bug (firing broke the Gouda Gun's text transparency
                    # specifically because that's the one frame an overlay particle actually
                    # draws something, versus returning immediately with nothing live).
                    self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
                    self._screen.depth_mask = False
                else:
                    self.ctx.disable(moderngl.BLEND)
                    self._screen.depth_mask = True
            # All of a weapon's parts sit at the camera, so they share one lookup, and it's
            # cached like a character's (refreshed a few times a second, per lighting cell).
            lit = self._mover_lighting(obj, self._SKELETAL_LIGHT_CELL)
            if lit is not lights_bound:
                bind_packed_lighting(prog, lit[2])
                lights_bound = lit
            bind_material(prog, obj, self._get_model_matrix(obj), view_proj)
            bind_bone_matrices(obj)
            # A viewmodel part never dissolves itself, but this program is SHARED with the
            # main skeletal pass (see bind_dissolve's own docstring) - without resetting it
            # here too, a dissolving character drawn earlier this same frame would leave
            # u_dissolve_amount sitting non-zero for every viewmodel draw after it, showing
            # the effect on your own gun instead of whoever was actually smited.
            bind_dissolve(prog, obj)
            obj["vao"].render()
        if blending:
            self.ctx.disable(moderngl.BLEND)
            self._screen.depth_mask = True
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"
