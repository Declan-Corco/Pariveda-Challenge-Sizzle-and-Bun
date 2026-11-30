"""Procedural glTF primitives, so demo scenes need no art assets.

Each helper writes a small .glb into a cache folder (once) and returns its path,
ready for `Scene.add_static(path, ...)`.
"""

import math
import os

import numpy as np
import pygltflib
import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial

CACHE_DIR = os.path.join("Assets", "_generated")


def _export(name, mesh, color, metallic, roughness):
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, f"{name}.glb")
    if not os.path.exists(path):
        mesh.visual = trimesh.visual.TextureVisuals(
            material=PBRMaterial(
                baseColorFactor=[int(c * 255) for c in color] + [255],
                metallicFactor=metallic,
                roughnessFactor=roughness,
            )
        )
        mesh.export(path)
    return path


def box(name, size=(1.0, 1.0, 1.0), color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.7):
    return _export(name, trimesh.creation.box(extents=size), color, metallic, roughness)


def sphere(name, radius=0.5, color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.5):
    return _export(name, trimesh.creation.icosphere(subdivisions=3, radius=radius), color, metallic, roughness)


def cylinder(name, radius=0.3, height=2.0, color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.6):
    mesh = trimesh.creation.cylinder(radius=radius, height=height, sections=32)
    mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))   # axis Z -> Y
    return _export(name, mesh, color, metallic, roughness)


def torus(name, major=0.7, minor=0.25, color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.4):
    return _export(name, trimesh.creation.torus(major_radius=major, minor_radius=minor), color, metallic, roughness)


def textured_plane(name, image_path, width=1.0, height=1.0, repeat=(1.0, 1.0), roughness=1.0):
    """A flat quad facing +Z, centred on the origin, wearing the picture at `image_path` repeated `repeat`
    (across, down) times - model textures tile, so a seamless picture repeats without seams. Cached by `name`
    like the other primitives, so a new picture or repeat needs a new name."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, f"{name}.glb")
    if os.path.exists(path):
        return path
    w, h = width / 2.0, height / 2.0
    across, down = repeat
    mesh = trimesh.Trimesh(vertices=[[-w, -h, 0], [w, -h, 0], [w, h, 0], [-w, h, 0]], faces=[[0, 1, 2], [0, 2, 3]],
                           process=False)
    image = Image.open(image_path).convert("RGB")
    mesh.visual = trimesh.visual.TextureVisuals(
        uv=[[0.0, 0.0], [across, 0.0], [across, down], [0.0, down]],
        material=PBRMaterial(baseColorTexture=image, metallicFactor=0.0, roughnessFactor=roughness),
    )
    mesh.export(path)
    return path


def skinned_plane(name, width=1.0, height=1.0):
    """A flat quad facing +Z, centred on the origin, rigged to a single joint so Scene.add_skeletal can load it
    and Scene.attach_skeletal can glue it to another model's bone. Its material cuts out transparent texels
    (alpha mode MASK), so a texture with a see-through background shows only its drawn parts. Give it a picture
    with add_skeletal's texture_path, change it later with Scene.set_skeletal_texture."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, f"{name}.glb")
    if os.path.exists(path):
        return path

    w, h = width / 2.0, height / 2.0
    positions = np.array([[-w, -h, 0], [w, -h, 0], [w, h, 0], [-w, h, 0]], dtype="<f4")
    normals = np.array([[0, 0, 1]] * 4, dtype="<f4")
    uvs = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], dtype="<f4")           # glTF's v runs down the image
    joints = np.zeros((4, 4), dtype="u1")
    weights = np.array([[1, 0, 0, 0]] * 4, dtype="<f4")
    indices = np.array([0, 1, 2, 0, 2, 3], dtype="<u2")
    inverse_bind = np.eye(4, dtype="<f4")[None]

    arrays = [positions, normals, uvs, joints, weights, indices, inverse_bind]
    blob, views = b"", []
    for array in arrays:
        data = array.tobytes()
        views.append(pygltflib.BufferView(buffer=0, byteOffset=len(blob), byteLength=len(data)))
        blob += data + b"\x00" * (-len(data) % 4)

    def accessor(view, component, count, kind, **extra):
        return pygltflib.Accessor(bufferView=view, componentType=component, count=count, type=kind, **extra)

    accessors = [
        accessor(0, pygltflib.FLOAT, 4, pygltflib.VEC3, min=positions.min(axis=0).tolist(), max=positions.max(axis=0).tolist()),
        accessor(1, pygltflib.FLOAT, 4, pygltflib.VEC3),
        accessor(2, pygltflib.FLOAT, 4, pygltflib.VEC2),
        accessor(3, pygltflib.UNSIGNED_BYTE, 4, pygltflib.VEC4),
        accessor(4, pygltflib.FLOAT, 4, pygltflib.VEC4),
        accessor(5, pygltflib.UNSIGNED_SHORT, 6, pygltflib.SCALAR),
        accessor(6, pygltflib.FLOAT, 1, pygltflib.MAT4),
    ]
    attributes = pygltflib.Attributes(POSITION=0, NORMAL=1, TEXCOORD_0=2, JOINTS_0=3, WEIGHTS_0=4)
    gltf = pygltflib.GLTF2(
        scene=0,
        scenes=[pygltflib.Scene(nodes=[2])],
        nodes=[
            pygltflib.Node(name="Joint"),
            pygltflib.Node(name=name, mesh=0, skin=0),
            pygltflib.Node(name="Armature", children=[1, 0]),
        ],
        skins=[pygltflib.Skin(name="Armature", joints=[0], inverseBindMatrices=6)],
        meshes=[pygltflib.Mesh(name=name, primitives=[pygltflib.Primitive(attributes=attributes, indices=5, material=0)])],
        materials=[pygltflib.Material(
            name=name, alphaMode="MASK", alphaCutoff=0.5, doubleSided=False,
            pbrMetallicRoughness=pygltflib.PbrMetallicRoughness(baseColorFactor=[1, 1, 1, 1], metallicFactor=0.0, roughnessFactor=1.0),
        )],
        accessors=accessors,
        bufferViews=views,
        buffers=[pygltflib.Buffer(byteLength=len(blob))],
    )
    gltf.set_binary_blob(blob)
    gltf.save_binary(path)
    return path
