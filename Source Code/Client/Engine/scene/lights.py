"""Point lights and the light-probe grid used to pick the nearest ones for movers."""

from __future__ import annotations

import math
import glm

from Engine.rendering.pbr_shader import pack_lighting, MAX_POINT_LIGHTS
from Engine.lighting.light_probes import build_light_probe_grid, sample_light_probe_visibility, sample_light_probe_irradiance


class LightsMixin:
    def add_point_light(self, position, color=(1.0, 1.0, 1.0), intensity=1.0,
                         radius=10.0, cast_shadows=False):
        """cast_shadows now means "shadow-test this light against static
        geometry during bake_static_lighting()", not "give it a real-time
        cubemap" - point lights are always unshadowed in real time (see
        pbr_shader.py's docstring). No cap on how many lights can request
        this: baking processes lights one at a time, so it doesn't hit
        the shader register-limit issue a large real-time array would."""
        light = {
            "position": glm.vec3(position),
            "color": glm.vec3(color),
            "intensity": float(intensity),
            "radius": float(radius),
            "bake_shadows": bool(cast_shadows),
            # Stable index into self.point_lights at the time this light
            # was added - what _build_light_probe_grid's visibility array
            # is indexed by, and what _nearest_point_lights looks its
            # light back up by (see light_probes.py's own docstring).
            # Assumes point lights are only ever added before
            # bake_static_lighting runs, same assumption
            # bake_static_lighting's own point-light bake loop already
            # makes.
            "_probe_index": len(self.point_lights),
        }
        self.point_lights.append(light)
        return light

    def _nearest_point_lights(self, position):
        """Returns the MAX_POINT_LIGHTS entries of self.point_lights
        closest to world-space `position`, nearest first - what a real-
        time-lit draw call (a dynamic/skeletal object, or any static
        object that somehow has no lightmap - see this method's own call
        sites in _render_scene/_render_transparent_objects) actually
        binds via bind_point_lights, instead of an arbitrary first-
        MAX_POINT_LIGHTS slice by list/insertion order (what a single
        frame-level bind_point_lights(self.pbr_program, self.
        point_lights) call - still fine for STATIC lightmapped geometry,
        which never reads these uniforms at all - would otherwise use
        for EVERY real-time-lit object regardless of where it actually
        is).

        MAX_POINT_LIGHTS (pbr_shader.py's own real-time shader array
        size, currently 4) is a hard, deliberate cap - NOT something to
        just raise to cover however many lights a level actually has
        (see pbr_shader.py's own module docstring: a larger per-light
        uniform array previously caused a real "Constant register limit
        exceeded" GLSL link error on some hardware once light counts
        grew). Scene.bake_static_lighting is what lets STATIC geometry
        see an unlimited number of lights despite this cap by baking
        them instead; a dynamic/skeletal object has no such option (its
        transform changes every frame, so nothing about its lighting can
        be pre-baked) - the best a real-time draw can do within the cap
        is make sure the few lights it DOES get are the ones that
        actually matter for wherever it currently is. Confirmed as the
        actual cause of dynamic/skeletal objects reading far less lit
        than nearby static geometry in a scene with more point lights
        than the cap (mainmap.glb has 11; without this, only the same
        first 4 in file order were EVER used for any real-time draw all
        game long, regardless of whether those 4 happened to be
        anywhere near a given dynamic object).

        Each returned light's "color" is additionally scaled by how much
        of it self.light_probe_grid says actually reaches `position` -
        see light_probes.py's own module docstring for why this reads a
        precomputed, trilinearly-interpolated grid instead of testing
        that live (a static-geometry raycast) every frame: a moving
        object crossing directly behind a wall from a light used to
        flicker hard as consecutive frames' live raycasts landed on
        opposite sides of the wall's exact silhouette edge, and the
        interpolated grid has no such single frame-to-frame disagreement
        to flicker from. Only allocates a modified copy of a light dict
        when its factor is actually less than fully visible - the common
        fully-lit case still returns the exact same dicts self.
        point_lights holds, same as before this existed."""
        def _distance_sq(light):
            delta = light["position"] - position
            return glm.dot(delta, delta)

        if len(self.point_lights) <= MAX_POINT_LIGHTS:
            candidates = self.point_lights
        else:
            candidates = sorted(self.point_lights, key=_distance_sq)[:MAX_POINT_LIGHTS]

        if self.light_probe_grid is None:
            return candidates

        visibility = sample_light_probe_visibility(
            self.light_probe_grid, position, len(self.point_lights)
        )

        result = []
        for light in candidates:
            factor = float(visibility[light["_probe_index"]])
            if factor >= 0.999:
                result.append(light)
            else:
                result.append({**light, "color": light["color"] * factor})
        return result

    def _build_light_probe_grid(self):
        """Builds self.light_probe_grid (see light_probes.py's own
        module docstring for what it's for and how _nearest_point_lights/
        _sample_probe_irradiance use it) from every static object's OWN
        world-space AABB (not one box combined across all of them - see
        light_probes.py's GRID SCOPE section for why that distinction is
        what lets a small, disconnected structure like a tunnel get real
        probe coverage regardless of how large the rest of the map is),
        using self.physics.line_of_sight as the per-cell/per-light
        occlusion test - safe to call here because add_static's collision
        geometry is already attached to self.physics by the time a Scene
        subclass's __init__ calls bake_static_lighting (every existing
        caller adds all its static objects first).

        Called unconditionally from bake_static_lighting, including on a
        cache-hit (lightmap textures loaded straight from disk) - unlike
        the lightmap bake itself, building this grid is cheap enough
        (see light_probes.py's own docstring) that there's no need for a
        matching disk cache/staleness-check scheme; it's just rebuilt
        fresh every load."""
        self.light_probe_grid = None
        if not self.point_lights or not self.static_objects:
            return

        aabbs = []
        for obj in self.static_objects:
            aabb = self._get_world_aabb(obj, movable=False)
            if aabb is not None:
                aabbs.append(aabb)
        if not aabbs:
            return

        self.light_probe_grid = build_light_probe_grid(
            aabbs, self.point_lights, self.physics.line_of_sight,
        )

    def _mover_lighting(self, obj, default_cell=None, per_object=False):
        """(nearest point lights, probe irradiance) for a real-time-lit object. A small chaotic
        mover (a gib: obj["light_cell"] = cell size in metres) shares one sample, refreshed a few
        times a second, with everything else in the same cell - so a burst of six chunks costs one
        lookup and one uniform bind instead of six of each; anything else is looked up fresh."""
        position = obj["position"]
        group = obj.get("light_group")
        if per_object:
            key = ("object", id(obj))   # this object alone, refreshed a few times a second
        elif group is not None:
            key = ("group", group)      # everything in the group is lit by one sample (a death's gibs)
        else:
            cell = obj.get("light_cell", default_cell)
            if not cell:
                return (self._nearest_point_lights(position), self._sample_probe_irradiance(position), None)
            key = (math.floor(position.x / cell), math.floor(position.y / cell), math.floor(position.z / cell))
        entry = self._light_cells.get(key)
        if entry is None or self._elapsed_time - entry[0] > self._LIGHT_CELL_REFRESH or self._elapsed_time < entry[0]:
            lights = self._nearest_point_lights(position)
            probe = self._sample_probe_irradiance(position)
            entry = (self._elapsed_time, (lights, probe, pack_lighting(lights, probe)))
            self._light_cells[key] = entry
            if len(self._light_cells) > 64:
                self._light_cells = {key: entry}
        return entry[1]

    def _sample_probe_irradiance(self, position):
        """The combined, unlimited-light-count diffuse point-light term
        for a real-time-lit object at world-space `position` - see
        light_probes.py's module docstring's "irradiance" bullet and
        pbr_shader.py's u_probe_irradiance. (0, 0, 0) (light_probes.py's
        own no-grid default) when there's no point light in the scene at
        all, or bake_static_lighting hasn't run yet."""
        return sample_light_probe_irradiance(self.light_probe_grid, position)

    _LIGHT_CELL_REFRESH = 0.1        # seconds a shared lighting sample is reused

    _SKELETAL_LIGHT_CELL = 1.5      # metres: characters share a lighting sample within a cell
