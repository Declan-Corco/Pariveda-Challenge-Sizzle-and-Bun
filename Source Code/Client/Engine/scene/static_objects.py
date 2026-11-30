"""Static (non-moving, lightmapped) geometry: loading, collision, removal."""

from __future__ import annotations

import glm

from pathlib import Path
from Engine.physics.physics_world import CollisionGroup
from Engine.loading.model_loader import load_glb, load_glb_by_material
from .gl_utils import _pump_load, _release


class StaticObjectsMixin:
    def _load_object(self, model_path):
        _pump_load()
        model = load_glb(model_path, self.ctx, self.pbr_program)
        if model is None:
            return None

        # load_textures=False - shadow_program now declares u_texture
        # too (an alpha-tested discard - see its own fragment shader),
        # but the shadow pass always reuses the PBR pass's ALREADY-
        # loaded texture at draw time instead (see Scene._bind_shadow_
        # alpha) - see _build_mesh_data's own load_textures docstring
        # for why loading one here too would be pure duplicated waste.
        shadow_model = load_glb(model_path, self.ctx, self.shadow_program, load_textures=False)

        # NO bake-program VAO here, ever, regardless of whether the glb has
        # a second UV channel - this method exclusively backs add_dynamic
        # (the only caller), and bake_static_lighting() only ever iterates
        # self.static_objects, never self.dynamic_objects, so a dynamic
        # object's lightmap bake pass would be built and then NEVER used -
        # pure wasted GPU VAO/VBO + an extra load_glb pass through bake_
        # program on every dynamic spawn for nothing. has_lightmap_uv is
        # still reported accurately below (it's just data about the
        # source file), but lightmap_vao is unconditionally None.
        if shadow_model is None:
            _release(model.get("vao"))
            _release(model.get("texture"))
            _release(model.get("metallic_roughness_texture"))
            _release(model.get("normal_texture"))
            _release(model.get("emissive_texture"))
            return None

        return {
            "name": Path(model_path).stem,
            "vao": model["vao"],
            # Kept around beyond just building the VAO above - see
            # Scene._bake_directional_shadow_map, which reads this back
            # on the CPU to compute the static scene's own world-space
            # bounds for the sun's bake-time shadow map, without a
            # second independent load of the source file.
            "vbo": model.get("vbo"),
            "shadow_vao": shadow_model["vao"],
            "lightmap_vao": None,
            "has_lightmap_uv": model.get("has_lightmap_uv", False),
            "lightmap_texture": None,
            # See TEX_UNIT_SUN_LIGHTMAP's own comment in pbr_shader.py -
            # set alongside lightmap_texture by bake_static_lighting,
            # None here until then (or forever, for an object that never
            # gets baked at all).
            "sun_lightmap_texture": None,
            "texture": model.get("texture"),
            "metallic_roughness_texture": model.get("metallic_roughness_texture"),
            "normal_texture": model.get("normal_texture"),
            "emissive_texture": model.get("emissive_texture"),
            "metallic": model.get("metallic", 0.1),
            "roughness": model.get("roughness", 0.5),
            "emissive": model.get("emissive", [0.0, 0.0, 0.0]),
            "normal_scale": model.get("normal_scale", 1.0),
            "double_sided": model.get("double_sided", False),
            "has_texture": model.get("has_texture", 0),
            "has_metallic_roughness_texture": model.get("has_metallic_roughness_texture", 0),
            "has_normal_texture": model.get("has_normal_texture", 0),
            "has_emissive_texture": model.get("has_emissive_texture", 0),
            "alpha_mode": model.get("alpha_mode", "OPAQUE"),
            "alpha_cutoff": model.get("alpha_cutoff", 0.5),
            "base_alpha": model.get("base_alpha", 1.0),
        }

    def _load_objects_by_material(self, model_path):
        _pump_load()
        """Like _load_object, but for a glb that may have more than one
        distinct material - see load_glb_by_material's own docstring for
        why this exists (load_glb/_load_object's _flatten_scene only
        ever keeps ONE material for the whole merged mesh, which is
        wrong for a real multi-material level). Returns a list of dicts,
        each shaped exactly like _load_object's own single return value,
        one per distinct material actually present in model_path (empty
        list on load failure) - add_static appends ALL of them to self.
        static_objects as independent entries sharing the same
        transform, rather than nesting them under one object, so every
        other per-object code path here (render, shadow, lightmap
        baking, release) needs no changes at all to handle a multi-
        material static object: from their perspective it's just several
        static objects, which they already know how to handle."""
        pbr_groups = load_glb_by_material(model_path, self.ctx, self.pbr_program)
        if not pbr_groups:
            return []

        # load_textures=False - see _load_object's own identical call
        # for why.
        shadow_groups = load_glb_by_material(model_path, self.ctx, self.shadow_program, load_textures=False)
        if len(shadow_groups) != len(pbr_groups):
            print(
                f"[Scene] {model_path}: pbr pass produced {len(pbr_groups)} material "
                f"group(s) but the shadow pass produced {len(shadow_groups)} - giving up "
                f"on this object rather than mismatching groups across passes."
            )
            for m in pbr_groups:
                _release(m.get("vao"))
                _release(m.get("texture"))
                _release(m.get("metallic_roughness_texture"))
                _release(m.get("normal_texture"))
                _release(m.get("emissive_texture"))
            for m in shadow_groups:
                _release(m.get("vao"))
            return []

        # Only bother with bake-program VAOs if at least one group
        # actually has a second UV channel to bake into - otherwise this
        # is wasted work, same reasoning as _load_object's own.
        lightmap_groups = [None] * len(pbr_groups)
        if any(m.get("has_lightmap_uv") for m in pbr_groups):
            loaded = load_glb_by_material(model_path, self.ctx, self.bake_program)
            if len(loaded) == len(pbr_groups):
                lightmap_groups = loaded
            else:
                print(
                    f"[Scene] {model_path}: pbr pass produced {len(pbr_groups)} material "
                    f"group(s) but the bake pass produced {len(loaded)} - disabling "
                    f"lightmap baking for this object rather than mismatching groups."
                )
                for m in loaded:
                    _release(m.get("vao"))

        results = []
        for i, model in enumerate(pbr_groups):
            shadow_model = shadow_groups[i]
            lightmap_model = lightmap_groups[i]
            results.append({
                "name": Path(model_path).stem,
                "vao": model["vao"],
                # See _load_object's own identical field for why this is
                # kept - Scene._bake_directional_shadow_map reads it back.
                "vbo": model.get("vbo"),
                "shadow_vao": shadow_model["vao"],
                "lightmap_vao": lightmap_model["vao"] if lightmap_model else None,
                "has_lightmap_uv": model.get("has_lightmap_uv", False),
                "lightmap_texture": None,
                "sun_lightmap_texture": None,
                "texture": model.get("texture"),
                "metallic_roughness_texture": model.get("metallic_roughness_texture"),
                "normal_texture": model.get("normal_texture"),
                "emissive_texture": model.get("emissive_texture"),
                "metallic": model.get("metallic", 0.1),
                "roughness": model.get("roughness", 0.5),
                "emissive": model.get("emissive", [0.0, 0.0, 0.0]),
                "normal_scale": model.get("normal_scale", 1.0),
                "double_sided": model.get("double_sided", False),
                "has_texture": model.get("has_texture", 0),
                "has_metallic_roughness_texture": model.get("has_metallic_roughness_texture", 0),
                "has_normal_texture": model.get("has_normal_texture", 0),
                "has_emissive_texture": model.get("has_emissive_texture", 0),
                "alpha_mode": model.get("alpha_mode", "OPAQUE"),
                "alpha_cutoff": model.get("alpha_cutoff", 0.5),
                "base_alpha": model.get("base_alpha", 1.0),
                # The source glTF material's own name (or id(mat) for
                # an unnamed one - see model_loader.py's _material_key)
                # - not used anywhere in the render path itself, only
                # so add_static's alpha_mode_overrides can target one
                # specific material by name.
                "material_name": model.get("material_name"),
            })
        return results

    def add_static(self, model_path, position=None, rotation=None, scale=None,
                    transform=None, metallic=None, roughness=None,
                    collision=False, collision_shape="mesh", collision_mask=CollisionGroup.ALL,
                    collision_exclude_local_bounds=None, physical_material=None,
                    alpha_mode_overrides=None, roughness_overrides=None, ssr_depth_overrides=None,
                    specular_strength_overrides=None, water_overrides=None,
                    double_sided_overrides=None, ignore_source_double_sided=False,
                    collision_overrides=None, collision_object_overrides=None,
                    base_alpha_overrides=None, self_illum_overrides=None):
        """collision=True registers a collider for this object in
        self.physics, so a CharacterController (or a dynamic object
        with its own collision=True) can stand/collide on it.
        collision_shape: "mesh" (default) is exact per-triangle
        collision built from model_path's own geometry - the right
        choice for level geometry (floors, walls, ramps). "box" is a
        cheaper axis-aligned-in-local-space box sized from the mesh's
        bounds - fine for simple blocking volumes. collision_mask: see
        CollisionGroup / physics_world.py's module docstring for the
        collision-filtering model - the default (ALL) collides with
        everything. collision_exclude_local_bounds: only for
        collision_shape="mesh" - see PhysicsWorld.add_static_mesh's
        exclude_local_bounds docstring; carves a region out of the mesh
        collision (e.g. one being replaced by a separate simplified
        collider added alongside this call). physical_material: a name
        like "dirt"/"concrete"/"wood" (see Modules/Audio/
        footstep_materials.py for the full set, derived from Assets/
        Audio/footsteps' filenames) - tags this object's collider so
        CharacterController's footstep sounds pick the right sample set
        while standing on it. None falls back to
        footstep_materials.DEFAULT_FOOTSTEP_MATERIAL. Only meaningful
        alongside collision=True.

        collision_overrides: optional {material_name: str_or_None} -
        per-MATERIAL collision behavior, matched by the same material
        name alpha_mode_overrides/roughness_overrides use. A string
        gives every object using that ONE material its own physical_
        material (footstep sound), independent of the blanket physical_
        material above; None instead builds NO collider AT ALL for that
        material's geometry, wherever it's used. A material NOT named
        here at all just uses the blanket physical_material like before
        this param existed. Use collision_object_overrides below
        instead when the thing you actually want to target is a
        specific OBJECT, not everything sharing one material (the more
        common case for a real level, where a handful of trim materials
        get reused across many distinct objects) - e.g. Blender scenes
        with separate "Water"/"CenterFloor" objects that happen to both
        use a shared material would need collision_object_overrides,
        not this, to target just one of them. Only meaningful alongside
        collision=True and collision_shape="mesh" (see PhysicsWorld.
        add_static_mesh_by_material, which this switches to internally
        when given - a "box" collision_shape has no meaningful per-
        material split, since it's already one single shape covering
        the whole model's bounds regardless).

        collision_object_overrides: optional {node_name: str_or_None} -
        the per-OBJECT equivalent of collision_overrides above, matched
        by each mesh's own NODE name instead (Blender's "Object name",
        carried through to the glTF node name on export - open the
        source file in Blender and check the Outliner, or a raw glTF
        dump's node list, if unsure what an object is actually called;
        it's frequently NOT the same as its material's name). A string
        gives that ONE object its own physical_material; None builds no
        collider at all for just that object, leaving every OTHER
        object - even ones sharing the exact same material - completely
        unaffected. This is almost always what you want for "make THIS
        one thing non-solid" or "THIS one floor sounds different"
        requests, since real levels rarely give a truly unique material
        to every individual object. Same collision=True/collision_
        shape="mesh" requirement as collision_overrides (see PhysicsWorld
        .add_static_mesh_by_object). If BOTH this and collision_overrides
        are given for the same add_static call, this one wins OUTRIGHT
        for the whole model - the two aren't merged triangle-by-triangle
        (that would need a third, per-(object,material)-pair grouping
        this doesn't build), so collision_overrides is simply ignored,
        with a note printed, rather than silently doing something more
        clever than it actually does. Pass one or the other, not both,
        for one add_static call.

        alpha_mode_overrides: optional {material_name: "OPAQUE" |
        "MASK" | "BLEND"} - forces how ONE specific material (matched
        by its own name in the source glTF - see model_loader.py's
        _material_key) renders here, regardless of what alphaMode it
        was actually authored/exported with. Exists specifically for
        "MASK" - Blender's glTF exporter has no direct equivalent to
        Unreal's Masked (hard-cutout, effectively-opaque) material
        blend mode; the closest matching Blender setting still exports
        as alphaMode=BLEND (real alpha blending: no depth write, drawn
        in a separate sorted pass - see Scene._render_transparent_
        objects' own docstring for why that's fundamentally unable to
        correctly resolve overlapping geometry WITHIN one object, like
        a tree's own trunk/leaves/backfaces all sharing one material).
        A material that's actually just a hard cutout (every pixel's
        alpha is either ~0 or ~1, nothing genuinely soft in between -
        true of most foliage/chain-link/grate textures) can safely be
        forced to "MASK" here instead: same visual result, but rendered
        in the ordinary opaque pass (full depth write/test, no sorting
        needed, only double-sided culling changes) since a MASK
        fragment is binary discard-or-opaque, never blended. Only
        meaningful when the material's alpha channel is ACTUALLY binary
        in practice - forcing a genuinely soft/translucent material
        (real glass, water) to MASK would just replace smooth edges
        with jagged ones, not fix anything.

        ssr_depth_overrides: optional {material_name: bool} - False leaves that material out of
        the screen-space-reflection depth pre-pass (an expensive redraw of every opaque object),
        so reflections ray-march straight past it. For something that rarely matters in a
        reflection but costs a lot to draw, like a dense tree.

        roughness_overrides: optional {material_name: float} - like
        alpha_mode_overrides above but for ONE specific material's
        roughnessFactor, rather than `roughness` above which (when
        given) blanket-overrides EVERY material this model_path contains
        - use this instead when only one material in a multi-material
        level needs correcting (a material authored with a placeholder/
        wrong roughness, or one worth tuning in code without re-
        exporting the source file) while the rest should keep whatever
        they were actually authored with. Applied AFTER the blanket
        `roughness` above, so a material named here always wins over it
        even if both are given. Matched by the same material_name as
        alpha_mode_overrides (see its own docstring for exactly what
        that name is).

        base_alpha_overrides: optional {material_name: float in [0, 1]} -
        same shape/matching as roughness_overrides above, but for the
        material's own base_alpha factor (glTF baseColorFactor's alpha
        channel - see model_loader.py's _extract_material). By itself
        this does NOTHING VISIBLE for an OPAQUE material (see pbr_
        shader.py's main() - OPAQUE always outputs full alpha regardless
        of this factor, and Scene._render_scene never even enables
        GL_BLEND for the OPAQUE pass to begin with) - real transparency
        also needs alpha_mode_overrides to switch that same material to
        "BLEND" (see its own docstring), at which point this is what
        actually controls how see-through it reads: 1.0 fully opaque
        (the default - matches every material's behavior before this
        param existed), lower values progressively more transparent,
        0.0 fully invisible. A material NOT named here at all keeps
        whatever base_alpha its own source file was authored with.

        specular_strength_overrides: optional {material_name: float} -
        same shape/matching as roughness_overrides above, but for
        u_specular_strength (pbr_shader.py's FRAGMENT_SHADER_BODY -
        Source's own $phongboost equivalent: a direct multiplier on the
        specular highlight's intensity, independent of roughness/
        metallic, which only shape the highlight's SIZE/tint, not how
        bright it is). No add_static caller sets this at all by default
        (every material silently gets pbr_shader.py's own 1.0 fallback),
        which is fine for ordinary matte/semi-glossy props, but a
        near-mirror-smooth STATIC material (roughness close to 0, e.g.
        water) needs it explicitly boosted well above 1.0 to actually
        read as shiny: this shader has no Fresnel edge-brightening term
        (real water's characteristic grazing-angle glare has no
        equivalent here at all) and uses a physically-modest F0≈0.04
        dielectric base reflectance, so the specular contribution is
        also multiplied by the scene's own light_intensity - in a scene
        authored with a deliberately dim direct light (mainmap_scene.py
        uses 0.1, relying on ambient/baked lighting for its overall
        exposure instead), the resulting highlight at strength=1.0 comes
        out close to imperceptible even though every other factor
        (roughness=0, metallic=0) is completely correct - reading as
        "fully rough" despite nothing being wrong with the material data
        itself, purely because the highlight is too dim to ever notice.

        water_overrides: optional {material_name: {param: value, ...}} -
        a Source-water-recipe knob set for ONE specific material, bundled
        together (unlike the single-value overrides above) since these
        are naturally authored as a group and Source's own water VMTs
        (water_dx90 etc.) expose them the same way. Recognized keys, all
        optional within a material's own dict:
          "pan1_speed": (u, v) - UV units/second the first normal-map
            layer scrolls at. Source's own $bumptransform equivalent.
          "pan2_speed": (u, v) - same, for a SECOND, independently-
            panned sample of the SAME normal map, blended with the
            first (see pbr_shader.py's apply_normal_map) - Source's
            water shaders do exactly this (two bump layers at different
            speeds/directions) so a repeating ripple tile doesn't read
            as an obviously-scrolling grid. Both default to (0, 0) -
            i.e. no panning/animation at all - if this key or the whole
            water_overrides entry is omitted, matching every material's
            behavior before this feature existed exactly.
          "uv_scale": float - tiles BOTH layers' UVs by this factor,
            applied BEFORE uv2_scale below (which then still means
            "relative to layer 1's own tiling", not the raw mesh UVs) -
            a value > 1.0 tiles the texture MORE times across the
            surface, so the pattern reads SMALLER/denser; < 1.0 tiles it
            FEWER times, so the pattern reads BIGGER/more spread out
            (the inverse of what "scale" might suggest at a glance,
            since this scales UV coordinates, not the visual pattern
            size directly - want bigger ripples, use a SMALLER number
            here). Defaults to 1.0 - the mesh's own authored UV density,
            unmodified, matching every material's behavior before this
            key existed.
          "uv2_scale": float - tiles the SECOND layer's UVs by this
            factor relative to uv_scale/layer 1's own tiling (see above)
            - a non-1.0, non-integer value (e.g. 2.3) further breaks up
            the repeat pattern since the two layers' tiling no longer
            lines back up on a simple cycle. Defaults to 1.0 (same
            tiling as layer 1).
          "normal_scale": float - how strongly the normal map perturbs
            the lighting normal (glTF's own normalTexture.scale -
            multiplies the sampled tangent-space normal's XY before
            renormalizing, see pbr_shader.py's apply_normal_map) -
            higher means MORE pronounced/bumpier-looking ripples, lower
            means a subtler, closer-to-flat surface. Overrides whatever
            the source glTF material itself was authored with (this
            project's own water normal map is authored at 0.3) rather
            than requiring a re-export just to try a stronger look.
            Defaults to whatever the material's own file specifies
            (see model_loader.py's _extract_material) if this key is
            left out entirely.
          "reflection_mode": "cheap" (default) or "ssr" - which source
            main()'s own env_reflection block samples for this material:
            "cheap" is the plain skybox reflection every near-mirror-
            smooth material already gets (see specular_strength_
            overrides above); "ssr" ray-marches the actual rendered
            scene (Screen-Space Reflections - see Scene.enable_screen_
            space_reflections, which must be called on this scene for
            "ssr" to do anything; it silently falls back to "cheap"
            otherwise) for a real reflection of whatever's actually
            above the water that moves correctly with the camera -
            unlike an earlier mirrored-camera approach this project
            tried first, which only ever looked right from a narrow
            range of angles and visibly swam otherwise (see pbr_
            shader.py's ssr_reflect for why SSR doesn't have that
            problem: it traces the SAME camera's own view, not a
            separate one, so there's no second projection to line up).
        Only meaningful alongside a normal_texture the source material
        already has (see model_loader.py's _extract_material) - pan
        speeds/uv2_scale have nothing to animate without one, though
        reflection_mode works on any near-mirror-smooth material
        regardless.

        self_illum_overrides: optional {material_name: bool} - Source's
        own $selfillum: True reinterprets that ONE material's base color
        texture's own ALPHA channel as a self-illumination mask (see
        pbr_shader.py's u_has_self_illum/main() own self_illum block)
        instead of transparency, and adds the surface's own full-bright
        albedo back in as emissive wherever that mask is nonzero -
        exactly Source's "paint a glow mask into a texture's spare alpha
        channel" trick, rather than needing a whole separate emissive_
        texture (see model_loader.py's _extract_material) just for a
        mask. Only actually does anything for an OPAQUE material - the
        alpha channel is otherwise completely unused there (an OPAQUE
        fragment always outputs full alpha regardless - see pbr_
        shader.py's alpha_mode==0 handling), which is exactly what makes
        it safe to repurpose; a MASK/BLEND material's alpha is already
        spoken for (cutout/transparency) and setting this on one would
        just make its own transparency double as a (wrong) glow mask.
        Matched by the same material_name as alpha_mode_overrides.
        Setting this True also clears whatever flat emissiveFactor/
        emissiveTexture that material's own source file was authored
        with (model_loader.py's "emissive"/"has_emissive_texture") -
        self_illum is meant to BE that material's one emissive
        mechanism (same as Source itself, where $selfillum and a
        separate emission map aren't both set on one material), not an
        extra glow stacked on top of an existing one - most likely to
        actually matter for a material exported with some placeholder/
        wrong flat emissiveFactor (a re-export default, not deliberate
        authoring) that would otherwise wash out the whole surface
        uniformly alongside the real, masked self-illum this adds.

        double_sided_overrides: optional {material_name: bool} - forces
        whether ONE specific material back-face culls (False) or not
        (True), overriding whatever Scene._render_scene would otherwise
        have decided for it (the glTF's own doubleSided flag for an
        OPAQUE material - see model_loader.py's _build_mesh_data - or
        the unconditional double-sided rendering a MASK/BLEND material
        already gets regardless of this override, since a cutout/
        translucent material reading wrong lit from one side is the
        actual reason that rule exists at all). Exists because a
        source file's own doubleSided authoring isn't always
        deliberate: many DCC tools (Blender's glTF exporter included)
        default an ordinary material to doubleSided=true unless
        "Backface Culling" was explicitly enabled on it - a re-export
        can silently flip a whole level's worth of OPAQUE materials to
        double-sided at once with nobody having actually decided that,
        which reads as broken rendering (extra draw cost, and backface
        normals/lighting showing through where they shouldn't) far more
        often than it reads as intentional.

        ignore_source_double_sided: False (default) trusts the source
        glTF's own doubleSided flag for any OPAQUE material NOT named in
        double_sided_overrides, exactly as before this pair of params
        existed. True instead treats every OPAQUE material not
        explicitly named in double_sided_overrides as back-face culled,
        full stop, regardless of what the file itself says - the
        practical fix for the "many materials suddenly double-sided
        after a re-export, nobody meant that" case above: list ONLY the
        few materials that genuinely need double-sided rendering in
        double_sided_overrides, set this to True, and every other
        material culls normally no matter how the source file's own
        doubleSided flags happen to be set. MASK/BLEND materials are
        never affected either way - see double_sided_overrides' own
        comment for why.

        Returns a LIST of the object dicts actually created - one per
        distinct material model_path contains (see _load_objects_by_
        material), almost always length 1 for an ordinary single-
        material prop, more for a multi-material level; empty on load
        failure. No current caller here uses this return value."""
        models = self._load_objects_by_material(model_path)
        if not models:
            return []

        for model in models:
            if metallic is not None:
                model["metallic"] = metallic
            if roughness is not None:
                model["roughness"] = roughness
            if alpha_mode_overrides and model.get("material_name") in alpha_mode_overrides:
                model["alpha_mode"] = alpha_mode_overrides[model["material_name"]]
            if roughness_overrides and model.get("material_name") in roughness_overrides:
                model["roughness"] = float(roughness_overrides[model["material_name"]])
            if ssr_depth_overrides and model.get("material_name") in ssr_depth_overrides:
                model["ssr_depth"] = bool(ssr_depth_overrides[model["material_name"]])
            if base_alpha_overrides and model.get("material_name") in base_alpha_overrides:
                model["base_alpha"] = float(base_alpha_overrides[model["material_name"]])
            if specular_strength_overrides and model.get("material_name") in specular_strength_overrides:
                model["specular_strength"] = float(specular_strength_overrides[model["material_name"]])
            if self_illum_overrides and model.get("material_name") in self_illum_overrides:
                model["self_illum"] = bool(self_illum_overrides[model["material_name"]])
                if model["self_illum"]:
                    model["emissive"] = [0.0, 0.0, 0.0]
                    model["has_emissive_texture"] = 0
            if water_overrides and model.get("material_name") in water_overrides:
                params = water_overrides[model["material_name"]]
                if "pan1_speed" in params:
                    model["normal_pan1_speed"] = tuple(float(v) for v in params["pan1_speed"])
                if "pan2_speed" in params:
                    model["normal_pan2_speed"] = tuple(float(v) for v in params["pan2_speed"])
                if "uv_scale" in params:
                    model["normal_uv_scale"] = float(params["uv_scale"])
                if "uv2_scale" in params:
                    model["normal_uv2_scale"] = float(params["uv2_scale"])
                if "normal_scale" in params:
                    model["normal_scale"] = float(params["normal_scale"])
                if "reflection_mode" in params:
                    model["reflection_mode"] = params["reflection_mode"]
            if double_sided_overrides and model.get("material_name") in double_sided_overrides:
                model["double_sided"] = bool(double_sided_overrides[model["material_name"]])
            elif ignore_source_double_sided and model.get("alpha_mode") == "OPAQUE":
                # Only OPAQUE - a MASK/BLEND material already renders
                # double-sided unconditionally regardless of this flag
                # (see Scene._render_scene's own cull-face decision), so
                # forcing it False here would be silently meaningless for
                # those, not an actual behavior change worth applying.
                model["double_sided"] = False

            if transform is not None:
                model["transform"] = glm.mat4(transform)
            else:
                model["position"] = glm.vec3(position if position is not None else glm.vec3(0.0))
                model["rotation"] = glm.vec3(rotation if rotation is not None else glm.vec3(0.0))
                model["scale"] = glm.vec3(scale if scale is not None else glm.vec3(1.0))

            # Precomputed once, here, rather than every frame - see
            # _get_model_matrix's own comment on why this is safe ONLY
            # because static geometry is provably never moved by
            # anything else in the codebase after this point.
            model["_cached_model_matrix"] = self._get_model_matrix(model)

            self.static_objects.append(model)

        # New static geometry invalidates any cached point-light shadow
        # bakes, since they only cover static objects.
        self.mark_static_dirty()

        if collision:
            # Every group shares the exact same transform (they're
            # pieces of one glb positioned as a unit), so any one of them
            # gives _add_static_collision the right position/rotation/
            # scale to work from - model_path itself (not any group's own
            # geometry) is what actually drives the collision shape.
            self._add_static_collision(
                model_path, models[0], collision_shape, collision_mask,
                collision_exclude_local_bounds, physical_material,
                collision_overrides, collision_object_overrides,
            )

        return models

        return model

    def _add_static_collision(self, model_path, model, collision_shape, collision_mask,
                               exclude_local_bounds=None, physical_material=None,
                               collision_overrides=None, collision_object_overrides=None):
        pos, rot, scl = self._collision_transform_args(model)
        if collision_overrides and collision_object_overrides:
            print(
                f"[Scene] add_static({model_path!r}): both collision_overrides and "
                f"collision_object_overrides were given - using collision_object_overrides only "
                f"(see add_static's own docstring for why these can't be merged)."
            )
        if collision_shape == "mesh" and collision_object_overrides:
            # See add_static's own collision_object_overrides docstring -
            # a SEPARATE collider per OBJECT (glTF node) instead of one
            # blanket mesh for the whole model_path, so an individual
            # object can skip collision entirely or use its own
            # physical_material regardless of what material it shares
            # with other objects.
            self.physics.add_static_mesh_by_object(
                model_path, position=pos, rotation=rot, scale=scl, collision_mask=collision_mask,
                object_overrides=collision_object_overrides, default_material=physical_material,
                recalculate_shadows=self.recalculate_shadows,
            )
        elif collision_shape == "mesh" and collision_overrides:
            # See add_static's own collision_overrides docstring - same
            # idea, split by MATERIAL instead of by object.
            self.physics.add_static_mesh_by_material(
                model_path, position=pos, rotation=rot, scale=scl, collision_mask=collision_mask,
                material_overrides=collision_overrides, default_material=physical_material,
                recalculate_shadows=self.recalculate_shadows,
            )
        elif collision_shape == "mesh":
            # recalculate_shadows: same flag/policy Scene already uses for
            # the lightmap bake cache (bake_static_lighting) - reused here
            # for PhysicsWorld's own collision_shape_cache_io.py cache,
            # since this per-triangle Bullet mesh build turned out to be
            # an even bigger uncached load-time cost than the lightmap UV
            # generation that prompted adding that first cache (~13s vs
            # ~6s on mainmap.glb, confirmed by direct timing).
            self.physics.add_static_mesh(
                model_path, position=pos, rotation=rot, scale=scl, collision_mask=collision_mask,
                exclude_local_bounds=exclude_local_bounds, material=physical_material,
                recalculate_shadows=self.recalculate_shadows,
            )
        elif collision_shape == "box":
            if collision_overrides or collision_object_overrides:
                print(
                    f"[Scene] add_static({model_path!r}): collision_overrides/"
                    f"collision_object_overrides are ignored for collision_shape='box' (a single box "
                    f"already covers the whole model's bounds regardless of material/object - see "
                    f"add_static's own docstring)."
                )
            self.physics.add_static_box_from_bounds(
                model_path, position=pos, rotation=rot, scale=scl, collision_mask=collision_mask,
                material=physical_material,
            )
        else:
            raise ValueError(f"Unknown collision_shape {collision_shape!r} for add_static - use 'mesh' or 'box'.")

    def _collision_transform_args(self, obj):
        """Returns (position, rotation, scale) in the form PhysicsWorld's
        add_* methods expect, whether obj uses a decomposed position/
        rotation/scale or a single transform-matrix override."""
        if "transform" in obj:
            scale, rot_quat, translation = glm.vec3(), glm.quat(), glm.vec3()
            skew, persp = glm.vec3(), glm.vec4()
            glm.decompose(obj["transform"], scale, rot_quat, translation, skew, persp)
            return translation, glm.eulerAngles(rot_quat), scale
        return (
            obj.get("position", glm.vec3(0.0)),
            obj.get("rotation", glm.vec3(0.0)),
            obj.get("scale", glm.vec3(1.0)),
        )

    def mark_static_dirty(self):
        """No-op. Kept only so existing call sites like add_static() don't
        break. There's no runtime point-light shadow cache to invalidate
        anymore - point lights are always unshadowed in real time, and
        baked shadows are recomputed by explicitly calling
        bake_static_lighting() again, not by a dirty flag."""
        pass

    def _release_object_gl_resources(self, obj):
        for key in self._OBJECT_GL_KEYS:
            res = obj.get(key)
            if res is not None:
                res.release()

    def remove_static_object(self, obj):
        """Fully undoes one add_static-created object dict: releases every
        GL resource it owns (see _OBJECT_GL_KEYS - vao/vbos/ibo/textures,
        plus lightmap_texture if bake_static_lighting already ran over it)
        and removes it from self.static_objects. No generic equivalent
        existed anywhere in this file before this - Modules/Actors/
        actor_base.py's own destroy() is the first real caller, for an
        actor that needs to disappear mid-game (e.g. a gamemode-specific
        prop once the active mode is known not to be the one it belongs
        to - see cheesepile.py). Collision (if any) is a SEPARATE body the
        caller tracks itself (see PhysicsWorld.remove_body) - this only
        ever touches rendering state."""
        if obj in self.static_objects:
            self.static_objects.remove(obj)
        self._release_object_gl_resources(obj)
        self.mark_static_dirty()

    def _release_object(self, obj):
        for key in (
            "vao", "shadow_vao", "lightmap_vao", "lightmap_texture", "sun_lightmap_texture",
            "texture", "metallic_roughness_texture", "normal_texture", "emissive_texture", "_material_ubo",
            "_material_ubo_untinted", "tint_mask_texture",
        ):
            _release(obj.get(key))

    # Every GL-resource dict key either loader path (add_static/add_dynamic's
    # own _load_object/_load_objects_by_material, OR load_prop_groups/gibs -
    # see _release_object below) can leave on an object dict - the union of
    # both, since remove_static_object/remove_dynamic_object below need to
    # correctly release whichever of these actually got set, not just the
    # subset _release_object already happened to cover (it's missing vbo/
    # normal_vbo/color_vbo/uv_vbo/lightmap_uv_vbo/tangent_vbo/ibo entirely -
    # fine for ITS own callers if those buffers are tracked/shared
    # elsewhere, but not safe to assume for an actor's own object).
    _OBJECT_GL_KEYS = (
        "vao", "vbo", "normal_vbo", "color_vbo", "uv_vbo", "lightmap_uv_vbo",
        "tangent_vbo", "morph_position_vbo", "morph_normal_vbo",
        "ibo", "shadow_vao", "lightmap_vao", "texture",
        "metallic_roughness_texture", "normal_texture", "emissive_texture",
        "lightmap_texture", "sun_lightmap_texture", "_material_ubo",
        "_material_ubo_untinted", "tint_mask_texture",
    )
