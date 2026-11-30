"""Per-frame update: physics step, actors, animation and pose evaluation."""

from __future__ import annotations

from Engine.rendering import pose_batch
from Engine.rendering.skeletal_shader import upload_bone_matrices
from .constants import POSE_UPDATE_INTERVAL, _POSE_INTERVALS
from .skeletal_helpers import _advance_clip_time, _advance_upper_offset_blend


class SimulationMixin:
    def update(self, dt, player_positions=(), game_mode=None):
        # player_positions: [(player_id, glm.vec3 world position), ...] - app.py
        # builds this fresh every frame (the local player plus every connected
        # remote player) and passes it straight through here purely so it can
        # reach self.actors' own update() below (see ActorBase.update's own
        # docstring, e.g. create_collision_shape's own on_enter/on_exit).
        # game_mode: the active Modules.GameModes.GameMode instance (app.py's
        # own closure variable, passed straight through the same way) - lets
        # an actor react to which mode is actually running (see cheesepile.py's
        # own update() override, which self-destroys outside "Cheese War").
        # Scene itself never reads either of these beyond forwarding them to
        # self.actors, same as dt.
        #
        # A plain running clock, seconds - the ONLY thing that drives a
        # water material's animated dual-layer normal pan (see pbr_
        # shader.py's u_time/MaterialBlock's own u_normal_pan1_speed/
        # u_normal_pan2_speed comments) - wrapped well before float32
        # precision would start to matter (a uniform this size loses
        # sub-millisecond precision past a few hours; wrapping resets
        # that budget long before it's ever reached, and pan_speed*time
        # modulo a period only ever discontinuously JUMPS the visible
        # scroll phase at the wrap instant if a material's own pan speed
        # doesn't evenly divide the period - 3600s is comfortably long
        # enough that this is once-an-hour at worst and imperceptible
        # for any sane pan speed).
        self._elapsed_time = (self._elapsed_time + dt) % 3600.0
        self._frame_count = (self._frame_count + 1) % 1000

        # Step collision/physics first so this frame's dynamic-object
        # sync below (and any CharacterController.get_position() calls
        # the caller makes after this) reflect where things just moved.
        self.physics.step(dt)

        for obj in self.dynamic_objects:
            physics_body = obj.get("_physics_body")
            if physics_body is not None:
                if obj.get("_kinematic"):
                    # WE drive a kinematic body's transform, not the
                    # other way around (see add_dynamic's docstring) -
                    # apply rot_speed exactly like a non-colliding
                    # object below, then push the result onto the
                    # physics node so Bullet uses it for collision.
                    rot_speed = obj.get("rot_speed", 0.0)
                    if rot_speed != 0.0 and "rotation" in obj:
                        obj["rotation"].y += rot_speed * dt
                    self.physics.set_transform(physics_body, obj["position"], obj["rotation"])
                else:
                    obj["position"], obj["rotation"] = self.physics.get_transform(physics_body)
                continue

            rot_speed = obj.get("rot_speed", 0.0)
            if rot_speed != 0.0 and "rotation" in obj:
                obj["rotation"].y += rot_speed * dt

        # Generic, same as the dynamic_objects loop just above - this knows
        # nothing about what kind of actor any entry is, only that it has
        # its own update(dt, player_positions, game_mode) (see Modules/
        # Actors/actor_base.py). Pruned in a SEPARATE pass after the loop,
        # not via list.remove() from inside it - an actor that destroys
        # itself mid-update (see ActorBase.destroy/_destroyed) would
        # otherwise mutate self.actors while this very loop is iterating it,
        # silently skipping whichever entry ends up shifted into the
        # just-removed slot.
        for actor in self.actors:
            actor.update(dt, player_positions, game_mode)
        if any(actor._destroyed for actor in self.actors):
            self.actors = [actor for actor in self.actors if not actor._destroyed]

        pose_requests = []      # characters whose pose is computed together, after this loop
        # One clock per skeletal update rate: everything on a rate ticks on the same frames, so the
        # characters due are posed together as one batch (see pose_batch.py). (+ half a frame:
        # whichever frame lands nearest the interval ticks, so a 144 fps display still updates every
        # frame instead of every other one.)
        pose_due = {}
        for rate in _POSE_INTERVALS:
            age = self._pose_clocks.get(rate, rate) + dt
            pose_due[rate] = age + 0.5 * dt >= rate
            self._pose_clocks[rate] = 0.0 if pose_due[rate] else age
        for obj in self.skeletal_objects:
            if obj.get("viewmodel") and not obj.get("viewmodel_visible"):
                continue   # hidden first-person arms: no need to animate
            skeleton = obj["skeleton"]
            upper_mask = obj.get("upper_joint_mask")

            # The clocks below (clip time, locomotion phase, crossfade progress) advance every
            # frame, but the pose itself - sampling every bone of every blended clip, the
            # expensive part - is only recomputed POSE_UPDATE_INTERVAL apart. At the hundreds
            # of fps this game can reach an animation only changes visibly a few times per
            # 1/120 s; at or below 120 fps this always recomputes (nothing changes).
            interval = POSE_UPDATE_INTERVAL
            view_dist = obj.get("_view_dist")
            if view_dist is not None:
                # A far or off-screen character's limbs can update less often: its body still
                # moves every frame, only the pose (the expensive sampling) is coarser.
                if obj.get("_culled") or view_dist > self._FAR_CHARACTER * 2.0:
                    interval = _POSE_INTERVALS[3]       # 30 Hz
                elif view_dist > self._NEAR_CHARACTER:
                    interval = _POSE_INTERVALS[2]       # 60 Hz
                else:
                    interval = _POSE_INTERVALS[1]       # 100 Hz
            if not obj.get("visible_in_color", True) and not obj.get("viewmodel"):
                # Shadow-only (the local player's own body and gun in first person): only its
                # shadow is ever seen, so its limbs don't need the near-character rate.
                interval = max(interval, _POSE_INTERVALS[2])
            skip_pose = not pose_due[interval] and obj.get("bone_matrices") is not None
            if skip_pose and view_dist is not None and obj.get("pose_snap") is None:
                # A character between its pose ticks does no per-frame animation bookkeeping at all:
                # the time is carried over and applied in one step when its tick comes (every clock
                # in here advances linearly, so the result is the same).
                obj["_dt_debt"] = obj.get("_dt_debt", 0.0) + dt
                continue
            step = dt + obj.pop("_dt_debt", 0.0)

            # Transition-from-snapshot blend (see _begin_pose_snapshot): while
            # active, Skeleton._world_matrices fades from the captured pose to
            # whatever this frame computes, with a smoothstep ease.
            snap = obj.get("pose_snap")
            if snap is not None:
                obj["pose_snap_elapsed"] += step
                w = min(1.0, obj["pose_snap_elapsed"] / obj["pose_snap_duration"])
                if w >= 1.0:
                    obj["pose_snap"] = None
                    skeleton._pose_snap = None
                else:
                    skeleton._pose_snap = (snap, w * w * (3.0 - 2.0 * w))
            else:
                skeleton._pose_snap = None

            # Every track (lower, and upper if this obj has a split) is
            # fed into Skeleton's weighted-list sampler either way - a
            # single clip is just a 1-entry list (weight 1.0), which
            # Skeleton._sample_weighted takes a fast path for that's
            # identical in behavior/cost to the old single-clip-only
            # sampler - so a locomotion-blend-space track (see
            # set_skeletal_locomotion) and a plain single-clip track (a
            # held jump/crouch pose, an upper-body override, a decorative
            # prop with no locomotion at all) share one code path here
            # instead of two parallel ones that could quietly drift apart.
            lower_weights = obj.get("locomotion_weights")
            upper_weights = obj.get("upper_locomotion_weights") if upper_mask is not None else None

            if lower_weights is not None:
                # Bookkeeping only - not read by compute_bone_matrices_
                # multi/compute_blended_bone_matrices_multi themselves -
                # so that LEAVING the blend space (e.g. jumping) has a
                # real single clip name (and, via anim_time below, the
                # correct CURRENT point in it) to crossfade FROM via the
                # ordinary set_skeletal_animation/prev_animation
                # mechanism, without that mechanism needing any notion of
                # "weighted list" at all.
                dominant_name, dominant_weight = max(lower_weights, key=lambda nw: nw[1], default=(None, 0.0))
                dominant_clip = skeleton.animations.get(dominant_name) if dominant_name is not None else None

                # Advances locomotion_phase (0..1, wrapped) by step divided
                # by the DOMINANT clip's own duration, then samples every
                # candidate clip at that SAME phase fraction of ITS OWN
                # duration - see add_skeletal's own locomotion_phase
                # docstring for why a shared free-running seconds clock
                # (the original approach here) instead let simultaneously-
                # blended clips of different authored lengths drift to
                # unrelated points in their stride, producing an
                # incoherent pose.
                if dominant_clip is not None and dominant_clip.duration > 0.0:
                    obj["locomotion_phase"] = (obj["locomotion_phase"] + step / dominant_clip.duration) % 1.0
                phase = obj["locomotion_phase"]
                weighted_lower = [
                    (name, phase * skeleton.animations[name].duration, weight)
                    for name, weight in lower_weights
                    if name in skeleton.animations and skeleton.animations[name].duration > 0.0
                ]

                # anim_time specifically must track the dominant clip's
                # own actual sampled time here (not be left stale from
                # before the blend space was entered) - set_skeletal_
                # animation freezes whatever anim_time currently holds as
                # prev_anim_time the instant it's called, and a stale
                # value there would crossfade OUT of the wrong pose.
                if dominant_name is not None:
                    obj["animation"] = dominant_name
                    obj["anim_time"] = (
                        phase * dominant_clip.duration
                        if dominant_clip is not None and dominant_clip.duration > 0.0 else 0.0
                    )
            else:
                _advance_clip_time(skeleton, obj, step)
                weighted_lower = [] if obj["animation"] is None else [(obj["animation"], obj["anim_time"], 1.0)]

            # Crossfade progress (see set_skeletal_animation/
            # set_skeletal_locomotion) - advances every frame regardless
            # of which clip(s) are current; reaches weight 1.0 (the
            # prev_animation fields stop mattering at that point, though
            # left set rather than cleared, which is harmless) once
            # anim_blend_elapsed catches up to anim_blend_duration, or
            # immediately if that duration is 0 (the old instant-cut
            # behavior, still available on request).
            obj["anim_blend_elapsed"] = min(obj["anim_blend_elapsed"] + step, obj["anim_blend_duration"])
            lower_blend_weight = (
                1.0 if obj["anim_blend_duration"] <= 0.0
                else obj["anim_blend_elapsed"] / obj["anim_blend_duration"]
            )

            if upper_mask is None:
                if not weighted_lower or skip_pose:
                    continue
                # A single-pose clip (a held weapon model: duration 0) that has finished blending
                # in never changes: compute it once, not every tick.
                only = weighted_lower[0][0] if len(weighted_lower) == 1 else None
                if (only is not None and lower_blend_weight >= 1.0 and obj.get("pose_snap") is None
                        and obj.get("_static_pose") == only and obj.get("bone_matrices") is not None):
                    continue
                clip = skeleton.animations.get(only) if only is not None else None
                obj["_static_pose"] = only if (clip is not None and clip.duration <= 0.0
                                               and lower_blend_weight >= 1.0) else None
                request = pose_batch.make_request(
                    skeleton, weighted_lower, obj["prev_animation"], obj["prev_anim_time"], lower_blend_weight)
                if request is not None:
                    pose_requests.append((obj, request))
                    continue
                obj["bone_matrices"] = skeleton.compute_bone_matrices_multi(
                    weighted_lower,
                    prev_animation_name=obj["prev_animation"], prev_time=obj["prev_anim_time"],
                    blend_weight=lower_blend_weight,
                )
                continue

            # Upper-body track advances independently of the lower one -
            # see add_skeletal's upper_body_root_joints and Skeleton.
            # compute_blended_bone_matrices_multi. Runs even if
            # weighted_lower is empty (lower body just sits in bind pose
            # while the upper body still plays) and even if
            # obj["upper_animation"] is None with no upper_locomotion_
            # weights either (falls back to the lower track for every
            # joint, matching the single-clip behavior exactly).
            if upper_weights is not None:
                # Own independent phase clock from the lower track's own
                # (see add_skeletal's locomotion_phase docstring) - the
                # upper body's directional table may pick a different
                # dominant clip (with its own different duration) than
                # the lower body's, so sharing one phase between them
                # would just move the same desync problem up a level.
                dominant_name, dominant_weight = max(upper_weights, key=lambda nw: nw[1], default=(None, 0.0))
                dominant_clip = skeleton.animations.get(dominant_name) if dominant_name is not None else None
                if dominant_clip is not None and dominant_clip.duration > 0.0:
                    obj["upper_locomotion_phase"] = (
                        obj["upper_locomotion_phase"] + step / dominant_clip.duration
                    ) % 1.0
                upper_phase = obj["upper_locomotion_phase"]
                weighted_upper = [
                    (name, upper_phase * skeleton.animations[name].duration, weight)
                    for name, weight in upper_weights
                    if name in skeleton.animations and skeleton.animations[name].duration > 0.0
                ]
                # See the lower-body bookkeeping above for why upper_
                # anim_time must track the dominant clip's actual sampled
                # time too, not be left stale.
                if dominant_name is not None:
                    obj["upper_animation"] = dominant_name
                    obj["upper_anim_time"] = (
                        upper_phase * dominant_clip.duration
                        if dominant_clip is not None and dominant_clip.duration > 0.0 else 0.0
                    )
            elif obj["upper_animation"] is not None:
                # Not in the upper-body blend space right now (e.g. a
                # manual set_upper_animation/set_upper_override while the
                # LOWER body still locomotes) - advance its own
                # single-clip time normally and wrap it as a 1-entry
                # weighted list, exactly equivalent to the old single-
                # clip-only upper sampling.
                _advance_clip_time(skeleton, obj, step, "upper_animation", "upper_anim_time", "upper_anim_loop", "upper_anim_loop_end")
                weighted_upper = [(obj["upper_animation"], obj["upper_anim_time"], 1.0)]
            else:
                weighted_upper = None

            obj["upper_anim_blend_elapsed"] = min(
                obj["upper_anim_blend_elapsed"] + step, obj["upper_anim_blend_duration"]
            )
            upper_blend_weight = (
                1.0 if obj["upper_anim_blend_duration"] <= 0.0
                else obj["upper_anim_blend_elapsed"] / obj["upper_anim_blend_duration"]
            )

            blended_offsets, offset_blend_weight = _advance_upper_offset_blend(obj, step)

            if skip_pose:
                continue
            obj["bone_matrices"] = skeleton.compute_blended_bone_matrices_multi(
                weighted_lower, weighted_upper, upper_mask,
                lower_prev_animation=obj["prev_animation"], lower_prev_time=obj["prev_anim_time"],
                lower_blend_weight=lower_blend_weight,
                upper_prev_animation=obj["upper_prev_animation"], upper_prev_time=obj["upper_prev_anim_time"],
                upper_blend_weight=upper_blend_weight,
                upper_rotation_offsets=blended_offsets,
                # Same timer as the offset blend above - both are set
                # together by set_skeletal_upper_joint_mask, see its own
                # docstring for why sharing one timer keeps them
                # synchronized.
                upper_joint_mask_prev=obj["upper_joint_mask_prev"],
                mask_blend_weight=offset_blend_weight,
            )

        if pose_requests:
            # Characters of the same model are evaluated together (pose_batch.evaluate's cost hardly
            # grows with their number); anything else in the batch list gets its own group.
            groups = {}
            for obj, request in pose_requests:
                groups.setdefault(pose_batch.structure_key(request[0]), []).append((obj, request))
            for members in groups.values():
                results = pose_batch.evaluate([request for _, request in members])
                for (obj, request), (bones, last_pose) in zip(members, results):
                    obj["bone_matrices"] = bones
                    request[0].last_pose = last_pose

        # One bone-buffer upload per object per frame, AFTER every pose
        # above is final (the loop has several early `continue`s, so this
        # can't live at its end) - every shadow cascade and the color pass
        # then just re-bind it. See skeletal_shader.py's module docstring.
        for obj in self.skeletal_objects:
            if obj.get("viewmodel") and not obj.get("viewmodel_visible"):
                continue
            upload_bone_matrices(self.ctx, obj)

    _NEAR_CHARACTER = 6.0           # metres: inside this a character animates at full rate

    _FAR_CHARACTER = 15.0           # metres: past this a character gets cheaper everything
