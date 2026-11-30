"""Tuning constants shared by the Scene mixins."""

from __future__ import annotations



# Default crossfade time (seconds) between two animation clips on a
# skeletal object - see set_skeletal_animation/set_skeletal_upper_
# animation. Short enough that a state change (e.g. idle -> walk) still
# feels immediate, long enough to smooth over the pop a hard instant cut
# between two different clips would otherwise show.
_DEFAULT_ANIM_BLEND_DURATION = 0.25


# See Scene._render_viewmodels: fraction of the depth range a viewmodel is
# squeezed into (from the near end).
_VIEWMODEL_DEPTH_SCALE = 0.05


# The viewmodel's OWN near clip plane (see Scene._render_viewmodels), much
# closer than the main camera's own (camera.near, typically 0.1 - see
# Camera's own default) - built as a separate projection matrix rather than
# just lowering camera.near globally, since that would reduce depth-buffer
# precision for the whole WORLD for a problem that's only ever about the
# viewmodel. Needed now that a weapon can scope in (see WeaponsBase.
# has_scope/ViewModel.update's own scope_blend handling) and push its own
# geometry right up to (at full scope, exactly AT) the camera's origin -
# parts of the gun trailing behind the scope point would otherwise clip
# through camera.near's own 0.1m plane well before the scope animation
# even finishes.
_VIEWMODEL_NEAR = 0.01


# Mirrors pbr_shader.py's own (private) _ALPHA_MODE_TO_INT - kept as a
# separate constant here rather than importing that one, since it's a
# plain literal with no real shared-ownership concern, and reaching into
# another module's underscore-prefixed name for a 3-entry dict isn't
# worth the coupling. Used by _bind_shadow_alpha, called once per
# shadow-casting object per cascade - hoisted out of that method (which
# used to rebuild this same dict literal on every single call) as a
# small bonus cleanup alongside the _has_uniform fix in the same method.
_SHADOW_ALPHA_MODE_TO_INT = {"OPAQUE": 0, "MASK": 1, "BLEND": 2}


# See Scene.update: the shortest time between recomputations of a skeletal object's pose.
POSE_UPDATE_INTERVAL = 1.0 / 120.0


_POSE_INTERVALS = (POSE_UPDATE_INTERVAL, 1.0 / 100.0, 1.0 / 60.0, 1.0 / 30.0)   # every rate update() uses


# The offscreen SSR target's own multisample count - see _ssr_target_samples's own docstring
# for why this is a fixed constant (matching window.py's own GL_MULTISAMPLESAMPLES request)
# instead of read from the window's actual, negotiated pixel format.
_SSR_TARGET_SAMPLES = 2
