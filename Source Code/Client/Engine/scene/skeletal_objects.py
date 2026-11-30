"""Skeletal (rigged) objects: creation, attachment, hats, tint, teardown, culling."""

from __future__ import annotations

from Engine.rendering import texture_filter

import moderngl
import glm

from pathlib import Path
from Engine.rendering.pbr_shader import TEX_UNIT_ALBEDO, invalidate_bind_plan, invalidate_material_ubo, bind_untinted_material
from Engine.rendering.frustum import aabb_outside_frustum
from Engine.loading.skeletal_loader import (
    load_skinned_glb,
    create_skeletal_vao,
    load_hat,
    _extract_rotation,
)
from Engine.rendering.skeletal_shader import upload_bone_matrices
from .constants import _DEFAULT_ANIM_BLEND_DURATION
from .gl_utils import _release
from .skeletal_helpers import _resolve_upper_rotation_offsets


class SkeletalObjectsMixin:
            # NOT child["visible_in_color"] = parent's own - attach_skeletal's only caller
            # (a weapon's world model, see weapons_base.py's _attach_worldmodel) already manages
            # this itself, explicitly, at every point it actually needs to change (WeaponsBase.
            # set_active on a weapon switch, RemotePlayer._set_dead/app.py's set_local_body_
            # visible on death or the third-person toggle) - inheriting it here too meant this
            # ran every single frame and force-showed EVERY attached weapon a player has ever
            # equipped (the player's own visible_in_color is always True while alive), undoing
            # set_active(False) the instant the next frame rendered. Invisible as a bug until a
            # SECOND weapon (Gouda) got a real, attached world model at the same time as the
            # first (USP) - before that there was only ever one real one to see stuck visible.

    def add_skeletal(self, model_path, position=None, rotation=None, scale=None,
                      transform=None, animation=None, metallic=None, roughness=None,
                      emissive=None, texture_path=None, tint_mask_path=None,
                      visible_in_color=True, cast_shadow=True,
                      upper_body_root_joints=None, upper_animation=None,
                      loop=True, upper_loop=True,
                      upper_rotation_offset_degrees=(0.0, 0.0, 0.0),
                      time_scale=1.0, skin_index=0, node_names=None):
        """Loads a skinned/animated glb - see skeletal_loader.py for
        format constraints (one skin, one mesh primitive, LINEAR/STEP
        interpolation only).

        The glb's own material (base color texture, metallic/roughness
        factors, emissive, metallic-roughness texture) is used
        automatically. Pass metallic/roughness/emissive/texture_path
        explicitly only if you want to override what's actually authored
        in the file.

        animation: name of the clip to start playing immediately. Pass
        None to start in the bind/rest pose with nothing playing yet -
        use set_skeletal_animation() later to start one.

        loop/upper_loop: whether `animation`/upper_animation repeat via
        modulo (the default, matching every existing caller) or instead
        clamp at the clip's own duration and hold its last frame once
        reached - e.g. a one-shot jump takeoff pose meant to freeze in
        mid-air until a landing event explicitly switches to something
        else, rather than looping the takeoff motion while airborne. See
        set_skeletal_animation/set_skeletal_upper_animation's own loop
        param to change this later on an already-playing clip.

        visible_in_color/cast_shadow: both default True (existing
        behavior, unchanged for every current caller). Set
        visible_in_color=False to still cast a shadow every frame (see
        _render_shadows) without ever being drawn in the normal color
        pass - built for a first-person player's own body model, which
        should shadow the ground but never actually be seen by its own
        camera. cast_shadow=False is the inverse (visible, no shadow).
        Bone matrices are still recomputed every frame in Scene.update()
        regardless of either flag, since a shadow-only object still
        needs correct bones for its shadow draw.

        upper_body_root_joints: optional list of joint names (see
        Skeleton.compute_joint_mask - a list, not a single pivot joint,
        since some rigs split into more than one subtree there). When
        given, `animation`/set_skeletal_animation drive every OTHER
        joint (the "lower body") while a second, independently-timed
        clip - set via upper_animation here or set_skeletal_upper_
        animation() later - drives just the masked joints, composited
        into one skeleton each frame (Skeleton.
        compute_blended_bone_matrices). Leave this None (the default)
        for the existing single-clip behavior - untouched for every
        current caller.

        upper_rotation_offset_degrees: a COMPONENT-space correction
        applied to upper_body_root_joints' ROOT joints only (not their
        descendants - see Skeleton.compute_blended_bone_matrices'/
        _world_matrices' own rotation_offsets docstrings for why just
        the roots, and why this is component- rather than bone- or
        world-space) every frame the upper body is driven by a separate
        clip - a practical knob for a pose authored on a rig whose bind
        orientation doesn't quite match this skeleton's own (the whole
        limb visibly rotates the wrong way despite the animation data
        itself being correct relative to ITS source rig) without needing
        to re-export or hand-edit the clip. "Component space" in the
        same sense Unreal's AnimGraph uses the term: fixed relative to
        this skeleton's own root, so e.g. "-45 on Y" reliably means the
        same turn relative to the character's own body regardless of
        whatever orientation the joint's parent bone leaves its local
        axes in (a bone-space value would only mean that by coincidence)
        - AND the correction rotates rigidly WITH the character as the
        player turns, unlike true world/level space, which would visibly
        fight that turn instead (confirmed the hard way - an earlier
        version of this used true world space and the correction
        un-rotated itself relative to the body every time the player
        turned). Two forms: a single (x, y, z) Euler tuple in degrees, applied
        identically to every root joint - or a dict
        {joint_name: (x, y, z)} for an independent correction per root,
        e.g. {"...R_Clavicle": (0,-90,0), "...L_Clavicle": (0,90,0)} -
        since a mirrored-pose bug commonly affects one side differently
        than the other (or only one side at all), a single shared value
        can't always fix both. (0,0,0) (the default) applies no
        correction at all - existing behavior, unchanged. Ignored
        entirely when upper_body_root_joints is None. See
        set_skeletal_upper_rotation_offset to change this later on an
        already-added object.

        Skeletal objects are always real-time only, never lightmap-baked
        - they're inherently dynamic (animated), so
        bake_static_lighting() never looks at this list at all, same as
        dynamic_objects already doesn't.

        time_scale: see skeletal_loader.load_skinned_glb's own
        docstring - an opt-in per-keyframe-time correction multiplier
        for a model file known to have been baked at the wrong frame
        rate. 1.0 (no change) by default.

        tint_mask_path: an RGBA image (same UV layout as the model's base
        texture) that makes the object recolorable via set_skeletal_tint:
        its alpha marks the tintable region, its RGB is the base color
        with that region desaturated. Nothing changes until a tint is set.

        skin_index: which skin to load from a glb that has several - see
        skeletal_loader.load_skinned_glb."""
        data = load_skinned_glb(model_path, ctx=self.ctx, time_scale=time_scale, skin_index=skin_index,
                                node_names=node_names)
        if data is None:
            return None

        render_vao_info = create_skeletal_vao(self.ctx, self.skeletal_program, data)
        shadow_vao_info = create_skeletal_vao(self.ctx, self.skeletal_shadow_program, data)

        texture = data.get("texture")
        if texture_path is not None:
            # Explicit override - release whatever the glb's own material
            # provided (if anything) and use this instead.
            _release(texture)
            from PIL import Image
            img = Image.open(texture_path).convert("RGB")
            texture = self.ctx.texture(img.size, 3, img.tobytes())
            # Set once here - see pbr_shader.py's _bind_material_textures
            # for why this is no longer set redundantly on every frame's
            # bind_material() call instead.
            texture_filter.apply(texture)
            texture.repeat_x = texture.repeat_y = True

        tint_mask_texture = self._load_tint_mask(tint_mask_path)

        mr_texture = data.get("metallic_roughness_texture")
        final_metallic = metallic if metallic is not None else data.get("metallic", 0.1)
        final_roughness = roughness if roughness is not None else data.get("roughness", 0.5)
        final_emissive = emissive if emissive is not None else data.get("emissive", [0.0, 0.0, 0.0])

        skeleton = data["skeleton"]
        upper_joint_mask = (
            skeleton.compute_joint_mask(upper_body_root_joints)
            if upper_body_root_joints is not None else None
        )
        upper_root_indices = (
            skeleton.resolve_joint_indices(upper_body_root_joints)
            if upper_body_root_joints is not None else ()
        )
        upper_rotation_offsets = _resolve_upper_rotation_offsets(
            skeleton, upper_root_indices, upper_rotation_offset_degrees
        )

        if upper_joint_mask is not None:
            initial_bones = skeleton.compute_blended_bone_matrices(
                animation, 0.0, upper_animation, 0.0, upper_joint_mask,
                upper_rotation_offsets=upper_rotation_offsets,
            )
        elif animation is not None:
            initial_bones = skeleton.compute_bone_matrices(animation, 0.0)
        else:
            initial_bones = [glm.mat4(1.0) for _ in skeleton.joints]

        obj = {
            "name": Path(model_path).stem,
            "vao": render_vao_info["vao"],
            "shadow_vao": shadow_vao_info["vao"],
            "_render_vbos": render_vao_info["vbos"],
            "_render_ibo": render_vao_info["ibo"],
            "_shadow_vbos": shadow_vao_info["vbos"],
            "_shadow_ibo": shadow_vao_info["ibo"],
            "skeleton": skeleton,
            # Optional hats (see set_skeletal_hat): source data for lazy
            # loading, a cache of built hats, and the one currently worn.
            "_hat_source": data.get("hat_source"),
            "hats": {},
            "active_hat": None,
            "animation": animation,
            "anim_time": 0.0,
            "anim_loop": bool(loop),
            "anim_loop_end": None,
            # Crossfade state (see set_skeletal_animation) - "done"
            "prev_animation": None,
            "prev_anim_time": 0.0,
            "anim_blend_elapsed": _DEFAULT_ANIM_BLEND_DURATION,
            "anim_blend_duration": _DEFAULT_ANIM_BLEND_DURATION,
            # Locomotion blend-space state (see set_skeletal_locomotion) -
            # None means "not in a blend-space state", i.e. behave exactly
            # like every object before this feature existed, driven
            # purely by the single-clip animation/anim_time fields above.
            # When set, these OVERRIDE animation/anim_time for sampling
            # (see Scene.update()'s skeletal loop) - animation/upper_
            # animation are still kept up to date as a bookkeeping "what's
            # currently dominant" name so leaving the blend space (back to
            # a single clip, e.g. jump/crouch) has a real clip to crossfade
            # FROM via the ordinary prev_animation mechanism above.
            "locomotion_weights": None,
            "upper_locomotion_weights": None,
            # Normalized 0..1 gait phase, SHARED across every candidate
            # clip in locomotion_weights this frame (see Scene.update()'s
            # own skeletal loop) - each candidate is sampled at
            # locomotion_phase * that clip's OWN duration, not a shared
            # raw elapsed-seconds clock, specifically so simultaneously-
            # blended clips of DIFFERENT authored lengths (confirmed a
            # real case: this project's own directional walk clips range
            # 0.7-1.08s) stay at the SAME relative point in their stride
            # instead of drifting apart - two walk cycles blended at
            # unrelated phases (e.g. one mid-swing, one at heel-strike)
            # produces an incoherent pose (legs crossing, both forward at
            # once), which read as the animation stuttering/glitching
            # whenever several directional clips got blended in quick
            # succession (rapidly changing move_direction, e.g. rubbing
            # against a wall). Advances each frame by dt divided by
            # whichever clip is currently DOMINANT (highest-weighted)
            # own duration - see Scene.update()'s own comment - so the
            # phase's own advance RATE can wobble slightly as dominance
            # shifts between differently-timed clips, but the phase VALUE
            # itself (and therefore every blended clip's relative stride
            # position) never desyncs.
            "locomotion_phase": 0.0,
            "upper_locomotion_phase": 0.0,
            "upper_joint_mask": upper_joint_mask,
            # "Already done" (matching current, no actual mask change to
            # blend from) - see set_skeletal_upper_joint_mask/Scene.
            # update()'s own mask-transition blend, which reuses this
            # SAME upper_offset_blend_elapsed/duration timer as
            # upper_rotation_offsets below (both are set together by
            # set_skeletal_upper_joint_mask, so one shared timer keeps
            # them synchronized).
            "upper_joint_mask_prev": upper_joint_mask,
            "upper_root_indices": upper_root_indices,
            "upper_rotation_offsets": upper_rotation_offsets,
            # Crossfade state for upper_rotation_offsets itself (see
            # _apply_upper_rotation_offsets) - separate from the clip
            # crossfade above (anim_blend_elapsed/duration), since a
            # rotation-offset change and a clip change don't always
            # happen together (set_upper_rotation_offset can be called
            # on its own). "Already done" (matching prev == current, no
            # actual initial correction change to blend from).
            "upper_rotation_offsets_prev": upper_rotation_offsets,
            "upper_offset_blend_elapsed": _DEFAULT_ANIM_BLEND_DURATION,
            "upper_offset_blend_duration": _DEFAULT_ANIM_BLEND_DURATION,
            "upper_animation": upper_animation,
            "upper_anim_time": 0.0,
            "upper_anim_loop": bool(upper_loop),
            "upper_prev_animation": None,
            "upper_prev_anim_time": 0.0,
            "upper_anim_blend_elapsed": _DEFAULT_ANIM_BLEND_DURATION,
            "upper_anim_blend_duration": _DEFAULT_ANIM_BLEND_DURATION,
            "bone_matrices": initial_bones,
            "bone_ubo": None,
            "texture": texture,
            "alpha_mode": data.get("alpha_mode", "OPAQUE"),
            "material_name": data.get("material_name"),
            "metallic_roughness_texture": mr_texture,
            "tint_mask_texture": tint_mask_texture,
            "tint_color": None,
            "metallic": float(final_metallic),
            "roughness": float(final_roughness),
            "emissive": list(final_emissive),
            "has_texture": 1 if texture else 0,
            "has_metallic_roughness_texture": 1 if mr_texture else 0,
            "has_lightmap_uv": False,
            "lightmap_texture": None,
            "visible_in_color": bool(visible_in_color),
            "cast_shadow": bool(cast_shadow),
        }

        if transform is not None:
            obj["transform"] = glm.mat4(transform)
        else:
            obj["position"] = glm.vec3(position) if position is not None else glm.vec3(0.0)
            obj["rotation"] = glm.vec3(rotation) if rotation is not None else glm.vec3(0.0)
            obj["scale"] = glm.vec3(scale) if scale is not None else glm.vec3(1.0)

        upload_bone_matrices(self.ctx, obj)
        self.skeletal_objects.append(obj)
        return obj

    def remove_skeletal(self, obj):
        """Removes a skeletal object (and anything attached to it or that it's
        attached to - see attach_skeletal) and frees its GPU resources."""
        self._attachments = [a for a in self._attachments if a["child"] is not obj and a["parent"] is not obj]
        if obj in self.skeletal_objects:
            self.skeletal_objects.remove(obj)
            self._release_skeletal_object(obj)

    def attach_skeletal(self, child, parent, joint_name, local_transform=None):
        """Glues skeletal object `child` to the named joint of skeletal
        object `parent` (a weapon in a character's hand): every frame
        (see _update_attachments) child's world matrix follows that joint's
        animated pose, plus `local_transform` (a glm.mat4 in the joint's own
        frame, for offsetting/rotating/scaling the child into place). The
        joint's own scale is discarded - a rig's joints carry a unit-
        conversion scale (rat.glb's is 0.024) that would otherwise shrink the
        child. child also inherits parent's visible_in_color. Returns the
        attachment, or None for an unknown joint; undo with detach_skeletal.
        """
        joints = parent["skeleton"].joints
        index = next((i for i, j in enumerate(joints) if j.name == joint_name), None)
        if index is None:
            print(f"[Scene] attach_skeletal: no joint '{joint_name}' on '{parent.get('name', '?')}'")
            return None
        attachment = {
            "child": child, "parent": parent, "joint": index,
            "bind_world": glm.inverse(joints[index].inverse_bind_matrix),
            "local": glm.mat4(local_transform) if local_transform is not None else glm.mat4(1.0),
        }
        self._attachments.append(attachment)
        return attachment

    def joint_world_position(self, obj, joint_name, local_offset=None):
        """Where the named joint of skeletal object `obj` is in the world, in
        the pose it was last updated to (a muzzle bone, a hand...). None if obj
        has no such joint or hasn't been posed yet. local_offset: an (x, y, z)
        in the joint's own frame and units (before the rig's scale) - a point
        that rides along with the joint, e.g. a barrel tip past the muzzle bone."""
        bones = obj.get("bone_matrices")
        joints = obj["skeleton"].joints
        index = next((i for i, j in enumerate(joints) if j.name == joint_name), None)
        if index is None or not bones:
            return None
        joint_in_model = bones[index] * glm.inverse(joints[index].inverse_bind_matrix)
        if local_offset is not None:
            return glm.vec3(self._get_model_matrix(obj) * joint_in_model * glm.vec4(*local_offset, 1.0))
        return glm.vec3(self._get_model_matrix(obj) * joint_in_model[3])

    def detach_skeletal(self, child):
        self._attachments = [a for a in self._attachments if a["child"] is not child]

    def _update_attachments(self):
        """Refreshes every attached object's world matrix from its parent's
        CURRENT pose. Runs at the top of render(), not in update(): the
        caller moves a character (sets obj["position"]/["rotation"]) after
        Scene.update, so anything computed there would trail it by a frame."""
        for att in self._attachments:
            parent, child = att["parent"], att["child"]
            bones = parent.get("bone_matrices")
            if not bones:
                continue
            # The joint's frame (a decompose - not cheap) only changes when the parent's pose does.
            frame_local = att.get("_frame_local") if att.get("_bones") is bones else None
            if frame_local is None:
                world = bones[att["joint"]] * att["bind_world"]
                frame = glm.translate(glm.mat4(1.0), glm.vec3(world[3])) * glm.mat4(_extract_rotation(world))
                frame_local = frame * att["local"]
                att["_frame_local"] = frame_local
                att["_bones"] = bones
            child["transform"] = self._get_model_matrix(parent) * frame_local
            child["position"] = parent["position"]

    def set_skeletal_hat(self, obj, name):
        """Puts the named hat (a "hat_<name>" node of the glb, e.g. "cowboy")
        on a skeletal object, or takes it off with name=None/"". Built on
        first use only - geometry, own texture and VAOs - and then just
        toggled; a hat is drawn right after the base mesh with the same bones
        (see the skeletal draw loops). Returns False for an unknown name."""
        if not name:
            obj["active_hat"] = None
            return True
        hats = obj["hats"]
        if name not in hats:
            source = obj.get("_hat_source")
            data = load_hat(source, name, self.ctx) if source else None
            if data is None:
                return False
            render = create_skeletal_vao(self.ctx, self.skeletal_program, data)
            shadow = create_skeletal_vao(self.ctx, self.skeletal_shadow_program, data)
            hats[name] = {
                "vao": render["vao"], "vbos": render["vbos"], "ibo": render["ibo"],
                "shadow_vao": shadow["vao"], "_shadow_vbos": shadow["vbos"], "_shadow_ibo": shadow["ibo"],
                "texture": data.get("texture"),
            }
        obj["active_hat"] = name
        return True

    def set_skeletal_texture(self, obj, path):
        """Swaps the albedo texture of a skeletal object for the image at `path` (RGBA is kept, so a see-through
        background stays see-through on an alpha-masked material). Each image is loaded once and kept on the
        object, so switching back and forth costs nothing. Uses the current texture_filter."""
        cache = obj.setdefault("_texture_cache", {})
        if path not in cache:
            from PIL import Image
            image = Image.open(path).convert("RGBA")
            texture = self.ctx.texture(image.size, 4, image.tobytes())
            texture_filter.apply(texture)
            texture.repeat_x = texture.repeat_y = False
            cache[path] = texture
        obj["texture"] = cache[path]
        obj["has_texture"] = 1
        invalidate_bind_plan(obj)       # the draw keeps a plan of which textures to bind; it has to be redone

    def set_skeletal_tint(self, obj, rgb):
        """Recolors the tintable region of a skeletal object built with
        tint_mask_path (see add_skeletal) to rgb - an (r, g, b) tuple of
        0-1 floats, or None to go back to the model's own colors. A no-op
        on an object with no mask."""
        if obj.get("tint_mask_texture") is None:
            return
        new = None if rgb is None else tuple(float(c) for c in rgb)
        if obj.get("tint_color") == new:
            return
        obj["tint_color"] = new
        invalidate_material_ubo(obj)

    def set_skeletal_opacity(self, obj, opacity):
        """Fades a skeletal object: 1 is solid, 0 is fully see-through. Below 1 it is drawn alpha-blended,
        after the other skeletal objects and without writing depth (see _render_scene), so whatever is behind
        it shows through; back at 1 it gets its own alpha mode again. See effects.FadeSkeletal to animate it."""
        opacity = min(max(float(opacity), 0.0), 1.0)
        if "_solid_alpha_mode" not in obj:
            obj["_solid_alpha_mode"] = obj.get("alpha_mode", "OPAQUE")
            obj["_solid_base_alpha"] = obj.get("base_alpha", 1.0)
        if opacity < 1.0:
            alpha_mode, base_alpha = "BLEND", obj["_solid_base_alpha"] * opacity
        else:
            alpha_mode, base_alpha = obj["_solid_alpha_mode"], obj["_solid_base_alpha"]
        if obj.get("alpha_mode") == alpha_mode and obj.get("base_alpha") == base_alpha:
            return
        obj["alpha_mode"], obj["base_alpha"] = alpha_mode, base_alpha
        invalidate_material_ubo(obj)        # both are packed into the material buffer

    @staticmethod
    def _active_hat(obj):
        name = obj.get("active_hat")
        return obj["hats"].get(name) if name else None

    def _draw_hat(self, obj):
        """Color pass: the worn hat, if any, over the just-drawn base mesh -
        same program/uniforms/bones, only the albedo texture differs."""
        hat = self._active_hat(obj)
        if hat is not None:
            if hat["texture"] is not None:
                hat["texture"].use(location=TEX_UNIT_ALBEDO)
            # The hat has its own UVs, which the player-color tint mask
            # doesn't line up with.
            bind_untinted_material(self.ctx, obj)
            hat["vao"].render()

    def _draw_hat_shadow(self, obj):
        hat = self._active_hat(obj)
        if hat is not None:
            hat["shadow_vao"].render()

    def _release_skeletal_object(self, obj):
        for key in ("vao", "shadow_vao", "_render_ibo", "_shadow_ibo", "texture", "bone_ubo", "_material_ubo",
                    "_material_ubo_untinted", "tint_mask_texture"):
            _release(obj.get(key))

        for vbo_dict_key in ("_render_vbos", "_shadow_vbos"):
            for vbo in obj.get(vbo_dict_key, {}).values():
                _release(vbo)

        for texture in obj.get("_texture_cache", {}).values():
            _release(texture)

        for hat in obj.get("hats", {}).values():
            for key in ("vao", "shadow_vao", "ibo", "_shadow_ibo", "texture"):
                _release(hat.get(key))
            for vbo_dict_key in ("vbos", "_shadow_vbos"):
                for vbo in hat.get(vbo_dict_key, {}).values():
                    _release(vbo)

    @staticmethod
    def _skeletal_signature(obj):
        """Everything that makes two skeletal objects' bound material identical (see the grouped
        draw in _render_scene)."""
        emissive = obj.get("emissive")
        return (
            id(obj.get("texture")), id(obj.get("normal_texture")), id(obj.get("metallic_roughness_texture")),
            id(obj.get("tint_mask_texture")), obj.get("tint_color"), obj.get("specular_strength"),
            obj.get("metallic"), obj.get("roughness"), tuple(emissive) if emissive is not None else None,
            obj.get("normal_scale"), obj.get("alpha_mode"), obj.get("base_alpha"), obj.get("double_sided"),
        )

    @staticmethod
    def _skeletal_culled(obj, frustum_planes):
        """True if a skeletal object that opted in (obj["frustum_cull"] = (half width, below, above),
        metres around its position - a character) is provably outside the camera's frustum.
        Skeletal objects have no mesh bounds of their own, so without this a player behind the
        camera was drawn (skinned, lit, textured) for nothing."""
        box = obj.get("frustum_cull")
        if box is None:
            return False
        p = obj["position"]
        half, below, above = box
        return aabb_outside_frustum(
            (p.x - half, p.y - below, p.z - half), (p.x + half, p.y + above, p.z + half), frustum_planes)
