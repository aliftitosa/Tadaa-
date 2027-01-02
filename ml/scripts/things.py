"""Stiff things on the body (F9): shoes, glasses, a watch. Used by `ml/notebooks/avatar/26_scan_barang.ipynb`.

The phone scans them all around (Object Capture) and gives a 3D model in real metres, y up. They are not bent or resized:
a shoe that is too large has to look too large.
"""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import ConvexHull, Delaunay

import cloth
import skin


@dataclass
class Thing:
    parts: list                         # (points, triangles, skin.Skin) per material

    @property
    def points(self) -> np.ndarray:
        return np.vstack([p for p, _, _ in self.parts])

    def moved(self, change) -> "Thing":
        """`change`: points -> points. A mirrored thing gets its triangles turned, so it still faces outwards."""
        test = change(np.vstack([np.zeros(3), np.eye(3)]))
        flip = np.linalg.det(test[1:] - test[0]) < 0
        return Thing([(change(p), f[:, ::-1] if flip else f, s) for p, f, s in self.parts])

    def drawn(self) -> list:
        """For `studio.portrait`."""
        return [(p, f, s, "textured") for p, f, s in self.parts]


def load(path: Path, long: float | None = None) -> Thing:
    """A .usdz from the phone, or a .glb from elsewhere. `long`: its real largest size in metres, if the file does not know."""
    path = Path(path)
    parts = _usdz(path) if path.suffix == ".usdz" else _glb(path)
    everything = np.vstack([p[0] for p in parts])
    low, high = everything.min(0), everything.max(0)
    size = long / (high - low).max() if long else 1.0
    middle = np.array([(low[0] + high[0]) / 2, low[1], (low[2] + high[2]) / 2])
    return Thing([((p - middle) * size, f, _look(p, uv, picture, colour, rough)) for p, f, uv, picture, colour, rough in parts])


def _look(points, uv, picture, colour, rough) -> skin.Skin:
    if picture is None:
        light, uv = np.tile(np.array(colour, np.float32), (8, 8, 1)), np.full((len(points), 2), 0.5)
    else:
        light = ((np.asarray(picture.convert("RGB")).astype(np.float32) / 255) ** 2.2) * np.array(colour, np.float32)
    flat = np.zeros(light.shape[:2], np.float32)
    return skin.Skin(points, None, uv, light.astype(np.float16), flat + rough, flat, np.arange(len(points)), np.array(colour))


