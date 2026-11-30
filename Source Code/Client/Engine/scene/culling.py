"""Model matrices, bounding boxes and frustum culling."""

from __future__ import annotations

import glm
import numpy as np

from Engine.rendering.frustum import aabb_outside_frustum


class CullingMixin:
    def _get_model_matrix(self, obj):
        # Only ever set by add_static (right after building this exact
        # dict, before it's appended to self.static_objects - see that
        # method's own comment) - NOT something this method sets on
        # itself for an arbitrary object, so there's no risk of handing
        # back a stale matrix for something that can actually move: a
        # dynamic object's position/rotation get overwritten every frame
        # by Scene.update's own physics-sync loop, and a skeletal
        # object's by PlayerModel.update/RemotePlayer.update_transform -
        # neither of those ever sets this key, so both always fall
        # through to a live recompute below regardless. Static geometry
        # has no such mutator anywhere in the codebase once add_static
        # returns, so precomputing this ONCE there and just returning
        # the same glm.mat4 every frame after is exactly equivalent to
        # recomputing it live - confirmed as a real, avoidable per-
        # object-per-frame cost (glm.translate/rotate x3/scale, each a
        # real Python/C++ binding call) for however many separate static
        # mesh groups a level actually has.
        cached = obj.get("_cached_model_matrix")
        if cached is not None:
            return cached

        # While a frame is being rendered nothing moves: an object's matrix (asked for by the
        # shadow cascades, the colour pass, the reflection depth pass and attachments) is built
        # once. Outside a render (a muzzle position asked for mid-update) it's always fresh.
        frame_cache = self._model_cache
        if frame_cache is not None:
            hit = frame_cache.get(id(obj))
            if hit is not None:
                return hit

        if "transform" in obj:
            model = glm.mat4(obj["transform"])
            if frame_cache is not None:
                frame_cache[id(obj)] = model
            return model

        model = glm.mat4(1.0)
        model = glm.translate(model, obj["position"])

        rotation = obj["rotation"]
        model = glm.rotate(model, rotation.x, glm.vec3(1.0, 0.0, 0.0))
        model = glm.rotate(model, rotation.y, glm.vec3(0.0, 1.0, 0.0))
        model = glm.rotate(model, rotation.z, glm.vec3(0.0, 0.0, 1.0))

        model = glm.scale(model, obj["scale"])

        if frame_cache is not None:
            frame_cache[id(obj)] = model
        return model

    @staticmethod
    def _get_local_aabb(obj):
        """Returns (mins, maxs) - each a length-3 numpy array, in the
        object's own LOCAL/untransformed space - read from obj["vbo"]
        (the position VBO - see model_loader.py's _build_mesh_data)
        once and cached on the object itself (key "_aabb_local"), since
        the raw vertex positions never change after load. Returns None
        for an object with no "vbo" (skeletal objects don't have one -
        see add_skeletal - so they're simply never culled; there's only
        ever a handful of them, unlike static/dynamic geometry, so this
        is a deliberate scope limit rather than an oversight)."""
        cached = obj.get("_aabb_local")
        if cached is not None:
            return cached
        vbo = obj.get("vbo")
        if vbo is None:
            return None
        positions = np.frombuffer(vbo.read(), dtype="f4").reshape(-1, 3)
        if len(positions) == 0:
            return None
        aabb = (positions.min(axis=0), positions.max(axis=0))
        obj["_aabb_local"] = aabb
        return aabb

    def _get_world_aabb(self, obj, movable):
        """World-space (mins, maxs) for obj, or None if it has no local
        AABB to work from (see _get_local_aabb) - transforms the local
        AABB's 8 corners by obj's CURRENT model matrix and takes a new
        axis-aligned box around them, rather than just translating the
        local box, so this stays correct under rotation too (a rotated
        box's true world extent isn't the same as its local extent
        moved to a new position).

        movable=False (a static object - never moves after load, see
        Scene.static_objects) caches the result on the object itself
        (key "_aabb_world") and reuses it on every later call instead
        of recomputing - confirmed via CPU profiling that doing this
        numpy corner-transform fresh EVERY FRAME for EVERY object (the
        first version of this method) was itself a real, measurable
        cost once static object counts grew into the hundreds, on the
        same "numpy per-call overhead dominates at small array sizes"
        principle already hit once before in this codebase (see
        AnimationChannel.sample's own docstring in skeletal_loader.py).
        A static object's model matrix provably never changes, so nor
        can its world AABB.

        movable=True (a dynamic object) always recomputes - correct,
        and cheap enough given how few dynamic objects a scene actually
        has (nothing like the hundred-plus static objects a real level
        contains)."""
        # An object that tracks its own bounds (aabb_world: ((min), (max)) tuples, e.g. a gib,
        # whose manager updates it with its matrix once a frame) skips the numpy transform
        # below, which costs more than the draw call it's guarding when repeated per pass.
        explicit = obj.get("aabb_world")
        if explicit is not None:
            return explicit
        if not movable:
            cached = obj.get("_aabb_world")
            if cached is not None:
                return cached

        local = self._get_local_aabb(obj)
        if local is None:
            return None
        local_min, local_max = local
        corners = np.array([
            [x, y, z]
            for x in (local_min[0], local_max[0])
            for y in (local_min[1], local_max[1])
            for z in (local_min[2], local_max[2])
        ], dtype="f8")

        model_np = np.frombuffer(
            self._get_model_matrix(obj).to_bytes(), dtype="f4"
        ).reshape(4, 4).astype("f8")
        homogeneous = np.concatenate([corners, np.ones((8, 1), dtype="f8")], axis=1)
        world_corners = (homogeneous @ model_np)[:, :3]
        # Plain Python float tuples, not numpy arrays - aabb_outside_
        # frustum unpacks/indexes these per plane per object, hundreds
        # of times a frame; numpy scalar overhead there was measured as
        # real (see that function's own docstring).
        aabb = (
            tuple(float(v) for v in world_corners.min(axis=0)),
            tuple(float(v) for v in world_corners.max(axis=0)),
        )

        if not movable:
            obj["_aabb_world"] = aabb
        return aabb

    def _static_render_arrays(self):
        """want_culling/has_lightmap (numpy bool arrays) and material_group (a plain list),
        one entry per self.static_objects - precomputed once and cached (invalidated the same
        way as _static_cull) instead of read via obj.get(...) every object, every frame, in
        the opaque draw loop's hot inner loop (see _render_scene). Correct to cache
        unconditionally: none of these three fields is ever changed on a static object after
        add_static builds it (nothing in this codebase mutates alpha_mode/double_sided/
        lightmap_texture/material_group on static geometry post-load) - confirmed via
        cProfile as a real cost: this inner loop was doing 3-4 dict lookups per object, and a
        dict lookup (even though it's itself a C call) dominates a tight Python loop's time far
        more than the branch/comparison around it does - see this optimization's own commit
        for the isolated microbenchmark that measured it (500 objects: ~160ns/object via
        obj.get() vs ~9ns/object reading a plain array/list by index, at this loop's actual
        branch shape)."""
        statics = self.static_objects
        n = len(statics)
        cache = self._static_render_cache
        if cache is None or cache[0] != n or cache[1] is not statics[-1] or cache[2] is not statics[0]:
            want_culling = np.empty(n, dtype=bool)
            has_lightmap = np.empty(n, dtype=bool)
            material_group = [None] * n
            for i, obj in enumerate(statics):
                want_culling[i] = not (obj.get("alpha_mode") == "MASK" or obj.get("double_sided"))
                has_lightmap[i] = obj.get("lightmap_texture") is not None
                material_group[i] = obj.get("material_group")
            cache = self._static_render_cache = (n, statics[-1], statics[0], want_culling, has_lightmap,
                                                  material_group)
        return cache[3], cache[4], cache[5]

    def _visible_statics(self, frustum_planes):
        """The static objects not provably outside the frustum, in load order - every static object's
        world box is tested against all six planes in one numpy pass, instead of a Python call and
        loop per object (which is what made a big map's off-screen geometry cost CPU every frame).
        The boxes are gathered once and reused while the static list is unchanged; an object with no
        bounds is never culled, as in _is_visible.

        Returns (objects, want_culling, has_lightmap, material_group) - four parallel lists (NOT
        just the objects list, as before) so a caller that also wants _static_render_arrays' three
        precomputed fields for exactly this visible subset gets them gathered here, in the same
        one-numpy-pass spirit as the culling test itself, rather than re-deriving them per object
        later."""
        statics = self.static_objects
        n = len(statics)
        if n == 0:
            return [], [], [], []
        cache = self._static_cull
        if cache is None or cache[0] != n or cache[1] is not statics[-1] or cache[2] is not statics[0]:
            mins = np.full((n, 3), -np.inf)
            maxs = np.full((n, 3), np.inf)
            for i, obj in enumerate(statics):
                box = self._get_world_aabb(obj, False)
                if box is not None:
                    mins[i] = box[0]
                    maxs[i] = box[1]
            cache = self._static_cull = (n, statics[-1], statics[0], mins, maxs)
        mins, maxs = cache[3], cache[4]
        planes = np.asarray(frustum_planes)                       # (6, 4): a, b, c, d
        normals = planes[:, None, :3]                             # (6, 1, 3)
        # the box corner furthest along each plane's normal - if even that is behind the plane, the
        # box is entirely outside it
        corner = np.where(normals >= 0.0, maxs[None], mins[None])                 # (6, n, 3)
        outside = ((corner * normals).sum(axis=2) + planes[:, 3:4] < 0.0).any(axis=0)
        idx = np.flatnonzero(~outside)
        want_culling, has_lightmap, material_group = self._static_render_arrays()
        idx_list = idx.tolist()
        return (
            [statics[i] for i in idx_list],
            want_culling[idx].tolist(),
            has_lightmap[idx].tolist(),
            [material_group[i] for i in idx_list],
        )

    def _is_visible(self, obj, frustum_planes, movable=False):
        """True unless obj's world AABB is PROVABLY entirely outside
        the given frustum (see frustum.py's own docstring) - an object
        with no AABB available (no "vbo" - see _get_local_aabb) is
        always considered visible, i.e. never culled, rather than
        risking hiding something this can't actually evaluate.

        movable: see _get_world_aabb - pass True for a dynamic object
        (its world AABB can't be cached, since it can move every
        frame); defaults False (cacheable) since most callers are
        checking static geometry."""
        aabb = self._get_world_aabb(obj, movable)
        if aabb is None:
            return True
        return not aabb_outside_frustum(aabb[0], aabb[1], frustum_planes)
