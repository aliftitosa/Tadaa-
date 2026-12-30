"""Skin, eyes, eyebrows, eyelashes, hair and shoes for the avatar (F8).

Pieces come from the MakeHuman system assets (CC0). They were modelled on the same base mesh as Anny, and every
vertex of a piece is tied to three vertices of that mesh, so the pieces follow the avatar's blend shapes.
Used by `ml/notebooks/avatar/12_kulit_dan_rambut.ipynb`. Points are in metres, y up, facing +z.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from PIL import Image
from scipy.spatial import cKDTree

BASE_VERTICES = 19158           # the MakeHuman base mesh including its helper vertices
SKIN_VERTICES = 13380           # the first ones are skin; eyes and tongue come after


@dataclass
class Piece:
    points: np.ndarray          # (n, 3) on the base body
    faces: np.ndarray           # (f, 3)
    uv: np.ndarray              # (n, 2), origin bottom left
    ties: sp.csr_matrix         # (n, skin points): the skin every point is tied to

    def move(self, skin_move: np.ndarray) -> np.ndarray:
        """How the piece moves when the body under it moves."""
        return self.ties @ skin_move


def read_obj(path: Path):
    """Vertices, texture coordinates and triangles; corners are (vertex, texture coordinate)."""
    points, uv, corners = [], [], []
    for line in path.read_text(errors="ignore").splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "v":
            points.append([float(x) for x in parts[1:4]])
        elif parts[0] == "vt":
            uv.append([float(x) for x in parts[1:3]])
        elif parts[0] == "f":
            polygon = [tuple(int(x) - 1 for x in (c.split("/") + [c.split("/")[0]])[:2]) for c in parts[1:]]
            corners += [[polygon[0], polygon[k], polygon[k + 1]] for k in range(1, len(polygon) - 1)]
    return np.array(points), np.array(uv), np.array(corners)


def split_seams(corners: np.ndarray):
    """One vertex per (point, texture coordinate) pair, so textures work together with blend shapes."""
    pairs, faces = np.unique(corners.reshape(-1, 2), axis=0, return_inverse=True)
    return pairs[:, 0], pairs[:, 1], faces.reshape(-1, 3)


class Fitter:
    """Puts MakeHuman pieces on the avatar.

    `body`: skin points of the avatar, `ids`: their number in the base mesh, `base_obj`: the base mesh itself.
    Some pieces hang on helper vertices that the avatar does not have (long hair, shoes). Those are rebuilt from the
    three nearest skin points of the base mesh.
    """

    def __init__(self, body: np.ndarray, ids: np.ndarray, base_obj: Path):
        base = read_obj(base_obj)[0][:BASE_VERTICES] / 10       # decimetres to metres
        missing = np.setdiff1d(np.arange(BASE_VERTICES), ids)
        skin = np.flatnonzero(ids < SKIN_VERTICES)
        far, near = cKDTree(base[ids[skin]]).query(base[missing], k=3)
        share = 1 / np.maximum(far, 1e-6)
        share /= share.sum(1, keepdims=True)

        rows = np.concatenate([ids, np.repeat(missing, 3)])
        columns = np.concatenate([np.arange(len(ids)), skin[near].ravel()])
        values = np.concatenate([np.ones(len(ids)), share.ravel()])
        self.ties = sp.csr_matrix((values, (rows, columns)), (BASE_VERTICES, len(ids)))

        offset = np.zeros((BASE_VERTICES, 3))
        size = np.ptp(body[:, 1]) / np.ptp(base[ids, 1])
        offset[missing] = (base[missing] - (base[ids[skin]][near] * share[..., None]).sum(1)) * size
        self.points = self.ties @ body + offset

    def piece(self, folder: Path) -> Piece:
        """Reads the .mhclo and .obj in `folder`."""
        scale, rows, reading = np.ones(3), [], False
        for line in next(folder.glob("*.mhclo")).read_text(errors="ignore").splitlines():
            parts = line.split()
            if not parts or parts[0].startswith("#"):
                continue
            if parts[0] in ("x_scale", "y_scale", "z_scale"):
                axis, (a, b) = "xyz".index(parts[0][0]), (int(parts[1]), int(parts[2]))
                scale[axis] = abs(self.points[a, axis] - self.points[b, axis]) / float(parts[3])
            elif parts[0] == "verts":
                reading = True
            elif reading and parts[0].isdigit():
                rows.append([float(x) for x in parts])

        full = [r if len(r) >= 9 else [r[0]] * 3 + [1, 0, 0, 0, 0, 0] for r in rows]
        table = np.array([r[:9] for r in full])
        refs, weights, offsets = table[:, :3].astype(int), table[:, 3:6], table[:, 6:9]
        ties = sp.csr_matrix((weights.ravel(), (np.repeat(np.arange(len(refs)), 3), refs.ravel())), (len(refs), BASE_VERTICES))
        points = ties @ self.points + offsets * scale

        _, uv, corners = read_obj(next(folder.glob("*.obj")))
        vertex, coordinate, faces = split_seams(corners)
        return Piece(points[vertex], faces, uv[coordinate], (ties @ self.ties)[vertex])


def skin_piece(body: np.ndarray, faces: np.ndarray, uv: np.ndarray, uv_faces: np.ndarray, ids: np.ndarray) -> Piece:
    """The avatar's own skin with texture coordinates, without its plain eyeballs and tongue."""
    keep = (ids[faces] < SKIN_VERTICES).all(1)
    vertex, coordinate, new = split_seams(np.stack([faces[keep], uv_faces[keep]], axis=-1))
    ties = sp.csr_matrix((np.ones(len(vertex)), (np.arange(len(vertex)), vertex)), (len(vertex), len(body)))
    return Piece(body[vertex], new, uv[coordinate], ties)


