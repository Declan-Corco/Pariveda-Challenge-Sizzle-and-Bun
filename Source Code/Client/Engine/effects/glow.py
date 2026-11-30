"""A soft glow over the whole picture (bloom), as a post-process.

    glow = Glow(ctx)
    ...draw the scene...
    glow.apply(window_width, window_height)      # before the UI and the fade

It copies the finished frame, keeps the parts brighter than `threshold`, blurs them at several
sizes (each level is half the size of the last, so later ones spread further) and adds the result
back on top, scaled by `strength`.
"""

import moderngl

_VERTEX = """
#version 330
out vec2 v_uv;
void main() {
    // One oversized triangle covering the target, no vertex buffer needed.
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

_BRIGHT = """
#version 330
uniform sampler2D u_tex;
uniform vec2 u_texel;        // size of one source texel
uniform float u_threshold;
uniform float u_knee;
in vec2 v_uv;
out vec4 frag_color;
void main() {
    // 4 bilinear taps = a 4x4 box, so shrinking the frame doesn't shimmer
    vec3 c = (texture(u_tex, v_uv + u_texel * vec2(-1.0, -1.0)).rgb + texture(u_tex, v_uv + u_texel * vec2(1.0, -1.0)).rgb
            + texture(u_tex, v_uv + u_texel * vec2(-1.0, 1.0)).rgb + texture(u_tex, v_uv + u_texel * vec2(1.0, 1.0)).rgb) * 0.25;
    float lum = max(c.r, max(c.g, c.b));
    float soft = clamp(lum - u_threshold + u_knee, 0.0, 2.0 * u_knee);
    soft = soft * soft / (4.0 * u_knee + 1e-4);
    float weight = max(soft, lum - u_threshold) / max(lum, 1e-4);
    frag_color = vec4(c * weight, 1.0);
}
"""

_DOWN = """
#version 330
uniform sampler2D u_tex;
uniform vec2 u_texel;
in vec2 v_uv;
out vec4 frag_color;
void main() {
    vec3 c = (texture(u_tex, v_uv + u_texel * vec2(-1.0, -1.0)).rgb + texture(u_tex, v_uv + u_texel * vec2(1.0, -1.0)).rgb
            + texture(u_tex, v_uv + u_texel * vec2(-1.0, 1.0)).rgb + texture(u_tex, v_uv + u_texel * vec2(1.0, 1.0)).rgb) * 0.25;
    frag_color = vec4(c, 1.0);
}
"""

_BLUR = """
#version 330
uniform sampler2D u_tex;
uniform vec2 u_step;         // one texel along the blur direction
in vec2 v_uv;
out vec4 frag_color;
void main() {
    // 9-tap gaussian from 5 bilinear taps
    vec3 c = texture(u_tex, v_uv).rgb * 0.2270270270;
    c += texture(u_tex, v_uv + u_step * 1.3846153846).rgb * 0.3162162162;
    c += texture(u_tex, v_uv - u_step * 1.3846153846).rgb * 0.3162162162;
    c += texture(u_tex, v_uv + u_step * 3.2307692308).rgb * 0.0702702703;
    c += texture(u_tex, v_uv - u_step * 3.2307692308).rgb * 0.0702702703;
    frag_color = vec4(c, 1.0);
}
"""

_ADD = """
#version 330
uniform sampler2D u_tex;
uniform float u_strength;
in vec2 v_uv;
out vec4 frag_color;
void main() {
    frag_color = vec4(texture(u_tex, v_uv).rgb * u_strength, 1.0);
}
"""


class _Level:
    """A pair of textures that take turns being blurred into, at one resolution."""

    def __init__(self, ctx, size):
        self.size = size
        self.textures = [ctx.texture(size, 4, dtype="f2") for _ in range(2)]
        for texture in self.textures:
            texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
            texture.repeat_x = texture.repeat_y = False
        self.fbos = [ctx.framebuffer(color_attachments=[t]) for t in self.textures]

    def release(self):
        for fbo in self.fbos:
            fbo.release()
        for texture in self.textures:
            texture.release()


class Glow:
    def __init__(self, ctx, threshold=0.6, knee=0.3, strength=0.38, levels=3, blur_passes=1):
        self.ctx = ctx
        self.threshold = threshold      # brightness (0-1) above which pixels start to glow
        self.knee = knee                # how softly the glow fades in around the threshold
        self.strength = strength        # how much glow is added back
        self.levels = levels            # blur sizes; each is half the resolution of the one before
        self.blur_passes = blur_passes  # horizontal+vertical blurs per level
        self.enabled = True
        self._programs = {name: ctx.program(vertex_shader=_VERTEX, fragment_shader=source)
                          for name, source in (("bright", _BRIGHT), ("down", _DOWN), ("blur", _BLUR), ("add", _ADD))}
        self._vao = {name: ctx.vertex_array(program, []) for name, program in self._programs.items()}
        self._size = None
        self._source = self._source_fbo = None
        self._levels = []

    def apply(self, width, height):
        """Add the glow to whatever is on the screen now."""
        if not self.enabled or self.strength <= 0.0:
            return
        if self._size != (width, height):
            self._allocate(width, height)
        ctx = self.ctx
        ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE | moderngl.BLEND)
        ctx.copy_framebuffer(self._source_fbo, ctx.screen)

        first = self._levels[0]
        self._pass("bright", self._source, first.fbos[0], first.size,
                   u_texel=(1.0 / width, 1.0 / height), u_threshold=self.threshold, u_knee=self.knee)
        for index, level in enumerate(self._levels):
            if index:
                previous = self._levels[index - 1]
                self._pass("down", previous.textures[0], level.fbos[0], level.size,
                           u_texel=(1.0 / previous.size[0], 1.0 / previous.size[1]))
            for _ in range(self.blur_passes):
                self._pass("blur", level.textures[0], level.fbos[1], level.size, u_step=(1.0 / level.size[0], 0.0))
                self._pass("blur", level.textures[1], level.fbos[0], level.size, u_step=(0.0, 1.0 / level.size[1]))

        ctx.screen.use()
        ctx.viewport = (0, 0, width, height)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        for level in self._levels:
            self._draw("add", level.textures[0], u_strength=self.strength / len(self._levels))
        ctx.disable(moderngl.BLEND)
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)

    def release(self):
        self._free()
        for vao in self._vao.values():
            vao.release()
        for program in self._programs.values():
            program.release()

    def _pass(self, name, source, target, size, **uniforms):
        target.use()
        self.ctx.viewport = (0, 0, *size)
        self._draw(name, source, **uniforms)

    def _draw(self, name, source, **uniforms):
        program = self._programs[name]
        source.use(0)
        program["u_tex"].value = 0
        for key, value in uniforms.items():
            program[key].value = value
        self._vao[name].render(moderngl.TRIANGLES, vertices=3)

    def _allocate(self, width, height):
        self._free()
        self._size = (width, height)
        self._source = self.ctx.texture((width, height), 4)
        self._source.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._source.repeat_x = self._source.repeat_y = False
        self._source_fbo = self.ctx.framebuffer(color_attachments=[self._source])
        self._levels = [_Level(self.ctx, (max(width >> (i + 1), 1), max(height >> (i + 1), 1)))
                        for i in range(self.levels)]

    def _free(self):
        for level in self._levels:
            level.release()
        self._levels = []
        if self._source is not None:
            self._source_fbo.release()
            self._source.release()
            self._source = self._source_fbo = None
        self._size = None
