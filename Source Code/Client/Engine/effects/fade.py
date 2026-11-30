"""Full-screen fade to/from a colour."""

import moderngl

from .animator import Timed
from .easing import ease_in_out

_VERTEX = """
#version 330
void main() {
    // One oversized triangle covering the screen, no vertex buffer needed.
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

_FRAGMENT = """
#version 330
uniform vec4 u_color;
out vec4 frag_color;
void main() { frag_color = u_color; }
"""


class ScreenFade:
    """A colour overlay with an adjustable opacity. Call draw(ctx) after the scene, last."""

    def __init__(self, ctx, color=(0.0, 0.0, 0.0), alpha=0.0):
        self.color = tuple(color)
        self.alpha = float(alpha)
        self._program = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self._vao = ctx.vertex_array(self._program, [])

    def draw(self, ctx):
        if self.alpha <= 0.0:
            return
        self._program["u_color"].value = (*self.color, min(self.alpha, 1.0))
        ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self._vao.render(moderngl.TRIANGLES, vertices=3)
        ctx.disable(moderngl.BLEND)
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)

    def release(self):
        self._vao.release()
        self._program.release()


class _FadeAnimation(Timed):
    def __init__(self, fade, start_alpha, end_alpha, duration, easing, delay):
        super().__init__(duration, easing, delay)
        self.fade, self.start_alpha, self.end_alpha = fade, start_alpha, end_alpha
        fade.alpha = start_alpha

    def apply(self, progress):
        self.fade.alpha = self.start_alpha + (self.end_alpha - self.start_alpha) * progress


def fade_from_black(fade, duration=1.5, easing=ease_in_out, delay=0.0):
    """Animation: fully opaque -> transparent."""
    return _FadeAnimation(fade, 1.0, 0.0, duration, easing, delay)


def fade_to_black(fade, duration=1.5, easing=ease_in_out, delay=0.0):
    """Animation: transparent -> fully opaque."""
    return _FadeAnimation(fade, 0.0, 1.0, duration, easing, delay)
