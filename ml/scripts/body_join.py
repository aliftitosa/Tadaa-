"""Puts the scanned head on the avatar's body (F2). Used by `ml/notebooks/avatar/14_kepala_ke_badan.ipynb`.

Points are in metres in the space of the avatar: y up, facing +z, feet on y = 0. Colours are linear light.
"""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from PIL import Image
from scipy.spatial import cKDTree

SEAM_LOW, SEAM_HIGH = 1.364, 1.398      # the neck changes from body to scanned head in between
HEAD = 1.43                             # above this height the head moves as one


@dataclass
class Part:
    """One mesh with a colour per point, and how its points move for every body shape."""
    points: np.ndarray
    faces: np.ndarray
    colours: np.ndarray
    moves: dict[str, np.ndarray] = field(default_factory=dict)
    shine: bool = False                 # wet, like an eye
    source: np.ndarray | None = None    # which points of the original these are, after cutting

    def shaped(self, weights: dict[str, float]) -> np.ndarray:
        """The points with body shapes switched on, for example {"tinggi": 0.5}."""
        return self.points + sum((w * self.moves[name] for name, w in weights.items() if name in self.moves), np.zeros(3))


def read_usdz(path: Path) -> list[Part]:
    """Reads the avatar or a garment as the app has it."""
    from pxr import Usd, UsdGeom, UsdShade, UsdSkel

    stage = Usd.Stage.Open(str(path))
    parts = []
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        points = np.array(mesh.GetPointsAttr().Get(), dtype=float)
        faces = np.array(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        colour, texture = np.array([0.5, 0.5, 0.5]), None
        material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
        for child in Usd.PrimRange(material.GetPrim()):
            for item in UsdShade.Shader(child).GetInputs() if child.IsA(UsdShade.Shader) else []:
                if item.GetBaseName() == "diffuseColor" and item.Get() is not None:
                    colour = np.array(item.Get(), dtype=float)
                if item.GetBaseName() == "file":
                    with zipfile.ZipFile(path) as package:
                        texture = Image.open(io.BytesIO(package.read(item.Get().path))).convert("RGB")
        colours = np.tile(colour, (len(points), 1))
        if texture is not None:
            image = (np.asarray(texture).astype(float) / 255) ** 2.2
            uv = np.array(UsdGeom.PrimvarsAPI(prim).GetPrimvar("st").Get())
            rows, columns = image.shape[:2]
            colours = image[((1 - uv[:, 1]) * rows).astype(int).clip(0, rows - 1), (uv[:, 0] * columns).astype(int).clip(0, columns - 1)]
        moves = {}
        for child in prim.GetChildren():
            if child.IsA(UsdSkel.BlendShape):
                shape = UsdSkel.BlendShape(child)
                offsets = np.array(shape.GetOffsetsAttr().Get(), dtype=float).reshape(-1, 3)
                where = shape.GetPointIndicesAttr().Get()
                full = np.zeros_like(points)
                full[np.arange(len(points)) if not where else np.array(where)] = offsets
                moves[child.GetName()] = full
        parts.append(Part(points, faces, colours, moves))
    return parts


def save_parts(file: Path, **parts: Part) -> None:
    """Several parts with all their shapes in one file. The moves are kept in tenths of a millimetre or finer."""
    data = {}
    for name, part in parts.items():
        data |= {f"{name}/points": part.points, f"{name}/faces": part.faces, f"{name}/colours": part.colours.astype(np.float32),
                 f"{name}/shapes": np.array(list(part.moves)), f"{name}/moves": np.array([m * 1000 for m in part.moves.values()], np.float16)}
    np.savez_compressed(file, **data)


def load_parts(file: Path) -> dict[str, Part]:
    data = np.load(file)
    get = lambda name, what: data[f"{name}/{what}"]
    return {name: Part(get(name, "points"), get(name, "faces"), get(name, "colours").astype(float),
                       dict(zip(get(name, "shapes").tolist(), get(name, "moves").astype(float) / 1000)))
            for name in dict.fromkeys(key.split("/")[0] for key in data.files)}


def skin_colour(points: np.ndarray, colours: np.ndarray) -> np.ndarray:
    """The colour of the skin on the front and the sides of the scanned neck and cheeks."""
    light = colours @ [0.3, 0.59, 0.11]
    skin = (points[:, 1] < 1.50) & (points[:, 1] > 1.40) & (points[:, 2] > 0.02) & (colours[:, 0] > 1.7 * colours[:, 2])
    low, high = np.percentile(light[skin], [35, 75])
    return np.median(colours[skin & (light > low) & (light < high)], axis=0)


def brighten(colours: np.ndarray, skin: np.ndarray, wanted: float) -> float:
    """How many times brighter the photo has to be for the skin to reach `wanted` (0...1, as seen on screen)."""
    return wanted ** 2.2 / float(skin @ [0.3, 0.59, 0.11])


def white_balance(skin: np.ndarray, hue: float = 19.0, most: float = 0.18) -> np.ndarray:
    """Lamps and walls colour a photo. Skin of every shade, dark or light, has nearly the same hue, so it tells how much
    red, green and blue have to change. Returns the three factors; brightness stays."""
    def off(green):
        seen = (skin * [1, green, 1]) ** (1 / 2.2)
        low, high = seen.min(), seen.max()
        return 60 * (seen[1] - seen[2]) / max(high - low, 1e-6) - hue
    tries = np.linspace(1 - most, 1 + most, 73)
    factors = np.array([1, tries[np.argmin([abs(off(g)) for g in tries])], 1.0])
    return factors * (skin @ [0.3, 0.59, 0.11]) / ((skin * factors) @ [0.3, 0.59, 0.11])


def paint_body(body: Part, skin: np.ndarray) -> None:
    """Gives the body the colour of the scanned skin and keeps its own fine grain."""
    grain = body.colours @ [0.3, 0.59, 0.11]
    arms = (body.points[:, 1] > 0.9) & (body.points[:, 1] < 1.35)
    body.colours = (grain / np.median(grain[arms])).clip(0.3, 1.6)[:, None] * skin


def join(body: Part, points: np.ndarray, faces: np.ndarray, colours: np.ndarray) -> tuple[Part, Part]:
    """Cuts both at the neck and lets shape and colour of the head run into the body. Returns body and head."""
    middle = np.array([0.0, body.points[(np.abs(body.points[:, 1] - 1.39) < 0.01) & (np.abs(body.points[:, 0]) < 0.08), 2].mean()])
    reach = lambda p: np.hypot(p[:, 0] - middle[0], p[:, 2] - middle[1])

    tree = cKDTree(body.points)
    far, near = tree.query(points, k=4)
    share = 1 / np.maximum(far, 1e-5) ** 2
    share /= share.sum(1, keepdims=True)
    on_body = lambda values: np.einsum("nk,nkx->nx", share, values[near])

    # The neck of the head already is the neck of the avatar; only the last centimetres take over its exact shape and grain.
    blend = _step(points[:, 1], SEAM_LOW, SEAM_HIGH)[:, None]
    facing = _normals(body)
    away = np.einsum("nkx,nkx->nk", points[:, None] - body.points[near], facing[near])
    onto = points - np.einsum("nk,nk,nkx->nx", share, away, facing[near])           # straight onto the skin, no steps
    points = onto * (1 - blend) + points * blend
    colours = on_body(body.colours) * (1 - blend) + colours * blend

    # The edge between both is evened out, in pairs so that nothing gets thinner.
    spread = _links(faces, len(points))
    soft = (np.exp(-((points[:, 1] - SEAM_HIGH) / 0.02) ** 2) * _step(points[:, 1], SEAM_LOW, SEAM_LOW + 0.012))[:, None]
    for _ in range(60):
        points = points + 0.60 * soft * (spread @ points - points)
        points = points - 0.61 * soft * (spread @ points - points)

    keep = (points[:, 1] > SEAM_LOW - 0.004) & ((points[:, 1] > SEAM_HIGH) | (reach(points) < 0.085))
    head = _cut(Part(points, faces, colours), keep)

    # The head turns and grows as one; only the neck bends with the body.
    solid = body.points[:, 1] > HEAD
    tree = cKDTree(body.points)
    far, near = tree.query(head.points, k=4)
    share = 1 / np.maximum(far, 1e-5) ** 2
    share /= share.sum(1, keepdims=True)
    blend = _step(head.points[:, 1], SEAM_HIGH, HEAD)[:, None]
    spread = _links(head.faces, len(head.points))
    sides = np.sort(np.vstack([head.faces[:, [0, 1]], head.faces[:, [1, 2]], head.faces[:, [2, 0]]]), axis=1)
    sides, times = np.unique(sides, axis=0, return_counts=True)
    rim = np.unique(sides[times == 1])
    rim = rim[head.points[rim, 1] < SEAM_HIGH]
    free = np.clip(cKDTree(head.points[rim]).query(head.points)[0] / 0.022, 0, 1)[:, None]      # the edge stays on the body
    for name, move in body.moves.items():
        whole = _as_one(body.points[solid], move[solid], head.points)
        neck = np.einsum("nk,nkx->nx", share, move[near])
        for _ in range(60):                                      # the body has few points here; without this the skin gets dents
            neck = neck + free * (spread @ neck - neck)
        head.moves[name] = neck * (1 - blend) + whole * blend

    body = _cut(body, ~((body.points[:, 1] > SEAM_LOW + 0.012) & (reach(body.points) < 0.12)))
    return body, head


def _normals(part: Part) -> np.ndarray:
    """Which way the skin faces; points that were split for the texture count as one."""
    corner = part.points[part.faces]
    face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    _, same = np.unique(part.points.round(5), axis=0, return_inverse=True)
    same = same.ravel()
    normals = np.zeros((same.max() + 1, 3))
    for k in range(3):
        np.add.at(normals, same[part.faces[:, k]], face)
    return (normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12))[same]