# ---------------------------------------------------------------- textures the app can colour

def tintable_skin(path: Path, size: int = 1024) -> tuple[Image.Image, np.ndarray]:
    """Skin texture divided by its own average colour. The app multiplies it by the colour of the user's skin,
    so lips and shadows stay visible on every tone. Returns the texture and the headroom that was needed."""
    image = np.asarray(Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS)).astype(float) / 255
    linear = image ** 2.2
    face = linear[int(size * 0.44):int(size * 0.60), int(size * 0.72):int(size * 0.82)].reshape(-1, 3)
    relative = linear / np.median(face, axis=0)
    room = 1.35                                         # brighter than average still has to fit below white
    return Image.fromarray((np.clip(relative / room, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)), room


def tintable_hair(path: Path, size: int = 1024) -> Image.Image:
    """Grey strands with their transparency; the app adds the hair colour."""
    image = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
    pixels = np.asarray(image).astype(float)
    grey, alpha = pixels[..., :3].mean(-1), pixels[..., 3]
    seen = grey[alpha > 128]
    low, high = np.percentile(seen, [2, 98])
    level = np.clip((grey - low) / max(high - low, 1), 0, 1) * 0.65 + 0.35
    return Image.fromarray(np.dstack([level * 255] * 3 + [alpha]).astype(np.uint8), "RGBA")


# ---------------------------------------------------------------- finishing and writing

def lift(piece: Piece, skin: Piece, gap: float = 0.004) -> Piece:
    """Pushes hair out of the scalp where it would sink in and leave bald spots."""
    normal = np.zeros_like(skin.points)
    a, b, c = (skin.points[skin.faces[:, k]] for k in range(3))
    for k in range(3):
        np.add.at(normal, skin.faces[:, k], np.cross(b - a, c - a))
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    far, near = cKDTree(skin.points).query(piece.points)
    depth = ((piece.points - skin.points[near]) * normal[near]).sum(1)
    push = np.where(far < 0.03, np.maximum(gap - depth, 0), 0)
    return Piece(piece.points + normal[near] * push[:, None], piece.faces, piece.uv, piece.ties)


def write_usdz(path: Path, pieces: list[tuple[str, Piece, Path]], moves: dict[str, np.ndarray],
               see_through: bool = False, moving_normals: bool = False) -> bool:
    """`pieces`: name, piece, texture. `moves`: blend shape name -> movement of the skin, as in the avatar file.
    `see_through` cuts the piece out along the transparent parts of its texture (strands of hair)."""
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdSkel, UsdUtils, Vt

    def vec3(array):
        return Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(array, dtype=np.float32))

    path.parent.mkdir(parents=True, exist_ok=True)
    layer = path.with_suffix(".usdc")
    layer.unlink(missing_ok=True)
    stage = Usd.Stage.CreateNew(str(layer))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.SetDefaultPrim(UsdSkel.Root.Define(stage, "/Tampilan").GetPrim())

    # RealityKit only reads blend shapes on a skinned mesh, so there is one joint that never moves.
    names, still = list(moves), Vt.Matrix4dArray([Gf.Matrix4d(1.0)])
    skeleton = UsdSkel.Skeleton.Define(stage, "/Tampilan/Rangka")
    skeleton.CreateJointsAttr(["akar"])
    skeleton.CreateBindTransformsAttr(still)
    skeleton.CreateRestTransformsAttr(still)
    animation = UsdSkel.Animation.Define(stage, "/Tampilan/Rangka/Gerak")
    animation.CreateBlendShapesAttr(names)
    animation.CreateBlendShapeWeightsAttr([0.0] * len(names))
    UsdSkel.BindingAPI.Apply(skeleton.GetPrim()).CreateAnimationSourceRel().SetTargets([animation.GetPath()])

    for name, piece, texture in pieces:
        # Points along a texture seam are doubled; they share one normal so the seam stays invisible.
        _, same = np.unique(piece.points.round(6), axis=0, return_inverse=True)
        same = same.ravel()

        def normals(points):
            merged = np.zeros((same.max() + 1, 3))
            corner = points[piece.faces]
            face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
            for k in range(3):
                np.add.at(merged, same[piece.faces[:, k]], face)
            return (merged / np.maximum(np.linalg.norm(merged, axis=1, keepdims=True), 1e-12))[same]

        at_rest = normals(piece.points)
        mesh = UsdGeom.Mesh.Define(stage, f"/Tampilan/{name}")
        mesh.CreatePointsAttr(vec3(piece.points))
        mesh.CreateFaceVertexCountsAttr([3] * len(piece.faces))
        mesh.CreateFaceVertexIndicesAttr(piece.faces.ravel().tolist())
        mesh.CreateNormalsAttr(vec3(at_rest))
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
        mesh.CreateSubdivisionSchemeAttr("none")
        mesh.CreateDoubleSidedAttr(see_through)
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex).Set(
            Vt.Vec2fArray.FromNumpy(np.ascontiguousarray(piece.uv, dtype=np.float32)))

        material = UsdShade.Material.Define(stage, f"/Tampilan/Bahan{name}")
        shader = UsdShade.Shader.Define(stage, f"/Tampilan/Bahan{name}/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.7)
        reader = UsdShade.Shader.Define(stage, f"/Tampilan/Bahan{name}/Uv")
        reader.CreateIdAttr("UsdPrimvarReader_float2")
        reader.CreateInput("varname", Sdf.ValueTypeNames.String).Set("st")
        reader.CreateOutput("result", Sdf.ValueTypeNames.Float2)
        image = UsdShade.Shader.Define(stage, f"/Tampilan/Bahan{name}/Gambar")
        image.CreateIdAttr("UsdUVTexture")
        image.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(str(texture))
        image.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set("sRGB")
        image.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(), "result")
        image.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(image.ConnectableAPI(), "rgb")
        if see_through:
            image.CreateOutput("a", Sdf.ValueTypeNames.Float)
            shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).ConnectToSource(image.ConnectableAPI(), "a")
            shader.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float).Set(0.4)
        material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)

        targets = []
        for shape_name, skin_move in moves.items():
            offset = piece.move(skin_move)
            offset[np.abs(offset) < 0.00005] = 0             # zeros and rounded numbers compress well
            shape = UsdSkel.BlendShape.Define(stage, f"/Tampilan/{name}/{shape_name}")
            shape.CreateOffsetsAttr(vec3(offset.round(5)))
            if moving_normals:
                turn = normals(piece.points + offset) - at_rest
                turn[np.abs(turn) < 0.002] = 0
                shape.CreateNormalOffsetsAttr(vec3(turn.round(3)))
            targets.append(shape.GetPath())
        binding = UsdSkel.BindingAPI.Apply(mesh.GetPrim())
        binding.CreateSkeletonRel().SetTargets([skeleton.GetPath()])
        binding.CreateBlendShapesAttr(names)
        binding.CreateBlendShapeTargetsRel().SetTargets(targets)
        binding.CreateJointIndicesPrimvar(False, 1).Set([0] * len(piece.points))
        binding.CreateJointWeightsPrimvar(False, 1).Set([1.0] * len(piece.points))
    stage.Save()
    packed = UsdUtils.CreateNewUsdzPackage(str(layer), str(path))
    layer.unlink()
    return packed
