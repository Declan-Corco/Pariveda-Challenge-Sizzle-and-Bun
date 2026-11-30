"""Screen-space reflections: offscreen target, scene grab, depth pre-pass, SSR pass."""

from __future__ import annotations

import moderngl
import numpy as np

from Engine.rendering.pbr_shader import bind_material, bind_ssr_textures
from Engine.rendering.frustum import extract_frustum_planes
from Engine.rendering.scene_target import SceneTarget
from Engine.rendering.skeletal_shader import bind_bone_matrices
from .gl_utils import _ssr_target_samples


class ReflectionsMixin:
    def enable_screen_space_reflections(self):
        """Sets up real Screen-Space Reflections (SSR) - a per-frame
        "grab" of the already-rendered opaque scene's own color+depth
        (Scene._grab_scene_textures, called automatically from render()
        once this is enabled), ray-marched by any static material with
        water_overrides "reflection_mode": "ssr" (see add_static's own
        docstring) to reflect whatever's ACTUALLY there - the "reflects
        what's above it" mode, replacing an earlier mirrored-camera
        planar-reflection approach that visibly swam/drifted as the
        camera moved (a naive screen-space UV sample only lines up
        correctly for a perfectly flat, screen-aligned mirror - it isn't
        a real reflection technique on its own). SSR instead ray-marches
        the MAIN camera's own depth buffer per reflective fragment - no
        second camera, no assumption the reflective surface is even
        flat, and it moves correctly with the camera because it IS the
        camera's own view, just traced further along a bounced ray. This
        is the standard, most common real-time approximation (used by
        Unreal/Unity/etc.) short of full ray tracing - see pbr_shader.
        py's own ssr_reflect for the actual view-space linear-march +
        thickness-test + binary-refine algorithm.

        No water_height (or any per-material plane assumption) needed
        at all, unlike the old planar approach - SSR only ever needs
        per-pixel depth, which every material contributes automatically.

        Sized to match self.ctx.screen exactly (a grab-and-blit only,
        not a full second scene render like planar reflection was - see
        _grab_scene_textures) - no meaningful sharpness/performance
        trade-off to expose here the way the old resolution param was.

        Calling this again is safe (releases the old textures first) but
        does nothing useful, since there's nothing left to reconfigure.
        There is no way to fully disable this again short of building a
        new Scene; nothing in this project currently needs that.

        _ssr_fbo (color) and _ssr_depth_fbo (depth) are deliberately TWO
        separate framebuffers, not one with both attachments - see
        _grab_scene_textures/_render_ssr_depth_prepass's own comments
        for why: depth is no longer obtained by blitting self.ctx.
        screen's own depth buffer at all (confirmed as the actual cause
        of SSR reading as the cheap skybox-only fallback on Intel
        integrated graphics - see this method's git history for the
        earlier, wrong "it's MSAA" theory this replaced once real
        diagnostic data ruled it out: self.ctx.screen.samples was 0)."""
        if self._ssr_fbo is not None:
            self._ssr_fbo.release()
        if self._ssr_depth_fbo is not None:
            self._ssr_depth_fbo.release()
        if self._ssr_color_texture is not None:
            self._ssr_color_texture.release()
        if self._ssr_depth_texture is not None:
            self._ssr_depth_texture.release()

        size = tuple(self.ctx.screen.size)
        if self._target is not None:
            self._target.release()
            self._target = None
        try:
            self._target = SceneTarget(self.ctx, size, _ssr_target_samples(self.ctx))
            self._ssr_resolution = size
            return
        except Exception as e:      # an unsupported sample count etc.: use the grab-and-redraw path below
            print(f"[Scene] offscreen SSR target unavailable ({e}) - using the screen grab + depth redraw instead.")
            self._target = None
        # 4 components (RGBA) - matches self.ctx.screen's own typical
        # format (this texture's own copy_framebuffer SOURCE, see
        # _grab_scene_textures) more closely than 3 (RGB) does, a real
        # portability improvement in its own right even though it wasn't
        # the actual root cause of the Intel bug this method's own
        # docstring references (that turned out to be depth, not color -
        # see below). The fragment shader already only ever reads .rgb
        # back out of u_scene_color (see ssr_reflect), so the extra
        # alpha channel here is otherwise unused.
        self._ssr_color_texture = self.ctx.texture(size, 4)
        self._ssr_color_texture.repeat_x = self._ssr_color_texture.repeat_y = False
        self._ssr_color_texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        # COLOR ONLY - no depth_attachment. self.ctx.screen's own depth
        # buffer is never explicitly requested at a specific format
        # (window.py's WindowManager sets no GL_DEPTH_SIZE attribute at
        # all), so its ACTUAL format is whatever the driver negotiates -
        # moderngl's own ctx.depth_texture() always creates a 32-bit
        # FLOATING-POINT depth texture (confirmed via its own .dtype
        # reading "f4"), which the window's default-framebuffer depth
        # buffer can basically never match on Windows/WGL (a floating-
        # point depth buffer for the DEFAULT framebuffer specifically
        # isn't something standard pixel-format negotiation can even
        # request - float depth is essentially an FBO-only feature in
        # practice). glBlitFramebuffer requires an EXACT depth-format
        # match; Nvidia/AMD's drivers were silently tolerating (or
        # working around) that mismatch, Intel's driver correctly
        # rejects it with GL_INVALID_OPERATION per spec - confirmed
        # directly via this scene's own temporary SSR diagnostic log.
        # Keeping this FBO color-only sidesteps the mismatch entirely:
        # there's no depth attachment left for a color blit into it to
        # ever need to touch.
        self._ssr_fbo = self.ctx.framebuffer(color_attachments=[self._ssr_color_texture])

        # Populated by a real camera-space depth-only RENDER
        # (_render_ssr_depth_prepass) every frame instead of a blit from
        # self.ctx.screen - see that method's own docstring. Still a
        # moderngl-default (float32) depth texture; the ONLY thing that
        # changes is HOW it gets filled in, not its own format, since
        # there's no longer any cross-framebuffer format-matching
        # requirement to satisfy at all once nothing is blit INTO it.
        # Half resolution: the ray march only needs a coarse depth, and this texture is the target of a full
        # extra depth-only redraw of the scene every frame SSR runs, so a quarter of the pixels is a
        # quarter of that fill cost (sampled through normalized UVs, so the shader doesn't care).
        self._ssr_depth_texture = self.ctx.depth_texture((max(1, size[0] // 2), max(1, size[1] // 2)))
        self._ssr_depth_texture.repeat_x = self._ssr_depth_texture.repeat_y = False
        self._ssr_depth_fbo = self.ctx.framebuffer(depth_attachment=self._ssr_depth_texture)
        self._ssr_resolution = size

    @property
    def _screen(self):
        """The framebuffer the scene draws into this frame: the offscreen SceneTarget while one is in use
        (a scene with SSR), else the window's."""
        return self._screen_override if self._screen_override is not None else self.ctx.screen

    def _ssr_enabled(self):
        return self._ssr_fbo is not None or self._target is not None

    def _ssr_textures(self):
        """(colour, depth) the reflection shader samples: the target's resolved copies, or the older grab."""
        if self._target is not None:
            return self._target.color_tex, self._target.depth_tex
        return self._ssr_color_texture, self._ssr_depth_texture

    def present(self):
        """Ends the frame's 3D drawing: copies the offscreen target (if one was in use) to the window and
        rebinds the window's framebuffer for the UI. Call after everything that draws into the scene's depth
        (tracers, particles). A no-op for a scene drawing straight to the window."""
        if self._screen_override is not None:
            self._target.present(self.ctx.screen)
            self._screen_override = None
        self._screen.use()

    def _grab_scene_textures(self, camera):
        """Populates SSR's two per-frame inputs for pbr_shader.py's
        ssr_reflect (see enable_screen_space_reflections) - self.
        _ssr_color_texture (a straight GPU-side blit of self.ctx.
        screen's just-rendered opaque color - color-only now, see
        enable_screen_space_reflections' own docstring for why depth
        is deliberately NOT blit from self.ctx.screen alongside it any
        more) and self._ssr_depth_texture (populated by a real depth-
        only re-render instead - see _render_ssr_depth_prepass).
        No-op if SSR was never enabled this scene (self._ssr_fbo is
        None) - render() only calls this at all in that case to begin
        with, so this guard is just defensive.

        Called AFTER the main _render_scene pass (so there's something
        real to grab) and BEFORE _render_ssr_pass (which needs both of
        these) - see render()'s own ordering."""
        if self._screen_override is not None:
            self._target.resolve()      # colour + depth of the scene so far, copied straight from the target
            return
        if self._ssr_fbo is None:
            return
        self.ctx.copy_framebuffer(self._ssr_fbo, self.ctx.screen)
        self._render_ssr_depth_prepass(camera)

    @staticmethod
    def _screen_coverage(mins, maxs, view_proj):
        """Fraction of the screen (0..1) the world box mins..maxs covers, as its projected bounding
        rectangle. 1.0 if any corner is behind/at the camera (it can't be projected, so assume the worst)."""
        corners = np.array([[x, y, z, 1.0] for x in (mins[0], maxs[0]) for y in (mins[1], maxs[1])
                            for z in (mins[2], maxs[2])], dtype="f8")
        clip = corners @ np.array(view_proj.to_list(), dtype="f8")     # columns as rows: v @ A == M * v
        if (clip[:, 3] <= 1e-4).any():
            return 1.0
        ndc = clip[:, :2] / clip[:, 3:4]
        lo = np.clip(ndc.min(axis=0), -1.0, 1.0)
        hi = np.clip(ndc.max(axis=0), -1.0, 1.0)
        return float(max(0.0, (hi[0] - lo[0]) * (hi[1] - lo[1])) / 4.0)

    def _ssr_needed(self, obj, movable, view_proj):
        """Whether this reflective object covers enough of the screen to be worth SSR this frame."""
        aabb = self._get_world_aabb(obj, movable)
        if aabb is None:
            return True
        coverage = self._screen_coverage(aabb[0], aabb[1], view_proj)
        on = coverage >= (self._SSR_COVERAGE_OFF if obj.get("_ssr_on") else self._SSR_COVERAGE_ON)
        obj["_ssr_on"] = on
        return on

    def _render_ssr_depth_prepass(self, camera):
        """Renders a real camera-space depth-only pass of every opaque/
        MASK object into self._ssr_depth_texture (via self.
        _ssr_depth_fbo) - what pbr_shader.py's ssr_reflect ray-marches
        against. Replaces what used to be a blit of self.ctx.screen's
        own depth buffer straight into an SSR-owned depth texture -
        confirmed via this Scene's own temporary SSR diagnostic log
        (see enable_screen_space_reflections' own docstring) that this
        blit reliably raised GL_INVALID_OPERATION on Intel integrated
        graphics: moderngl's ctx.depth_texture() always creates a 32-bit
        FLOATING-POINT depth texture, and self.ctx.screen's own depth
        buffer - never given an explicit format request by window.py's
        WindowManager - gets whatever the driver negotiates for the
        DEFAULT framebuffer, which is essentially never floating-point
        on Windows/WGL (that's practically an FBO-only feature) -
        glBlitFramebuffer requires an EXACT depth-format match, so
        Intel's (correctly spec-conformant) driver rejects the blit
        outright where Nvidia/AMD's more permissive ones didn't. A real
        render sidesteps the whole problem: this texture's format is
        entirely self-consistent (moderngl picked it, moderngl reads
        it back, no cross-framebuffer format negotiation involved at
        all), at the cost of one extra depth-only redraw of the opaque
        scene per frame - the exact same cost class as one more shadow
        cascade (see _render_shadows, which this closely mirrors:
        same shadow_program/skeletal_shadow_program, same "shadow_vao"
        per object, just the CAMERA's own view_proj instead of a
        light's light_mvp, and one fixed view instead of several
        cascades).

        Must match EXACTLY what _render_scene actually wrote into self.
        ctx.screen's own depth buffer this frame, or SSR would ray-
        march against a depth surface that doesn't match what's really
        on screen: a BLEND object (water) is excluded, same as _render_
        scene's own main loop never writing depth for one either (see
        that method's own alpha_mode comment) - including the water's
        own depth here would otherwise make its own reflection ray
        immediately self-intersect at distance ~0. A skeletal object
        with visible_in_color=False (the local player's own first-
        person-invisible body) is excluded too, for the same "match
        what _render_scene actually drew" reason - see that method's
        own skeletal loop, which skips it identically."""
        if self._ssr_depth_fbo is None:
            return

        self._ssr_depth_fbo.use()
        self._ssr_depth_fbo.clear(depth=1.0)
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<"
        # No culling - same reasoning as _bake_directional_shadow_map's
        # own shadow-caster pass (a thin, single-sided wall would
        # otherwise vanish from this depth-only pass entirely on
        # whichever side gets culled).
        self.ctx.disable(moderngl.CULL_FACE)

        view_proj = camera.get_projection_matrix() * camera.get_view_matrix()
        # Same camera as _render_scene's own main pass, so the same
        # frustum test applied there is exactly correct here too - not
        # just an optimization shortcut: an object _render_scene culled
        # never wrote color OR depth to self.ctx.screen this frame
        # either, so redrawing it into the SSR depth texture anyway was
        # pure waste (a real, unconditional draw call - matrix build,
        # uniform writes, shadow_vao.render() - for geometry that can
        # never actually be ray-marched against, since nothing on
        # screen is behind it to reflect). Confirmed via CPU profiling
        # as a real cost: this pass previously redrew EVERY static
        # object every time SSR was active, regardless of how much of
        # the level was actually in view.
        frustum_planes = extract_frustum_planes(view_proj)

        # The main pass already found which opaque/MASK objects are in view (same camera), so
        # reuse that list instead of testing every object again.
        visible = getattr(self, "_frame_opaque_visible", None)
        if visible is None:
            # has_morph objects excluded here too, same as _render_
            # scene's own tagged_objects - their shadow_vao is built
            # against morph_shadow_program (own attributes/uniform), not
            # shadow_program, which is all this pass knows how to drive.
            visible = [
                (o, movable) for o, movable in (
                    *((o, False) for o in self.static_objects),
                    *((o, True) for o in self.dynamic_objects if not o.get("has_morph")))
                if o.get("alpha_mode") != "BLEND" and self._is_visible(o, frustum_planes, movable=movable)]
        opaque_bound = False    # the program's alpha state currently says "opaque" (no per-object texture)
        for obj, movable in visible:
            if obj.get("ssr_depth") is False:
                continue
            mvp = view_proj * self._get_model_matrix(obj)
            self.shadow_program["u_light_mvp"].write(mvp.to_bytes())
            if obj.get("alpha_mode") == "MASK":
                self._bind_shadow_alpha(obj)        # needs its own texture/cutoff
                opaque_bound = False
            elif not opaque_bound:
                self._bind_shadow_alpha(obj)        # opaque: nothing per-object, so once is enough
                opaque_bound = True
            obj["shadow_vao"].render()

        for obj in self.skeletal_objects:
            if not obj.get("visible_in_color", True) or self._skeletal_culled(obj, frustum_planes):
                continue
            if obj.get("alpha_mode") == "BLEND":
                continue        # fading (see Scene.set_skeletal_opacity): it doesn't write depth in the color pass either
            if obj.get("frustum_cull") is not None and obj.get("_view_dist", 0.0) > self._SSR_CHARACTER_DISTANCE:
                continue        # too far to matter in a reflection: not worth a draw
            # No-op for a skeletal object in practice (_is_visible
            # always returns True for one - see its own docstring, no
            # cached AABB available), kept here anyway so this stays
            # correct/consistent if that ever changes rather than
            # silently relying on the exemption.
            if not self._is_visible(obj, frustum_planes, movable=True):
                continue
            mvp = view_proj * self._get_model_matrix(obj)
            self.skeletal_shadow_program["u_light_mvp"].write(mvp.to_bytes())
            bind_bone_matrices(obj)
            obj["shadow_vao"].render()
            self._draw_hat_shadow(obj)

        self._screen.use()
        self.ctx.enable(moderngl.CULL_FACE)
        self.ctx.cull_face = "back"

    def _render_ssr_pass(self, camera, pbr_view_proj):
        """Redraws ONLY the OPAQUE/MASK static objects whose material has
        water_overrides "reflection_mode": "ssr" (see add_static's own
        docstring), a second time, now with the just-grabbed scene
        color+depth (_grab_scene_textures) bound so pbr_shader.py's
        ssr_reflect can actually ray-march real geometry instead of
        falling back to the plain skybox (which is all the FIRST,
        main _render_scene pass could do - no grab exists yet that
        early). Depth func <= (not the normal <) so this redraw passes
        the depth test at the EXACT same depth the first pass already
        wrote for this exact geometry, cleanly overwriting just those
        pixels rather than needing a separate stencil/mask to target
        them. No-op if SSR was never enabled, or no static object
        actually uses it (the common case for most scenes, including
        ones that never touch this feature at all).

        BLEND objects are deliberately excluded here (unlike the OPAQUE/
        MASK ones this redraws) - they were never drawn by the main
        _render_scene pass to begin with (see its own alpha_mode
        comment), so there's no earlier opaque draw of them at this
        exact depth to overwrite; _render_transparent_objects handles
        their own SSR-reflected draw instead, later in the frame, with
        real alpha blending enabled - see that method's own comment."""
        if not self._ssr_enabled():
            return
        ssr_objects = [
            o for o in self.static_objects
            if o.get("reflection_mode") == "ssr" and o.get("alpha_mode") != "BLEND"
        ]
        if not ssr_objects:
            return

        self._screen.use()
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ctx.depth_func = "<="
        self.ctx.enable(moderngl.CULL_FACE)

        # Point lights/environment/reflection/camera/light/shadow
        # uniforms were already bound once this frame by _bind_pbr_
        # frame_uniforms (see its own docstring - nothing here changed
        # since then) - only the just-grabbed SSR color/depth are
        # genuinely new data this pass needs to bind itself.
        bind_ssr_textures(self.pbr_program, *self._ssr_textures())
        for obj in ssr_objects:
            if obj.get("double_sided"):
                self.ctx.disable(moderngl.CULL_FACE)
            else:
                self.ctx.enable(moderngl.CULL_FACE)
                self.ctx.cull_face = "back"
            model_matrix = self._get_model_matrix(obj)
            bind_material(self.pbr_program, obj, model_matrix, pbr_view_proj)
            obj["vao"].render()

        self.ctx.depth_func = "<"

    _SSR_CHARACTER_DISTANCE = 10.0  # ...and stops being drawn into the reflection depth pass

    # SSR (the grab plus a full depth-only redraw of the scene) only pays for itself when the reflective
    # surface takes up a real part of the screen; a small patch of water just gets the cheap sky reflection.
    # Hysteresis (on above _ON, off below _OFF) keeps it from flickering at the threshold.
    _SSR_COVERAGE_ON = 0.015

    _SSR_COVERAGE_OFF = 0.0075
