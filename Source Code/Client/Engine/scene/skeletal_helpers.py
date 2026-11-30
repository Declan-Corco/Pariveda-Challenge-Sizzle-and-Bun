"""Stateless helpers that operate on a skeletal object's dict (blend/offset/clock bookkeeping)."""

from __future__ import annotations

import glm

from .constants import _DEFAULT_ANIM_BLEND_DURATION


def _resolve_upper_rotation_offsets(skeleton, upper_root_indices, degrees_spec):
    """Builds the {joint_index: glm.quat} map Skeleton.
    compute_blended_bone_matrices' own upper_rotation_offsets expects,
    from add_skeletal/set_skeletal_upper_rotation_offset's
    upper_rotation_offset_degrees - see that param's own docstring for
    the two accepted forms. A dict input is keyed by joint NAME (matched
    the same way resolve_joint_indices matches any other joint name -
    silently skipping one that doesn't exist on this skeleton) so each
    root can get an independent correction; a plain (x, y, z) tuple
    applies identically to every joint in upper_root_indices."""
    if isinstance(degrees_spec, dict):
        offsets = {}
        for name, degrees in degrees_spec.items():
            for index in skeleton.resolve_joint_indices([name]):
                offsets[index] = glm.quat(glm.radians(glm.vec3(degrees)))
        return offsets
    offset_quat = glm.quat(glm.radians(glm.vec3(degrees_spec)))
    return {i: offset_quat for i in upper_root_indices}


def _apply_upper_rotation_offsets(obj, new_offsets, blend_duration=_DEFAULT_ANIM_BLEND_DURATION):
    """Replaces obj["upper_rotation_offsets"] with new_offsets, starting
    a crossfade FROM whatever was active a moment ago instead of
    snapping straight to the new correction - shared by set_skeletal_
    upper_rotation_offset (a direct correction change) and
    set_skeletal_upper_joint_mask (which resets offsets to {} as part of
    switching masks - see its own docstring) so both go through the same
    blend rather than one of them being an instant cut. See Scene.
    update()'s own per-frame blend (mirrors anim_blend_elapsed/duration's
    existing pattern for clip crossfades) for how upper_rotation_offsets_
    prev/upper_offset_blend_elapsed actually get consumed - a joint
    present in one dict but not the other fades from/to the identity
    quaternion (no correction), which is exactly right for e.g. widening
    the joint mask from clavicles to Spine4: the old clavicle corrections
    ease OUT to nothing while Spine4's new one eases IN, rather than
    either popping."""
    obj["upper_rotation_offsets_prev"] = obj["upper_rotation_offsets"]
    obj["upper_rotation_offsets"] = new_offsets
    obj["upper_offset_blend_elapsed"] = 0.0
    obj["upper_offset_blend_duration"] = blend_duration


def _begin_pose_snapshot(obj, duration):
    """Starts a transition that fades FROM the pose currently on screen.
    The older per-track crossfades (prev_animation & co.) fade from a single
    clip frozen at one time, which is not what the bones were actually doing
    when leaving a blend space (several clips mixed, a rotation offset, a
    mask split...) - so the pose jumped to that clip and only then blended,
    which reads as looking one way and turning back. A snapshot of the real
    last pose has no such gap. Returns True if a snapshot was taken; the
    caller then makes its own crossfade instant so the two don't stack."""
    if duration <= 0.0:
        # A real hard cut (e.g. ViewModel.play's one-shot states) must
        # actually BE instant - cancel any snapshot blend still in flight
        # from an EARLIER call on this same obj this frame (e.g. Scene.
        # set_weapon's own "idle" transition, which uses the default
        # nonzero blend and runs right before a one-shot "draw" on the
        # very next line). Without this, that leftover obj["pose_snap"]
        # keeps blending on subsequent frames (see Scene.update()'s own
        # per-frame pose-snap advance) toward whatever the NEW one-shot
        # clip's rapidly-changing pose is - two unrelated poses
        # interpolated joint-by-joint, which reads as the mesh briefly
        # flying apart rather than a clean cut (confirmed: this is what
        # was actually causing the pistol's draw animation to look
        # "totally wrong" for its first second or so before snapping
        # correct - not anything in the draw clip's own keyframes).
        obj["pose_snap"] = None
        return False
    last = obj["skeleton"].last_pose
    if last is None:
        return False
    obj["pose_snap"] = list(last)
    obj["pose_snap_elapsed"] = 0.0
    obj["pose_snap_duration"] = duration
    return True


def _advance_clip_time(skeleton, obj, dt, anim_key="animation", time_key="anim_time", loop_key="anim_loop",
                       loop_end_key="anim_loop_end"):
    """Advances obj[time_key] by dt against obj[anim_key]'s own clip
    duration - the single-clip time-advance every non-blend-space track
    needs, whether it's the lower body, the upper body, or an object with
    no split at all: looping via modulo, or clamping at the clip's own
    duration to hold its last frame if loop_key reads False (see
    set_skeletal_animation's own loop param for why - e.g. a one-shot
    jump takeoff pose that should freeze mid-air). A no-op (resets
    time_key to 0.0) if obj[anim_key] is None or not a real/zero-length
    clip on this skeleton.

    obj[loop_end_key], when set (seconds), is where a looping clip wraps back to 0
    instead of the clip's own end - see set_skeletal_animation's loop_end."""
    clip = skeleton.animations.get(obj[anim_key])
    if clip is not None and clip.duration > 0.0:
        obj[time_key] = (
            (obj[time_key] + dt) % (obj.get(loop_end_key) or clip.duration) if obj[loop_key]
            else min(obj[time_key] + dt, clip.duration)
        )
    else:
        obj[time_key] = 0.0


def _advance_upper_offset_blend(obj, dt):
    """Advances upper_offset_blend_elapsed by dt and returns
    (blended_offsets, offset_blend_weight) - the crossfaded upper_
    rotation_offsets to use this frame, and the same weight Scene.
    update()'s mask-transition blend also uses (see _apply_upper_
    rotation_offsets and compute_blended_bone_matrices's own mask_blend_
    weight docstring for why a joint present in one dict but not the
    other fades to/from the identity quaternion). Shared by both the
    single-clip and locomotion-blend-space skeletal update paths in
    Scene.update(), which otherwise duplicate this exact computation."""
    obj["upper_offset_blend_elapsed"] = min(obj["upper_offset_blend_elapsed"] + dt, obj["upper_offset_blend_duration"])
    offset_blend_weight = (
        1.0 if obj["upper_offset_blend_duration"] <= 0.0
        else obj["upper_offset_blend_elapsed"] / obj["upper_offset_blend_duration"]
    )
    prev_offsets = obj["upper_rotation_offsets_prev"]
    new_offsets = obj["upper_rotation_offsets"]
    if offset_blend_weight >= 1.0:
        blended_offsets = new_offsets
    elif prev_offsets or new_offsets:
        identity_rotation = glm.quat(1.0, 0.0, 0.0, 0.0)
        blended_offsets = {
            i: glm.slerp(prev_offsets.get(i, identity_rotation), new_offsets.get(i, identity_rotation), offset_blend_weight)
            for i in (prev_offsets.keys() | new_offsets.keys())
        }
    else:
        blended_offsets = new_offsets
    return blended_offsets, offset_blend_weight
