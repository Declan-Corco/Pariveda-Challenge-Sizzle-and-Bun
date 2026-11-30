"""Skyboxes and the ambient (hemisphere) light derived from them."""

from __future__ import annotations

from Engine.rendering.skybox import (
    load_skybox_textures,
    create_skybox_vao,
    load_equirect_texture,
    create_equirect_skybox_vao,
)


class EnvironmentMixin:
    def add_skybox(self, face_paths, tint=None, rotations=None, top_height=1.0,
                    bottom_height=-1.0, half_extent=1.0, padding=0, edge_fade=0.05):
        """face_paths: sequence of exactly 6 image file paths, in order
        +X, -X, +Y, -Y, +Z, -Z (same face-order convention already used
        by PointShadowMap elsewhere in this project). Each face is its
        own plain 2D texture at its native resolution/aspect - not
        forced square or matched in size, unlike an earlier version of
        this built on a hardware cubemap (see skybox.py's module
        docstring for why that was the wrong approach here).

        tint: optional (r, g, b) color correction applied to all 6 faces
        (or a list of 6, one per face).

        rotations: optional list of 6 degree values (0/90/180/270), one
        per face - for a face whose source material rotates its texture.

        top_height/bottom_height/half_extent: box shape in world units.
        Defaults make a full symmetric cube (every face, including the
        top/bottom caps, exactly 1:1) - right when all 6 textures are the
        same square size. Since the skybox's view matrix has translation
        stripped, the camera is always effectively at local origin
        (0,0,0) inside this box - bottom_height MUST stay strictly
        negative (floor below the camera), never 0.0 or positive, or
        most viewing directions won't intersect the box's geometry at
        all (see skybox.py's create_skybox_vao docstring).

        padding: pixels of edge-replication padding added to each face
        (see skybox.py's load_skybox_textures docstring - with the
        current per-face UV mapping and clamp-to-edge already active,
        this doesn't change what's visible; it won't fix the harsh seam
        between different faces either, since that's caused by zero
        blending between separate textures, not edge sampling).

        edge_fade: UV-space margin each face fades toward black over,
        softening the seam where two different face textures meet - see
        skybox.py's render_skybox docstring. Default 0.05; set to 0.0
        for hard, unfaded edges (the original behavior).

        Only one skybox per scene - calling this again replaces the
        previous one (releasing its GPU resources first)."""
        if self.skybox_textures is not None:
            for tex in self.skybox_textures:
                tex.release()
        if self.skybox_vao is not None:
            self.skybox_vao.release()
        if self.skybox_vbo is not None:
            self.skybox_vbo.release()

        self.skybox_textures, self.skybox_average_colors = load_skybox_textures(
            self.ctx, face_paths, tint=tint, padding=padding
        )
        self.skybox_vao, self.skybox_vbo = create_skybox_vao(
            self.ctx, self.skybox_program, top_height=top_height,
            bottom_height=bottom_height, half_extent=half_extent, rotations=rotations
        )
        self.skybox_edge_fade = edge_fade

        # Approximate hemisphere ambient from the +Y/-Y face averages
        # (face order is +X,-X,+Y,-Y,+Z,-Z - see load_skybox_textures)
        # - see environment_sky_color's definition in __init__. These
        # average_colors are gamma-encoded display values (they're only
        # otherwise used for on-screen edge-fade blending), not
        # gamma-decoded to linear the way add_equirect_skybox's are, so
        # this is a cruder approximation than that path - acceptable
        # for a subtle ambient term on a shader that's already not
        # claiming photometric accuracy (see pbr_shader.py's docstring).
        self._base_sky_color = self.skybox_average_colors[2]
        self._base_ground_color = self.skybox_average_colors[3]
        self._apply_ambient_intensity()

    def add_equirect_skybox(self, path, exposure=1.0):
        """Loads a single equirectangular panorama as the skybox, sampled
        directly by direction vector - no discrete faces, so none of
        add_skybox()'s seam-blending machinery (edge_fade, average-color
        neighbor blending) applies or is needed here.

        Accepts either HDR (.exr, requires the OpenEXR package) or LDR
        (.png/.jpg/etc, via PIL, no extra dependency) - auto-detected
        from the file extension. See skybox.py's load_equirect_texture
        docstring for the tonemapping difference between the two.

        exposure: brightness multiplier applied before tonemapping - the
        standard HDRI exposure control, since raw radiance values don't
        have one inherently "correct" display brightness. Still applies
        for LDR sources too (plain brightness multiplier).

        Don't call this alongside add_skybox() in the same scene - both
        would render, wastefully (whichever draws wouldn't be dangerous,
        just redundant with the other)."""
        if self.equirect_skybox_texture is not None:
            self.equirect_skybox_texture.release()
        if self.equirect_skybox_vao is not None:
            self.equirect_skybox_vao.release()
        if self.equirect_skybox_vbo is not None:
            self.equirect_skybox_vbo.release()

        self.equirect_skybox_texture, self.equirect_is_hdr, sky_color, ground_color = load_equirect_texture(
            self.ctx, path
        )
        self.equirect_skybox_vao, self.equirect_skybox_vbo = create_equirect_skybox_vao(
            self.ctx, self.equirect_skybox_program
        )
        self.equirect_exposure = exposure

        # See environment_sky_color's definition in __init__ - already
        # linear (load_equirect_texture handles LDR gamma-decoding), so
        # just apply the same exposure multiplier the skybox itself
        # renders with, for a consistent look between the visible sky
        # and its ambient contribution. exposure is folded into the
        # BASE here (unlike ambient_intensity below) because it's also
        # what render_equirect_skybox uses to draw the visible backdrop
        # itself (see Scene.render) - the two should always agree, so
        # there's no separate "un-exposed" base worth keeping around the
        # way there is for ambient_intensity, which deliberately only
        # ever affects the ambient LIGHTING term, never the visible sky.
        self._base_sky_color = tuple(c * exposure for c in sky_color)
        self._base_ground_color = tuple(c * exposure for c in ground_color)
        self._apply_ambient_intensity()

    def _apply_ambient_intensity(self):
        """Recomputes environment_sky_color/environment_ground_color -
        what pbr_shader.py's hemisphere_ambient actually samples every
        frame (see bind_environment) - from self._base_sky_color/
        _base_ground_color (whatever add_skybox/add_equirect_skybox last
        derived from the loaded texture, exposure already folded in for
        the equirect case - see that method's own comment) times self.
        ambient_intensity. Called by both skybox loaders after they set
        a new base, and by set_ambient_intensity whenever the multiplier
        itself changes - either one alone is a no-op without the other
        also having run at least once, which is exactly why this is its
        own small shared step instead of being duplicated inline in
        three places."""
        self.environment_sky_color = tuple(c * self.ambient_intensity for c in self._base_sky_color)
        self.environment_ground_color = tuple(c * self.ambient_intensity for c in self._base_ground_color)

    def set_ambient_intensity(self, multiplier):
        """Scales the skybox-derived hemisphere ambient term (pbr_
        shader.py's u_sky_color/u_ground_color - the soft, direction-
        less "skylight" every surface picks up regardless of the sun/
        point lights, blended by how much it faces up vs down - see
        FRAGMENT_SHADER_BODY's own hemisphere_ambient comment) by
        `multiplier`, WITHOUT touching how bright the skybox itself
        looks on screen - unlike add_equirect_skybox's own `exposure`,
        which affects both (see that method's own comment for why the
        two intentionally don't share one knob). 1.0 is neutral (today's
        actual brightness, unchanged); > 1.0 brightens just the ambient
        contribution (useful when a scene's own light_intensity is
        deliberately dim - e.g. MainMapScene's 0.05 - and surfaces facing
        away from the sun are reading too dark/flat as a result); < 1.0
        dims it.

        Safe to call before OR after add_skybox/add_equirect_skybox (or
        neither, or repeatedly, to re-tune) - always recomputes from
        whatever base color is currently on file (the dim default gray
        from __init__ if no skybox has been loaded yet at all), never
        needs the skybox reloaded from disk just to change this."""
        self.ambient_intensity = float(multiplier)
        self._apply_ambient_intensity()
