"""GLSL depth-only programs used by every shadow-casting pass (cascades, static map, bakes)."""


def create_shadow_program(ctx):
    return ctx.program(
        vertex_shader="""
            #version 330

            uniform mat4 u_light_mvp;

            in vec3 in_position;
            in vec2 in_uv;

            out vec2 v_uv;

            invariant gl_Position;   // bit-identical to pbr_shader's, for the early-Z pre-pass
            void main()
            {
                v_uv = in_uv;
                gl_Position = u_light_mvp * vec4(in_position, 1.0);
            }
        """,
        fragment_shader="""
            #version 330

            // Alpha-tested shadow casting: a MASK/BLEND caster
            // (a leaf card, a chain-link fence, ...) used to cast a
            // solid shadow shaped like its whole mesh silhouette,
            // since this pass never looked at the material's own
            // alpha at all - confirmed as exactly why a cutout tree
            // canopy baked/cast a big rectangular block shadow
            // instead of a leaf-shaped one. Mirrors the real-time
            // color shader's own OPAQUE-never-discards, MASK/BLEND-
            // discard-below-cutoff logic (pbr_shader.py's main()) -
            // same u_alpha_cutoff a material already carries, no
            // new authoring needed. Applied to BLEND too, not just
            // MASK: a shadow is a binary depth write, there's no
            // such thing as a "50% transparent" shadow to write, so
            // BLEND reuses the same cutoff as the least-bad
            // approximation (the same practical shortcut real-time
            // engines take for "alpha tested shadows" on
            // translucent-looking foliage) rather than either
            // casting a fully solid shadow or none at all.
            //
            // Every shadow-CASTING call site (the real-time
            // cascades in Scene._render_shadows, and both bake-time
            // passes - Scene._bake_directional_shadow_map and
            // bake_static_lighting's own per-point-light shadow
            // cube) shares this one program, so this fix applies to
            // all of them uniformly rather than needing to be
            // duplicated per pass. u_has_texture/u_alpha_mode
            // default to 0 (moderngl zero-initializes uniforms) for
            // any call site that doesn't explicitly bind them,
            // which safely means "never discard" - exactly the old
            // behavior - rather than silently breaking whichever
            // pass hasn't been updated to bind them yet.
            uniform sampler2D u_texture;
            uniform int u_has_texture;
            uniform int u_alpha_mode;
            uniform float u_alpha_cutoff;
            uniform float u_base_alpha;

            in vec2 v_uv;

            void main()
            {
                if (u_alpha_mode != 0 && u_has_texture == 1) {
                    float alpha = texture(u_texture, v_uv).a * u_base_alpha;
                    if (alpha < u_alpha_cutoff) {
                        discard;
                    }
                }
            }
        """
    )


def create_morph_shadow_program(ctx):
    # Morph-aware counterpart of shadow_program above - exists
    # because a has_morph dynamic object's real-time shadow (see
    # _render_shadows' own dynamic_objects loop) was being cast from
    # its UNMORPHED rest-pose shadow_vao regardless of its current
    # morph_weight (self.shadow_program has no morph attributes/
    # uniform at all) - confirmed as exactly why a morphing object's
    # cast shadow visibly didn't match its own current squashed/
    # stretched silhouette: the mesh animates, the shadow doesn't.
    # No alpha-tested discard support (unlike shadow_program) -
    # every morph object add_dynamic_morph builds is hardcoded
    # alpha_mode="OPAQUE" (see its own docstring), so there's
    # nothing to discard for; add one if a future morph target
    # genuinely needs MASK/BLEND shadow casting.
    return ctx.program(
        vertex_shader="""
            #version 330

            uniform mat4 u_light_mvp;
            uniform float u_morph_weight;

            in vec3 in_position;
            in vec3 in_morph_delta_position;

            invariant gl_Position;
            void main()
            {
                vec3 morphed_position = in_position + in_morph_delta_position * u_morph_weight;
                gl_Position = u_light_mvp * vec4(morphed_position, 1.0);
            }
        """,
        fragment_shader="""
            #version 330
            void main() {}
        """
    )
