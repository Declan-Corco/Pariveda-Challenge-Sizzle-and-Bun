"""Draws pygame surfaces on screen as textured rectangles, composited on the GPU.

    quads = QuadRenderer(ctx)
    quads.begin(window_width, window_height, alpha)
    quads.draw(quads.cached("key", lambda: make_surface()), x, y)      # painted once, then reused
    quads.end()
"""

import moderngl
import pygame

_VERTEX = """
#version 330
uniform vec2 u_screen;      // window size in pixels
uniform vec4 u_rect;        // x, y, width, height of the quad in pixels (y down from the top)
out vec2 v_uv;
void main() {
    // A triangle strip of four vertices: (0,0) (1,0) (0,1) (1,1), no vertex buffer needed.
    vec2 corner = vec2(gl_VertexID & 1, (gl_VertexID >> 1) & 1);
    v_uv = corner;
    vec2 p = u_rect.xy + corner * u_rect.zw;
    gl_Position = vec4(p.x / u_screen.x * 2.0 - 1.0, 1.0 - p.y / u_screen.y * 2.0, 0.0, 1.0);
}
"""

_FRAGMENT = """
#version 330
uniform sampler2D u_tex;
uniform float u_alpha;
in vec2 v_uv;
out vec4 frag_color;
void main() {
    vec4 c = texture(u_tex, v_uv);
    frag_color = vec4(c.rgb, c.a * u_alpha);
}
"""


class QuadRenderer:
    def __init__(self, ctx):
        self.ctx = ctx
        self._program = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self._program["u_tex"].value = 0
        self._vao = ctx.vertex_array(self._program, [])
        self._textures = {}
        self._height = 0

    def upload(self, surface):
        """A new GPU texture from a pygame surface; the caller owns (and releases) it."""
        texture = self.ctx.texture(surface.get_size(), 4, pygame.image.tobytes(surface, "RGBA", False))
        texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        texture.repeat_x = texture.repeat_y = False
        return texture

    def cached(self, key, build):
        """The texture for `key`, uploading build() (a surface) the first time it is asked for."""
        if key not in self._textures:
            self._textures[key] = self.upload(build())
        return self._textures[key]

    def clear_cache(self):
        for texture in self._textures.values():
            texture.release()
        self._textures.clear()

    def begin(self, width, height, alpha=1.0):
        self._height = height
        self._program["u_alpha"].value = alpha
        self._program["u_screen"].value = (float(width), float(height))
        self.ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA

    def end(self):
        self.ctx.scissor = None
        self.ctx.disable(moderngl.BLEND)
        self.ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)

    def clip(self, rect=None):
        """Only draw inside `rect` (pygame Rect, y down from the top) until clip(None)."""
        self.ctx.scissor = None if rect is None else (rect.x, self._height - rect.bottom, rect.w, rect.h)

    def draw(self, texture, x, y, width=None, height=None):
        """Draw `texture` with its top-left at (x, y), at its own size unless width/height are given."""
        texture.use(0)
        w, h = texture.size
        self._program["u_rect"].value = (float(x), float(y), float(width or w), float(height or h))
        self._vao.render(moderngl.TRIANGLE_STRIP, vertices=4)

    def release(self):
        self.clear_cache()
        self._vao.release()
        self._program.release()
