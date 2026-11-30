"""Reads a camera start pose from a named marker node in a glTF (e.g. an empty called "CamDummy")."""

import math

import glm
import pygltflib


def _local_matrix(node):
    if node.matrix:
        return glm.mat4(*node.matrix)
    m = glm.translate(glm.mat4(1.0), glm.vec3(*(node.translation or (0, 0, 0))))
    if node.rotation:
        x, y, z, w = node.rotation
        m = m * glm.mat4_cast(glm.quat(w, x, y, z))
    return glm.scale(m, glm.vec3(*(node.scale or (1, 1, 1))))


def _world_matrix(gltf, index):
    parents = {c: i for i, n in enumerate(gltf.nodes) for c in (n.children or [])}
    chain = []
    while index is not None:
        chain.append(index)
        index = parents.get(index)
    world = glm.mat4(1.0)
    for i in reversed(chain):
        world = world * _local_matrix(gltf.nodes[i])
    return world


def extract_camera_marker(path, name="CamDummy"):
    """Returns (position, yaw_degrees, pitch_degrees) for the node called `name`, or None.

    The view direction is the node's local -Z if it is a real glTF camera; for an empty it is
    the local -Y, which is what Blender's "looks down -Z" camera convention becomes after the
    exporter's Y-up conversion (an empty rotated like a Blender camera looks the same way)."""
    gltf = pygltflib.GLTF2().load(path)
    for i, node in enumerate(gltf.nodes):
        if node.name == name:
            world = _world_matrix(gltf, i)
            local_forward = glm.vec3(0, 0, -1) if node.camera is not None else glm.vec3(0, -1, 0)
            f = glm.normalize(glm.vec3(world * glm.vec4(local_forward, 0.0)))
            pos = world[3]
            return ((pos.x, pos.y, pos.z),
                    math.degrees(math.atan2(f.z, f.x)),
                    math.degrees(math.asin(max(-1.0, min(1.0, f.y)))))
    return None
