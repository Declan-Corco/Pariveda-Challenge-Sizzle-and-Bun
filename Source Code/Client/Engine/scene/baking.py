"""Offline static lighting: sun shadow bake, lightmaps, point-light shadows, probes."""

from __future__ import annotations

import math
import moderngl
import glm
import numpy as np

from Engine.rendering.pbr_shader import invalidate_bind_plan
from Engine.shadows.point_shadow_module import PointShadowMap
from Engine.lighting.lightmap_baker import (
    create_lightmap,
    bake_point_light,
    bake_directional_light,
    dilate_lightmap,
    blur_lightmap,
)
from Engine.lighting.lightmap_uv_generator import DEFAULT_RESOLUTION as _LIGHTMAP_UV_DEFAULT_RESOLUTION, DEFAULT_PADDING_TEXELS as _LIGHTMAP_UV_DEFAULT_PADDING_TEXELS
from Engine.lighting import lightmap_cache_io
from .gl_utils import _pump_load, _release


class BakingMixin:
    def _bake_directional_shadow_map(self, resolution):
        """Builds a single orthographic depth texture covering every
        static object's world-space bounds, seen from self.light_dir -
        the sun's own shadow-caster pass for bake_static_lighting,
        built ONCE per bake call rather than per object or per light:
        unlike a point light's position-and-radius-scoped shadow cube
        (see PointShadowMap), a directional light has no position for a
        per-light shadow volume to be scoped to, so every eligible
        object can share this same one map.

        Bounds are read back directly from each static object's own
        position VBO (obj["vbo"] - see model_loader.py's _build_mesh_
        data) rather than reloading the source file a second time
        (physics_world.py does that for collision, but that's a
        different, already-necessary independent load for a different
        purpose) - transformed into world space with the same model
        matrix _get_model_matrix already builds for rendering, via
        plain numpy rather than a per-vertex glm loop (verified the
        column-major byte layout .to_bytes() produces lines up with
        this row-vector-times-matrix form, matching glm's own
        model * vec4(p, 1) exactly).

        Returns (depth_texture, light_vp) - light_vp is projection *
        view (no model matrix folded in yet, same convention as
        PointShadowMap.light_mvps' own per-face entries before a
        caller multiplies in an object's model matrix). Caller owns
        depth_texture and must release it once done baking against it."""
        mins = glm.vec3(float("inf"))
        maxs = glm.vec3(float("-inf"))
        for obj in self.static_objects:
            vbo = obj.get("vbo")
            if vbo is None:
                continue
            positions = np.frombuffer(vbo.read(), dtype="f4").reshape(-1, 3).astype("f8")
            if len(positions) == 0:
                continue
            model_np = np.frombuffer(
                self._get_model_matrix(obj).to_bytes(), dtype="f4"
            ).reshape(4, 4).astype("f8")
            homogeneous = np.concatenate(
                [positions, np.ones((len(positions), 1), dtype="f8")], axis=1
            )
            world = homogeneous @ model_np
            obj_min, obj_max = world[:, :3].min(axis=0), world[:, :3].max(axis=0)
            mins = glm.min(mins, glm.vec3(float(obj_min[0]), float(obj_min[1]), float(obj_min[2])))
            maxs = glm.max(maxs, glm.vec3(float(obj_max[0]), float(obj_max[1]), float(obj_max[2])))

        if mins.x > maxs.x:
            # No static geometry with readable position data at all -
            # nothing to shadow against. Fall back to a small box around
            # the origin rather than feeding +-inf into glm.ortho below.
            mins, maxs = glm.vec3(-0.5), glm.vec3(0.5)

        center = (mins + maxs) * 0.5
        radius = glm.length(maxs - mins) * 0.5 + 0.5

        light = glm.normalize(glm.vec3(self.light_dir))
        if glm.length(light) < 1e-6:
            light = glm.vec3(0.5, 1.0, 0.8)
        world_up = (
            glm.vec3(0.0, 0.0, 1.0)
            if abs(glm.dot(light, glm.vec3(0, 1, 0))) > 0.95
            else glm.vec3(0, 1, 0)
        )

        light_view = glm.lookAt(center + light * (radius * 2.0 + 1.0), center, world_up)
        light_proj = glm.ortho(-radius, radius, -radius, radius, 0.01, radius * 4.0 + 2.0)
        light_vp = light_proj * light_view

        depth_texture = self.ctx.depth_texture((resolution, resolution))
        depth_texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        depth_texture.repeat_x = depth_texture.repeat_y = False
        fbo = self.ctx.framebuffer(depth_attachment=depth_texture)
        fbo.use()
        self.ctx.viewport = (0, 0, resolution, resolution)
        fbo.clear(depth=1.0)

        # No culling - same reasoning as the point-light bake's own
        # shadow-cube pass in bake_static_lighting (a thin, single-sided
        # wall would otherwise vanish from this pass entirely on
        # whichever side gets culled, producing zero depth data and
        # letting the sun bleed straight through it).
        self.ctx.disable(moderngl.CULL_FACE)
        for obj in self.static_objects:
            light_mvp = light_vp * self._get_model_matrix(obj)
            self.shadow_program["u_light_mvp"].write(light_mvp.to_bytes())
            self._bind_shadow_alpha(obj)
            obj["shadow_vao"].render()

        fbo.release()
        return depth_texture, light_vp

    def bake_static_lighting(self, lightmap_resolution=256, point_shadow_resolution=1024,
                              directional_shadow_resolution=2048, blur_sigma=2.0):
        """Call this once, after adding all static objects and point
        lights, to bake shadow-tested point light contributions (from
        lights added with cast_shadows=True) AND the directional (sun)
        light's own shadowed contribution into each static object's
        lightmap. Lights are baked one at a time (additively blended) -
        see lightmap_baker.py's docstring for why that matters.

        blur_sigma: a Gaussian blur (lightmap_baker.blur_lightmap, in
        texels) applied after dilation, before saving to cache - see its
        own docstring for why ("soft, blurry static lighting" was
        already the documented design goal, yet nothing blurred the bake
        at all; the sharp/noisy result this left also compressed far
        worse to disk). 0 keeps the old sharp/unblurred behavior exactly
        if some object/scene genuinely wants that.

        The sun is baked using a single orthographic shadow map sized to
        cover every static object's world-space bounds (built once for
        this whole call by _bake_directional_shadow_map, not per
        object - a directional light has no position, so unlike a point
        light's per-light shadow cube there's nothing to build more than
        once here regardless of how many objects get baked against it).

        To avoid double-counting the sun (this bake AND a real-time
        directional term would otherwise both light every lightmapped
        surface), pbr_shader.py's runtime shader skips its own real-time
        sun calculation entirely for any object with a lightmap - see
        that file's main(). Static geometry still RENDERS into the
        real-time shadow cascades every frame regardless (see
        _render_shadows) - not for its own lighting, which is fully
        baked, but so it still correctly occludes the sun for a moving
        object (the player, any dynamic/skeletal object) standing
        behind or under it, and so a moving object still casts a
        real-time shadow onto static ground. Only dynamic/skeletal
        objects (which can't be baked - their transform changes every
        frame) still compute the sun's shading live.

        Point lights added with cast_shadows=False are not baked at all;
        they stay real-time-unshadowed only (see add_point_light).

        Also (re)builds self.light_probe_grid (see
        _build_light_probe_grid) - unconditionally, even if every
        lightmap below turns out to be a cache hit, since a dynamic/
        skeletal object's real-time point-light visibility depends on
        this grid regardless of whether any STATIC lightmap needed
        rebaking."""
        self._build_light_probe_grid()
        # has_lightmap (one of _static_render_arrays' three cached fields - see its own
        # docstring) changes here, below, on an object that already exists in self.static_
        # objects: neither its identity nor the list's length changes, so _static_render_
        # arrays' own cache-invalidation check (keyed on those two things, like _static_cull's)
        # would never notice on its own - drop it explicitly instead, unconditionally, since
        # this whole method only ever runs rarely (once at scene setup, or an explicit rebake),
        # never per frame.
        self._static_render_cache = None

        eligible = [
            obj for obj in self.static_objects
            if obj.get("has_lightmap_uv") and obj.get("lightmap_vao") is not None
        ]

        # This runs once, typically from a Scene subclass's __init__ -
        # i.e. before the app's main loop has necessarily set a real
        # window viewport. Capturing/restoring self.ctx.viewport like the
        # per-frame render passes do isn't safe here, since that snapshot
        # could just be moderngl's early default rather than the actual
        # window size - restore to the real framebuffer size explicitly
        # instead.
        restore_viewport = (0, 0, *self.ctx.screen.size)

        if not eligible:
            print(
                f"[Scene] bake_static_lighting: no static objects have lightmap UVs - "
                f"nothing to bake ({len(self.static_objects)} static object(s) checked)."
            )
            for i, obj in enumerate(self.static_objects):
                print(f"  static_objects[{i}]: has_lightmap_uv={obj.get('has_lightmap_uv')}")
            return

        self.lightmap_dir.mkdir(parents=True, exist_ok=True)

        # Named after the object (its model file's stem - see
        # _load_object) rather than a bare index, so cache files are
        # identifiable on disk (e.g. floorbase.exr instead of
        # lightmap_0.exr) - disambiguated with a _2, _3, ... suffix on
        # any repeat, since two static objects loaded from the same
        # model (or coincidentally sharing a stem) would otherwise
        # collide on the same cache file.
        seen_name_counts = {}
        cache_names = []
        for obj in eligible:
            name = obj["name"]
            seen_name_counts[name] = seen_name_counts.get(name, 0) + 1
            count = seen_name_counts[name]
            cache_names.append(name if count == 1 else f"{name}_{count}")
        cache_paths = [
            lightmap_cache_io.lightmap_cache_path(self.lightmap_dir, name)
            for name in cache_names
        ]
        # A second, separate cache file per object - see TEX_UNIT_SUN_
        # LIGHTMAP's own comment in pbr_shader.py for what this holds
        # (the sun's own isolated contribution, never combined with any
        # point light) and why it needs to exist as its own texture/
        # cache entry rather than being derivable from the combined one.
        sun_cache_paths = [
            lightmap_cache_io.lightmap_cache_path(self.lightmap_dir, f"{name}_sun")
            for name in cache_names
        ]

        def _load_cache(paths):
            """Returns the loaded arrays if every cache file in `paths`
            exists AND matches the resolutions currently being requested,
            else None. This check is what stops the cache from silently
            reusing stale data when lightmap_resolution or point_shadow_
            resolution change between runs."""
            loaded = []
            for path in paths:
                array = lightmap_cache_io.load_lightmap_cache(
                    path, lightmap_resolution, point_shadow_resolution,
                    directional_shadow_resolution
                )
                if array is None:
                    return None
                loaded.append(array)
            return loaded

        def _texture_from_cache_array(array):
            # .astype/.tobytes() rather than relying on the loaded
            # array's dtype directly - guards against a cache file
            # ever ending up float32 (e.g. from a different numpy
            # version) not matching the f2 (half-float) texture
            # format below.
            #
            # 3 components (RGB), not 4: the RGBA requirement only
            # applied during baking, because GL_RGB16F isn't a
            # guaranteed-renderable framebuffer format. This
            # texture is only ever sampled at runtime, never
            # rendered into again, so that constraint doesn't
            # apply here - no reason to carry a wasted alpha
            # channel through disk storage and back.
            array = array.astype(np.float16)
            texture = self.ctx.texture(
                (array.shape[1], array.shape[0]), 3, array.tobytes(), dtype="f2"
            )
            texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
            return texture

        if not self.recalculate_shadows:
            cached_arrays = _load_cache(cache_paths)
            cached_sun_arrays = _load_cache(sun_cache_paths) if cached_arrays is not None else None
            if cached_arrays is not None and cached_sun_arrays is not None:
                for obj, array, sun_array in zip(eligible, cached_arrays, cached_sun_arrays):
                    _release(obj.get("lightmap_texture"))
                    _release(obj.get("sun_lightmap_texture"))
                    obj["lightmap_texture"] = _texture_from_cache_array(array)
                    obj["sun_lightmap_texture"] = _texture_from_cache_array(sun_array)
                    invalidate_bind_plan(obj)

                return

            print(
                f"[Scene] recalculate_shadows is False but no valid cached "
                f"lightmaps found in {self.lightmap_dir} - baking instead."
            )

        print(f"[Scene] Baking lighting for {len(eligible)} static object(s)...")

        for obj in eligible:
            _release(obj.get("lightmap_texture"))
            _release(obj.get("sun_lightmap_texture"))
            obj["lightmap_texture"] = create_lightmap(self.ctx, lightmap_resolution)
            obj["sun_lightmap_texture"] = create_lightmap(self.ctx, lightmap_resolution)
            invalidate_bind_plan(obj)

        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<="
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = moderngl.ONE, moderngl.ONE

        # Point lights flagged for baked shadows, one at a time. Each
        # gets its own temporary 6-face shadow cube (static geometry
        # only), used just for this bake, then destroyed.
        for light in self.point_lights:
            if not light.get("bake_shadows"):
                continue

            temp_shadow = PointShadowMap(
                self.ctx, resolution=point_shadow_resolution,
                near=0.05, far=max(light["radius"] * 2.0, 1.0)
            )
            temp_shadow.set_position(light["position"])

            # No culling for this depth pass. Front-face culling only
            # gives correct results for closed/watertight geometry (it
            # relies on a "back" face still being there to record depth
            # once the front is culled) - for thin, single-sided walls
            # (a flat quad with no backside), culling the front face on
            # certain sides of the light can remove the wall from this
            # pass ENTIRELY, leaving zero depth data recorded there. No
            # depth data means the shadow test can never find an
            # occluder, so light passes straight through as if the wall
            # weren't there - which is exactly "bleeding through walls"
            # rather than a subtler bias/precision artifact. Rendering
            # both sides is the safe choice for arbitrary/open geometry;
            # the existing depth bias in the shadow test should still
            # handle ordinary acne fine without front-face culling's help.
            self.ctx.disable(moderngl.CULL_FACE)

            for face in range(6):
                fbo = temp_shadow.live_fbos[face]
                fbo.use()
                self.ctx.viewport = (0, 0, temp_shadow.resolution, temp_shadow.resolution)
                fbo.clear(depth=1.0)
                light_vp = temp_shadow.light_mvps[face]
                for obj in self.static_objects:
                    light_mvp = light_vp * self._get_model_matrix(obj)
                    self.shadow_program["u_light_mvp"].write(light_mvp.to_bytes())
                    self._bind_shadow_alpha(obj)
                    obj["shadow_vao"].render()

            for obj in eligible:
                _pump_load()
                bake_point_light(
                    self.ctx, self.bake_program, obj, self._get_model_matrix(obj),
                    light, temp_shadow
                )

            temp_shadow.destroy()

        # The sun, baked once against a single static-scene-covering
        # shadow map (see _bake_directional_shadow_map's own docstring
        # for why this needs building only once here, unlike the
        # per-light shadow cube the point-light loop above rebuilds for
        # every light).
        directional_depth, directional_light_vp = self._bake_directional_shadow_map(
            directional_shadow_resolution
        )
        self.ctx.viewport = restore_viewport
        for obj in eligible:
            # directional_light_vp is passed as-is (NOT multiplied by
            # this object's own model matrix) - calc_directional_shadow
            # in the bake shader transforms v_world_pos, which the
            # vertex shader already put in world space via u_model, so
            # folding u_model in a second time here would double-apply
            # it (unlike u_light_mvp in the shadow-CAST pass above,
            # which transforms raw object-local in_position and so does
            # need the model matrix folded in).
            bake_directional_light(
                self.ctx, self.bake_program, obj, self._get_model_matrix(obj),
                self.light_dir, self.light_color, self.light_intensity,
                directional_depth, directional_light_vp,
                directional_shadow_resolution,
            )
            # ALSO baked into its own separate texture, in isolation from
            # every point light baked above - see TEX_UNIT_SUN_LIGHTMAP's
            # own comment for why a moving object's shadow needs this
            # (the sun's own known contribution, never combined with a
            # point light's) to subtract back out of the combined
            # lightmap_texture correctly. bake_directional_light only
            # ever reads/writes whatever's under "lightmap_texture" on
            # the dict it's given, so a shallow copy with that one key
            # swapped is all this needs - no change to bake_directional_
            # light itself.
            bake_directional_light(
                self.ctx, self.bake_program, {**obj, "lightmap_texture": obj["sun_lightmap_texture"]},
                self._get_model_matrix(obj),
                self.light_dir, self.light_color, self.light_intensity,
                directional_depth, directional_light_vp,
                directional_shadow_resolution,
            )
        directional_depth.release()

        # Disabled BEFORE dilation, not after (see the old position of
        # this same disable() call, just after the cache-save loop
        # below) - GL_BLEND was left enabled additive (ONE, ONE) all the
        # way from the point/directional light accumulation passes
        # above, and dilate_lightmap's own ping-pong (see its own
        # docstring) draws a fresh fullscreen quad into whichever of its
        # two textures is currently the destination WITHOUT ever
        # clearing it first between iterations - under leftover additive
        # blending, each of its 6 iterations didn't overwrite that
        # texture's previous contents (from 2 iterations ago, since it's
        # a 2-way ping-pong) but ADDED on top of them, compounding real
        # brightness growth across every already-correctly-lit interior
        # texel too, not just the padding gap dilation is actually meant
        # to fill - confirmed as the actual cause of baked lighting
        # reading significantly brighter overall after dilation was
        # added, independent of anything about the padding/margin
        # amount itself (that stays exactly as tuned - only this leaked
        # GL state was ever the bug).
        self.ctx.disable(moderngl.BLEND)

        # Blur BEFORE dilating: blur_lightmap only reads the interior of each chart (never its
        # edge texels, which can hold light from the wrong side of a seam) and leaves the empty
        # padding gap alone, then the dilate below extends the cleaned result outward. Done
        # before the cache-save loop below, so a cache reload gets the blurred result too.
        if blur_sigma > 0.0:
            for obj in eligible:
                blur_lightmap(self.ctx, self.blur_program, self.blur_quad_vao, obj["lightmap_texture"], sigma=blur_sigma)
                blur_lightmap(self.ctx, self.blur_program, self.blur_quad_vao, obj["sun_lightmap_texture"], sigma=blur_sigma)

        # Dilate AFTER every light (points + sun) has been baked into
        # each object's lightmap, and BEFORE the cache-save loop below -
        # so a cached reload gets the already-dilated result too,
        # without needing to redo this on every load. See lightmap_
        # baker.py's dilate_lightmap for what/why.
        #
        # iterations scaled to THIS bake's own real lightmap_resolution,
        # not dilate_lightmap's own default (which only ever matches
        # generate_lightmap_uvs' internal DEFAULT_RESOLUTION assumption,
        # 256) - see both functions' own docstrings for the full
        # reasoning. +4 texels of slack past the exact scaled-up margin,
        # matching the same "a bit more than the minimum" cushion the
        # original 6-vs-4 default already used, so two dilation fronts
        # growing toward each other from opposite edges of a chart's own
        # margin comfortably meet in the middle rather than just barely
        # touching.
        dilate_iterations = math.ceil(
            _LIGHTMAP_UV_DEFAULT_PADDING_TEXELS
            * (lightmap_resolution / _LIGHTMAP_UV_DEFAULT_RESOLUTION)
        ) + 4
        for obj in eligible:
            dilate_lightmap(
                self.ctx, self.dilate_program, self.dilate_quad_vao, obj["lightmap_texture"],
                iterations=dilate_iterations,
            )
            dilate_lightmap(
                self.ctx, self.dilate_program, self.dilate_quad_vao, obj["sun_lightmap_texture"],
                iterations=dilate_iterations,
            )

        def _save_texture_cache(texture, path):
            width, height = texture.size
            array = np.frombuffer(texture.read(), dtype=np.float16).reshape(height, width, 4)
            # Drop the alpha channel before persisting - it's unused dead
            # weight here (see the load path above for why).
            lightmap_cache_io.save_lightmap_cache(
                path, array[:, :, :3], lightmap_resolution, point_shadow_resolution,
                directional_shadow_resolution
            )

        for obj, path, sun_path in zip(eligible, cache_paths, sun_cache_paths):
            _save_texture_cache(obj["lightmap_texture"], path)
            _save_texture_cache(obj["sun_lightmap_texture"], sun_path)

        print(f"[Scene] Baked and saved {len(eligible)} lightmap(s) to {self.lightmap_dir}")

        self.ctx.enable(moderngl.CULL_FACE)
        self._screen.use()
        self.ctx.viewport = restore_viewport
        self.ctx.depth_func = "<"
        self.ctx.cull_face = "back"
