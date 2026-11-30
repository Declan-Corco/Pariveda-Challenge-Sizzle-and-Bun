"""Dynamic props (rigid bodies, morph targets, prop groups)."""

from __future__ import annotations

import glm
import numpy as np

from pathlib import Path
from Engine.physics.physics_world import CollisionGroup, to_physics_vec
from Engine.loading.model_loader import _upload_texture, _has_attribute
from Engine.loading.gltf_morph import load_morph_primitives


class DynamicObjectsMixin:
    def add_dynamic(self, model_path, position=glm.vec3(0.0), rotation=glm.vec3(0.0),
                     scale=glm.vec3(1.0), rot_speed=0.0, transform=None,
                     metallic=None, roughness=None,
                     collision=False, collision_shape="box", mass=1.0,
                     collision_mask=CollisionGroup.ALL, gravity=True, kinematic=False,
                     physical_material=None):
        """collision=True hands this object over to self.physics as a
        rigid body (mass, in kg-equivalent units) - from then on its
        position/rotation are driven by the physics simulation every
        frame (see Scene.update). collision_shape: "box" (default) or
        "sphere" are cheap primitives sized from the mesh's own
        bounds; "mesh" is a convex hull built from the mesh's actual
        vertices (Bullet requires a convex shape for anything that
        moves, so this is as exact as a dynamic body can get - use it
        for oddly-shaped props where a box/sphere would clip visibly).

        gravity=False (only meaningful alongside collision=True,
        ignored if kinematic=True) keeps full collision response -
        other bodies can still push it and it can still push them -
        but exempts just this body from falling, via a per-body
        gravity override rather than the world's own gravity. Still a
        normal DYNAMIC body otherwise, so any collision impulse (the
        player walking into it, another prop landing on it) is free to
        knock it around - fine for a floating-but-shovable obstacle,
        wrong for something that should hold a fixed path (see
        kinematic below for that case).

        kinematic=True (also only meaningful alongside collision=True)
        makes this body immovable by any physical force or collision
        impulse whatsoever - other things still collide against it
        solidly, but nothing can ever push, knock, or otherwise budge
        IT. rot_speed keeps working normally for a kinematic object
        (driving its actual transform every frame, same as with no
        collision at all) rather than being replaced by a real angular
        velocity the way it is for a plain dynamic body - use this for
        a spinning/moving obstacle that must follow an exact path
        regardless of what bumps into it. gravity is meaningless here
        (a kinematic body is never affected by it either way).

        See CollisionGroup / physics_world.py's module docstring for
        collision_mask."""
        model = self._load_object(model_path)
        if model is None:
            return None

        if metallic is not None:
            model["metallic"] = metallic
        if roughness is not None:
            model["roughness"] = roughness

        if transform is not None:
            model["transform"] = glm.mat4(transform)
        else:
            model["position"] = glm.vec3(position)
            model["rotation"] = glm.vec3(rotation)
            model["scale"] = glm.vec3(scale)

        model["rot_speed"] = float(rot_speed)
        self.dynamic_objects.append(model)

        if collision:
            self._add_dynamic_collision(
                model_path, model, collision_shape, mass, collision_mask, gravity, kinematic, physical_material,
            )

        return model

    def add_dynamic_morph(self, model_path, position=glm.vec3(0.0), rotation=glm.vec3(0.0),
                           scale=glm.vec3(1.0), physical_material=None):
        """Like add_dynamic, but for a glb with a glTF morph target
        ("shape key") - e.g. Assets/Models/Cheese/Cheesepile.glb's
        "Empty" target. Loads via gltf_morph.load_morph_primitives
        (raw accessor parsing, bypassing model_loader.py's trimesh
        pipeline entirely - trimesh has no morph target concept at all,
        see that module's own docstring for why), one dynamic_objects
        entry per mesh PRIMITIVE in the file (so a sibling primitive with
        no morph target of its own, e.g. Cheesepile's "Plate", still
        renders correctly with its own material - every primitive is
        built against self.morph_program regardless of whether it
        personally has a nonzero morph delta, at zero runtime cost for
        the ones that don't).

        Every returned object shares ONE "morph_weight" value, driven
        together via set_morph_weight(objs, weight) below - this project
        has no case yet for a model whose several primitives each need
        an INDEPENDENT weight, so this doesn't support that.

        No solid collider is built here at all (unlike add_dynamic) - a
        morphing shape's own silhouette changes constantly, so a fixed
        collision shape built from its rest pose would be wrong for most
        of the animation; add one by hand against self.physics afterward
        if a future morph-target actor actually needs to be solid.

        Shadow casting uses self.morph_shadow_program (built in Scene.
        __init__, mirroring morph_program's own relationship to pbr_
        program) - the SAME morph offset the color pass gets, driven by
        the same set_morph_weight(weight) below, so a cast shadow
        actually tracks this object's current shape-key animation
        instead of always showing its rest pose. No alpha-tested discard
        support there, unlike shadow_program - fine since every
        primitive here is hardcoded alpha_mode="OPAQUE" below anyway."""
        primitives = load_morph_primitives(model_path)
        if not primitives:
            return None

        objs = []
        for prim in primitives:
            count = len(prim["position"])
            attr_data = {
                "in_position": (prim["position"], "3f"),
                "in_normal": (prim["normal"], "3f"),
                "in_color": (np.ones((count, 3), dtype=np.float32), "3f"),
                "in_uv": (prim["uv"], "2f"),
                "in_lightmap_uv": (np.zeros((count, 2), dtype=np.float32), "2f"),
                "in_tangent": (np.tile(np.array([1.0, 0.0, 0.0, 1.0], dtype=np.float32), (count, 1)), "4f"),
                "in_morph_delta_position": (prim["morph_delta_position"], "3f"),
                "in_morph_delta_normal": (prim["morph_delta_normal"], "3f"),
            }
            vbos = {
                name: self.ctx.buffer(data.tobytes())
                for name, (data, fmt) in attr_data.items() if _has_attribute(self.morph_program, name)
            }
            small = count <= 65536
            ibo = self.ctx.buffer(prim["indices"].astype("u2" if small else "u4").tobytes())
            vao_content = [(vbos[name], attr_data[name][1], name) for name in vbos]
            vao = self.ctx.vertex_array(self.morph_program, vao_content, ibo, index_element_size=2 if small else 4)
            # morph_shadow_program, NOT shadow_program - a morph object's
            # shadow needs the SAME morph offset its color-pass vao gets
            # (see that program's own docstring for why this is a
            # separate program, and _render_shadows' own has_morph
            # branch for where this actually gets used at draw time).
            shadow_vao = self.ctx.vertex_array(
                self.morph_shadow_program,
                [
                    (vbos["in_position"], "3f", "in_position"),
                    (vbos["in_morph_delta_position"], "3f", "in_morph_delta_position"),
                ],
                ibo, index_element_size=2 if small else 4,
            )
            texture = _upload_texture(self.ctx, prim["image"])

            obj = {
                "name": Path(model_path).stem,
                "vao": vao, "shadow_vao": shadow_vao, "lightmap_vao": None,
                "vbo": vbos.get("in_position"), "normal_vbo": vbos.get("in_normal"),
                "color_vbo": vbos.get("in_color"), "uv_vbo": vbos.get("in_uv"),
                "lightmap_uv_vbo": vbos.get("in_lightmap_uv"), "tangent_vbo": vbos.get("in_tangent"),
                "morph_position_vbo": vbos.get("in_morph_delta_position"),
                "morph_normal_vbo": vbos.get("in_morph_delta_normal"),
                "ibo": ibo,
                "has_lightmap_uv": False, "lightmap_texture": None, "sun_lightmap_texture": None,
                "texture": texture, "metallic_roughness_texture": None, "normal_texture": None,
                "emissive_texture": None,
                "metallic": prim["metallic"], "roughness": prim["roughness"],
                "emissive": [0.0, 0.0, 0.0], "normal_scale": 1.0,
                "double_sided": prim["double_sided"],
                "has_texture": 1 if texture else 0, "has_metallic_roughness_texture": 0,
                "has_normal_texture": 0, "has_emissive_texture": 0,
                "alpha_mode": "OPAQUE", "alpha_cutoff": 0.5, "base_alpha": prim["base_color_factor"][3],
                "material_name": prim["material_name"],
                "has_morph": True, "morph_weight": 0.0, "morph_target_names": prim["target_names"],
                "position": glm.vec3(position), "rotation": glm.vec3(rotation), "scale": glm.vec3(scale),
                "rot_speed": 0.0,
            }
            self.dynamic_objects.append(obj)
            objs.append(obj)
        return objs

    def set_morph_weight(self, objs, weight):
        """Sets the shared shape-key weight on every object add_dynamic_
        morph returned together (see its own docstring on why they share
        one weight) - read by morph_program's own u_morph_weight uniform
        at draw time (Scene._render_scene's own morph pass). Deliberately
        NOT clamped to [0, 1] - glTF's own spec doesn't clamp a mesh's
        default weight either (Cheesepile.glb's own "Empty" target is
        authored at -1, confirmed directly), and overshooting a shape key
        past its "normal" range (negative, or past 1.0) is an ordinary,
        intentional way to exaggerate or invert its delta, not a bug to
        guard against."""
        for obj in objs:
            obj["morph_weight"] = float(weight)

    def load_prop_groups(self, model_path):
        """Loads a (possibly multi-material) glb as a list of drawable objects, one
        per material, WITHOUT adding them to the scene - see add_prop_object. For a
        moving thing the game drives itself (gibs): set each object's "transform"
        (and "position") every frame. Several copies can share the GPU data
        (dict(obj)); release the originals once, with release_prop_object."""
        return self._load_objects_by_material(model_path)

    def add_prop_object(self, obj):
        """Starts drawing (and shadow-casting) an object from load_prop_groups or a
        copy of one."""
        self.dynamic_objects.append(obj)

    def remove_prop_object(self, obj):
        try:
            self.dynamic_objects.remove(obj)
        except ValueError:
            pass

    def release_prop_object(self, obj):
        """Frees the GPU data of an ORIGINAL object from load_prop_groups."""
        self._release_object(obj)

    def _add_dynamic_collision(self, model_path, model, collision_shape, mass, collision_mask,
                                gravity=True, kinematic=False, physical_material=None):
        pos, rot, scl = self._collision_transform_args(model)
        rot_speed = model.get("rot_speed", 0.0)

        # Physics (or, for a kinematic body, THIS method's own caller -
        # see Scene.update) owns position/rotation from here on -
        # replace any transform-matrix override with the equivalent
        # decomposed fields so _get_model_matrix keeps following it
        # every frame. For a plain dynamic body, rot_speed itself is
        # zeroed here (Scene.update() ignores it entirely for anything
        # with a _physics_body that isn't _kinematic - it'd otherwise
        # fight the physics rotation applied each frame) but its VALUE
        # is kept above and re-applied below as a real angular velocity
        # on the rigid body instead, so a spinning prop keeps spinning
        # through actual physics rather than silently stopping the
        # moment collision is turned on. A kinematic body keeps
        # rot_speed working exactly as it always did (Scene.update
        # applies it directly to model["rotation"] every frame, same
        # as a non-colliding object) since IT drives the transform,
        # not the other way around.
        model.pop("transform", None)
        model["position"] = pos
        model["rotation"] = rot
        model["scale"] = scl
        if not kinematic:
            model["rot_speed"] = 0.0
        model["_kinematic"] = kinematic

        if collision_shape == "box":
            body = self.physics.add_dynamic_box_from_bounds(
                model_path, position=pos, rotation=rot, scale=scl, mass=mass,
                collision_mask=collision_mask, gravity=gravity, kinematic=kinematic,
                material=physical_material,
            )
        elif collision_shape == "sphere":
            body = self.physics.add_dynamic_sphere_from_bounds(
                model_path, position=pos, scale=scl, mass=mass,
                collision_mask=collision_mask, gravity=gravity, kinematic=kinematic,
                material=physical_material,
            )
        elif collision_shape == "mesh":
            body = self.physics.add_dynamic_mesh(
                model_path, position=pos, rotation=rot, scale=scl, mass=mass,
                collision_mask=collision_mask, gravity=gravity, kinematic=kinematic,
                material=physical_material,
            )
        else:
            raise ValueError(f"Unknown collision_shape {collision_shape!r} for add_dynamic - use 'box', 'sphere', or 'mesh'.")

        model["_physics_body"] = body

        if rot_speed != 0.0 and not kinematic:
            # Real angular velocity (render Y axis - vertical spin,
            # the same axis rot_speed always meant) rather than the
            # dead rot_speed field, so this keeps spinning through
            # actual physics and still fully participates in collision
            # (something bumping into it interacts with its real,
            # continuously-changing orientation). Not applicable to a
            # kinematic body - it ignores velocity-based integration
            # entirely by design, which is exactly what makes it
            # immovable; rot_speed drives it directly instead, pushed
            # into the physics transform each frame by Scene.update.
            body.node().setAngularVelocity(to_physics_vec(glm.vec3(0.0, rot_speed, 0.0)))

    def remove_dynamic_object(self, obj):
        """The add_dynamic equivalent of remove_static_object - releases the
        same GL resources (see _OBJECT_GL_KEYS) and removes obj from self.
        dynamic_objects. Collision (obj.get("_physics_body")) is, again, a
        separate body the caller tears down itself via PhysicsWorld.
        remove_body - this only ever touches rendering state. remove_
        prop_object (above) is a DIFFERENT, older, narrower helper for
        load_prop_groups/gibs specifically (list removal only, no GL
        release at all - see release_prop_object's own separate call for
        that) - not reused here since this needs to release resources too,
        every time, not leave that to a second explicit call."""
        if obj in self.dynamic_objects:
            self.dynamic_objects.remove(obj)
        self._release_object_gl_resources(obj)