def attach(body: Part, points: np.ndarray, faces: np.ndarray, colours: np.ndarray, shine: bool = False) -> Part:
    """Something that sits on the head, such as eyes or hair, and goes along with it for every body shape.
    `body` is the whole avatar, before `join`."""
    solid = body.points[:, 1] > HEAD
    moves = {name: _as_one(body.points[solid], move[solid], points) for name, move in body.moves.items()}
    return Part(points, faces, colours, moves, shine)


def carry(body: Part, points: np.ndarray, weights: dict[str, float]) -> np.ndarray:
    """Where points on the head go for one body shape. For hair, which has far too many points to keep every shape."""
    solid = body.points[:, 1] > HEAD
    for name, w in weights.items():
        if name in body.moves:
            points = points + w * _as_one(body.points[solid], body.moves[name][solid], points)
    return points


def _links(faces, count):
    a, b = faces[:, [0, 1, 2]].T.ravel(), faces[:, [1, 2, 0]].T.ravel()
    links = sp.coo_matrix((np.ones(len(a)), (a, b)), (count, count)).tocsr()
    links = links + links.T
    return sp.diags(1 / np.maximum(np.asarray(links.sum(1)).ravel(), 1)) @ links


def _cut(part: Part, keep: np.ndarray) -> Part:
    faces = part.faces[keep[part.faces].all(1)]
    used = np.unique(faces)
    number = np.full(len(part.points), -1)
    number[used] = np.arange(len(used))
    source = used if part.source is None else part.source[used]
    return Part(part.points[used], number[faces], part.colours[used], {k: m[used] for k, m in part.moves.items()}, part.shine, source)


