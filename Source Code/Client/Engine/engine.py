"""
Windowed renderer for the Frontend: window, scene, camera and render loop.

Not run directly - Client/app.py is the entry point and drives this module:

    python Client/app.py                        # 1920x1080 window, main menu over the restaurant scene
    python Client/app.py --no-menu --scene test --vsync
    python Client/app.py --frames 120 --screenshot out.png      # render, save, exit (smoke test)

Inputs are disabled for now (Esc or closing the window quits); pass --inputs to get
WASD + mouse to fly, F10 vsync and F11 fullscreen.

The application only wires the Frontend packages together; everything it shows
comes from a scene factory registered in `scenes/` (see scenes/registry.py).
"""

import argparse
import os
import sys
from dataclasses import dataclass
from typing import Optional

# `Engine` is imported as a package, so the project folder above it must be on sys.path;
# effects, scenes and ui are also imported directly, so Engine/ itself must be too.
# Asset paths ("Assets/...") are relative to the project folder.
ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(ENGINE_DIR)
# Built into a single EXE, everything (Assets too) is unpacked into one temporary folder while it runs
if getattr(sys, "frozen", False):
    PROJECT_DIR = sys._MEIPASS
sys.path.insert(0, PROJECT_DIR)
if ENGINE_DIR not in sys.path:
    sys.path.insert(1, ENGINE_DIR)
os.chdir(PROJECT_DIR)

import math  # noqa: E402

import pygame  # noqa: E402

from Engine.camera import Camera  # noqa: E402
from Engine.window import WindowManager  # noqa: E402

from effects import Animator, Glow, ScreenFade, play_intro  # noqa: E402

import scenes  # noqa: E402


@dataclass
class AppConfig:
    width: int = 1920
    height: int = 1080
    title: str = "Frontend"
    scene: str = "restaurant"
    fullscreen: bool = False
    vsync: bool = False
    msaa_samples: int = 2
    fov: float = 62.0                       # horizontal field of view in degrees, as Blender shows it
    glow: bool = True                       # soft bloom over the scene
    intro: bool = True                      # fade in from black + camera dolly on load
    menu: bool = True                       # Client/app.py shows the main menu over the scene, fading in with it
    inputs_enabled: bool = False            # False: no fly camera, mouse look or F10/F11 (Esc/close still quit)
    clear_color: tuple = (0.45, 0.58, 0.75)
    frames: Optional[int] = None            # exit after this many frames (None = run until closed)
    screenshot: Optional[str] = None        # save the last frame here when the run ends

    @classmethod
    def from_args(cls, argv=None):
        p = argparse.ArgumentParser(description="Frontend renderer demo")
        p.add_argument("--width", type=int, default=cls.width)
        p.add_argument("--height", type=int, default=cls.height)
        p.add_argument("--scene", default=cls.scene, choices=scenes.scene_names())
        p.add_argument("--fullscreen", action="store_true")
        p.add_argument("--vsync", action="store_true")
        p.add_argument("--no-glow", action="store_true", help="turn off the soft glow")
        p.add_argument("--no-intro", action="store_true", help="skip the fade-in and camera move")
        p.add_argument("--no-menu", action="store_true", help="skip the main menu and show just the scene")
        p.add_argument("--inputs", action="store_true", help="enable fly camera, mouse look and F10/F11")
        p.add_argument("--msaa", type=int, default=cls.msaa_samples, help="MSAA samples (0 disables)")
        p.add_argument("--frames", type=int, help="exit after N frames")
        p.add_argument("--screenshot", help="write the final frame to this PNG")
        a = p.parse_args(argv)
        return cls(width=a.width, height=a.height, scene=a.scene, fullscreen=a.fullscreen,
                   vsync=a.vsync, msaa_samples=a.msaa, inputs_enabled=a.inputs, intro=not a.no_intro, glow=not a.no_glow, menu=not a.no_menu, frames=a.frames, screenshot=a.screenshot)


