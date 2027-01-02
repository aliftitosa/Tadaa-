"""A calm surface for the scanned head (F2). Used by `ml/notebooks/avatar/27_avatar_to_iphone.ipynb`.

The depth camera is a millimetre off here and there, and it goes up and down in waves of one or two centimetres. In the soft light
of the notebooks nobody sees that; under one hard lamp, as on the phone, cheeks look dented. A real cheek has no waves of that
size, but eyelids, nose and lips do have shapes of a few millimetres. So every place gets its own smoothing: wide where skin is
plain, hardly any where the face has its features.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

import proportion


def _step(x, low, high):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def _stiffness(points: np.ndarray, faces: np.ndarray) -> tuple[sp.csc_matrix, np.ndarray]:
    """How a surface resists bending out of its neighbourhood (cotangent weights), and the area that belongs to each point."""
    a, b, c = (points[faces[:, k]] for k in range(3))
    area = np.maximum(np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2, 1e-10)
    rows, columns, values = [], [], []
    for k in range(3):
        one, two, top = faces[:, k], faces[:, (k + 1) % 3], faces[:, (k + 2) % 3]
        cot = ((points[one] - points[top]) * (points[two] - points[top])).sum(1) / (2 * area)
        cot = np.clip(cot, 0.05, 5) / 2
        rows += [one, two, one, two]
        columns += [two, one, one, two]
        values += [-cot, -cot, cot, cot]
    count = len(points)
    table = sp.coo_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(columns))), shape=(count, count)).tocsc()
    mine = np.bincount(faces.ravel(), np.repeat(area / 3, 3), count)
    return table, np.maximum(mine, 1e-10)


def smooth(points: np.ndarray, faces: np.ndarray, wide: np.ndarray, values: np.ndarray | None = None) -> np.ndarray:
    """Takes out waves that are short compared to `wide` (metres, one number per point, times about 4). The second round gives
    back most of what the first one took from the large shape, so the head does not shrink."""
    table, area = _stiffness(points, faces)
    hold = sp.diags(area / np.maximum(wide, 3e-4) ** 4)
    solve = splu((hold + table @ sp.diags(1 / area) @ table).tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True), diag_pivot_thresh=0.0).solve
    values = points if values is None else values
    once = solve(hold @ values)
    return once + solve(hold @ (values - once))


def into_face(points: np.ndarray, eyes: list[np.ndarray]) -> np.ndarray:
    """A measure in which every face is alike: 0 between the eyes, 1 is the distance from eye to eye. `eyes`: both middles."""
    one, two = sorted(eyes, key=lambda e: e[0])
    size = np.linalg.norm(two - one)
    return (points - (one + two) / 2) / size


def features(face: np.ndarray) -> np.ndarray:
    """0...1: how much a place of the face has a shape of its own."""
    x, y, z = np.abs(face[:, 0]), face[:, 1], face[:, 2]
    eye = np.exp(-(((x - 0.5) / 0.36) ** 4 + ((y - 0.02) / 0.20) ** 4))
    nose = np.exp(-((x / 0.30) ** 4 + ((y + 0.42) / 0.40) ** 4))
    mouth = np.exp(-((x / 0.48) ** 4 + ((y + 1.02) / 0.20) ** 4))
    return np.maximum.reduce([eye, nose, mouth]) * _step(z, -0.55, -0.25)


def ears(face: np.ndarray, flat: np.ndarray, size: float) -> np.ndarray:
    """0...1: what stands off the side of the head. `flat`: the same points on a head whose sides are smoothed away."""
    near = (np.abs(face[:, 0]) > 0.75) & (np.abs(face[:, 1] + 0.2) < 0.75) & (np.abs(face[:, 2] + 1.45) < 0.75)
    return near * _step(np.linalg.norm(face - flat, axis=1) * size, 0.002, 0.005)


# ---------------------------------------------------------------- the whole head

def head(bust, sheet, whole, folder_face, folder_avatar, plain: float = 0.007):
    """`bust`: from `body.reopen`, `sheet`: the skin of the head, `whole`: from `body.whole_head`. Returns all three again, calm.
    `plain`: how wide cheeks, forehead and neck are smoothed, in metres; 0.003 keeps nearly everything, 0.012 is a doll."""
    points, faces = bust.posed, sheet.source[sheet.faces]
    eyes = [p.mean(0) for p, _, _, kind in whole.parts if kind == "eye"]
    face = into_face(points, eyes)

    patch = _patches(points, faces, face)
    faces = np.vstack([faces, patch])
    first = np.full(len(points), -1)
    first[sheet.source[::-1]] = np.arange(len(sheet.source))[::-1]

    new, ear = points.copy(), np.zeros(len(points))
    for index, model, outside in tidy_ears(folder_face, folder_avatar, len(points)):
        # The size, the place and the tilt of the own ear; the folds of a tidy one.
        inside = outside < -0.001
        flat = np.column_stack([model, np.ones(len(model))])
        put = flat @ np.linalg.lstsq(flat[inside], points[index][inside], rcond=None)[0]
        new[index] += (1 - _step(outside, 0.001, 0.009))[:, None] * (put - points[index])
        ear[index] = 1 - _step(outside, -0.001, 0.005)

    special = features(face)
    wide = plain * (1 - special) + 0.0007 * special
    wide = (wide * (1 - ear) + 0.0010 * ear) * _step(bust.edge, 0.004, 0.030)         # the edge lies on the body and stays there
    new = smooth(new, faces, wide)

    tree = cKDTree(points)

    def along(things: np.ndarray) -> np.ndarray:
        """Brows, lashes and hair move with the skin that they grow from."""
        far, near = tree.query(things, k=6)
        share = 1 / np.maximum(far, 1e-4) ** 2
        return ((new - points)[near] * (share / share.sum(1, keepdims=True))[..., None]).sum(1)

    parts = [(p + along(p) if kind == "lash" else p, f, colour, kind) for p, f, colour, kind in whole.parts]
    hair = whole.hair + along(whole.hair[:, 0])[:, None]
    neck = _step(-face[:, 1], 1.30, 1.75) * _step(face[:, 2], -1.9, -1.3)
    sheet = replace(sheet, faces=np.vstack([sheet.faces, first[patch]]), colour=_even(sheet, new, faces, neck))

    right = proportion.find(bust, folder_face, folder_avatar, Path(folder_face).parent / "badan")
    print(f"kepala {100 / right.size - 100:+.1f}% | lebar leher {100 * right.wider - 100:+.0f}% | dagu naik {np.degrees(right.lift):.0f} derajat")
    parts = [(right.move(p), f, colour, kind) for p, f, colour, kind in parts]
    return (replace(bust, posed=right.move(new)), sheet,
            replace(whole, parts=parts, hair=right.move(hair)))


def _even(sheet, points: np.ndarray, faces: np.ndarray, much: np.ndarray) -> np.ndarray:
    """The colours of the texture without streaks and stains of one to three centimetres; pores and the large course of light
    and dark stay. `much`: 0...1, per point of the head."""
    import cv2
    high, wide = sheet.colour.shape[:2]
    x = (sheet.places[:, 0] * (wide - 1)).round().astype(int).clip(0, wide - 1)
    y = ((1 - sheet.places[:, 1]) * (high - 1)).round().astype(int).clip(0, high - 1)
    seen = np.zeros_like(points)
    seen[sheet.source] = np.log(np.maximum(sheet.colour[y, x].astype(float), 2e-3))
    near, broad = (smooth(points, faces, np.full(len(points), size), seen) for size in (0.003, 0.035))
    change = (np.clip(broad - near, -0.6, 0.6) * much[:, None])[sheet.source]
    total, count = np.zeros((high, wide, 3), np.float32), np.zeros((high, wide), np.float32)
    np.add.at(total, (y, x), change.astype(np.float32))
    np.add.at(count, (y, x), 1)
    size = wide / 350
    change = cv2.GaussianBlur(total, (0, 0), size) / np.maximum(cv2.GaussianBlur(count, (0, 0), size), 1e-4)[..., None]
    return (sheet.colour * np.exp(change)).astype(sheet.colour.dtype)


def _patches(points: np.ndarray, faces: np.ndarray, face: np.ndarray) -> np.ndarray:
    """Triangles for the slits that the scan left under the hair. Not for the eyes and the open bottom."""
    sides = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    name = sides.min(1).astype(np.int64) * len(points) + sides.max(1)
    _, back, count = np.unique(name, return_inverse=True, return_counts=True)
    after = {int(b): int(a) for a, b in sides[count[back] == 1]}        # the other way round than the triangles next to it
    result = []
    while after:
        start, here = after.popitem()
        loop = [start]
        while here != start and here in after:
            loop.append(here)
            here = after.pop(here)
        if here != start or len(loop) > 150 or face[loop, 1].mean() < 0.5:
            continue
        i, j = 0, len(loop) - 1                                 # a slit: to and fro between its two sides
        while j - i > 1:
            result.append([loop[i], loop[i + 1], loop[j]])
            i += 1
            if j - i > 1:
                result.append([loop[i], loop[j - 1], loop[j]])
                j -= 1
    return np.array(result, int).reshape(-1, 3)


def tidy_ears(folder_face, folder_avatar, count: int) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """For both ears: which points of the head they are, where those are on a tidy ear, and how far outside its outline.
    Repeats the matching of notebook 20 to know which point is which; that takes a minute or two, so it is kept."""
    import json

    import body_join
    import ears
    import eyes
    import head_scan
    import neck
    file = Path(folder_face) / "telinga_rapi.npz"
    if not file.exists() or int(np.load(file)["count"]) != count:
        data = json.loads((folder_face / "muka.json").read_text())
        to_head, _ = eyes.head_space(data, folder_avatar / "avatar.usdz")
        body = body_join.read_usdz(folder_avatar / "avatar.usdz")[0]
        old = body_join.load_parts(folder_face / "avatar_kelopak.npz")["kepala"]
        old = eyes.Mesh(to_head(old.points), old.faces, old.colours)
        views = head_scan.read_views(data)
        head_scan.line_up(views)
        found = []
        for side in ("left", "right"):
            photo, model = ears.frame(views, side), ears.model(body, side, to_head)
            bent = ears.bend(photo, model, ears.match(photo, model)[0], side, old)
            bent = ears.carve(photo, model, bent, strength=0.8)
            inside = (ears._place(bent.points) < 0.955)[bent.faces].all(1)
            used, _ = neck._pack(neck._clean(bent.faces[inside], len(bent.points)), len(bent.points))
            found.append(model.points[used])
        np.savez_compressed(file, count=count, left=found[0], right=found[1])
    data = np.load(file)
    result, end = [], count
    for side in ("right", "left"):                              # they were sewn on last, the right one after the left one
        model = data[side]
        result.append((np.arange(end - len(model), end), model, ears._is_ear(model)))
        end -= len(model)
    return result
