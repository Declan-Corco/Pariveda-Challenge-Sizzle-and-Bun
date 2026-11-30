"""Name -> factory table for demo scenes."""

from dataclasses import dataclass


@dataclass
class SceneSetup:
    """What a scene factory hands back to the application."""
    scene: object                       # a Engine.scene.Scene
    camera_position: tuple = (0.0, 2.0, 8.0)
    camera_yaw: float = -90.0           # degrees; -90 looks down -Z
    camera_pitch: float = 0.0
    clear_color: tuple = None           # background; None keeps the app's default


_FACTORIES = {}


def register_scene(name, factory):
    """factory(ctx) -> SceneSetup"""
    _FACTORIES[name] = factory


def get_scene(name):
    try:
        return _FACTORIES[name]
    except KeyError:
        raise KeyError(f"unknown scene {name!r}; available: {', '.join(scene_names())}") from None


def scene_names():
    return sorted(_FACTORIES)
