import os
import sys
import time
import pygame
import moderngl

from .windows_icon import apply_window_icon, enable_dpi_awareness, set_app_id


def resource_path(relative_path):
    """Get absolute path to resource, works for dev and for PyInstaller"""
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


class WindowManager:
    def __init__(self, width=800, height=600, title="Frontend", fullscreen=True,
                 icon_path=None, capture_mouse=True, hotkeys=True, msaa_samples=2, vsync=0, app_id=None):
        """icon_path: optional PNG used as the window icon (skipped if None or missing).
        capture_mouse: hide + grab the cursor for mouse-look; False leaves it free.
        msaa_samples: requested MSAA level (0 disables); falls back to 0 if the driver refuses.
        hotkeys: enable the F10/F11 window hotkeys.
        app_id: optional Windows taskbar grouping id."""
        enable_dpi_awareness()
        if app_id:
            set_app_id(app_id)
        self.capture_mouse = capture_mouse
        self.hotkeys = hotkeys      # F10 vsync / F11 fullscreen (Esc and closing the window always quit)
        self.msaa_samples = msaa_samples
        pygame.init()
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(
            pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE
        )
        pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLEBUFFERS, 1 if msaa_samples else 0)
        # 2x rather than 4x - MSAA resolve cost is a real bandwidth tax
        # on the Arc iGPU this project targets (shared system memory,
        # no dedicated VRAM - see this file's own vsync comment below
        # for the same class of hardware-specific tradeoff). Dropping
        # to 2x roughly halves the resolve/edge-shading cost while
        # keeping most of the anti-aliasing benefit over no MSAA at
        # all - if edges still look acceptable, this is a cheap frame-
        # time win; raise back to 4 if the difference in quality isn't
        # worth it.
        pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLESAMPLES, msaa_samples)

        has_icon = bool(icon_path) and os.path.exists(icon_path)
        if has_icon:
            pygame.display.set_icon(pygame.image.load(icon_path))

        # Remembered so F11 (toggle_fullscreen) and a future windowed
        # switch have a sane size to fall back to, rather than whatever
        # the desktop resolution happened to be - toggle_fullscreen()
        # only flips the FULLSCREEN flag on the existing surface, it
        # doesn't resize, so this is the size that sticks once someone
        # toggles back out of fullscreen.
        self.windowed_width = width
        self.windowed_height = height
        self.title = title
        self.flags = pygame.OPENGL | pygame.DOUBLEBUF | pygame.RESIZABLE

        if fullscreen:
            # size (0, 0) with FULLSCREEN tells SDL to use the current
            # desktop resolution rather than a fixed one - the right
            # default for "launch fullscreen" since it matches whatever
            # display the game happens to start on instead of assuming
            # a specific resolution.
            self.width, self.height = 0, 0
            self.flags |= pygame.FULLSCREEN
        else:
            self.width, self.height = width, height

        # Off by default (F10 toggles it, see handle_events): on the
        # Intel Arc iGPU this was developed on, wglSwapBuffers with a
        # swap interval of 1 intermittently blocked for 50-165ms even
        # though a whole frame's CPU+GPU work is ~2-3ms - measured as
        # ~6% of frames over 33ms with vsync on (in fullscreen, borderless
        # and windowed alike, and unchanged by MSAA or extra GPU load),
        # vs ~0.01% with it off. It costs screen tearing instead, but
        # this scene renders at ~500fps uncapped so tears are very brief.
        self.vsync = vsync
        try:
            self.screen = pygame.display.set_mode(
                (self.width, self.height), self.flags, vsync=self.vsync
            )
        except pygame.error as e:
            # A GPU/driver that can't satisfy the requested MSAA sample
            # count for this pixel format is a well-known, genuinely
            # cross-vendor way for context creation to fail outright
            # instead of just silently downgrading - and with this
            # project's own --windows-console-mode=disable build (see
            # BuildCMD_Nuitka), an uncaught failure here has no console
            # to ever print to, so it reads as the whole window just
            # flashing and closing with no visible error at all (see
            # app.py's own _write_crash_log for the other half of
            # making that diagnosable). Retrying once with MSAA
            # disabled entirely costs nothing on hardware that didn't
            # need this fallback (this branch never runs there) and
            # turns a hard crash into "runs without anti-aliasing" on
            # hardware that does.
            print(f"[WindowManager] set_mode failed with MSAA requested ({e}) - retrying without it.")
            pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLEBUFFERS, 0)
            pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLESAMPLES, 0)
            self.screen = pygame.display.set_mode(
                (self.width, self.height), self.flags, vsync=self.vsync
            )
        # set_mode with (0, 0) resolves to the actual desktop resolution -
        # read it back so self.width/height (and anything computing
        # camera aspect from them) reflect reality, not the (0, 0) request.
        self.width, self.height = self.screen.get_size()
        pygame.display.set_caption(title)

        # pygame.display.set_icon() above is a cross-platform baseline
        # (and needs to run before set_mode() on some platforms), but
        # it only ever produces ONE Windows HICON that the OS then
        # scales down at every size it actually displays - low quality
        # scaling that's exactly why a sharp source image still looks
        # blurry once it's on screen (see _build_multires_ico's
        # docstring). On Windows, replace it with a real multi-
        # resolution .ico applied directly via WM_SETICON so the OS
        # never has to scale anything at all.
        if has_icon:
            apply_window_icon(icon_path, os.path.splitext(icon_path)[0] + ".ico")

        if capture_mouse:
            pygame.mouse.set_visible(False)
            pygame.event.set_grab(True)
            pygame.event.clear(pygame.MOUSEMOTION)
            pygame.mouse.get_rel()

        self.ctx = moderngl.create_context()
        self.clock = pygame.time.Clock()
        self._fps_display_timer = 0.0
        self._last_time = time.perf_counter()

    def reset_frame_timer(self):
        """Call this after any deliberate blocking stretch on the main
        thread that ISN'T normal frame work - a scene's blocking first-
        time construction (see app.py's get_or_load_scene/loading_
        screen.py) is the actual case this exists for. Without it, the
        NEXT handle_events() call computes dt as time-since-the-frame-
        BEFORE-loading-started, so a multi-second scene load would
        appear as a single multi-second dt on the very next frame -
        physics already clamps a huge dt on its own (see physics_
        world.py's own _PHYSICS_MAX_STEP_DT), but nothing else reading
        dt directly (animation blending, footstep timers, ...) does,
        so left alone this would show up as those systems jumping far
        ahead in one tick instead of a smooth continuation from "now"."""
        self._last_time = time.perf_counter()
        # Clicks made while loading would otherwise all land on whatever is under the mouse now.
        pygame.event.clear([pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEWHEEL])

    def toggle_vsync(self):
        self.vsync = 0 if self.vsync else 1
        self.screen = pygame.display.set_mode(
            (self.width, self.height), self.flags, vsync=self.vsync
        )

    def handle_events(self, camera, on_key_down=None, event_filter=None):
        """on_key_down: optional callback(pygame_key_constant), invoked
        for every KEYDOWN event this method sees (after its own internal
        handling below, which happens regardless - it always still
        toggles fullscreen/vsync/quits on its own reserved keys even if
        a caller is also watching for other ones). Lets a caller react
        to an edge-triggered key press (e.g. a mode toggle) without this
        generic window/input module needing to know anything about
        game-specific concepts like "third person mode" - it only ever
        hands back which key went down, callers decide what that means.
        Not called for QUIT/ESCAPE, since those already end the loop
        before reaching it.

        event_filter: optional callback(event) -> bool, offered every
        event except QUIT first; returning True marks it consumed and
        skips this method's own handling of it (the UI uses this to keep
        mouse motion from turning the camera while a menu has the cursor)."""
        now = time.perf_counter()
        dt = now - self._last_time
        self._last_time = now
        self.clock.tick()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False, dt
            if event_filter is not None and event_filter(event):
                continue
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False, dt
                elif event.key == pygame.K_F11 and self.hotkeys:
                    pygame.display.toggle_fullscreen()
                elif event.key == pygame.K_F10 and self.hotkeys:
                    self.toggle_vsync()
                if on_key_down is not None:
                    on_key_down(event.key)
            elif event.type == pygame.MOUSEMOTION:
                if camera is not None and self.capture_mouse:
                    camera.process_mouse(event.rel[0], event.rel[1])
            elif event.type == pygame.VIDEORESIZE:
                self.width, self.height = event.w, event.h
                self.screen = pygame.display.set_mode(
                    (self.width, self.height), self.flags, vsync=self.vsync
                )
                self.ctx.viewport = (0, 0, self.width, self.height)
                if camera is not None:
                    camera.aspect = self.width / self.height

        self._fps_display_timer += dt
        if self._fps_display_timer >= 0.5:
            self._fps_display_timer = 0.0
            vsync_label = "vsync on" if self.vsync else "vsync off (uncapped)"
            pygame.display.set_caption(
                f"{self.title} - {self.clock.get_fps():.0f} FPS - {vsync_label}"
            )
        return True, dt

    def flip(self):
        pygame.display.flip()

    def quit(self):
        pygame.quit()