class Application:
    def __init__(self, config: Optional[AppConfig] = None):
        config = config or AppConfig()
        self.config = config
        self.window = WindowManager(
            width=config.width, height=config.height, title=config.title,
            fullscreen=config.fullscreen, msaa_samples=config.msaa_samples,
            capture_mouse=config.inputs_enabled, hotkeys=config.inputs_enabled,
            vsync=int(config.vsync), icon_path=os.path.join("Assets", "icon", "icon.png"),
        )
        self.ctx = self.window.ctx
        aspect = self.window.width / self.window.height
        # Camera.fov is vertical; the configured value is horizontal (Blender's convention).
        vertical_fov = math.degrees(2 * math.atan(math.tan(math.radians(config.fov) / 2) / aspect))
        self.camera = Camera(fov=vertical_fov, aspect=aspect, far=200.0)
        self.animator = Animator()
        self.fade = ScreenFade(self.ctx)
        self.glow = Glow(self.ctx)
        self.glow.enabled = config.glow
        self.scene = None
        self.clear_color = config.clear_color
        self.load_scene(config.scene)
        self.ui = None                      # the active 2D screen (see set_ui); the backend owns it
        from ui import Toast
        self.toast = Toast(self.ctx)        # a short message over everything (see show_toast)

    # ------------------------------------------------------------ scenes
    def load_scene(self, name):
        """Replace the current scene with the one registered as `name`."""
        if self.scene is not None:
            self.scene.destroy()
        setup = scenes.get_scene(name)(self.ctx)
        self.scene = setup.scene
        self.clear_color = setup.clear_color or self.config.clear_color
        self.camera.position.x, self.camera.position.y, self.camera.position.z = setup.camera_position
        self.camera.yaw, self.camera.pitch = setup.camera_yaw, setup.camera_pitch
        self.camera.update_vectors()
        self.window.reset_frame_timer()
        if self.config.intro:
            play_intro(self.animator, self.camera, self.fade)

    def set_ui(self, ui):
        """Show `ui` over the scene (None removes it). A UI offers handle_event(event) -> bool,
        update(dt), draw(ctx, width, height) and release(); the previous one is released."""
        if self.ui is not None:
            self.ui.release()
        self.ui = ui

    def show_toast(self, text):
        """Pop up a short message near the bottom of the window, over whatever is showing."""
        self.toast.show(text)

    # -------------------------------------------------------------- loop
    def run(self):
        frame = 0
        try:
            running = True
            while running:
                running, dt = self.window.handle_events(
                    self.camera, event_filter=self.ui.handle_event if self.ui else None)
                if not running:
                    break
                self.update(dt)
                self.render()
                frame += 1
                if self.config.frames is not None and frame >= self.config.frames:
                    break
            if self.config.screenshot:
                self.save_screenshot(self.config.screenshot)
        finally:
            self.shutdown()

    def update(self, dt):
        if self.ui is not None:
            self.ui.update(dt)
        self.toast.update(dt)
        if self.config.inputs_enabled:
            self.camera.process_keyboard(pygame.key.get_pressed(), dt)
        self.animator.update(dt)
        self.scene.update(dt)
        self.scene.update_audio(self.camera)

    def render(self):
        self.ctx.screen.use()
        self.ctx.viewport = (0, 0, self.window.width, self.window.height)
        self.ctx.clear(*self.clear_color)
        self.scene.render(self.camera)
        self.scene.present()
        self.glow.apply(self.window.width, self.window.height)
        if self.ui is not None:
            self.ui.draw(self.ctx, self.window.width, self.window.height)
        self.toast.draw(self.ctx, self.window.width, self.window.height)
        self.fade.draw(self.ctx)
        self.window.flip()

    # ----------------------------------------------------------- helpers
    def save_screenshot(self, path):
        from PIL import Image
        w, h = self.window.width, self.window.height
        data = self.ctx.screen.read(viewport=(0, 0, w, h), components=3)
        Image.frombytes("RGB", (w, h), data).transpose(Image.FLIP_TOP_BOTTOM).save(path)
        print(f"[app] saved {path}")

    def shutdown(self):
        self.set_ui(None)
        self.toast.release()
        if self.scene is not None:
            self.scene.destroy()
            self.scene = None
        self.window.quit()

