"""Things a glTF map declares through marker nodes: punctual lights and actors."""

from __future__ import annotations

from Engine.lighting.gltf_lights import extract_punctual_lights
from Engine.loading.gltf_actors import extract_actor_markers
from Engine.actors import create_actor


class MapMarkersMixin:
    def add_lights_from_glb(self, model_path, cast_shadows=False, default_radius=8.0,
                             intensity_multiplier=1.0, radius_multiplier=1.0):
        """Reads KHR_lights_punctual lights out of a glb and adds any
        point lights found as real point lights in the scene.

        intensity_multiplier: scales the converted intensity (see the
        unit-conversion note in gltf_lights.extract_punctual_lights) -
        useful since the candela->linear conversion is only approximate
        and glTF-authored lights often end up too dim/bright as-is.

        radius_multiplier: scales the light's falloff radius (from the
        glTF "range" field, or default_radius if range wasn't authored).
        Useful because "range" is just a culling hint in the glTF spec,
        not a value tuned for your shader's specific falloff curve."""
        added = []

        for light in extract_punctual_lights(model_path):
            if light["type"] != "point":
                print(
                    f"[Scene] Skipping '{light['type']}' light from "
                    f"{model_path} - only 'point' lights are supported "
                    f"(no spot cone / directional handling)."
                )
                continue

            added.append(self.add_point_light(
                position=light["position"],
                color=light["color"],
                intensity=(light["intensity"] or 1.0) * intensity_multiplier,
                radius=(light["range"] or default_radius) * radius_multiplier,
                cast_shadows=cast_shadows,
            ))

        return added

    def add_actors_from_glb(self, model_path):
        """Reads "actor_<id>" marker nodes out of a glb (see
        Modules/Graphics/gltf_actors.py's own module docstring for the
        naming convention, including placing more than one of the same
        actor type) and spawns a registered Modules.Actors instance at
        each one's own world transform. A marker whose id isn't a
        registered actor type (a typo, or one removed from the codebase
        since the map was authored) is skipped with a console warning
        rather than crashing map load - same tolerance add_lights_from_glb
        above already has for an unsupported light type."""
        added = []
        for marker in extract_actor_markers(model_path):
            actor = create_actor(
                marker["actor_id"], self,
                marker["position"], marker["rotation"], marker["scale"],
            )
            if actor is None:
                print(
                    f"[Scene] Skipping unknown actor id '{marker['actor_id']}' "
                    f"from {model_path} - no registered actor class for it "
                    f"(check Modules/Actors/__init__.py's own imports)."
                )
                continue
            self.actors.append(actor)
            added.append(actor)

        return added

        return added
