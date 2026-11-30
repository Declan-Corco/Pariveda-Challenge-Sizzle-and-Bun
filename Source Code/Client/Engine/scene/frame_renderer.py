"""The frame: pass ordering, main colour pass, transparents, early-Z."""

from __future__ import annotations

import moderngl
import glm

from Engine.settings import settings
from Engine.rendering.pbr_shader import (
    bind_material,
    bind_transform_only,
    pack_point_lights,
    bind_packed_lighting,
    bind_frame_uniforms,
    bind_point_lights,
    bind_probe_irradiance,
    bind_environment,
    bind_reflection_environment,
    bind_ssr_textures,
)
from Engine.rendering.frustum import extract_frustum_planes
from Engine.rendering.skeletal_shader import bind_bone_matrices, bind_dissolve
from Engine.rendering.skybox import render_skybox, render_equirect_skybox
from . import config


class FrameRendererMixin:
    def _bind_pbr_frame_uniforms(self, camera):
        """Everything on self.pbr_program that's identical for every
        object AND every pass this whole frame (point lights, ambient
        environment, equirect reflection environment, camera/light/
        shadow uniforms) - bound exactly ONCE here, reused by
        _render_scene, _render_ssr_pass, and _render_transparent_objects
        alike, instead of each of those three separately re-calling
        bind_point_lights/bind_environment/bind_reflection_environment/
        bind_frame_uniforms with the literal same arguments.

        This used to be 3 separate call sites (once per pass) doing the
        exact same work three times a frame - confirmed via CPU
        profiling as a real, disproportionately large cost: bind_frame_
        uniforms alone rebuilds several mat4 arrays via Python-side
        glm.to_bytes()/b"".join() calls (see its own docstring), and
        paying that 3x for a "transparent" pass that then goes on to
        draw as few as ONE blend object, or an "ssr" pass with a
        handful of objects, made those passes cost nearly as much as
        the main opaque pass despite drawing a fraction of the content -
        exactly backwards from where the cost should concentrate.
        Nothing these functions bind can actually have changed between
        those three passes within the same frame (same camera, same
        sun, same shadow cascades, same ambient/reflection environment),
        so doing it a second or third time was pure waste, not fresher
        data.

        Returns pbr_view_proj (see bind_frame_uniforms' own docstring)
        so every pass can still cheaply build its own per-object u_mvp
        without re-deriving the camera's view/projection matrices."""
        self._frame_light_pack = pack_point_lights(self.point_lights)      # shared with the skeletal bind in _render_scene
        bind_point_lights(self.pbr_program, self.point_lights, packed=self._frame_light_pack)
        bind_environment(self.pbr_program, self.environment_sky_color, self.environment_ground_color)
        bind_reflection_environment(
            self.pbr_program, self.equirect_skybox_texture,
            exposure=self.equirect_exposure, is_hdr=self.equirect_is_hdr,
        )
        # No scene grab exists yet this early in the frame (this IS the
        # pass that produces one - see _grab_scene_textures/_render_ssr_
        # pass, called AFTER this) - an "ssr" material just falls back
        # to the plain skybox reflection on THIS draw; _render_ssr_pass/
        # _render_transparent_objects each rebind this a second time,
        # later, with the real thing (genuinely fresh data every frame,
        # unlike everything else this method binds - not folded in here).
        bind_ssr_textures(self.pbr_program, None, None)
        active_shadow_manager = self.shadow_manager if config.ENABLE_SHADOWS else None
        return bind_frame_uniforms(
            self.pbr_program, camera, self.light_dir, active_shadow_manager,
            light_color=self.light_color, light_intensity=self.light_intensity,
            time=self._elapsed_time, near=camera.near, far=camera.far, frame=self._frame_count,
            static_shadow_texture=self._static_shadow_texture if config.ENABLE_SHADOWS else None,
            static_shadow_light_vp=self._static_shadow_light_vp,
        )

    def _render_early_z(self, objects, view_proj):
        """Depth-only pre-pass of `objects` into the screen's own depth buffer, with the same
        transform and culling the colour pass will use, so _render_scene's colour draws (depth
        <=, no depth write) only shade the surface that ends up visible. Uses shadow_program's
        trivial shader; a MASK object gets its alpha cutout (see _bind_shadow_alpha) so its
        depth matches what the colour pass draws. Both vertex shaders declare gl_Position
        invariant, so the depths are bit-identical and the <= test can't punch holes."""
        ctx = self.ctx
        program = self.shadow_program
        self._screen.color_mask = (False, False, False, False)
        ctx.depth_func = "<"
        self._screen.depth_mask = True
        opaque_bound = False       # the program's alpha state currently says "opaque"
        for obj, _movable in objects:
            masked = obj.get("alpha_mode") == "MASK"
            if masked or obj.get("double_sided"):
                ctx.disable(moderngl.CULL_FACE)
            else:
                ctx.enable(moderngl.CULL_FACE)
                ctx.cull_face = "back"
            program["u_light_mvp"].write((view_proj * self._get_model_matrix(obj)).to_bytes())
            if masked:
                self._bind_shadow_alpha(obj)
                opaque_bound = False
            elif not opaque_bound:
                self._bind_shadow_alpha(obj)
                opaque_bound = True
            obj["shadow_vao"].render()
        self._screen.color_mask = (True, True, True, True)

    def _render_scene(self, camera, pbr_view_proj):
        self._screen.use()
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<"
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"

        # pbr_view_proj (and everything else self.pbr_program needs this
        # frame) was already bound once by _bind_pbr_frame_uniforms - see
        # its own docstring for why this no longer redoes that here.
        # skeletal_program is a SEPARATE compiled GL program (its own
        # uniform locations, same names) that only ever needs this once,
        # right here - not duplicated across passes the way pbr_program's
        # binding used to be, so it stays exactly as before.
        bind_point_lights(self.skeletal_program, self.point_lights, packed=self._frame_light_pack)
        bind_environment(self.skeletal_program, self.environment_sky_color, self.environment_ground_color)
        bind_reflection_environment(
            self.skeletal_program, self.equirect_skybox_texture,
            exposure=self.equirect_exposure, is_hdr=self.equirect_is_hdr,
        )
        bind_ssr_textures(self.skeletal_program, None, None)
        active_shadow_manager = self.shadow_manager if config.ENABLE_SHADOWS else None
        skeletal_view_proj = bind_frame_uniforms(
            self.skeletal_program, camera, self.light_dir, active_shadow_manager,
            light_color=self.light_color, light_intensity=self.light_intensity,
            time=self._elapsed_time, near=camera.near, far=camera.far, frame=self._frame_count,
            static_shadow_texture=self._static_shadow_texture if config.ENABLE_SHADOWS else None,
            static_shadow_light_vp=self._static_shadow_light_vp,
        )
        self._skeletal_view_proj = skeletal_view_proj

        # morph_program is a SEPARATE compiled GL program too (own uniform
        # locations, same names as pbr_program's fragment side - see
        # pbr_shader.create_morph_program's own docstring), same reasoning
        # as skeletal_program just above: bound once per frame, right
        # here, rather than relying on anything pbr_program's own binding
        # earlier this frame left set (a different program's uniforms are
        # never shared). Only bothered with at all if something visible
        # this frame actually needs it.
        morph_objects = [o for o in self.dynamic_objects if o.get("has_morph")]
        morph_view_proj = None
        if morph_objects:
            bind_point_lights(self.morph_program, self.point_lights, packed=self._frame_light_pack)
            bind_environment(self.morph_program, self.environment_sky_color, self.environment_ground_color)
            bind_reflection_environment(
                self.morph_program, self.equirect_skybox_texture,
                exposure=self.equirect_exposure, is_hdr=self.equirect_is_hdr,
            )
            bind_ssr_textures(self.morph_program, None, None)
            morph_view_proj = bind_frame_uniforms(
                self.morph_program, camera, self.light_dir, active_shadow_manager,
                light_color=self.light_color, light_intensity=self.light_intensity,
                time=self._elapsed_time, near=camera.near, far=camera.far, frame=self._frame_count,
                static_shadow_texture=self._static_shadow_texture if config.ENABLE_SHADOWS else None,
                static_shadow_light_vp=self._static_shadow_light_vp,
            )

        # Split by alpha_mode (see model_loader.py's _extract_material/
        # Scene._load_object - "OPAQUE" is the default for anything that
        # doesn't set one): OPAQUE keeps today's exact behavior (back-
        # face culled, no blending); MASK and BLEND both render double-
        # sided (no culling) per this project's own choice to treat "not
        # fully opaque" as "render both sides" - a cutout leaf/foliage
        # card or a glass pane reads wrong lit from only one side. MASK
        # still writes depth normally (its own fragment shader `discard`s
        # below alpha_cutoff instead of blending, so it's otherwise an
        # ordinary opaque draw) and renders in this same pass as OPAQUE.
        # BLEND objects are deliberately NOT drawn here at all - see
        # _render_transparent_objects, called separately from render()
        # AFTER the skybox, and why that order specifically matters.
        # View-frustum culling (see frustum.py's own docstring for the
        # method) - built once per frame from the exact matrix already
        # being computed for rendering, so this costs nothing beyond
        # what bind_frame_uniforms already did. Objects that fail this
        # test never reach the visible/blended split below, so a culled
        # BLEND object correctly never enters _render_transparent_
        # objects' own pass either - one cull point covers both.
        frustum_planes = extract_frustum_planes(pbr_view_proj)

        blended_objects = []
        opaque_list = []           # visible opaque/MASK objects, drawn below (depth pre-pass, then colour)
        # Tracked here (where every object's visibility is already being
        # tested for culling anyway) so render() can skip _grab_scene_
        # textures/_render_ssr_pass entirely on a frame where nothing
        # visible actually needs them - see render()'s own use of the
        # returned value and _render_ssr_depth_prepass's own docstring
        # for why that pair is expensive enough (a full second depth-only
        # redraw of every opaque/MASK object) to be worth skipping
        # whenever there's genuinely nothing for it to feed - e.g. the
        # camera facing away from the scene's only "ssr" material (an
        # enable_screen_space_reflections water plane, typically), not
        # just "SSR was ever enabled for this scene at all" (which stays
        # true for the scene's whole lifetime and so never actually
        # skips anything on its own).
        any_ssr_visible = False
        vis_statics, vis_want_culling, vis_has_lightmap, vis_group = self._visible_statics(frustum_planes)
        tagged_objects = (
            *zip(vis_statics, (False,) * len(vis_statics), vis_want_culling, vis_has_lightmap, vis_group),
            # has_morph objects are excluded here - they're built against
            # self.morph_program (extra morph-delta attributes/uniform
            # pbr_program's own VAOs don't have), not self.pbr_program, so
            # they can't be drawn by this loop's pbr_program-bound
            # uniforms at all - see the dedicated morph pass below instead.
            *((o, True, None, None, None) for o in self.dynamic_objects
              if not o.get("has_morph") and self._is_visible(o, frustum_planes, movable=True)),
        )
        # Parallel to opaque_list below (same length, same order): the three fields the draw
        # loop's hot inner loop needs, precomputed for a static object (see _static_render_
        # arrays) or None for a dynamic one (which the draw loop still reads live via obj.get -
        # rare/small relative to a level's static geometry, so left exactly as it always was).
        opaque_render_flags = []
        last_group = None          # material_group of the previous object drawn (see below)
        lights_bound_at = None     # where the lights/probe uniforms were last bound for
        lights_bound = None        # ...and which (lights, probe) pair, for objects sharing a cell
        for obj, movable, want_culling, has_lightmap, group in tagged_objects:
            if obj.get("reflection_mode") == "ssr":
                any_ssr_visible = True
            if obj.get("alpha_mode") == "BLEND":
                # movable carried along too - _render_transparent_
                # objects needs it to depth-sort correctly (see its own
                # docstring on why draw ORDER matters now that blend
                # surfaces don't write depth).
                blended_objects.append((obj, movable))
                continue
            opaque_list.append((obj, movable))
            opaque_render_flags.append((want_culling, has_lightmap, group))

        self._frame_opaque_visible = opaque_list       # reused by the SSR depth pre-pass
        early_z = config.EARLY_Z_PREPASS and bool(opaque_list)
        if early_z:
            self._render_early_z(opaque_list, pbr_view_proj)
            # The colour pass now only needs to match the depth just written: equal-or-nearer
            # passes, and nothing more is written.
            self.ctx.depth_func = "<="
            self._screen.depth_mask = False

        # Face culling is set to back-face at the top of this method; it's only re-set below when
        # an object needs it different (None = unknown, after the early-Z pass left its own state).
        culling_on = None if early_z else True
        for (obj, movable), (want_culling, has_lightmap, group) in zip(opaque_list, opaque_render_flags):
            # double_sided (glTF's own flag, independent of alpha_mode - see model_loader.py's
            # _build_mesh_data) covers an OPAQUE material that still wants both sides rendered, e.g. a
            # water plane authored to be seen from above and below - MASK already renders double-sided
            # unconditionally regardless of this flag, so either condition alone skips culling.
            # want_culling/has_lightmap/group came precomputed (see _static_render_arrays) for a
            # static object - want_culling is never None for one, so that alone tells a static
            # entry from a dynamic one (None here) below, which still reads live exactly as
            # before (rare/small relative to a level's static geometry).
            is_static = want_culling is not None
            if not is_static:
                want_culling = not (obj.get("alpha_mode") == "MASK" or obj.get("double_sided"))
            if want_culling != culling_on:
                if want_culling:
                    self.ctx.enable(moderngl.CULL_FACE)
                    self.ctx.cull_face = "back"
                else:
                    self.ctx.disable(moderngl.CULL_FACE)
                culling_on = want_culling
            # A lightmapped object never reads u_point_lights at all (see
            # pbr_shader.py's own u_has_lightmap branch), so the once-
            # per-frame bind above this loop is already correct/ignored
            # for it - only a movable (dynamic) object, or a static one
            # that somehow has no lightmap texture (bake_static_lighting
            # not yet run, or excluded from it), actually needs its OWN
            # nearest-lights rebind here (see _nearest_point_lights' own
            # docstring for why "nearest to THIS object" instead of
            # whatever the frame-level call left bound).
            if movable or not (has_lightmap if is_static else obj.get("lightmap_texture")):
                # (uniforms persist between draws: a second material of the same mover, at
                # the same position, needs no rebind)
                if lights_bound_at is None or obj["position"] != lights_bound_at:
                    lit = self._mover_lighting(obj)
                    if lit is not lights_bound:
                        if lit[2] is not None:
                            bind_packed_lighting(self.pbr_program, lit[2])
                        else:
                            bind_point_lights(self.pbr_program, lit[0])
                            bind_probe_irradiance(self.pbr_program, lit[1])
                        lights_bound = lit
                    lights_bound_at = obj["position"]
            model_matrix = self._get_model_matrix(obj)
            # Objects tagged with the same material_group (a burst of gibs) have identical
            # textures and material buffers: after the first, only the transform changes.
            if not is_static:
                group = obj.get("material_group")
            if group is not None and group == last_group:
                bind_transform_only(self.pbr_program, model_matrix, pbr_view_proj)
            else:
                bind_material(self.pbr_program, obj, model_matrix, pbr_view_proj)
            last_group = group
            obj["vao"].render()

        if early_z:
            self.ctx.depth_func = "<"
            self._screen.depth_mask = True

        # Restored before the skeletal loop below - every skeletal object
        # currently renders fully opaque/back-face-culled regardless of
        # alpha_mode (skeletal_loader.py's own pipeline doesn't extract
        # one at all yet), so it needs this project's normal default
        # state, not whatever a MASK/double_sided static object mid-loop
        # left CULL_FACE disabled as.
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"

        skeletal_lit = None
        cam_pos = glm.vec3(camera.position)
        by_material = {}
        seen = {}       # (position object, box) -> (distance, outside): a character and its gun share one
        for obj in self.skeletal_objects:
            if not obj.get("visible_in_color", True):
                continue
            if obj.get("frustum_cull") is not None:
                # A character: remember how far it is (animation, shadow, reflection and lighting
                # detail all scale with that - see Scene.update and the passes below) and skip it
                # when it's out of view or past its draw distance.
                key = (id(obj["position"]), obj["frustum_cull"])
                found = seen.get(key)
                if found is None:
                    found = seen[key] = (glm.distance(glm.vec3(obj["position"]), cam_pos),
                                         self._skeletal_culled(obj, frustum_planes))
                dist, outside = found
                obj["_view_dist"] = dist
                limit = obj.get("max_draw_distance")
                obj["_culled"] = outside
                if outside or (limit is not None and dist > limit):
                    continue
            by_material.setdefault(self._skeletal_signature(obj), []).append(obj)

        # Drawn grouped by material so consecutive characters (ten players, ten guns) with the
        # same textures and material buffer skip re-binding them - only the transform and the
        # bones change from one to the next.
        bound_signature = None
        # Fading objects (alpha_mode BLEND, see Scene.set_skeletal_opacity) go last, blended over everything
        # drawn so far and without writing depth, so what's behind them is already there to show through.
        # alpha_mode is part of the signature, so a group is either all BLEND or none of it.
        groups = sorted(by_material.items(), key=lambda group: group[1][0].get("alpha_mode") == "BLEND")
        blending = False
        for signature, objects in groups:
            if not blending and objects[0].get("alpha_mode") == "BLEND":
                self.ctx.enable(moderngl.BLEND)
                self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
                self._screen.depth_mask = False
                blending = True
            for obj in objects:
                model_matrix = self._get_model_matrix(obj)

                # Skeletal objects have no lightmapping pipeline at all (see
                # the CULL_FACE comment just above) - always real-time-lit,
                # so unlike the static/dynamic loop above this isn't
                # conditional: every skeletal object needs its OWN nearest-
                # lights rebind, not whatever the frame-level call (or the
                # previous skeletal object's own rebind) left bound.
                lit = self._mover_lighting(
                    obj, self._SKELETAL_LIGHT_CELL if obj.get("_view_dist", 0.0) < self._FAR_CHARACTER else 4.0)
                if lit is not skeletal_lit:
                    if lit[2] is not None:
                        bind_packed_lighting(self.skeletal_program, lit[2])
                    else:
                        bind_point_lights(self.skeletal_program, lit[0])
                        bind_probe_irradiance(self.skeletal_program, lit[1])
                    skeletal_lit = lit

                # bind_material is fully generic on prog - reused as-is here
                # rather than duplicating a "bind_skeletal_material":
                # skeletal_program declares the exact same uniform names (it
                # reuses pbr_shader's fragment shader verbatim, see
                # skeletal_shader.py's docstring), so this works unmodified.
                if signature == bound_signature:
                    bind_transform_only(self.skeletal_program, model_matrix, skeletal_view_proj)
                else:
                    bind_material(self.skeletal_program, obj, model_matrix, skeletal_view_proj)
                    bound_signature = signature
                bind_bone_matrices(obj)
                # Written for every object (not just a dissolving one) - see bind_dissolve's
                # own docstring on why: the program's u_dissolve_amount otherwise carries
                # over from whichever object last set it, onto everyone drawn after.
                bind_dissolve(self.skeletal_program, obj)
                obj["vao"].render()
                if self._active_hat(obj) is not None:
                    self._draw_hat(obj)
                    bound_signature = None      # the hat rebinds an untinted material buffer
        if blending:
            self.ctx.disable(moderngl.BLEND)
            self._screen.depth_mask = True

        if morph_objects:
            self.ctx.enable(moderngl.CULL_FACE)
            self.ctx.cull_face = "back"
            morph_lit = None
            for obj in morph_objects:
                if not obj.get("visible_in_color", True) or not self._is_visible(obj, frustum_planes, movable=True):
                    continue
                model_matrix = self._get_model_matrix(obj)
                lit = self._mover_lighting(obj)
                if lit is not morph_lit:
                    if lit[2] is not None:
                        bind_packed_lighting(self.morph_program, lit[2])
                    else:
                        bind_point_lights(self.morph_program, lit[0])
                        bind_probe_irradiance(self.morph_program, lit[1])
                    morph_lit = lit
                # bind_material is fully generic on prog (same reasoning
                # bind_material's own call in the skeletal loop above
                # relies on - morph_program reuses pbr_shader's fragment
                # shader verbatim too).
                bind_material(self.morph_program, obj, model_matrix, morph_view_proj)
                self.morph_program["u_morph_weight"].value = obj.get("morph_weight", 0.0)
                obj["vao"].render()

        return blended_objects, any_ssr_visible

    def _render_transparent_objects(self, camera, blended_objects, pbr_view_proj):
        """Draws BLEND-alpha_mode objects (see _render_scene's own
        comment on why they're excluded from its own pass) - called from
        render() AFTER the skybox specifically, not just after _render_
        scene: skybox rendering fills in the framebuffer's background
        color wherever nothing opaque/cutout was drawn (see render_
        skybox/render_equirect_skybox's own depth_func<=-at-the-far-
        plane trick), and a BLEND object's own alpha blending reads
        whatever color is ALREADY in the framebuffer at that pixel to mix
        with. Draw this pass before the skybox instead, and a translucent
        surface with open sky (or, more generally, any not-yet-drawn
        background) behind it blends against the raw glClear color
        instead of the real sky/background - confirmed exactly this bug
        via a tree's leaf-card material (BLEND alpha_mode): the gaps
        between leaves showed flat background instead of the sky actually
        behind them, because the skybox hadn't been drawn yet when those
        pixels were blended. Depth WRITES from the opaque/cutout pass
        (and the skeletal pass) still correctly stop the skybox from
        drawing over real geometry either way, so drawing skybox in
        between doesn't risk painting over anything solid - only ever
        fills in pixels nothing else claimed yet, which is exactly what a
        BLEND object still sitting in front of should keep blending
        against.

        blended_objects: list of (obj, movable) pairs (see _render_
        scene's own tagged_objects) - sorted back-to-front by distance
        from `camera` before drawing (farthest first, nearest last), so
        the nearest surface's own blend correctly composites ON TOP of
        anything farther behind it. This matters specifically because
        this pass no longer writes depth (see the depth_mask comment
        below) - depth WRITES used to at least make same-pixel ordering
        between two blend surfaces partially self-correcting (whichever
        drew first "won" that pixel), but with writes off there is
        nothing stopping a farther surface drawn AFTER a nearer one from
        painting straight over it in the wrong order. Sorting by
        distance is the standard fix short of true order-independent
        transparency - not exact for two surfaces that interpenetrate
        (there's no single "farther" object at every pixel of an
        intersection), but correct for the common case of separate,
        non-intersecting translucent surfaces this project actually
        has (water, foliage)."""
        if not blended_objects:
            return

        eye = camera.position
        def _distance_sq(entry):
            obj, movable = entry
            aabb = self._get_world_aabb(obj, movable)
            if aabb is None:
                return 0.0
            center = glm.vec3(
                (aabb[0][0] + aabb[1][0]) * 0.5,
                (aabb[0][1] + aabb[1][1]) * 0.5,
                (aabb[0][2] + aabb[1][2]) * 0.5,
            )
            delta = center - eye
            return glm.dot(delta, delta)
        # Farthest first, nearest last - see this method's own docstring
        # for why draw order matters now.
        blended_objects = sorted(blended_objects, key=_distance_sq, reverse=True)

        # depth_mask=False for this whole pass - blended surfaces still
        # DEPTH TEST normally (so they correctly disappear behind real
        # opaque geometry), they just don't WRITE depth themselves.
        # Without this, the FIRST blend object drawn at a pixel writes
        # its own depth, and every blend object drawn AFTER it then
        # fails ITS depth test at that same pixel (since it's farther
        # than whatever already wrote depth there) - not just against
        # other blend surfaces, but against ITSELF on any concave/
        # multi-sided card, and confirmed as the actual cause of a
        # translucent surface intermittently showing whatever was
        # behind IT (sky, in the reported case) instead of correctly
        # blending - exactly the class of bug this project's mainmap
        # scene started hitting once it grew to many separate BLEND
        # material groups (foliage, water) that can overlap in screen
        # space, rather than the single simple tree case this pass was
        # originally built and tested against.
        #
        # This was previously believed unavailable ("moderngl doesn't
        # expose glDepthMask at all in this version") - that check was
        # against Context itself, which indeed has no such attribute;
        # it turns out to live on Framebuffer instead (confirmed via
        # moderngl 5.12.0's own Framebuffer.depth_mask, settable on
        # self.ctx.screen, the actual bound default framebuffer this
        # whole render() call draws into).
        self._screen.depth_mask = False
        self.ctx.disable(moderngl.CULL_FACE)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        # Point lights/environment/reflection/camera/light/shadow
        # uniforms (and pbr_view_proj, passed in) were already bound once
        # this frame by _bind_pbr_frame_uniforms (see its own docstring)
        # - reflection_environment in particular used to be re-bound here
        # defensively in case _render_ssr_pass's own ssr_objects list was
        # empty and skipped binding it, but _bind_pbr_frame_uniforms now
        # guarantees it's fresh every frame regardless, so that's no
        # longer a concern. Only the just-grabbed SSR color/depth are
        # genuinely new data this pass needs to bind itself - a BLEND
        # material (e.g. transparent water) with reflection_mode="ssr"
        # needs the real grabbed color/depth for its own env_reflection
        # block to do anything but fall back to the cheap skybox path.
        ssr_color, ssr_depth = self._ssr_textures()
        bind_ssr_textures(self.pbr_program, ssr_color if settings.ssr else None, ssr_depth)
        lights_bound = None
        for obj, _movable in blended_objects:
            # BLEND objects are never lightmapped (see add_static's own
            # alpha_mode_overrides docstring - baking assumes opaque,
            # static-lit geometry), so unlike _render_scene's own static/
            # dynamic loop this isn't conditional on movable/lightmap -
            # every one of these always needs its own nearest-lights
            # rebind, same as the skeletal loop above. Looked up through
            # the shared cache (refreshed a few times a second) rather than
            # recomputed every frame.
            lit = self._mover_lighting(obj, per_object=True)
            if lit is not lights_bound:
                bind_packed_lighting(self.pbr_program, lit[2])
                lights_bound = lit
            model_matrix = self._get_model_matrix(obj)
            bind_material(self.pbr_program, obj, model_matrix, pbr_view_proj)
            obj["vao"].render()
        self.ctx.disable(moderngl.BLEND)
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"
        # Restored before returning - _render_shadows' own depth passes
        # (next frame) and anything else touching self.ctx.screen both
        # need depth writes back on, or their own geometry would stop
        # updating the depth buffer too.
        self._screen.depth_mask = True

    def render(self, camera, prog=None):
        self._model_cache = {}
        try:
            self._render_frame(camera, prog)
        finally:
            self._model_cache = None

    def _render_frame(self, camera, prog=None):
        if self._target is not None and settings.ssr:
            if tuple(self.ctx.screen.size) != self._target.size:    # window resized
                self.enable_screen_space_reflections()
        if self._target is not None and settings.ssr:
            self._screen_override = self._target.fbo
            self._target.begin()
        else:
            self._screen_override = None
        self._update_attachments()
        self._caster_sphere = ("unbounded",)       # _render_shadows narrows this down
        if config.ENABLE_SHADOWS:
            self._render_shadows(camera)

        # ONE frame-level bind for everything self.pbr_program needs
        # that doesn't change between now and the end of this frame -
        # see _bind_pbr_frame_uniforms' own docstring for why this used
        # to be 3 separate, identical rebinds (main scene/ssr/transparent
        # passes) and what that actually cost.
        pbr_view_proj = self._bind_pbr_frame_uniforms(camera)
        self._bind_caster_sphere()

        blended_objects, any_ssr_visible = self._render_scene(camera, pbr_view_proj)

        if self.skybox_textures is not None:
            render_skybox(
                self.ctx, self.skybox_program, self.skybox_vao, self.skybox_textures,
                self.skybox_average_colors, camera, edge_fade=self.skybox_edge_fade
            )

        if self.equirect_skybox_texture is not None:
            render_equirect_skybox(
                self.ctx, self.equirect_skybox_program, self.equirect_skybox_vao,
                self.equirect_skybox_texture, camera, exposure=self.equirect_exposure,
                apply_tonemap=self.equirect_is_hdr
            )

        # AFTER the skybox specifically, same reasoning SSR itself is
        # placed here for: the just-grabbed color/depth (see _grab_
        # scene_textures) needs the sky already filled in, or an SSR ray
        # that reaches open sky would grab a stale/cleared background
        # instead of an actual reflected sky. No-ops (see their own
        # docstrings) if enable_screen_space_reflections was never
        # called this scene, or no static object actually uses
        # "reflection_mode": "ssr" - free for every scene/material that
        # doesn't touch this feature at all.
        #
        # Also skipped outright (any_ssr_visible, from _render_scene's
        # own per-object visibility test above) when NOTHING currently
        # on screen actually has reflection_mode="ssr" this frame - e.g.
        # the camera facing away from the scene's only ssr water plane.
        # _grab_scene_textures/_render_ssr_depth_prepass redraw every
        # opaque/MASK object a SECOND time (a real full extra pass, not
        # just uniform rebinding - see _render_ssr_depth_prepass's own
        # docstring), confirmed via CPU profiling as a genuinely large
        # per-frame cost that was previously paid unconditionally for
        # the scene's entire lifetime once enable_screen_space_
        # reflections had ever been called, regardless of whether the
        # one thing it exists to feed was even in view.
        ssr_on = settings.ssr
        if any_ssr_visible and ssr_on:
            self._grab_scene_textures(camera)
            self._render_ssr_pass(camera, pbr_view_proj)

        # AFTER the skybox (and the SSR redraw above, which needs to be
        # the LAST thing to touch water's own opaque pixels before
        # anything transparent composites on top of them) - see _render_
        # transparent_objects' own docstring for exactly why the skybox
        # part of this order matters.
        self._render_transparent_objects(camera, blended_objects, pbr_view_proj)
        if self.before_viewmodels is not None:
            self.before_viewmodels()
        self._render_viewmodels(camera)
