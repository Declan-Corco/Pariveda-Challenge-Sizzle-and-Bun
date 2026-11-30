"""Animation control for skeletal objects (clips, blend spaces, upper-body masks)."""

from __future__ import annotations

from Engine.loading.skeletal_loader import AnimationClip, load_animation_clips
from .constants import _DEFAULT_ANIM_BLEND_DURATION
from .skeletal_helpers import _apply_upper_rotation_offsets, _begin_pose_snapshot, _resolve_upper_rotation_offsets


# A clip with no keyframes: every joint falls back to its bind pose, so crossfading to it lerps to the default pose.
_REST_CLIP = "__rest__"


class SkeletalAnimationMixin:
    def set_skeletal_animation(self, obj, animation_name, blend_duration=_DEFAULT_ANIM_BLEND_DURATION,
                                loop=True, start_time=0.0, loop_end=None):
        """Switches obj to a different animation clip, restarting from
        start_time (0.0, i.e. the clip's own beginning, unless a caller
        overrides it - see start_time below) - crossfading from whatever
        pose was showing the instant this is called (frozen there, not
        still advancing) over blend_duration seconds, rather than an
        instant hard cut (see Skeleton._sample_track/_local_matrix for
        how that blend is actually computed - decomposed TRS lerp/slerp
        per joint, applied by Scene.update()'s own per-frame bone
        recompute). Pass blend_duration=0.0 for the old instant-cut
        behavior. animation_name must exist in obj["skeleton"].
        animations (print obj["skeleton"].animations.keys() to see what
        a loaded glb actually has).

        start_time: seconds into animation_name to start playback from,
        instead of the clip's own beginning - for a caller that wants
        the NEW clip to pick up already in-stride rather than resetting
        to frame 0 (e.g. a held pose resuming after some other clip was
        playing). PlayerModel's own locomotion no longer needs this for
        its directional walk clips specifically - see set_skeletal_
        locomotion instead, which drives several clips continuously via
        Skeleton._sample_weighted rather than ever hard-switching between
        them. 0.0 (the default) matches every caller before this param
        existed. Not clamped to the clip's own duration here - Scene.
        update()'s own per-frame modulo (looping) or clamp (loop=False)
        already handles any value, including one larger than the new
        clip's duration.

        loop: True (default) repeats the clip via modulo once Scene.
        update() reaches its duration, matching every caller before this
        param existed. False instead clamps anim_time at the clip's own
        duration and holds its last frame there - e.g. a one-shot jump
        takeoff pose that should freeze mid-air rather than loop the
        takeoff motion while still airborne, until something explicitly
        switches away from it (typically on a landing event).

        Also EXITS the locomotion blend-space state if obj was in one
        (see set_skeletal_locomotion) - obj["locomotion_weights"] is
        cleared to None so Scene.update()'s skeletal loop goes back to
        sampling this single clip instead of continuing to blend
        whatever weighted list was active a moment ago (that clearing is
        why the no-op guard below also checks locomotion_weights, not
        just animation_name - otherwise leaving the blend space for a
        clip that happens to already match obj["animation"]'s own
        bookkept "currently dominant" name - see Scene.update()'s own
        comment on that field - would wrongly skip the exit).

        loop_end: seconds into the clip at which a looping clip wraps back to 0, instead of
        at the clip's own end (None, the default, = the clip's own end). For a clip whose
        useful loop is shorter than what was authored, e.g. 47 frames of a 60-frame clip.

        A no-op if animation_name is already what's playing/being
        blended toward AND obj wasn't in the locomotion blend space
        (loop/start_time are NOT updated in that case either - if you
        need to change loop on an already-current clip, switch away and
        back, or call this only on the transition edge as PlayerModel's
        own state machine already does) - calling this every frame while
        a state persists (as PlayerModel's own transition-only guard
        already avoids, but a future caller might not) would otherwise
        restart the crossfade from scratch each time and it would never
        finish."""
        if animation_name == obj["animation"] and obj["locomotion_weights"] is None:
            return
        if _begin_pose_snapshot(obj, blend_duration):
            blend_duration = 0.0
        obj["prev_animation"] = obj["animation"]
        obj["prev_anim_time"] = obj["anim_time"]
        obj["anim_blend_elapsed"] = 0.0
        obj["anim_blend_duration"] = blend_duration
        obj["animation"] = animation_name
        obj["anim_time"] = float(start_time)
        obj["anim_loop"] = bool(loop)
        obj["anim_loop_end"] = None if loop_end is None else float(loop_end)
        obj["locomotion_weights"] = None

    def set_skeletal_rest_pose(self, obj, blend_duration=_DEFAULT_ANIM_BLEND_DURATION):
        """Crossfades obj from whatever it is doing now to its skeleton's default (bind) pose, over
        blend_duration seconds, and holds it there. The pose keeps being sampled each frame; once the
        blend is over, set_skeletal_animation(obj, None) stops that too (see effects.RestSkeletal)."""
        skeleton = obj["skeleton"]
        if _REST_CLIP not in skeleton.animations:
            skeleton.animations[_REST_CLIP] = AnimationClip(_REST_CLIP, [])
        self.set_skeletal_animation(obj, _REST_CLIP, blend_duration=blend_duration, loop=False)

    def set_skeletal_upper_animation(self, obj, animation_name, blend_duration=_DEFAULT_ANIM_BLEND_DURATION,
                                      loop=True, start_time=0.0):
        """The upper-body equivalent of set_skeletal_animation - same
        crossfade, loop/hold-last-frame, and start_time behavior,
        independent of the lower-body one. Only meaningful for an obj
        created with upper_body_root_joints set (see add_skeletal);
        switches just the masked joints' clip. Calling this on an obj
        without a mask configured is harmless (the fields get set but
        nothing ever reads them, since Scene.update()'s bone recompute
        only takes the blended path when obj["upper_joint_mask"] is not
        None). Also EXITS the upper-body locomotion blend space if obj
        was in one, clearing obj["upper_locomotion_weights"] to None -
        see set_skeletal_animation's own docstring for exactly why (same
        mechanism, upper-body side)."""
        if animation_name == obj["upper_animation"] and obj["upper_locomotion_weights"] is None:
            return
        if _begin_pose_snapshot(obj, blend_duration):
            blend_duration = 0.0
        obj["upper_prev_animation"] = obj["upper_animation"]
        obj["upper_prev_anim_time"] = obj["upper_anim_time"]
        obj["upper_anim_blend_elapsed"] = 0.0
        obj["upper_anim_blend_duration"] = blend_duration
        obj["upper_animation"] = animation_name
        obj["upper_locomotion_weights"] = None
        obj["upper_anim_time"] = float(start_time)
        obj["upper_anim_loop"] = bool(loop)

    def set_skeletal_locomotion(self, obj, weighted_clips, upper_weighted_clips=None,
                                 blend_duration=_DEFAULT_ANIM_BLEND_DURATION):
        """ENTERS the locomotion blend-space state - see add_skeletal's
        own locomotion_weights/upper_locomotion_weights/locomotion_phase
        docstring. weighted_clips/upper_weighted_clips: list of
        (clip_name, weight) pairs (weights need not already sum to 1 -
        see Skeleton._sample_weighted, which renormalizes); upper_
        weighted_clips=None mirrors the lower track for every joint,
        matching set_skeletal_upper_animation's own animation_name=None
        convention.

        Unlike a plain per-frame reweight (which a caller does directly -
        just assign obj["locomotion_weights"]/obj["upper_locomotion_
        weights"] to the new list every frame the blend space is already
        active, no method call needed, exactly the continuous re-weighting
        a blend space exists for), THIS call is for the discrete edge of
        actually ENTERING the blend space (e.g. landing from a jump, or
        standing up from a crouch) - it crossfades FROM whatever single
        clip was playing a moment ago (obj["animation"]/obj["upper_
        animation"], frozen via the exact same prev_animation/anim_blend_
        elapsed mechanism set_skeletal_animation already uses) over
        blend_duration seconds, and resets locomotion_phase/upper_
        locomotion_phase to 0 so the newly-entered blend space's clips
        all start from their own frame 0 rather than picking up wherever
        a previous locomotion stint left off.

        A no-op if weighted_clips/upper_weighted_clips already exactly
        match what's set (mirrors set_skeletal_animation's own no-op
        guard) - calling this every frame while already in locomotion, as
        a per-frame reweight would, must go through the direct-assignment
        path above instead, or the crossfade would restart from scratch
        every single frame and never finish."""
        if weighted_clips == obj["locomotion_weights"] and upper_weighted_clips == obj["upper_locomotion_weights"]:
            return
        if _begin_pose_snapshot(obj, blend_duration):
            blend_duration = 0.0
        obj["prev_animation"] = obj["animation"]
        obj["prev_anim_time"] = obj["anim_time"]
        obj["anim_blend_elapsed"] = 0.0
        obj["anim_blend_duration"] = blend_duration
        obj["locomotion_weights"] = weighted_clips

        obj["upper_prev_animation"] = obj["upper_animation"]
        obj["upper_prev_anim_time"] = obj["upper_anim_time"]
        obj["upper_anim_blend_elapsed"] = 0.0
        obj["upper_anim_blend_duration"] = blend_duration
        obj["upper_locomotion_weights"] = upper_weighted_clips

        obj["locomotion_phase"] = 0.0
        obj["upper_locomotion_phase"] = 0.0

    def set_skeletal_upper_rotation_offset(self, obj, degrees, blend_duration=_DEFAULT_ANIM_BLEND_DURATION):
        """Changes an already-added obj's upper_rotation_offset_degrees
        (see add_skeletal's own docstring for the two accepted forms - a
        single (x,y,z) tuple applied to every root, or a dict
        {joint_name: (x,y,z)} for independent per-side correction) at
        runtime - e.g. dialing in the right correction interactively
        rather than guessing a constant up front. (0,0,0) removes the
        correction entirely.

        Crossfades from whatever correction was active a moment ago over
        blend_duration seconds (see _apply_upper_rotation_offsets and
        Scene.update()'s own per-frame blend) rather than snapping
        straight to the new one - matching set_skeletal_animation's own
        crossfade so a pose switch that also changes the rotation offset
        (e.g. PlayerModel's pistol_idle override) eases both the
        underlying clip AND its correction in together, instead of the
        clip blending smoothly while the correction pops in instantly on
        top of it. Harmless no-op if obj wasn't created with
        upper_body_root_joints set (upper_root_indices is then empty, so
        there's nothing for the offset to apply to)."""
        new_offsets = _resolve_upper_rotation_offsets(obj["skeleton"], obj["upper_root_indices"], degrees)
        if _begin_pose_snapshot(obj, blend_duration):
            blend_duration = 0.0
        _apply_upper_rotation_offsets(obj, new_offsets, blend_duration)

    def set_skeletal_upper_joint_mask(self, obj, root_joint_names, blend_duration=_DEFAULT_ANIM_BLEND_DURATION):
        """Replaces which joints obj's upper-body clip actually drives -
        recomputes both obj["upper_joint_mask"] (via Skeleton.
        compute_joint_mask) and obj["upper_root_indices"] (via
        Skeleton.resolve_joint_indices) from root_joint_names, the same
        way add_skeletal's own upper_body_root_joints does at
        construction time. Meant for a caller that needs a WIDER (or
        just different) split for some clips than others - e.g.
        PlayerModel's set_upper_override widening the mask to
        ["...Spine4"] (which also pulls in the neck/head, since Spine4
        parents both the clavicle chains AND Neck1 in rat.glb's rig) for
        a manually-forced pose, while ordinary locomotion-driven upper-
        body poses stay rooted at just the clavicles (see [[upper-body-
        joint-split]] for why locomotion needs the narrower split: a
        gun-holding pose swapped in every frame regardless of movement
        shouldn't fight the lower body for control of the head/spine
        lean). Also clears any existing upper_rotation_offsets, fading
        them out over blend_duration (see _apply_upper_rotation_offsets)
        rather than cutting them instantly - a mask change is meant to
        replace that kind of manual per-joint correction, not stack with
        it silently held over from whatever mask was active before, but
        the OLD correction easing back to nothing while the pose itself
        is also crossfading (set_skeletal_upper_animation, typically
        called right alongside this) reads as one smooth transition
        instead of the correction snapping off mid-blend.

        The mask swap ITSELF is also blended, over the same
        blend_duration: any joint whose upper/lower assignment actually
        changes (e.g. Spine4/Neck1/Head1 when widening/narrowing between
        clavicles-only and Spine4-rooted) eases between its old and new
        pose source instead of hard-cutting the instant this is called -
        confirmed as a real, separate pop from upper_rotation_offsets'
        own crossfade (that one only smooths the CORRECTION, not the
        pose it sits on top of) - see Skeleton.compute_blended_bone_
        matrices' own upper_joint_mask_prev/mask_blend_weight docstring.

        Takes effect on the very next Scene.update()."""
        skeleton = obj["skeleton"]
        if _begin_pose_snapshot(obj, blend_duration):
            blend_duration = 0.0
        obj["upper_joint_mask_prev"] = obj["upper_joint_mask"]
        obj["upper_joint_mask"] = skeleton.compute_joint_mask(root_joint_names)
        obj["upper_root_indices"] = skeleton.resolve_joint_indices(root_joint_names)
        _apply_upper_rotation_offsets(obj, {}, blend_duration)

    def load_additional_animations(self, obj, path, rename=None, time_scale=1.0, skin_index=0):
        """Loads animation clip(s) from a SEPARATE .glb file sharing
        obj's own armature (matched by joint NAME, not file/node order -
        see skeletal_loader.load_animation_clips) and merges them into
        obj's skeleton, so a "pose" file exported on its own (this
        project's Assets/Animations/Poses/Rifle/*.glb, sharing rat.glb's
        skeleton) can be played on this obj without re-exporting the
        mesh into every pose file. Returns the list of clip names
        actually added (after any `rename` - see load_animation_clips'
        own docstring for why that's usually needed: it's common for
        several separately-exported pose files to all name their one
        clip the same generic thing, which would otherwise collide).

        time_scale: see skeletal_loader.load_animation_clips' own
        docstring - an opt-in per-keyframe-time correction multiplier
        for a pose file known to have been baked at the wrong frame
        rate. 1.0 (no change) by default.

        skin_index: which rig of `path` to read (see load_animation_clips)."""
        return load_animation_clips(
            path, obj["skeleton"], rename=rename, time_scale=time_scale, skin_index=skin_index)