def _glb(path: Path) -> list:
    """Enough of glTF for a plain model: meshes with their places in the scene, colour and one texture."""
    import json
    raw = Path(path).read_bytes()
    size = int.from_bytes(raw[12:16], "little")
    tree, data = json.loads(raw[20: 20 + size]), raw[28 + size:]

    def values(number):
        a = tree["accessors"][number]
        view = tree["bufferViews"][a["bufferView"]]
        kind = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
        wide = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        step = view.get("byteStride") or np.dtype(kind).itemsize * wide
        start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        rows = np.lib.stride_tricks.as_strided(np.frombuffer(data, "u1", offset=start), (a["count"], np.dtype(kind).itemsize * wide), (step, 1))
        result = np.frombuffer(rows.tobytes(), kind).reshape(a["count"], wide)
        return result / np.iinfo(kind).max if a.get("normalized") else result

    def matrix(node):
        if "matrix" in node:
            return np.array(node["matrix"], float).reshape(4, 4).T
        x, y, z, w = node.get("rotation", (0, 0, 0, 1))
        turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = turn * node.get("scale", (1, 1, 1)), node.get("translation", (0, 0, 0))
        return m

    result = []

    def visit(number, above):
        node = tree["nodes"][number]
        place = above @ matrix(node)
        for part in tree["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
            material = tree["materials"][part["material"]] if "material" in part else {}
            look = material.get("pbrMetallicRoughness", {})
            if "KHR_materials_transmission" in material.get("extensions", {}) and "baseColorTexture" not in look and "baseColorFactor" not in look:
                continue                                        # clear glass
            points = values(part["attributes"]["POSITION"]) @ place[:3, :3].T + place[:3, 3]
            faces = values(part["indices"]).reshape(-1, 3).astype(int) if "indices" in part else np.arange(len(points)).reshape(-1, 3)
            uv, picture = np.zeros((len(points), 2)), None
            if "baseColorTexture" in look and "TEXCOORD_0" in part["attributes"]:
                texture = tree["textures"][look["baseColorTexture"]["index"]]
                view = tree["bufferViews"][tree["images"][texture["source"]]["bufferView"]]
                picture = Image.open(io.BytesIO(data[view.get("byteOffset", 0): view.get("byteOffset", 0) + view["byteLength"]])).convert("RGB")
                uv = values(part["attributes"]["TEXCOORD_0"]) * [1, -1] % 1.0                # glTF counts from the top
            result.append((points, faces, uv, picture, np.array(look.get("baseColorFactor", (1, 1, 1))[:3], float), max(0.15, look.get("roughnessFactor", 1.0))))
        for child in node.get("children", []):
            visit(child, place)
    for root in tree["scenes"][tree.get("scene", 0)]["nodes"]:
        visit(root, np.eye(4))
    return result


def _usdz(path: Path) -> list:
    from pxr import Usd, UsdGeom, UsdShade
    stage = Usd.Stage.Open(str(path))
    unit = UsdGeom.GetStageMetersPerUnit(stage)
    upright = UsdGeom.GetStageUpAxis(stage) == "Y"
    result = []
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        matrix = np.array(UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(0))
        points = np.array(mesh.GetPointsAttr().Get(), float)
        points = (np.column_stack([points, np.ones(len(points))]) @ matrix)[:, :3] * unit
        if not upright:
            points = points[:, [0, 2, 1]] * [1, 1, -1]
        counts, index = np.array(mesh.GetFaceVertexCountsAttr().Get()), np.array(mesh.GetFaceVertexIndicesAttr().Get())
        starts = np.r_[0, np.cumsum(counts)[:-1]]
        corner = np.vstack([np.column_stack([starts[counts > k + 2], starts[counts > k + 2] + k + 1, starts[counts > k + 2] + k + 2]) for k in range(counts.max() - 2)])
        colour, picture = np.full(3, 0.5), None
        material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
        shaders = [UsdShade.Shader(c) for c in Usd.PrimRange(material.GetPrim()) if c.IsA(UsdShade.Shader)] if material else []
        for shader in shaders:
            seen = shader.GetInput("diffuseColor")
            if not seen:
                continue
            if seen.HasConnectedSource():
                file = UsdShade.Shader(seen.GetConnectedSources()[0][0].source.GetPrim()).GetInput("file").Get()
                with zipfile.ZipFile(path) as package:
                    name = next(n for n in package.namelist() if Path(n).name == Path(file.path).name)
                    picture, colour = Image.open(io.BytesIO(package.read(name))).convert("RGB"), np.ones(3)
            elif seen.Get() is not None:
                colour = np.array(seen.Get(), float)
        primvar = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
        uv = np.array(primvar.ComputeFlattened()) if primvar and primvar.HasValue() else np.zeros((len(index), 2))
        if len(uv) == len(points):
            uv = uv[index]
        # A point on a seam of the texture needs to be there twice.
        key, back = np.unique(np.column_stack([index, (uv * 1e5).round()]), axis=0, return_index=True)[1], None
        _, back = np.unique(np.column_stack([index, (uv * 1e5).round()]), axis=0, return_inverse=True)
        result.append((points[index[key]], back.ravel()[corner], uv[key], picture, colour, 0.6))
    return result


# ---------------------------------------------------------------- shoes

@dataclass
class Shoes:
    pair: dict                          # "l", "r" -> Thing on its foot
    sole: float                         # how much higher one stands, metres
    foot: float                         # length of the foot
    inside: float                       # room the shoe has for it, roughly

    def word(self) -> str:
        room = 100 * (self.inside - self.foot)
        return "kesempitan" if room < 0.2 else "pas" if room < 1.8 else "agak kebesaran" if room < 3 else "kebesaran"

    def hides(self, points: np.ndarray, faces: np.ndarray) -> np.ndarray:
        """Which triangles of the skin are left to draw: a foot inside a shoe is not."""
        inside = np.zeros(len(points), bool)
        for thing in self.pair.values():
            p = thing.points
            near = ((points > p.min(0)) & (points < p.max(0))).all(1)
            inside[near] |= Delaunay(p[ConvexHull(p).vertices]).find_simplex(points[near]) >= 0
            # A foot that is wider than the shoe gives way in reality; here it may not come through the side.
            beside = ((points[:, [0, 2]] > p[:, [0, 2]].min(0) - 0.03) & (points[:, [0, 2]] < p[:, [0, 2]].max(0) + 0.03)).all(1)
            inside |= beside & (points[:, 1] < 0.72 * p[:, 1].max())
        return ~inside[faces].all(1)

    def shapes(self, g: cloth.Garment, who: cloth.Wearer) -> list:
        """What trouser legs fall on: the shoes, without their openings."""
        result = []
        for s in self.pair:
            points, faces = self.felt(s)
            result.append(cloth.Shape(faces, [points] * 2, [(g.on(f"depan_{s}", f"belakang_{s}"), np.ones(len(points), bool))]))
        return result

    def felt(self, side: str) -> tuple[np.ndarray, np.ndarray]:
        """Points and triangles of one shoe as cloth feels it."""
        points = self.pair[side].points
        hull = ConvexHull(points)
        faces, middle = hull.simplices.copy(), points[hull.vertices].mean(0)
        a, b, c = (points[faces[:, k]] for k in range(3))
        inwards = (np.cross(b - a, c - a) * ((a + b + c) / 3 - middle)).sum(1) < 0
        faces[inwards] = faces[inwards][:, ::-1]
        for _ in range(12):                                 # long triangles are halved until cloth feels a smooth surface
            ends = points[np.roll(faces, -1, axis=1)] - points[faces]
            long = np.linalg.norm(ends, axis=2)
            split = long.max(1) > 0.014
            if not split.any():
                break
            at = long.argmax(1)[split]
            f, row = faces[split], np.arange(split.sum())
            p, q, r = f[row, at], f[row, (at + 1) % 3], f[row, (at + 2) % 3]
            side, new = np.unique(np.sort(np.column_stack([p, q]), axis=1), axis=0, return_inverse=True)
            new = len(points) + new.ravel()
            points = np.vstack([points, points[side].mean(1)])
            faces = np.vstack([faces[~split], np.column_stack([p, new, r]), np.column_stack([new, q, r])])
        used, faces = np.unique(faces, return_inverse=True)
        points, faces = points[used], faces.reshape(-1, 3)
        return points, faces


def wear_shoes(shoe: Thing, who: cloth.Wearer, side: str = "r") -> Shoes:
    """One scanned shoe is enough: the other one is its mirror image. `side`: which one was scanned."""
    points = shoe.points
    flat = points[:, [0, 2]]
    way = np.linalg.svd(flat - flat.mean(0), full_matrices=False)[2][0]                     # the long side
    along = (flat - flat.mean(0)) @ way
    ends = [points[along < np.quantile(along, 0.12), 1].max(), points[along > np.quantile(along, 0.88), 1].max()]
    way = way if ends[1] < ends[0] else -way                    # the toe is the low end
    long = np.ptp((flat @ way))
    # The insole: the lowest surfaces that look up, inside, along the middle.
    normal = np.cross(*(np.vstack([p[f[:, k]] - p[f[:, 0]] for p, f, _ in shoe.parts]) for k in (1, 2)))
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    middle = np.vstack([p[f].mean(1) for p, f, _ in shoe.parts])
    m = middle[:, [0, 2]] - flat.mean(0)
    inner = (np.abs(normal[:, 1]) > 0.8) & (np.abs(m @ way + 0.12 * long) < 0.15 * long) & (np.abs(m @ [-way[1], way[0]]) < 0.018) & (middle[:, 1] > 0.006)
    sole = float(np.clip(np.quantile(middle[inner, 1], 0.08) if inner.sum() > 5 else 0.028, 0.008, 0.06))
    skin_, pair, feet = who.poses[-1], {}, []
    for s in "lr":
        foot = skin_[(who.share[f"leg_{s}"] > 0.5) & (skin_[:, 1] < 0.10)]
        ground = foot[foot[:, 1] < 0.05][:, [0, 2]]
        axis = np.linalg.svd(ground - ground.mean(0), full_matrices=False)[2][0]
        axis = axis * np.sign(axis[1])                          # toes forward
        reach = ground @ axis
        feet.append(np.ptp(reach))
        across = np.array([axis[1], -axis[0]])
        centre = axis * (reach.min() + reach.max()) / 2 + across * ((ground @ across).min() + (ground @ across).max()) / 2
        mirror = 1 if s == side else -1
        side_way = np.array([way[1], -way[0]]) * mirror
        box = [(flat @ way).min() + long / 2, ((flat @ side_way).min() + (flat @ side_way).max()) / 2]

        def put(p, axis=axis, across=across, centre=centre, side_way=side_way, box=box):
            a, b = p[:, [0, 2]] @ way - box[0], p[:, [0, 2]] @ side_way - box[1]
            spot = centre + a[:, None] * axis + b[:, None] * across
            return np.column_stack([spot[:, 0], p[:, 1] - sole, spot[:, 1]])
        pair[s] = shoe.moved(put)
    return Shoes(pair, sole, float(np.mean(feet)), float(long - 0.022))                    # walls and toe cap take about 2 cm


# ---------------------------------------------------------------- glasses and watch

def wear_glasses(glasses: Thing, head_skin: np.ndarray, eyes: list[np.ndarray], low: float = 0.003) -> Thing:
    """On the bridge of the nose, `low` metres below the middle of the eyes. The front of the glasses looks towards +z."""
    left, right = (e.mean(0) for e in eyes)
    x = (left - right) / np.linalg.norm(left - right) * np.sign((left - right)[0])
    z = np.cross(x, [0, 1.0, 0])
    z /= np.linalg.norm(z)
    y = np.cross(z, x)
    middle = (left + right) / 2
    p = glasses.points
    front = p[p[:, 2] > p[:, 2].max() - 0.02]
    centre = np.array([(p[:, 0].min() + p[:, 0].max()) / 2, (front[:, 1].min() + front[:, 1].max()) / 2, 0])
    local = (head_skin - middle) @ np.column_stack([x, y, z])
    bridge = p[(np.abs(p[:, 0] - centre[0]) < 0.004) & (p[:, 2] > p[:, 2].max() - 0.03)]
    height = bridge[:, 1].mean() - centre[1] - low
    nose = local[(np.abs(local[:, 0]) < 0.005) & (np.abs(local[:, 1] - height) < 0.005)][:, 2].max()
    deep = nose + 0.0015 - bridge[:, 2].min()
    # The eyes and lashes also need room behind the lenses.
    eye = local[(np.abs(np.abs(local[:, 0]) - 0.032) < 0.014) & (np.abs(local[:, 1]) < 0.012)][:, 2].max()
    deep = max(deep, eye + 0.006 - np.median(front[:, 2]))
    turn = np.column_stack([x, y, z])
    return glasses.moved(lambda q: middle + (q - centre + [0, -low, deep]) @ turn.T)


def wear_watch(watch: Thing, who: cloth.Wearer, side: str = "l", high: float = 0.018) -> Thing:
    """Around the wrist, the face on the back of the hand. In the file the face looks towards +z and the strap goes around x."""
    names = who.share[f"arm_{side}"]
    pose, first = who.poses[-1], who.poses[0]
    # Where the wrist is in the last pose: the skin around the joint in the first one.
    a, b = who.joints[f"{side}_wrist"], who.joints[f"{side}_lowarm"]
    way = (b - a) / np.linalg.norm(b - a)
    along = (first - a) @ way
    ring = (np.linalg.norm(first - a - along[:, None] * way, axis=1) < 0.06) & (names > 0.5)
    near, far = ring & (np.abs(along - high) < 0.014), ring & (np.abs(along - high - 0.05) < 0.014)
    spot = (pose[near].min(0) + pose[near].max(0)) / 2
    axis = pose[far].mean(0) - pose[near].mean(0)
    axis /= np.linalg.norm(axis)
    outside = np.array([1.0 if side == "l" else -1.0, 0, 0])    # with hanging arms the back of the hand looks outwards
    outside = outside - axis * (outside @ axis)
    outside /= np.linalg.norm(outside)
    p = watch.points
    centre = (p.min(0) + p.max(0)) / 2
    turn = np.column_stack([axis, np.cross(outside, axis), outside])
    return watch.moved(lambda q: spot + (q - centre) @ turn.T)
