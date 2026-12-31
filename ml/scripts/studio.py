"""Portraits of the avatar with real light: rays bounce through every strand of hair (path tracing with Mitsuba 3, BSD licence).
Only for looking at the result in notebooks; the app draws with RealityKit. Points are in metres, y up, facing +z."""
from __future__ import annotations

import pickle
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


ROUND = 8                               # rays per pixel in one go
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


def _mesh(folder: Path, number: int, points, faces, colours, bsdf, places=None) -> dict:
    """Mitsuba reads meshes from a file. The colours arrive there as the attribute `vertex_color`."""
    corner = points[faces]
    face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    _, same = np.unique(points.round(6), axis=0, return_inverse=True)
    same = same.ravel()
    normals = np.zeros((same.max() + 1, 3))
    for k in range(3):
        np.add.at(normals, same[faces[:, k]], face)
    normals = (normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12))[same]
    names = "x y z nx ny nz r g b".split() + (["s", "t"] if places is not None else [])
    corners = np.zeros(len(faces), dtype=[("n", "u1"), ("i", "<i4", 3)])
    corners["n"], corners["i"] = 3, faces
    file = folder / f"part{number}.ply"
    with open(file, "wb") as out:
        head = f"ply\nformat binary_little_endian 1.0\nelement vertex {len(points)}\n" + "".join(f"property float {n}\n" for n in names)
        out.write((head + f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        out.write(np.hstack([points, normals, np.clip(colours, 0, 1)] + ([places] if places is not None else [])).astype("<f4").tobytes())
        out.write(corners.tobytes())
    return dict(type="ply", filename=str(file), bsdf=bsdf)


SKIN = dict(type="principled", base_color=dict(type="mesh_attribute", name="vertex_color"), roughness=0.48, specular=0.35)
def textured(mi, skin, cloth: bool = False, far: bool = False) -> dict:
    """The material for a head from `skin.paint`: colour, shine and pores from its texture."""
    def picture(values, raw):
        values = values if values.ndim == 3 else values[..., None]
        return dict(type="bitmap", bitmap=mi.Bitmap(values.astype(np.float16)), raw=raw, filter_type="bilinear", format="fp16")    # half the memory
    pixel, colour, rough, height = 0.00015, skin.colour, skin.rough, skin.height
    if far and min(colour.shape[:2]) > 2500:              # a whole body: nobody sees single pores, and it takes a quarter of the memory
        half = lambda v: (v[::2, ::2].astype(np.float32) + v[1::2, ::2] + v[::2, 1::2] + v[1::2, 1::2]) / 4
        pixel, colour, rough, height = 0.0003, half(colour), half(rough), half(height)
    down, right = np.gradient(height.astype(np.float32) / pixel)            # slopes, as a normal map
    way = np.dstack([-right, down, np.ones_like(down)])
    way /= np.linalg.norm(way, axis=2, keepdims=True)
    look = dict(specular=0.12, sheen=0.5, sheen_tint=0.6) if cloth else dict(specular=0.40)
    inner = dict(type="principled", base_color=picture(colour, True), roughness=picture(rough, True), **look)
    return dict(type="twosided", bsdf=dict(type="normalmap", normalmap=picture(way * 0.5 + 0.5, True), bsdf=inner))


def lean(parts: list) -> list:
    """The same parts with textures of half the size: enough for a picture of the whole body, and a quarter of the memory."""
    from dataclasses import replace
    def half(v):
        v = v[: v.shape[0] // 2 * 2, : v.shape[1] // 2 * 2]
        return ((v[::2, ::2].astype(np.float32) + v[1::2, ::2] + v[::2, 1::2] + v[1::2, 1::2]) / 4).astype(np.float16)
    return [(p, f, replace(c, colour=half(c.colour), rough=half(c.rough), height=half(c.height * 1e3) / 2e3), kind)
            if kind in ("textured", "fabric") else (p, f, c, kind) for p, f, c, kind in parts]


CLOTH = dict(type="principled", base_color=dict(type="mesh_attribute", name="vertex_color"), roughness=0.95, specular=0.1, sheen=0.6)
EYE = dict(type="principled", base_color=dict(type="mesh_attribute", name="vertex_color"), roughness=0.9, specular=0.02, clearcoat=0.5, clearcoat_gloss=0.995)
LASH = dict(type="diffuse", reflectance=dict(type="rgb", value=[0.01, 0.008, 0.007]))


def portrait(parts: list, strands: np.ndarray | None, degrees: float = 0, middle=(0.0, 1.53, 0.0), high: float = 0.42, size=(720, 900),
             rays: int = 64, melanin: float = 4.5, red: float = 0.25, thick: float = 0.00005, backdrop=(0.42, 0.42, 0.44),
             above: float = 1, ground: float = 0) -> Image.Image:
    """`parts`: tuples (points, faces, colours, kind) with kind skin, cloth, eye or lash;
    or (points, faces, what `skin.paint` returned, "textured"), or what `cloth.sheet` returned, "fabric". `melanin`: 0.3 blond, 1.3 brown,
    3 or more black; `red`: the reddish kind; `thick`: radius of the hairs in metres, one number or one per hair. `degrees` turns the camera around the head, `above` lifts it, also in degrees.
    `ground`: height of the floor; with shoes on that is a little below the feet."""
    folder = Path(tempfile.mkdtemp())
    job = dict(parts=parts, strands=strands, degrees=degrees, middle=middle, high=high, size=size, melanin=melanin, red=red, thick=thick, backdrop=backdrop, above=above, ground=ground)
    # Mitsuba itself crashes now and then on hair. So it works in a program of its own, a few rays at a time: a crash costs
    # one round instead of the whole notebook, and all memory comes back at the end.
    try:
        with open(folder / "job.pkl", "wb") as out:            # straight to the file: textures are too large to keep twice
            pickle.dump(job, out, protocol=5)
        rounds, crashes = max(1, round(rays / ROUND)), 0
        while len(done := sorted(folder.glob("round*.npy"))) < rounds:
            run = subprocess.run([sys.executable, __file__, str(folder), str(rounds), str(crashes)], capture_output=True, text=True)
            if run.returncode == 0:
                continue
            crashes = crashes + 1 if len(list(folder.glob("round*.npy"))) == len(done) else 1
            if run.returncode > 0 or crashes > 8:               # a mistake, not a crash
                raise RuntimeError(f"Mitsuba stopped ({run.returncode}):\n{run.stderr[-2000:]}")
        picture = np.mean([np.load(file) for file in done], axis=0)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    picture = np.clip(picture, 0, None)
    picture = picture * (1 + picture / 6.0) / (1 + picture)                 # like film: bright spots do not burn out
    return Image.fromarray((np.clip(picture * 1.25, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8))


def _render(folder: Path, rounds: int, crashes: int, parts, strands, degrees, middle, high, size, melanin, red, thick, backdrop, above, ground) -> None:
    """Runs in the program of its own. Every round is saved at once, with other random numbers after a crash."""
    mi = _load()
    kinds = dict(skin=SKIN, cloth=CLOTH, eye=EYE, lash=LASH)
    scene = dict(type="scene", integrator=dict(type="path", max_depth=24, rr_depth=12))
    for number, (points, faces, colours, kind) in enumerate(parts):
        parts[number] = None                                    # frees its texture as soon as Mitsuba has it
        if kind in ("textured", "fabric"):                              # then `colours` is what `skin.paint` returned
            scene[f"part{number}"] = _mesh(folder, number, points, faces, np.zeros_like(points), textured(mi, colours, kind == "fabric", high / size[1] > 0.0004), np.stack([colours.places[:, 0], 1 - colours.places[:, 1]], 1))
            continue
        bsdf = kinds[kind] if kind == "eye" else dict(type="twosided", bsdf=kinds[kind])
        scene[f"part{number}"] = _mesh(folder, number, points, faces, colours, bsdf)
    if strands is not None:
        n, dots = strands.shape[:2]
        # A B-spline does not reach its first and last point, so these are doubled.
        curve = np.concatenate([strands[:, :1], strands, strands[:, -1:]], 1)
        t = np.concatenate([[0], np.linspace(0, 1, dots), [1]])
        width = np.broadcast_to(thick, n)[:, None] * (1 - 0.65 * np.clip(t - 0.55, 0, 1) / 0.45)[None]
        table = np.concatenate([curve, width[..., None]], 2)
        file = folder / "hair.txt"
        with open(file, "w") as out:
            for piece in np.array_split(table, max(1, n // 4000)):
                out.write("\n\n".join("\n".join("%.6f %.6f %.6f %.7f" % tuple(p) for p in strand) for strand in piece) + "\n\n")
        scene["hair"] = dict(type="bsplinecurve", filename=str(file), bsdf=dict(
            type="hair", eumelanin=melanin, pheomelanin=red, longitudinal_roughness=0.20, azimuthal_roughness=0.30, scale_tilt=2.5))
    look = np.array(middle)
    room = max(1.0, high / 0.5)                               # a whole body needs a larger studio
    angle, far = np.radians(degrees), 1.25 * room
    T = mi.ScalarTransform4f
    around = lambda x, y, z: look + [np.cos(angle) * x + np.sin(angle) * z, y, -np.sin(angle) * x + np.cos(angle) * z]
    eye = around(0, np.sin(np.radians(above)) * far, np.cos(np.radians(above)) * far)
    scene["camera"] = dict(
        type="perspective", fov_axis="y", fov=float(np.degrees(2 * np.arctan(high / 2 / far))),
        to_world=T().look_at(origin=eye.tolist(), target=look.tolist(), up=[0, 1, 0]),
        film=dict(type="hdrfilm", width=size[0], height=size[1], rfilter=dict(type="gaussian"), pixel_format="rgb"),
        sampler=dict(type="independent", sample_count=ROUND))
    # The lights of a photo studio, which turn along with the camera: a large soft one, a weak one opposite, one from behind.
    for name, place, wide, strong in (("key", (-0.75, 0.75, 1.05), 0.45, 9.5), ("fill", (1.1, 0.1, 0.9), 0.55, 1.6), ("rim", (0.55, 0.9, -1.0), 0.30, 12.0)):
        scene[name] = dict(type="rectangle", to_world=T().look_at(origin=around(*(np.array(place) * room)).tolist(), target=look.tolist(), up=[0, 1, 0]) @ T().scale(wide * room),
                           emitter=dict(type="area", radiance=dict(type="rgb", value=[strong, strong * 0.97, strong * 0.93])))
    scene["room"] = dict(type="constant", radiance=dict(type="rgb", value=0.38))
    wall = around(0, 0, -1.6 * room)
    scene["wall"] = dict(type="rectangle", to_world=T().look_at(origin=wall.tolist(), target=eye.tolist(), up=[0, 1, 0]) @ T().scale(4 * room),
                         bsdf=dict(type="diffuse", reflectance=dict(type="rgb", value=list(backdrop))))
    if high > 1:                                            # and a floor to stand on
        scene["floor"] = dict(type="rectangle", to_world=T().translate([0, ground, 0]) @ T().rotate([1, 0, 0], -90) @ T().scale(20),
                              bsdf=dict(type="diffuse", reflectance=dict(type="rgb", value=list(backdrop))))
    scene = mi.load_dict(scene)
    for number in range(rounds):
        file = folder / f"round{number:03}.npy"
        if not file.exists():
            picture = np.array(mi.render(scene, spp=ROUND, seed=number + 1000 * crashes))[..., :3]
            np.save(folder / "unfinished.npy", picture.astype(np.float32))
            (folder / "unfinished.npy").rename(file)


if __name__ == "__main__":
    place = Path(sys.argv[1])
    _render(place, int(sys.argv[2]), int(sys.argv[3]), **pickle.load(open(place / "job.pkl", "rb")))
