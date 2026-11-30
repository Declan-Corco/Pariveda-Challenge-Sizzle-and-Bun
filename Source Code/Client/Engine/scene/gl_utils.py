"""Small GL/loading helpers shared by the Scene mixins."""

from __future__ import annotations

import pygame

from . import config
from .constants import _SSR_TARGET_SAMPLES


def _release(resource):
    """Best-effort GL resource release - swallows errors since this is
    always called during cleanup/replacement, never on a hot path where
    a failure should be visible."""
    if resource is not None:
        try:
            resource.release()
        except Exception:
            pass


def _pump_load():
    if pygame.display.get_init():
        pygame.event.pump()      # keeps Windows treating the window as responsive
    if config.LOAD_PUMP is not None:
        try:
            config.LOAD_PUMP()
        except Exception:
            pass


def _ssr_target_samples(ctx):
    """The offscreen SSR target's sample count - window.py's own intended MSAA level
    (_SSR_TARGET_SAMPLES), clamped only by this GPU's real hardware limit (GL_MAX_SAMPLES,
    which doesn't change between launches on the same machine - deterministic).

    Deliberately NOT read from the window's own actual pixel format (an earlier version did,
    via pygame.display.gl_get_attribute(GL_MULTISAMPLESAMPLES)): window.py's own MSAA request
    can fail outright on some driver states and silently retries with MSAA disabled instead
    (see its own set_mode try/except) - a real, already-observed, launch-to-launch flip between
    two different pixel formats on the exact same hardware. Once SceneTarget is in use, the
    scene renders entirely into IT, not the window's own multisample buffer at all (the window
    is only ever a plain-colour blit destination now, via SceneTarget.present) - so inheriting
    that flip meant the offscreen target's own sample count (a real, measurable resolve/
    bandwidth cost every frame) was silently riding on a pixel-format negotiation that no
    longer has anything to do with what's actually being drawn, producing two genuinely
    different, reproducible performance levels from one launch to the next for no visible
    reason. A fixed value removes that: same hardware, same result, every time."""
    try:
        limit = int(ctx.info.get("GL_MAX_SAMPLES", _SSR_TARGET_SAMPLES))
    except Exception:
        limit = _SSR_TARGET_SAMPLES
    return max(0, min(_SSR_TARGET_SAMPLES, limit))
