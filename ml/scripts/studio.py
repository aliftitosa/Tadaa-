"""Portraits of the avatar with real light: rays bounce through every strand of hair (path tracing with Mitsuba 3, BSD licence).
Only for looking at the result in notebooks; the app draws with RealityKit. Points are in metres, y up, facing +z."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


_ready = None


def _load():
    """Mitsuba with the fastest engine this computer has: the GPU of a Mac, else LLVM, else plain C++ (slow but always there)."""
    global _ready
    import mitsuba as mi
    if _ready is None:
        for name in ("metal_ad_rgb", "llvm_ad_rgb", "scalar_rgb"):
            if name in mi.variants():
                try:
                    mi.set_variant(name)
                    mi.load_dict(dict(type="sphere"))
                    _ready = name
                    break
                except Exception:
                    continue
    mi.set_variant(_ready)
    return mi


def _mesh(folder: Path, number: int, points, faces, colours, bsdf) -> dict:
    """Mitsuba reads meshes from a file. The colours arrive there as the attribute `vertex_color`."""
    corner = points[faces]
    face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    _, same = np.unique(points.round(6), axis=0, return_inverse=True)
    same = same.ravel()
    normals = np.zeros((same.max() + 1, 3))
    for k in range(3):
        np.add.at(normals, same[faces[:, k]], face)
    normals = (normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12))[same]
    names = "x y z nx ny nz r g b".split()
    corners = np.zeros(len(faces), dtype=[("n", "u1"), ("i", "<i4", 3)])
    corners["n"], corners["i"] = 3, faces
    file = folder / f"part{number}.ply"
    with open(file, "wb") as out:
        head = f"ply\nformat binary_little_endian 1.0\nelement vertex {len(points)}\n" + "".join(f"property float {n}\n" for n in names)
        out.write((head + f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        out.write(np.hstack([points, normals, np.clip(colours, 0, 1)]).astype("<f4").tobytes())
        out.write(corners.tobytes())
    return dict(type="ply", filename=str(file), bsdf=bsdf)


SKIN = dict(type="principled", base_color=dict(type="mesh_attribute", name="vertex_color"), roughness=0.48, specular=0.35)
CLOTH = dict(type="principled", base_color=dict(type="mesh_attribute", name="vertex_color"), roughness=0.95, specular=0.1, sheen=0.6)
EYE = dict(type="principled", base_color=dict(type="mesh_attribute", name="vertex_color"), roughness=0.5, specular=0.1, clearcoat=0.7, clearcoat_gloss=0.99)
LASH = dict(type="diffuse", reflectance=dict(type="rgb", value=[0.01, 0.008, 0.007]))


def portrait(parts: list, strands: np.ndarray | None, degrees: float = 0, middle=(0.0, 1.53, 0.0), high: float = 0.42, size=(720, 900),
             rays: int = 64, melanin: float = 4.5, red: float = 0.25, thick: float = 0.00005, backdrop=(0.42, 0.42, 0.44)) -> Image.Image:
    """`parts`: tuples (points, faces, colours, kind) with kind skin, cloth, eye or lash. `melanin`: 0.3 blond, 1.3 brown,
    3 or more black; `red`: the reddish kind. `degrees` turns the camera around the head."""
    mi = _load()
    folder = Path(tempfile.mkdtemp())
    kinds = dict(skin=SKIN, cloth=CLOTH, eye=EYE, lash=LASH)
    scene = dict(type="scene", integrator=dict(type="path", max_depth=24, rr_depth=12))
    for number, (points, faces, colours, kind) in enumerate(parts):
        bsdf = kinds[kind] if kind == "eye" else dict(type="twosided", bsdf=kinds[kind])
        scene[f"part{number}"] = _mesh(folder, number, points, faces, colours, bsdf)
    if strands is not None:
        n, dots = strands.shape[:2]
        # A B-spline does not reach its first and last point, so these are doubled.
        curve = np.concatenate([strands[:, :1], strands, strands[:, -1:]], 1)
        t = np.concatenate([[0], np.linspace(0, 1, dots), [1]])
        width = thick * (1 - 0.65 * np.clip(t - 0.55, 0, 1) / 0.45)
        table = np.concatenate([curve, np.broadcast_to(width[None, :, None], curve.shape[:2] + (1,))], 2)
        file = folder / "hair.txt"
        with open(file, "w") as out:
            for piece in np.array_split(table, max(1, n // 4000)):
                out.write("\n\n".join("\n".join("%.6f %.6f %.6f %.7f" % tuple(p) for p in strand) for strand in piece) + "\n\n")
        scene["hair"] = dict(type="bsplinecurve", filename=str(file), bsdf=dict(
            type="hair", eumelanin=melanin, pheomelanin=red, longitudinal_roughness=0.20, azimuthal_roughness=0.30, scale_tilt=2.5))
    look = np.array(middle)
    angle, far = np.radians(degrees), 1.25
    T = mi.ScalarTransform4f
    around = lambda x, y, z: look + [np.cos(angle) * x + np.sin(angle) * z, y, -np.sin(angle) * x + np.cos(angle) * z]
    eye = around(0, 0.02, far)
    scene["camera"] = dict(
        type="perspective", fov_axis="y", fov=float(np.degrees(2 * np.arctan(high / 2 / far))),
        to_world=T().look_at(origin=eye.tolist(), target=look.tolist(), up=[0, 1, 0]),
        film=dict(type="hdrfilm", width=size[0], height=size[1], rfilter=dict(type="gaussian"), pixel_format="rgb"),
        sampler=dict(type="independent", sample_count=rays))
    # The lights of a photo studio, which turn along with the camera: a large soft one, a weak one opposite, one from behind.
    for name, place, wide, strong in (("key", (-0.75, 0.75, 1.05), 0.45, 9.5), ("fill", (1.1, 0.1, 0.9), 0.55, 1.6), ("rim", (0.55, 0.9, -1.0), 0.30, 12.0)):
        scene[name] = dict(type="rectangle", to_world=T().look_at(origin=around(*place).tolist(), target=look.tolist(), up=[0, 1, 0]) @ T().scale(wide),
                           emitter=dict(type="area", radiance=dict(type="rgb", value=[strong, strong * 0.97, strong * 0.93])))
    scene["room"] = dict(type="constant", radiance=dict(type="rgb", value=0.38))
    wall = around(0, 0, -1.6)
    scene["wall"] = dict(type="rectangle", to_world=T().look_at(origin=wall.tolist(), target=eye.tolist(), up=[0, 1, 0]) @ T().scale(4),
                         bsdf=dict(type="diffuse", reflectance=dict(type="rgb", value=list(backdrop))))
    picture = np.array(mi.render(mi.load_dict(scene), spp=rays))[..., :3]
    shutil.rmtree(folder)
    picture = np.clip(picture, 0, None)
    picture = picture * (1 + picture / 6.0) / (1 + picture)                 # like film: bright spots do not burn out
    return Image.fromarray((np.clip(picture * 1.25, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8))
