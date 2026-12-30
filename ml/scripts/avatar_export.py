"""Writes the avatar for the iPhone app (F8): the 3D body with its blend shapes, and the points the app measures.

Used by `ml/notebooks/avatar/10_kirim_postur.ipynb`. The Swift side is `AvatarRig` (usdz) and `AvatarTape` (json).
Points are in metres, y up, facing +z, feet on y = 0. Skin points come first in `base`, joints after them.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import trimesh
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdSkel, UsdUtils, Vt

COLOR = (0.57, 0.45, 1.0)


def _vec3(array) -> Vt.Vec3fArray:
    return Vt.Vec3fArray.FromNumpy(np.asarray(array, dtype="float32"))


def write_usdz(path: Path, skin: np.ndarray, faces: np.ndarray, names: list[str], offsets: np.ndarray) -> bool:
    """`skin` (N, 3), `offsets` (shapes, N, 3): how far every point moves when a shape is fully on."""
    def normals(points):
        return trimesh.Trimesh(points, faces, process=False).vertex_normals

    usdc = path.with_suffix(".usdc")
    usdc.unlink(missing_ok=True)
    stage = Usd.Stage.CreateNew(str(usdc))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.SetDefaultPrim(UsdSkel.Root.Define(stage, "/Avatar").GetPrim())

    base_normals = normals(skin)
    mesh = UsdGeom.Mesh.Define(stage, "/Avatar/Badan")
    mesh.CreatePointsAttr(_vec3(skin))
    mesh.CreateFaceVertexCountsAttr([3] * len(faces))
    mesh.CreateFaceVertexIndicesAttr(faces.flatten().tolist())
    mesh.CreateNormalsAttr(_vec3(base_normals))
    mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
    mesh.CreateSubdivisionSchemeAttr("none")

    material = UsdShade.Material.Define(stage, "/Avatar/Bahan")
    shader = UsdShade.Shader.Define(stage, "/Avatar/Bahan/Shader")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*COLOR))
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.8)
    material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)

    targets = []
    for name, offset in zip(names, offsets):
        normal_offset = normals(skin + offset) - base_normals
        normal_offset[np.abs(normal_offset) < 0.001] = 0      # zeros compress well
        shape = UsdSkel.BlendShape.Define(stage, f"/Avatar/Badan/{name}")
        shape.CreateOffsetsAttr(_vec3(offset))
        shape.CreateNormalOffsetsAttr(_vec3(normal_offset))
        targets.append(shape.GetPath())

    # RealityKit only reads blend shapes on a skinned mesh, so there is one joint that never moves.
    still = Vt.Matrix4dArray([Gf.Matrix4d(1.0)])
    skeleton = UsdSkel.Skeleton.Define(stage, "/Avatar/Rangka")
    skeleton.CreateJointsAttr(["akar"])
    skeleton.CreateBindTransformsAttr(still)
    skeleton.CreateRestTransformsAttr(still)
    animation = UsdSkel.Animation.Define(stage, "/Avatar/Rangka/Gerak")
    animation.CreateBlendShapesAttr(names)
    animation.CreateBlendShapeWeightsAttr([0.0] * len(names))
    UsdSkel.BindingAPI.Apply(skeleton.GetPrim()).CreateAnimationSourceRel().SetTargets([animation.GetPath()])

    binding = UsdSkel.BindingAPI.Apply(mesh.GetPrim())
    binding.CreateBlendShapesAttr(names)
    binding.CreateBlendShapeTargetsRel().SetTargets(targets)
    binding.CreateSkeletonRel().SetTargets([skeleton.GetPath()])
    binding.CreateJointIndicesPrimvar(False, 1).Set([0] * len(skin))
    binding.CreateJointWeightsPrimvar(False, 1).Set([1.0] * len(skin))
    stage.Save()
    return UsdUtils.CreateNewUsdzPackage(str(usdc), str(path))


class MeasuringPoints:
    """Collects the few points the app needs. Every point is a mix of two body points: a·(1-t) + b·t."""

    def __init__(self, base: np.ndarray, offsets: np.ndarray):
        self.all = np.concatenate([base[None], offsets])
        self.rows: list[list[float]] = []

    def add(self, a, b, t) -> list[int]:
        start = len(self.rows)
        for one_a, one_b, one_t in zip(np.ravel(a), np.ravel(b), np.ravel(t)):
            point = self.all[:, one_a] * (1 - one_t) + self.all[:, one_b] * one_t
            self.rows.append([round(float(value), 5) for value in point.flatten()])
        return list(range(start, len(self.rows)))

    def add_one(self, index: int) -> int:
        return self.add([index], [index], [0.0])[0]


def write_json(path: Path, names: list[str], measures: list[dict], outline: dict, points: MeasuringPoints) -> None:
    path.write_text(json.dumps({"bentuk": names, "ukuran": measures, "garis": outline, "titik": points.rows}))
