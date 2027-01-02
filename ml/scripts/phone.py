"""The avatar from the notebooks as one file for the iPhone (F2, F8). Used by `ml/notebooks/avatar/27_avatar_to_iphone.ipynb`.

The studio follows every ray and every hair; a phone has a few milliseconds. So hair becomes ribbons that are wider and fewer,
the finest skin detail becomes a normal map, and pictures get smaller. Shape and colours stay what they are.
"""
from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

import skin as skins

HAIR = np.array([0.020, 0.0135, 0.010])                         # linear light; matches melanin 3 in the studio


@dataclass
class Look:
    """Pictures for one material; `light`, `rough` and `normal` have the first row at the top."""
    light: np.ndarray
    rough: np.ndarray | float
    normal: np.ndarray | None = None
    both_sides: bool = False


def write(path: Path, scene: list, head, things: list = (), sole: float = 0, strands: int = 26000, most: int = 4096) -> dict:
    """`scene`: what `cloth.scene` returned, `head`: what `body.whole_head` returned, `things`: shoes and such from `things.py`,
    `sole`: how much higher one stands on those shoes. Returns how many triangles every part has."""
    parts = []
    names = {"textured": ["Kepala", "Badan"], "fabric": [f"Kain{k}" for k in range(9)], "eye": ["MataKiri", "MataKanan"], "lash": ["BuluMataKiri", "BuluMataKanan"]}
    for points, faces, colour, kind in [*scene, *head.parts]:
        if kind in ("textured", "fabric") and not len(faces):
            continue
        name = names[kind].pop(0)
        if kind in ("textured", "fabric"):
            look = _sheet(colour, most if name == "Kepala" else most // 2 if kind == "textured" else 3072, kind == "fabric")
            if name == "Kepala":
                look.light = _shade(look.light, points, colour.places, head.hair[_on_top(head.thick), 0])
            parts.append((name, points, faces, colour.places, look))
        elif kind == "eye":
            uv, picture = _eye(points, colour)
            parts.append((name, points, faces, uv, Look(picture, 0.08)))
        else:
            parts.append((name, points, faces, np.full((len(points), 2), 0.5), Look(np.tile(HAIR.astype(np.float32), (4, 4, 1)), 0.5, both_sides=True)))
    for thing in things:
        for points, faces, look in thing.parts:
            parts.append((f"Benda{len(parts)}", points, faces, look.places, _sheet(look, most // 2, False)))
    points, faces, uv, normals = ribbons(head.hair, head.thick, strands)
    parts.append(("Rambut", points, faces, uv, Look(_hair_colours(), 0.62, both_sides=True), normals))
    parts = [(name, points + [0, sole, 0], *rest) for name, points, *rest in parts]
    _usdz(Path(path), parts)
    return {p[0]: len(p[2]) for p in parts}


def pack(path: Path, who, sizes: dict, scene: list, head, shoes=None, items: list = (), **more) -> dict:
    """The avatar the app can dress by itself: what `write` makes, but with a whole body in plain innerwear, plus the body as
    cloth feels it, and `items`: folders of the wardrobe to start with. `sizes`: girths from `shape.Tape`."""
    import json
    scene = [(p, f, _innerwear(c, p, f, who) if k < 2 else c, kind) for k, (p, f, c, kind) in enumerate(scene)]
    if shoes is not None:
        scene = [(p, f[shoes.hides(p, f)] if kind == "textured" else f, c, kind) for p, f, c, kind in scene]
    with tempfile.TemporaryDirectory() as place:
        file = Path(place) / "avatar.usdz"
        parts = write(file, scene, head, things=[] if shoes is None else list(shoes.pair.values()), sole=0 if shoes is None else shoes.sole, **more)
        files = {"avatar.usdz": file.read_bytes()}
    numbers = lambda values, kind: np.ascontiguousarray(values, kind).tobytes()
    files["badan/segitiga"] = numbers(who.faces, "<i4")
    files["badan/pose"] = numbers(np.array(who.poses), "<f4")
    files["badan/bagian"] = numbers([who.share[k] for k in ("arm_l", "arm_r", "leg_l", "leg_r")], "<f4")
    files["badan/sendi.json"] = json.dumps({k: [float(x) for x in v] for k, v in who.joints.items()}).encode()
    files["badan/ukuran.json"] = json.dumps({**{k: float(v) for k, v in sizes.items()}, "alas": 0.0 if shoes is None else float(shoes.sole)}).encode()
    for side in () if shoes is None else ("l", "r"):
        points, faces = shoes.felt(side)
        files[f"sepatu/{side}/titik"], files[f"sepatu/{side}/segitiga"] = numbers(points, "<f4"), numbers(faces, "<i4")
    for folder in map(Path, items):
        files.update(_item(folder))
    place, start = {}, 0
    for name, data in files.items():
        place[name] = [start, len(data)]
        start += len(data)
    top = json.dumps(place).encode()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as out:
        for data in (b"TADA", len(top).to_bytes(4, "little"), top, *files.values()):
            out.write(data)
    return parts


def unpack(path: Path) -> dict:
    """Name -> bytes, for checking what `pack` wrote."""
    import json
    data = Path(path).read_bytes()
    start = 8 + int.from_bytes(data[4:8], "little")
    return {name: data[start + a:start + a + n] for name, (a, n) in json.loads(data[8:start]).items()}


def _item(folder: Path) -> dict:
    """One item with the names `ScannedItem.swift` expects; an item from a notebook has no number and date yet."""
    import json
    import uuid
    about = json.loads((folder / "barang.json").read_text())
    about.setdefault("id", str(uuid.uuid5(uuid.NAMESPACE_URL, folder.name)).upper())
    about.setdefault("tanggal", 0)
    about["nama"] = about["nama"].replace("_", " ").capitalize()
    result = {f"barang/{about['id']}/{f.name}": f.read_bytes() for f in sorted(folder.iterdir()) if f.suffix in (".jpg", ".png")}
    result[f"barang/{about['id']}/barang.json"] = json.dumps(about).encode()
    if (folder / "gambar.png").exists() or not (folder / "depan.jpg").exists():
        return result
    picture = cv2.imread(str(folder / "depan.jpg"))
    mask = cv2.resize(cv2.imread(str(folder / "depan_masker.png"), cv2.IMREAD_GRAYSCALE), picture.shape[1::-1])
    y, x = np.nonzero(mask > 127)
    cut = np.dstack([picture, mask])[y.min():y.max() + 1, x.min():x.max() + 1]
    result[f"barang/{about['id']}/gambar.png"] = cv2.imencode(".png", cut)[1].tobytes()
    return result


def _roomier(sheet: skins.Skin) -> skins.Skin:
    """Part of the chest lies just above the picture, and the phone would only stretch its last row there. So it gets more rows."""
    from copy import copy
    result = copy(sheet)
    top = max(float(sheet.places[:, 1].max()) - 1, 0) + 0.002
    for name in ("colour", "rough", "height"):
        picture = getattr(sheet, name)
        rows = int(np.ceil(top * len(sheet.colour))) * len(picture) // len(sheet.colour)
        setattr(result, name, np.pad(picture, [(rows, 0)] + [(0, 0)] * (picture.ndim - 1), mode="edge"))
    result.places = np.clip(sheet.places * [1, len(sheet.colour) / len(result.colour)], 0.0005, 0.9995)
    return result


def _innerwear(sheet: skins.Skin, points: np.ndarray, faces: np.ndarray, who) -> skins.Skin:
    """A plain grey tank top and shorts, painted on: that is what one stands in while trying on clothes."""
    from copy import copy

    from body import _onto
    sheet = _roomier(sheet)
    which, share = _onto(points, who.poses[-1], who.faces)
    arm = who.share["arm_l"] + who.share["arm_r"]
    for _ in range(25):                                         # or the armholes get teeth
        arm = np.bincount(who.faces.ravel(), arm[who.faces].mean(1).repeat(3), len(arm)) / np.maximum(np.bincount(who.faces.ravel(), minlength=len(arm)), 1)
    arm = (arm[who.faces[which]] * share).sum(1)
    neck, hip = who.joints["c_neck"], (who.joints["l_upleg"] + who.joints["r_upleg"]) / 2
    x, y, z = points.T
    drop = np.interp(z - neck[2], [-0.03, 0.05], [0.090, 0.130])                                    # lower in front
    # Positive where there is fabric, about in metres; so an edge runs smoothly through a triangle.
    much = np.minimum.reduce([y - (hip[1] - 0.24), 0.15 * (0.42 - arm), 0.1 * (np.hypot(x / 0.120, (y - neck[1] - 0.02) / drop) - 1), neck[1] + 0.05 - y])
    high, wide = sheet.colour.shape[:2]
    spots = np.column_stack([sheet.places[:, 0] * wide, (1 - sheet.places[:, 1]) * high]) - 0.5
    fixed = (spots * 16).round().astype(np.int32)
    mask, known = np.zeros((high, wide), np.uint8), np.zeros((high, wide), np.uint8)
    count = (much[faces] > 0).sum(1)
    for triangles, picture in ((faces, known), (faces[count == 3], mask)):
        for triangle in triangles:
            cv2.fillConvexPoly(picture, fixed[triangle], 255, cv2.LINE_8, 4)
    for triangle in faces[(count > 0) & (count < 3)]:
        a, b, c = spots[triangle]
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-9:
            continue
        (left, top), (right, low) = np.floor(spots[triangle].min(0)).astype(int).clip(0), np.ceil(spots[triangle].max(0)).astype(int) + 1
        u, v = np.meshgrid(np.arange(left, min(right, wide)), np.arange(top, min(low, high)))
        q = ((u - a[0]) * (c[1] - a[1]) - (v - a[1]) * (c[0] - a[0])) / area
        r = ((b[0] - a[0]) * (v - a[1]) - (b[1] - a[1]) * (u - a[0])) / area
        inside = (q >= -0.02) & (r >= -0.02) & (q + r <= 1.02)
        value = much[triangle] @ np.stack([1 - q - r, q, r]).reshape(3, -1)
        mask[v[inside], u[inside]] = np.where(value.reshape(u.shape) > 0, 255, 0)[inside]
    # Around the pieces of the texture the fabric runs on, or the seams would show skin.
    mask = np.where(known > 0, mask, cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=6))
    mask = cv2.GaussianBlur(mask, (0, 0), 0.8).astype(np.float32)[..., None] / 255
    result = copy(sheet)
    result.colour = (sheet.colour * (1 - mask) + 0.075 * mask).astype(sheet.colour.dtype)
    small = cv2.resize(mask, sheet.rough.shape[1::-1], interpolation=cv2.INTER_AREA)
    result.rough = (sheet.rough * (1 - small) + 0.85 * small).astype(sheet.rough.dtype)
    return result


# ---------------------------------------------------------------- pictures

def _smaller(picture: np.ndarray, most: int) -> np.ndarray:
    size = most / max(picture.shape[:2])
    picture = picture.astype(np.float32)
    return picture if size >= 1 else cv2.resize(picture, None, fx=size, fy=size, interpolation=cv2.INTER_AREA)


def _sheet(sheet: skins.Skin, most: int, cloth: bool) -> Look:
    """`lean` has already halved some sheets and their heights; a slope is the same number either way."""
    if not sheet.height.any():
        return Look(_smaller(sheet.colour, most), _smaller(sheet.rough, most // 2), both_sides=cloth)
    height = _smaller(sheet.height.astype(np.float32) * 1e3, most) / 1e3
    step = skins.FINE * max(sheet.height.shape) / max(height.shape)
    down, right = np.gradient(height / step)
    normal = np.dstack([-right, down, np.ones_like(down)])      # x to the right, y up, z out of the surface
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    return Look(_smaller(sheet.colour, most), _smaller(sheet.rough, most // 2), normal, both_sides=cloth)


def _shade(light: np.ndarray, points: np.ndarray, places: np.ndarray, roots: np.ndarray) -> np.ndarray:
    """Where a hundred thousand hairs grow no light reaches the scalp. With fewer hairs that has to be in the colour."""
    from scipy.spatial import cKDTree
    near = cKDTree(roots).query_ball_point(points, 0.004, return_length=True, workers=-1)
    dense = np.clip(near / 25, 0, 1)
    high, wide = light.shape[:2]
    x, y = (places[:, 0] * (wide - 1)).round().astype(int), ((1 - places[:, 1]) * (high - 1)).round().astype(int)
    total, count = np.zeros((high, wide), np.float32), np.zeros((high, wide), np.float32)
    np.add.at(total, (y, x), dense)
    np.add.at(count, (y, x), 1)
    size = max(2.0, wide / 500)
    much = cv2.GaussianBlur(total, (0, 0), size) / np.maximum(cv2.GaussianBlur(count, (0, 0), size), 1e-4)
    much = np.clip(much, 0, 1)[..., None] * 0.92
    return light * (1 - much) + 1.4 * HAIR.astype(np.float32) * much


def _eye(points: np.ndarray, colours: np.ndarray, size: int = 512) -> tuple[np.ndarray, np.ndarray]:
    """An eyeball has a colour per point. Seen from its pupil, the darkest spot in front, it is unrolled onto a picture."""
    from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
    middle = (points.min(0) + points.max(0)) / 2
    way = points - middle
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    front = way[:, 2] > 0.5
    dark = colours.mean(1) < np.quantile(colours[front].mean(1), 0.08)
    axis = way[front & dark].mean(0)
    axis /= np.linalg.norm(axis)
    side = np.cross([0, 1.0, 0], axis)
    side /= np.linalg.norm(side)
    up = np.cross(axis, side)
    angle = np.arccos(np.clip(way @ axis, -1, 1)) / np.pi
    turn = np.arctan2(way @ up, way @ side)
    # Square root: most of the picture is spent on the iris, not on the back that nobody sees.
    flat = (np.sqrt(angle) * np.array([np.cos(turn), np.sin(turn)])).T
    x, y = np.meshgrid(np.linspace(-1, 1, size), np.linspace(1, -1, size))
    picture = LinearNDInterpolator(flat, colours)(x, y)
    empty = np.isnan(picture[..., 0])
    picture[empty] = NearestNDInterpolator(flat, colours)(x[empty], y[empty])
    return flat / 2 + 0.5, picture.astype(np.float32)


def _hair_colours(size: int = 64, seed: int = 0) -> np.ndarray:
    """Every column is one kind of hair, a little lighter towards the tip."""
    random = np.random.default_rng(seed)
    kinds = np.exp(random.normal(0, 0.28, size))[None, :, None]
    along = np.linspace(1.5, 0.85, size)[:, None, None]         # the first row is the tip
    return (HAIR * kinds * along).astype(np.float32)


# ---------------------------------------------------------------- hair as ribbons

def _on_top(thick: np.ndarray) -> np.ndarray:
    """Which hairs grow on the head: brows and moustache have another thickness and are far fewer."""
    which = np.unique(thick, return_inverse=True)[1]
    return which == np.bincount(which).argmax()


def ribbons(hair: np.ndarray, thick: np.ndarray, count: int, dots: int = 9, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Fewer hairs that cover the same area. Brows and moustache have few hairs, so all of those stay."""
    random = np.random.default_rng(seed)
    usual = _on_top(thick)
    many = np.flatnonzero(usual)
    kept = random.choice(many, min(count, len(many)), replace=False)
    wider = np.sqrt(len(many) / len(kept)) * 1.6
    chosen = np.concatenate([kept, np.flatnonzero(~usual)])
    path = hair[chosen][:, np.linspace(0, hair.shape[1] - 1, dots).round().astype(int)]
    wide = np.concatenate([np.full(len(kept), wider), np.full((~usual).sum(), 1.3)]) * thick[chosen]

    along = np.gradient(path, axis=1)
    along /= np.maximum(np.linalg.norm(along, axis=2, keepdims=True), 1e-9)
    middle = hair[many][:, 0].mean(0) + [0, -0.03, -0.01]
    out = path - middle
    out -= (out * along).sum(2, keepdims=True) * along
    out /= np.maximum(np.linalg.norm(out, axis=2, keepdims=True), 1e-9)
    across = np.cross(along, out)
    # Turned a little, each one differently: seen from the side a flat ribbon would disappear.
    turn = random.uniform(-0.9, 0.9, len(path))[:, None, None]
    across = across * np.cos(turn) + out * np.sin(turn)
    half = wide[:, None] * np.interp(np.linspace(0, 1, dots), [0, 0.6, 1], [1, 0.9, 0.12])[None]
    left, right = path - across * half[..., None], path + across * half[..., None]
    points = np.stack([left, right], 2).reshape(-1, 3)
    normals = np.repeat(out[:, :, None], 2, 2).reshape(-1, 3)
    column = (random.integers(0, 64, len(path)) + 0.5) / 64      # a tiny step across, so the phone knows which way a hair runs
    u = np.repeat(column, dots * 2) + np.tile([-0.003, 0.003], len(path) * dots)
    v = np.tile(np.repeat(np.linspace(0.01, 0.99, dots), 2), len(path))
    k = np.arange(dots - 1) * 2
    strip = np.vstack([np.column_stack([k, k + 1, k + 3]), np.column_stack([k, k + 3, k + 2])])
    faces = (np.arange(len(path))[:, None, None] * dots * 2 + strip[None]).reshape(-1, 3)
    return points, faces, np.column_stack([u, v]), normals


# ---------------------------------------------------------------- the file

def _normals(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Smooth, also across the seams of a texture, where points lie on top of each other."""
    _, same = np.unique((points * 1e6).round().astype(np.int64), axis=0, return_inverse=True)
    same = same.ravel()
    a, b, c = (points[faces[:, k]] for k in range(3))
    way = np.cross(b - a, c - a)
    total = np.column_stack([np.bincount(same[faces].ravel(), np.repeat(way[:, k], 3), minlength=same.max() + 1) for k in range(3)])
    total /= np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-12)
    return total[same]


def _usdz(path: Path, parts: list) -> None:
    from pxr import Gf, Sdf, Tf, Usd, UsdGeom, UsdShade, UsdUtils, Vt
    with tempfile.TemporaryDirectory() as place:
        place = Path(place)
        stage = Usd.Stage.CreateNew(str(place / "avatar.usdc"))
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
        UsdGeom.SetStageMetersPerUnit(stage, 1.0)
        root = UsdGeom.Xform.Define(stage, "/Avatar")
        stage.SetDefaultPrim(root.GetPrim())
        for name, points, faces, uv, look, *normals in parts:
            used, faces = np.unique(faces, return_inverse=True)
            faces = faces.reshape(-1, 3).astype(np.int32)
            points, uv = points[used], uv[used]
            normals = normals[0][used] if normals else _normals(points, faces)
            mesh = UsdGeom.Mesh.Define(stage, f"/Avatar/{name}")
            mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points.astype(np.float32)))
            mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel()))
            mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces), 3, np.int32)))
            mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals.astype(np.float32)))
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
            mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
            mesh.CreateDoubleSidedAttr(look.both_sides)
            mesh.CreateExtentAttr(Vt.Vec3fArray.FromNumpy(np.array([points.min(0), points.max(0)], np.float32)))
            UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex).Set(Vt.Vec2fArray.FromNumpy(uv.astype(np.float32)))

            material = UsdShade.Material.Define(stage, f"/Avatar/Bahan/{name}")
            surface = UsdShade.Shader.Define(stage, f"/Avatar/Bahan/{name}/Permukaan")
            surface.CreateIdAttr("UsdPreviewSurface")
            surface.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
            reader = UsdShade.Shader.Define(stage, f"/Avatar/Bahan/{name}/St")
            reader.CreateIdAttr("UsdPrimvarReader_float2")
            reader.CreateInput("varname", Sdf.ValueTypeNames.String).Set("st")

            def picture(kind, values, file, colour):
                data = np.clip(values, 0, 1)
                data = data ** (1 / 2.2) if colour else data
                data = (data * 255).round().astype(np.uint8)
                cv2.imwrite(str(place / file), data[..., ::-1] if data.ndim == 3 else data, [cv2.IMWRITE_JPEG_QUALITY, 93] if file.endswith("jpg") else [])
                shader = UsdShade.Shader.Define(stage, f"/Avatar/Bahan/{name}/{kind}")
                shader.CreateIdAttr("UsdUVTexture")
                shader.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(file)
                shader.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set("sRGB" if colour else "raw")
                for way in ("wrapS", "wrapT"):
                    shader.CreateInput(way, Sdf.ValueTypeNames.Token).Set("clamp")
                shader.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(reader.CreateOutput("result", Sdf.ValueTypeNames.Float2))
                return shader
            colour = picture("Warna", look.light, f"{name}_warna.jpg", True)
            surface.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(colour.CreateOutput("rgb", Sdf.ValueTypeNames.Float3))
            rough = surface.CreateInput("roughness", Sdf.ValueTypeNames.Float)
            if np.ndim(look.rough):
                rough.ConnectToSource(picture("Kilap", look.rough, f"{name}_kilap.png", False).CreateOutput("r", Sdf.ValueTypeNames.Float))
            else:
                rough.Set(look.rough)
            if look.normal is not None:
                bumps = picture("Normal", look.normal / 2 + 0.5, f"{name}_normal.png", False)
                bumps.CreateInput("scale", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(2, 2, 2, 1))
                bumps.CreateInput("bias", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
                surface.CreateInput("normal", Sdf.ValueTypeNames.Normal3f).ConnectToSource(bumps.CreateOutput("rgb", Sdf.ValueTypeNames.Float3))
            material.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput("surface", Sdf.ValueTypeNames.Token))
            UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)
        stage.GetRootLayer().Save()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        with Tf.DiagnosticTrap() as notes:                      # it complains about pictures that it does pack
            fine = UsdUtils.CreateNewUsdzPackage(str(place / "avatar.usdc"), str(path))
            notes.Clear()
        if not fine:
            raise RuntimeError("the .usdz could not be written")
