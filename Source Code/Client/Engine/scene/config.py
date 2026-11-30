"""Runtime switches for the Scene renderer. Read as `config.NAME` so changes take effect immediately."""

from __future__ import annotations



# Temporary perf-comparison switch - set False to skip the real-time
# shadow pass entirely (_render_shadows never runs, and every
# bind_frame_uniforms call gets shadow_manager forced to None, so the
# fragment shader's own u_has_shadows reads as 0 too, which also
# zeroes calculate_movable_shadow's own result - see that function's
# own comment on why it reads the same u_has_shadows/u_shadow_maps as
# calculate_shadow now). Baked static lighting is unaffected either
# way - only the real-time cascades/sampling are skipped. Revert to
# True when done comparing.
ENABLE_SHADOWS = True


# Draws the opaque static/dynamic geometry depth-only first, so the expensive colour
# shader then runs only on the nearest surface at each pixel instead of on everything
# drawn over it (see Scene._render_early_z). Costs one extra cheap draw per object.
# OFF: measured on mainmap it cut the colour pass by ~0.25 ms but the pre-pass cost
# about the same, so the net FPS was flat to slightly worse (and depth ties resolve
# differently). Worth turning on for a scene with heavy overdraw or a costlier shader.
EARLY_Z_PREPASS = False


# Called at natural points while a scene loads/bakes (which blocks the main
# loop for 10+ seconds). app.py points it at the network manager so Steam
# callbacks - notably accepting a peer's P2P session request - keep running;
# unanswered for the whole load, the peer's connection attempt times out.
LOAD_PUMP = None