def _as_one(points, move, where):
    """The move of `points`, simplified to turning, growing and shifting, applied to `where`."""
    a, b = points.mean(0), (points + move).mean(0)
    p, q = points - a, points + move - b
    u, s, vt = np.linalg.svd(p.T @ q)
    flip = np.array([1, 1, np.sign(np.linalg.det(u @ vt))])
    turn = u @ np.diag(flip) @ vt
    return (where - a) @ turn * ((s * flip).sum() / (p ** 2).sum()) + b - where


def _step(x, low, high):
    x = np.clip((x - low) / (high - low), 0, 1)
    return x * x * (3 - 2 * x)


def draw(parts: list[Part], degrees: float, weights: dict[str, float] | None = None, bottom: float = -0.04, top: float = 1.72,
         height: int = 1100) -> Image.Image:
    """A picture of everything together. `bottom` and `top` choose what is in view, in metres."""
    width, scale = int(height * 0.62), height / (top - bottom)
    angle = np.radians(degrees)
    c, s = np.cos(angle), np.sin(angle)
    turn = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    sun = np.array([-0.45, 0.45, 0.77])
    dots, paint = [], []
    for part in parts:
        points = part.shaped(weights or {}) @ turn
        corner = points[part.faces]
        face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
        _, same = np.unique(points.round(5), axis=0, return_inverse=True)
        same = same.ravel()
        normals = np.zeros((same.max() + 1, 3))
        for k in range(3):
            np.add.at(normals, same[part.faces[:, k]], face)
        normals = (normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12))[same]
        light = (0.55 + 0.55 * np.clip(normals @ sun, 0, 1))[:, None] * part.colours
        if part.shine:                                      # the window next to the camera, mirrored in the eye
            window = np.array([-0.10, 0.03, 0.99]) / np.linalg.norm([-0.10, 0.03, 0.99])
            light = light + np.clip(normals @ window, 0, 1)[:, None] ** 1500
        size = np.linalg.norm(corner[:, [1, 2, 0]] - corner, axis=2).max(1) * scale
        for steps in (2, 5, 12, 30, 70):                    # big triangles need more dots
            low = {2: 0, 5: 1.4, 12: 3.5, 30: 8.5, 70: 21}[steps]
            high = {2: 1.4, 5: 3.5, 12: 8.5, 30: 21, 70: np.inf}[steps]
            some = part.faces[(size >= low) & (size < high)]
            if len(some):
                grid = np.array([(i, j, steps - i - j) for i in range(steps + 1) for j in range(steps + 1 - i)]) / steps
                dots.append(np.einsum("dk,fkx->fdx", grid, points[some]).reshape(-1, 3).astype(np.float32))
                paint.append(np.einsum("dk,fkx->fdx", grid, light[some]).reshape(-1, 3).astype(np.float32))
    dots, paint = np.concatenate(dots), np.concatenate(paint)
    x = np.round(width / 2 + dots[:, 0] * scale).astype(int)
    y = np.round(height - (dots[:, 1] - bottom) * scale).astype(int)
    use = (x >= 0) & (x < width) & (y >= 0) & (y < height)
    x, y, z, paint = x[use], y[use], dots[use, 2], paint[use]
    order = np.argsort(z, kind="stable")
    picture = np.full((height, width, 3), 0.55)
    picture[y[order], x[order]] = paint[order]
    return Image.fromarray((np.clip(picture, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8))
