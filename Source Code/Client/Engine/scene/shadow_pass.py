"""Real-time shadows: static shadow map, cascade rendering, caster bounds."""

from __future__ import annotations

import moderngl
import glm
import numpy as np

from Engine.rendering.pbr_shader import _has_uniform
from Engine.rendering.skeletal_shader import bind_bone_matrices
from .constants import _SHADOW_ALPHA_MODE_TO_INT
from .culling import CullingMixin


class ShadowPassMixin:
    def _ensure_static_shadow_map(self):
        """Builds this Scene's fixed, whole-level static-only shadow map
        ONCE, then caches it - see this method's own call site in
        _render_shadows. The camera-fit cascade set (self.shadow_manager)
        is tightly re-fit to the camera's current view frustum every
        frame (CascadedShadowMap.update), so
        a texture rendered against one of THEIR light_mvps would go
        stale/misaligned the instant the camera moves - nothing about
        that scheme can be cached across frames. Static geometry itself
        never moves though, so a separate, FIXED (camera-independent)
        ortho volume covering the whole static scene, built once, gets
        the same result the old per-frame "redraw every static object
        into every cascade" approach did, at a fraction of the ongoing
        cost - see Scene._render_shadows' own comment on dropping static
        objects from that loop.

        Reuses _bake_directional_shadow_map - the exact same fixed-
        ortho-covering-the-whole-scene logic bake_static_lighting
        already calls for the sun's OWN shadow-caster pass during
        baking - just at a HIGHER resolution (self.
        static_shadow_resolution, not whatever directional_shadow_
        resolution a bake call used) since this one has to stand in for
        a tightly-fit near cascade instead of just contributing to a
        lightmap, and kept alive afterward here instead of released
        once baking finishes.

        No-op once already built, or if there's no static geometry yet -
        e.g. called on the very first frame before this is a problem
        (see this method's own call site: it runs at the top of every
        _render_shadows call, but only ever does real work exactly
        once)."""
        if self._static_shadow_texture is not None or not self.static_objects:
            return
        self._static_shadow_texture, self._static_shadow_light_vp = (
            self._bake_directional_shadow_map(self.static_shadow_resolution)
        )

    def _bind_shadow_alpha(self, obj):
        """Binds obj's own texture/alpha factors onto self.shadow_
        program - see that program's own fragment shader for why (an
        alpha-tested discard, so a MASK/BLEND caster's shadow matches
        its actual cutout shape instead of its whole mesh silhouette).
        Called once per object per shadow-cast draw - every call site
        that renders "shadow_vao" against self.shadow_program (the
        real-time cascades in _render_shadows, and both bake-time
        passes - _bake_directional_shadow_map and bake_static_
        lighting's own per-point-light shadow cube) needs this, since
        an object's alpha factors otherwise stay at whatever the LAST
        different object left the program's uniforms holding."""
        # _has_uniform, not the bare `"name" in self.shadow_program`
        # this used to be - moderngl's Program has no __contains__, so
        # the bare form falls back to a full linear scan of every
        # uniform the program declares (see _has_uniform's own
        # docstring). This method alone showed up as the second-largest
        # single cost in a CPU profile of the whole renderer (called
        # once per shadow-casting object per cascade), almost entirely
        # from these 5 membership checks.
        tex = obj.get("texture")
        if tex is not None and _has_uniform(self.shadow_program, "u_texture"):
            tex.use(location=0)
            self.shadow_program["u_texture"].value = 0
        if _has_uniform(self.shadow_program, "u_has_texture"):
            self.shadow_program["u_has_texture"].value = obj.get("has_texture", 0)
        if _has_uniform(self.shadow_program, "u_alpha_mode"):
            self.shadow_program["u_alpha_mode"].value = _SHADOW_ALPHA_MODE_TO_INT.get(
                obj.get("alpha_mode", "OPAQUE"), 0
            )
        if _has_uniform(self.shadow_program, "u_alpha_cutoff"):
            self.shadow_program["u_alpha_cutoff"].value = float(obj.get("alpha_cutoff", 0.5))
        if _has_uniform(self.shadow_program, "u_base_alpha"):
            self.shadow_program["u_base_alpha"].value = float(obj.get("base_alpha", 1.0))

    @staticmethod
    def _in_cascade(center, radius, near_d, far_d, cam_pos, cam_forward):
        depth = glm.dot(center - cam_pos, cam_forward)
        reach = radius + ShadowPassMixin._CASCADE_REACH
        return depth + reach >= near_d and depth - reach <= far_d

    def _render_shadows(self, camera):
        # Captured before _ensure_static_shadow_map (which sets its own
        # temporary viewport for its one-time bake pass and doesn't
        # restore it) - has to reflect the real screen viewport, not
        # whatever that lazy build leaves behind on the one frame it
        # actually runs.
        old_viewport = self.ctx.viewport

        self._ensure_static_shadow_map()

        self.shadow_manager.update(camera, self.light_dir)

        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<="
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "front"

        resolution = self.shadow_manager.resolution
        cam_pos = glm.vec3(camera.position)
        cam_forward = glm.normalize(glm.vec3(camera.front))
        casters = {}        # id(obj) -> (centre, radius) of every mover drawn into the cascades, or None
        bounds = [self.shadow_manager.near, *self.shadow_manager.splits, self.shadow_manager.far]
        for cascade in range(self.shadow_manager.num_cascades):
            framebuffer = self.shadow_manager.framebuffers[cascade]
            light_vp = self.shadow_manager.light_mvps[cascade]
            near_d, far_d = bounds[cascade], bounds[cascade + 1]
            shadow_group = None        # material_group of the previous caster: skips re-binding its alpha state

            framebuffer.use()
            self.ctx.viewport = (0, 0, resolution, resolution)
            framebuffer.clear(depth=1.0)

            # Dynamic/skeletal objects only, NOT static (see this
            # cascade set's own comment where it's constructed in
            # __init__) - static geometry's own shadow contribution now
            # comes from self._static_shadow_texture instead (combined
            # in via calculate_shadow's own max()), a single fixed map
            # built once rather than every static object being redrawn
            # into this camera-fit cascade every single frame regardless
            # of whether the camera or the static geometry actually
            # changed - confirmed as a real, avoidable per-frame cost
            # for even a simple test map.
            #
            # This single pass now also stands in for what used to be a
            # SECOND, separate cascade render here (into a "movable_
            # shadow_manager" of its own) - that second pass drew this
            # exact same dynamic/skeletal content, camera-fit the exact
            # same way, into a second texture set for no actual
            # difference (see this Scene's own shadow_manager comment in
            # __init__), so bind_frame_uniforms' own shadow_manager AND
            # movable_shadow_manager params are both fed this one
            # manager now instead.
            for obj in self.dynamic_objects:
                if not obj.get("cast_shadow", True):
                    continue
                sphere = obj.get("shadow_sphere")     # (centre, radius) of a small mover
                if sphere is not None and not self._in_cascade(sphere[0], sphere[1], near_d, far_d, cam_pos, cam_forward):
                    continue
                self._note_caster(casters, obj, self._mover_bound(obj))
                light_mvp = light_vp * self._get_model_matrix(obj)
                if obj.get("has_morph"):
                    # Its own separate program (see morph_shadow_program's
                    # own docstring) - no alpha-tested discard to bind
                    # here, every morph object is hardcoded OPAQUE.
                    self.morph_shadow_program["u_light_mvp"].write(light_mvp.to_bytes())
                    self.morph_shadow_program["u_morph_weight"].value = obj.get("morph_weight", 0.0)
                    shadow_group = None     # next non-morph object must rebind shadow_program's own alpha state
                else:
                    self.shadow_program["u_light_mvp"].write(light_mvp.to_bytes())
                    group = obj.get("material_group")
                    if group is None or group != shadow_group:
                        self._bind_shadow_alpha(obj)
                    shadow_group = group
                obj["shadow_vao"].render()

            for obj in self.skeletal_objects:
                if not obj.get("cast_shadow", True):
                    continue
                shadow_limit = obj.get("max_shadow_distance")
                if shadow_limit is not None and obj.get("_view_dist", 0.0) > shadow_limit:
                    continue
                position = obj.get("position")
                if position is not None and not self._in_cascade(
                        glm.vec3(position), self._SKELETAL_SHADOW_RADIUS, near_d, far_d, cam_pos, cam_forward):
                    continue
                self._note_caster(casters, obj, (
                    (glm.vec3(position), self._SKELETAL_SHADOW_RADIUS) if position is not None else None))
                light_mvp = light_vp * self._get_model_matrix(obj)
                self.skeletal_shadow_program["u_light_mvp"].write(light_mvp.to_bytes())
                bind_bone_matrices(obj)
                obj["shadow_vao"].render()
                self._draw_hat_shadow(obj)

        self._screen.use()
        self.ctx.viewport = old_viewport

        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<"
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"

        self._caster_sphere = self._union_sphere(casters)

    @staticmethod
    def _note_caster(casters, obj, bound):
        casters[id(obj)] = bound

    @staticmethod
    def _mover_bound(obj):
        """(centre, radius) enclosing a dynamic object however it's rotated - its local AABB's
        farthest corner from its origin, scaled - or None if it has no bounds to go on."""
        cached = obj.get("_caster_radius")
        if cached is None:
            # Keyed by the mesh buffer, so copies of one model (a burst of gibs) share one
            # answer instead of each reading the buffer back from the GPU on its first frame.
            vbo = obj.get("vbo")
            entry = ShadowPassMixin._radius_by_vbo.get(id(vbo)) if vbo is not None else None
            if entry is not None and entry[0] is vbo:
                cached = entry[1]
            else:
                aabb = CullingMixin._get_local_aabb(obj)
                if aabb is None:
                    return None
                far = np.maximum(np.abs(aabb[0]), np.abs(aabb[1]))
                cached = float(np.linalg.norm(far))
                ShadowPassMixin._radius_by_vbo[id(vbo)] = (vbo, cached)
            obj["_caster_radius"] = cached
        scale = obj.get("scale")
        largest = max(abs(scale.x), abs(scale.y), abs(scale.z)) if scale is not None else 1.0
        return glm.vec3(obj["position"]), cached * largest

    @staticmethod
    def _union_sphere(casters):
        """One sphere enclosing every caster: None-free (see u_caster_sphere) result of
        ("none",) when nothing was drawn, ("unbounded",) if any caster has no bound, else
        ("sphere", centre, radius)."""
        if not casters:
            return ("none",)
        centre = radius = None
        for bound in casters.values():
            if bound is None:
                return ("unbounded",)
            c, r = bound
            if centre is None:
                centre, radius = glm.vec3(c), float(r)
                continue
            d = glm.distance(centre, c)
            if d + r <= radius:
                continue
            if d + radius <= r:
                centre, radius = glm.vec3(c), float(r)
                continue
            new_radius = (d + radius + r) / 2.0
            centre = centre + (glm.vec3(c) - centre) * ((new_radius - radius) / d)
            radius = new_radius
        return ("sphere", centre, radius + ShadowPassMixin._CASTER_SPHERE_MARGIN)

    def _bind_caster_sphere(self):
        """Uploads the frame's mover bound (see _render_shadows/_union_sphere) for the
        pbr shader's may_be_shadowed_by_movers early-out."""
        state = getattr(self, "_caster_sphere", ("unbounded",))
        prog = self.pbr_program
        if not _has_uniform(prog, "u_use_caster_sphere"):
            return
        if state[0] == "unbounded":
            prog["u_use_caster_sphere"].value = 0
            return
        prog["u_use_caster_sphere"].value = 1
        if state[0] == "none":
            prog["u_caster_sphere"].value = (0.0, 0.0, 0.0, -1.0)
        else:
            c = state[1]
            prog["u_caster_sphere"].value = (c.x, c.y, c.z, state[2])

    # A small caster (a gib, a player) only needs drawing into the cascades whose view-distance
    # slice it could shadow something in - its own depth range plus how far its shadow can fall.
    _CASCADE_REACH = 4.0      # metres either side of a small caster's own depth

    _SKELETAL_SHADOW_RADIUS = 2.5

    # The shader's soft-shadow filter, the normal offset and a character's gun/hat reach a bit
    # past a caster's own bounds.
    _CASTER_SPHERE_MARGIN = 1.0

    _radius_by_vbo = {}      # id(mesh buffer) -> (buffer, local bounding radius), see _mover_bound
