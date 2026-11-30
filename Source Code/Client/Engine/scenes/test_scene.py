"""A small lit room of primitives, for checking the renderer end to end."""

import glm

from Engine.scene import Scene

from . import primitives
from .registry import SceneSetup, register_scene


class TestScene(Scene):
    def __init__(self, ctx):
        super().__init__(ctx, recalculate_shadows=False)
        self.light_dir = glm.normalize(glm.vec3(0.4, 1.0, 0.6))
        self.light_color = glm.vec3(1.0, 0.96, 0.9)
        self.light_intensity = 2.5
        self._build()

    def _build(self):
        floor = primitives.box("floor", (24.0, 0.2, 24.0), color=(0.55, 0.55, 0.58), roughness=0.85)
        self.add_static(floor, position=glm.vec3(0.0, -0.1, 0.0))

        pillar = primitives.cylinder("pillar", radius=0.35, height=3.0, color=(0.85, 0.82, 0.75))
        for x in (-6.0, 6.0):
            for z in (-6.0, 6.0):
                self.add_static(pillar, position=glm.vec3(x, 1.5, z))

        red_box = primitives.box("red_box", (1.4, 1.4, 1.4), color=(0.75, 0.12, 0.1), roughness=0.5)
        self.add_static(red_box, position=glm.vec3(-2.5, 0.7, 0.0), rotation=glm.radians(glm.vec3(0.0, 25.0, 0.0)))

        gold_ball = primitives.sphere("gold_ball", radius=0.8, color=(1.0, 0.77, 0.34), metallic=1.0, roughness=0.25)
        self.add_static(gold_ball, position=glm.vec3(0.0, 0.8, -1.0))

        blue_ring = primitives.torus("blue_ring", color=(0.15, 0.35, 0.85), metallic=0.1, roughness=0.3)
        self.add_static(blue_ring, position=glm.vec3(2.8, 0.95, 0.5), rotation=glm.radians(glm.vec3(70.0, 0.0, 20.0)))

        self.add_point_light(glm.vec3(0.0, 2.6, 2.5), color=(1.0, 0.55, 0.25), intensity=6.0, radius=9.0)


def make_test_scene(ctx):
    return SceneSetup(scene=TestScene(ctx), camera_position=(0.0, 2.2, 8.5), camera_pitch=-8.0)


register_scene("test", make_test_scene)
