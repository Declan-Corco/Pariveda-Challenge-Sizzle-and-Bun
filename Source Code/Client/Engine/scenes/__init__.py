"""Demo scenes, selectable by name with `python Client/app.py --scene <name>`.

A scene factory takes the GL context and returns a ready-to-render `Engine.scene.Scene`
plus the `Camera` pose to start from. Register your own with `register_scene`.
"""

from .registry import SceneSetup, get_scene, register_scene, scene_names
from . import test_scene, restaurant_scene  # noqa: F401  (register "test" and "restaurant")
