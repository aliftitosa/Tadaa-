"""Real ears (F2). Used by `ml/notebooks/avatar/20_telinga.ipynb`.

The depth sensor is too coarse for the folds of an ear, but the anatomy is the same for everyone. So the avatar's own ear,
which has all its folds, is laid over the photo from the side and bent until its folds match: what lies deep in the model
has to be dark in the photo. Points are in head space unless it says avatar space. "left" is the user's own left.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import scipy.sparse as sp
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.optimize import minimize
from scipy.spatial import cKDTree

import head_scan
import neck
import skin
from body_join import Part, _links
from eyes import Mesh

LIGHT = np.array([0.3, 0.59, 0.11], np.float32)
SIDES = {"left": 1, "right": -1}
MIDDLE = np.array([0.0, 0.004, -0.040])            # of the piece that is replaced, seen from the side
HALF = np.array([0.054, 0.048])                    # its size: up, and to the front

# The outline of the avatar's own ear, seen from the side (up, front). Fixed, like the avatar itself.
OUTLINE = np.array([[.0050, -.0387], [.0154, -.0400], [.0276, -.0455], [.0365, -.0600], [.0330, -.0745], [.0150, -.0790], [.0000, -.0760],
                    [-.0138, -.0700], [-.0262, -.0600], [-.0275, -.0482], [-.0209, -.0370], [-.0082, -.0365]])


def _place(points: np.ndarray) -> np.ndarray:
    """0 in the middle of the piece, 1 on its edge: a rounded rectangle, seen from the side."""
    d = np.abs((points[:, [1, 2]] - MIDDLE[[1, 2]]) / HALF)
    return (d ** 4).sum(1) ** 0.25


# ---------------------------------------------------------------- the avatar's own ear

def model(body: Part, side: str, to_head) -> Mesh:
    """The ear of the avatar and the skin around it, in triangles of less than a millimetre."""
    points = to_head(body.points)
    near = (points[:, 0] * SIDES[side] > 0.035) & (_place(points) < 1.45)
    faces = body.faces[near[body.faces].all(1)]
    _, first, same = np.unique(points.round(5), axis=0, return_index=True, return_inverse=True)
    faces = neck._biggest(same.ravel()[faces], len(first))
    used, faces = np.unique(faces, return_inverse=True)
    faces, weave = faces.reshape(-1, 3), sp.identity(len(used), format="csr")
    border = neck._rim(faces)
    for _ in range(3):
        faces, weave, border = neck._halve(faces, weave, border)
    p = weave @ points[first[used]]
    spread = _links(faces, len(p))
    held = np.zeros((len(p), 1), bool)
    held[border] = True
    for _ in range(60):                                         # rounds the edges of the big triangles
        p = np.where(held, p, p + 0.60 * (spread @ p - p))
        p = np.where(held, p, p - 0.62 * (spread @ p - p))
    return Mesh(p, faces, np.full_like(p, 0.4))


# ---------------------------------------------------------------- over the photo

@dataclass
class Frame:
    """A square piece of the photo around the ear."""
    view: head_scan.View
    left: int
    top: int
    size: int
    scale: float                        # pixels per millimetre
    colour: np.ndarray
    light: np.ndarray                   # logarithm of the light

    def at(self, points: np.ndarray):
        x, y, far = neck._look_up(self.view, points, photo=True)
        high, wide = self.view.image.shape[:2]
        return x * wide - 0.5 - self.left, y * high - 0.5 - self.top, far

    def soft(self, picture: np.ndarray, reach: float) -> np.ndarray:
        return cv2.GaussianBlur(picture.astype(np.float32), (0, 0), reach * self.scale)


def frame(views: list, side: str) -> Frame:
    view = next(v for v in views if v.name == side + "Far")
    high, wide = view.image.shape[:2]
    middle = np.array([[SIDES[side] * 0.082, 0.002, -0.035]])
    x, y, _ = neck._look_up(view, middle, photo=True)
    a, b, _ = neck._look_up(view, middle + [[0, 0.01, 0]], photo=True)
    scale = float(np.hypot((a - x) * wide, (b - y) * high)[0] / 10)
    half = int(52 * scale)
    left, top = int(x[0] * wide) - half, int(y[0] * high) - half
    row, column = np.mgrid[top:top + 2 * half, left:left + 2 * half]
    colour = np.stack([map_coordinates(view.image[..., k], [row, column], order=1, mode="nearest") for k in range(3)], 2)
    return Frame(view, left, top, 2 * half, scale, colour, np.log(np.maximum(colour @ LIGHT, 0.004)))


def _depth(picture: Frame, points: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far the model is in every pixel, and which triangle is seen."""
    corners = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [.5, .5, 0], [0, .5, .5], [.5, 0, .5], [1 / 3] * 3])
    dots = np.einsum("ck,fkx->fcx", corners, points[faces]).reshape(-1, 3)
    x, y, far = picture.at(dots)
    x, y = np.round(x).astype(int), np.round(y).astype(int)
    good = np.flatnonzero((x >= 0) & (y >= 0) & (x < picture.size) & (y < picture.size))
    good = good[np.argsort(-far[good])]                         # the nearest is written last
    depth, which = np.full((picture.size,) * 2, 9.0, np.float32), np.full((picture.size,) * 2, -1)
    depth[y[good], x[good]] = far[good]
    which[y[good], x[good]] = good // len(corners)
    return np.where(depth > 8, cv2.erode(depth, np.ones((3, 3))), depth), which


def _folds(picture: Frame, depth: np.ndarray) -> np.ndarray:
    """Light and dark as the form alone would give it: what lies deeper than its surroundings gets less light."""
    depth = np.where(depth > 8, np.median(depth[depth < 8]) + 0.03, depth)
    deep = np.clip(depth - picture.soft(depth, 4), -0.006, 0.006)
    return (picture.soft(deep, 6) - picture.soft(deep, 0.4)) / 0.003


def _shades(picture: Frame) -> np.ndarray:
    return np.clip((picture.soft(picture.light, 0.4) - picture.soft(picture.light, 6)) / 0.35, -1.6, 1.6)


def _warp(image: np.ndarray, move: np.ndarray) -> np.ndarray:
    row, column = np.mgrid[0:image.shape[0], 0:image.shape[1]].astype(np.float32)
    return cv2.remap(image.astype(np.float32), column + move[..., 0], row + move[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _alike(a, b, w):
    w = w + 1e-6
    a, b = a - (a * w).sum() / w.sum(), b - (b * w).sum() / w.sum()
    return (a * b * w).sum() / np.sqrt((a * a * w).sum() * (b * b * w).sum() + 1e-9)


def match(picture: Frame, ear: Mesh) -> tuple[np.ndarray, float, float]:
    """Where every pixel of the photo lies in the picture of the model (in pixels), and how alike both are before and after."""
    depth, _ = _depth(picture, ear.points, ear.faces)
    folds, shades = np.clip(_folds(picture, depth), -1.6, 1.6), _shades(picture)
    # Only the ear itself counts, with a narrow border: hair and wall say nothing.
    inside = _is_ear(ear.points) < 0
    front = np.abs(ear.points[:, 0]) > np.median(np.abs(ear.points[inside, 0])) - 0.012
    x, y, _ = picture.at(ear.points[inside & front])
    mask = np.zeros((picture.size,) * 2, np.float32)
    hull = cv2.convexHull(np.column_stack([x, y]).round().astype(np.int32))
    cv2.fillConvexPoly(mask, hull, 1.0)
    grown = lambda mm: cv2.GaussianBlur(cv2.dilate(mask, np.ones((3, 3)), iterations=max(1, int(mm * picture.scale))), (0, 0), picture.scale)
    weight = grown(3.0)
    middle = np.array([x.mean(), y.mean()])
    grid = np.dstack(np.meshgrid(np.arange(picture.size), np.arange(picture.size))).astype(np.float32) - middle

    def bend(t):                                                # turn, size, lean, shift: from the photo to the model
        a = np.array([[1 + t[0], t[1]], [t[2], 1 + t[3]]]) / 10 + np.eye(2) * 0.9
        return (grid @ a.T + t[4:] * picture.scale - grid).astype(np.float32)

    blurry = [(picture.soft(folds, s), picture.soft(shades, s)) for s in (1.2, 0.4)]

    def cost(t, level):
        move = bend(t)
        return -_alike(_warp(blurry[level][0], move), blurry[level][1], _warp(weight, move)) + 0.02 * (t[:4] ** 2).sum() + 0.0015 * (t[4:] ** 2).sum()

    before = _alike(folds, shades, weight)
    t = min((minimize(cost, np.r_[0, 0, 0, 0, a, b], (0,), method="Powell", options=dict(maxiter=6, xtol=0.01, ftol=1e-4)) for a in (-6, 0, 6) for b in (-4, 0, 4)),
            key=lambda r: r.fun).x
    t = minimize(cost, t, (1,), method="Powell", options=dict(maxiter=8, xtol=0.005, ftol=1e-5)).x
    move = bend(t)

    # Then every part by itself, first loosely, then more and more precisely.
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    byte = lambda a: np.clip(a * 70 + 128, 0, 255).astype(np.uint8)
    for soft in (7.0, 6.0, 5.0, 4.5, 4.0, 3.5, 3.0, 3.0):
        now, w = _warp(folds, move), _warp(weight, move)
        step = flow.calc(byte(shades * w), byte(now * w), None)
        limit = 1.5 * picture.scale
        step = np.clip(step, -limit, limit) * w[..., None]
        change = picture.soft(step, soft) / np.maximum(picture.soft(w, soft), 0.05)[..., None]
        change *= np.minimum(1, picture.soft(w, soft) * 3)[..., None]
        trial = move + 0.7 * change
        if _alike(_warp(folds, trial), shades, _warp(weight, trial)) > _alike(now, shades, w) - 0.005:
            move = trial
    return move, before, _alike(_warp(folds, move), shades, _warp(weight, move))


def _is_ear(points: np.ndarray) -> np.ndarray:
    """How far outside the outline of the avatar's ear, in metres, seen from the side. Negative within."""
    shape = np.round(OUTLINE * 1e5).astype(np.float32).reshape(-1, 1, 2)
    return np.array([-cv2.pointPolygonTest(shape, (float(a), float(b)), True) for a, b in points[:, 1:] * 1e5]) / 1e5


def show(picture: Frame, ear: Mesh) -> Image.Image:
    """The photo, and on it the edges of the model."""
    depth, _ = _depth(picture, ear.points, ear.faces)
    folds = _folds(picture, depth)
    edges = cv2.Canny(np.clip(folds * 60 + 128, 0, 255).astype(np.uint8), 40, 110) > 0
    photo = (np.clip(picture.colour, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
    size = (700, 700)
    drawn = np.asarray(Image.fromarray(photo).resize(size, Image.LANCZOS)).copy()
    drawn[np.asarray(Image.fromarray(edges).resize(size))] = (80, 255, 120)
    plain = [np.repeat((np.clip(a / 3 + 0.5, 0, 1) * 255).astype(np.uint8)[..., None], 3, 2) for a in (folds, _shades(picture))]
    sheet = Image.new("RGB", (2800, 700))
    for k, a in enumerate((photo, drawn, *plain)):
        sheet.paste(Image.fromarray(a).resize(size, Image.LANCZOS), (700 * k, 0))
    return sheet


def _ground(points: np.ndarray, side: str, free: np.ndarray, bend: float = 0.02):
    """The skin of the head as if it had no ear: how far out it is, for every place seen from the side."""
    from scipy.interpolate import RBFInterpolator
    p = points[free] * [SIDES[side], 1, 1]
    cell = np.round(p[:, 1:] / 0.004).astype(int)               # one point every 4 mm: the outermost
    order = np.lexsort((-p[:, 0], cell[:, 1], cell[:, 0]))
    _, first = np.unique(cell[order], axis=0, return_index=True)
    p = p[order][first]
    surface = RBFInterpolator(p[:, 1:] * 100, p[:, 0] * 100, kernel="thin_plate_spline", smoothing=bend, neighbors=None)
    return lambda q: surface(q[:, 1:] * 100) / 100


def _outline_moved(ear: Mesh, moved: np.ndarray) -> np.ndarray:
    """The outline after bending."""
    at = [np.argmin(np.linalg.norm(ear.points[:, 1:] - o, axis=1) - 0.2 * np.abs(ear.points[:, 0])) for o in OUTLINE]
    return moved[at][:, 1:]


def _beyond(points: np.ndarray, outline: np.ndarray) -> np.ndarray:
    """The skin of the scanned head that has nothing to do with its old ear, which went on behind and below the real one."""
    shape = np.float32(outline * 1e3).reshape(-1, 1, 2)
    far = np.array([-cv2.pointPolygonTest(shape, (float(a), float(b)), True) for a, b in points[:, 1:] * 1e3]) / 1e3
    return far > np.where((points[:, 2] < outline[:, 1].mean()) | (points[:, 1] < -0.012), 0.014, 0.003)


def bend(picture: Frame, ear: Mesh, move: np.ndarray, side: str, head: Mesh) -> Mesh:
    """Brings the model to where the photo has it. The skin around it goes onto the skin of the scanned head."""
    outside = _is_ear(ear.points)
    edge = outside > 0.004
    height = ear.points[:, 0] * SIDES[side] - _ground(ear.points, side, edge)(ear.points)     # how far it stands out
    height = height * (1 - head_scan._step(outside, 0.0, 0.008))
    # `move` goes from the photo to the model; the points need the way back.
    x, y, _ = picture.at(ear.points)
    start = np.column_stack([x, y])
    goal = start.copy()
    for _ in range(40):
        goal = start - np.column_stack([map_coordinates(move[..., k], [goal[:, 1], goal[:, 0]], order=1, mode="nearest") for k in range(2)])
    share = 1 - head_scan._step(outside, 0.002, 0.018)
    goal = start + (goal - start) * share[:, None]
    spread = _links(ear.faces, len(ear.points))
    way = goal - start
    for _ in range(220):                                        # an ear bends, it does not crease
        way = spread @ way
    goal = start + way

    # First guess: slide along the head. The old ear of the scan is in the way, so the ground is taken around it.
    points = ear.points.copy()
    near = (head.points[:, 0] * SIDES[side] > 0.03) & (_place(head.points) < 1.5)
    around = head.points[near]
    shape = np.round(OUTLINE.mean(0) + (OUTLINE - OUTLINE.mean(0)) * 1.0, 5)
    for _ in range(2):
        ground = _ground(around, side, _beyond(around, shape), 0.05)
        for _ in range(8):
            points[:, 0] = SIDES[side] * (ground(points) + height)
            now = np.column_stack(picture.at(points)[:2])
            tiny, slopes = 0.0005, []
            for axis in (1, 2):                                 # what a step up or to the front does in the photo
                q = points.copy()
                q[:, axis] += tiny
                slopes.append((np.column_stack(picture.at(q)[:2]) - now) / tiny)
            miss = (goal - now) * share[:, None]
            det = slopes[0][:, 0] * slopes[1][:, 1] - slopes[0][:, 1] * slopes[1][:, 0]
            up = (miss[:, 0] * slopes[1][:, 1] - miss[:, 1] * slopes[1][:, 0]) / det
            front = (slopes[0][:, 0] * miss[:, 1] - slopes[0][:, 1] * miss[:, 0]) / det
            points[:, 1] += 0.7 * np.clip(up, -0.004, 0.004)
            points[:, 2] += 0.7 * np.clip(front, -0.004, 0.004)
        shape = _outline_moved(ear, points)
    points[:, 0] = SIDES[side] * (ground(points) + height)
    return Mesh(points, ear.faces, ear.colours)


def carve(picture: Frame, ear: Mesh, moved: Mesh, strength: float = 0.8, rounds: int = 3) -> Mesh:
    """The folds only this person has: where the photo is darker than the form explains, the skin goes deeper, and
    where it is lighter it comes forward. `strength`: 0 leaves the ear as it is."""
    points = moved.points.copy()
    outline = _outline_moved(ear, points)
    shape = np.float32(outline * 1e3).reshape(-1, 1, 2)
    inside = np.array([cv2.pointPolygonTest(shape, (float(a), float(b)), True) for a, b in points[:, 1:] * 1e3]) / 1e3
    share = head_scan._step(inside, 0.0005, 0.004)
    shades = _shades(picture)
    spread = _links(ear.faces, len(points))
    lens = picture.view.photo_turn @ picture.view.lens + picture.view.photo_shift
    for _ in range(rounds):
        depth, _ = _depth(picture, points, ear.faces)
        x, y, far = picture.at(points)
        seen = np.abs(map_coordinates(depth, [y, x], order=0, mode="nearest") - far) < 0.0022
        rest = picture.soft(shades - np.clip(_folds(picture, depth), -1.6, 1.6), 0.35)
        push = 0.003 * strength / rounds * 1.6 * np.clip(map_coordinates(rest, [y, x], order=1, mode="nearest"), -1.2, 1.2) * seen * share
        for _ in range(3):
            push = spread @ push
        way = lens - points
        points += way / np.linalg.norm(way, axis=1, keepdims=True) * push[:, None]
        for _ in range(2):
            points += 0.5 * share[:, None] * (spread @ points - points)
    return Mesh(points, ear.faces, ear.colours)


# ---------------------------------------------------------------- onto the head

@dataclass
class Swap:
    """The head with new ears, and what is needed to paint them."""
    part: Part
    kept: np.ndarray                    # triangles of the old head that are still there, they come first in the new one
    ears: dict                          # side -> (first triangle, one past the last)
    outlines: dict                      # side -> the outline of the new ear, seen from the side


def fit_in(part: Part, models: dict[str, Mesh], ears: dict[str, Mesh], to_head, to_avatar) -> Swap:
    """Cuts the ears of the scan out and sews the new ones in. `models`: the same ears before they were bent."""
    points, faces = to_head(part.points), part.faces
    cut = np.zeros(len(points), bool)
    for side, sign in SIDES.items():
        cut |= (points[:, 0] * sign > 0.045) & (_place(points) < 1.0)
    kept = np.flatnonzero(~cut[faces].any(1))
    clean = neck._clean(faces[kept], len(points))
    kept = kept[np.isin(_key(faces[kept]), _key(clean))]
    used, number = neck._pack(faces[kept], len(points))
    all_points, all_faces, where = [points[used]], [number[faces[kept]]], {}
    count, done = len(used), len(kept)
    moves = {name: [move[used]] for name, move in part.moves.items()}
    colours = [part.colours[used]]
    tree = cKDTree(points[used])
    for side, ear in ears.items():
        inside = (_place(ear.points) < 0.955)[ear.faces].all(1)
        f = neck._clean(ear.faces[inside], len(ear.points))
        mine, number = neck._pack(f, len(ear.points))
        p, f = ear.points[mine], number[f] + count
        both = np.vstack([*all_points, p])
        here = lambda q: (q[:, 0] * SIDES[side] > 0.04) & (np.abs(_place(q) - 0.98) < 0.12)
        one = _around(np.vstack(all_faces[:1]), both, here)
        two = _around(f, both, here)
        sewn = _sew(both, one, two, SIDES[side])
        where[side] = (done, done + len(f) + len(sewn))
        all_points.append(p)
        all_faces += [f, sewn]
        far, near = tree.query(p, k=6)
        share = 1 / np.maximum(far, 1e-5) ** 2
        share /= share.sum(1, keepdims=True)
        for name, move in part.moves.items():
            moves[name].append(np.einsum("nk,nkx->nx", share, move[used][near]))
        colours.append(np.einsum("nk,nkx->nx", share, part.colours[used][near]))
        count, done = count + len(p), done + len(f) + len(sewn)
    p, f = np.vstack(all_points), np.vstack(all_faces)
    # The seam is smoothed, and so is the way the new skin moves with the body.
    spread = _links(f, len(p))
    seam = np.exp(-((_place(p) - 0.977) / 0.045) ** 2) * (np.abs(p[:, 0]) > 0.04)
    for _ in range(40):
        p = p + 0.60 * seam[:, None] * (spread @ p - p)
        p = p - 0.61 * seam[:, None] * (spread @ p - p)
    fresh = np.zeros((len(p), 1))
    fresh[len(used):] = 1
    result = Part(to_avatar(p), f, np.vstack(colours))
    for name, move in moves.items():
        move = np.vstack(move)
        for _ in range(40):
            move = move + fresh * (spread @ move - move)
        result.moves[name] = move
    return Swap(result, kept, where, {side: _outline_moved(models[side], ears[side].points) for side in ears})


def _key(faces):
    f = np.sort(faces, axis=1).astype(np.int64)
    return f[:, 0] * (1 << 42) + f[:, 1] * (1 << 21) + f[:, 2]


def _angle(points):
    d = (points[:, [1, 2]] - MIDDLE[[1, 2]]) / HALF
    return np.arctan2(d[:, 0], d[:, 1])


def _around(faces, points, here) -> np.ndarray:
    after = dict(neck._open_sides(faces).tolist())
    best = []
    while after:
        walk = [next(iter(after))]
        while walk[-1] in after:
            walk.append(after.pop(walk[-1]))
        if len(walk) > len(best) and here(points[walk]).mean() > 0.9:
            best = walk
    ring = np.array(best[:-1])
    angle = np.unwrap(_angle(points[ring]))
    if angle[-1] < angle[0]:
        ring, angle = ring[::-1], angle[::-1]
    return np.roll(ring, -np.argmin(np.mod(angle + np.pi, 2 * np.pi)))


def _sew(points, one, two, sign) -> np.ndarray:
    a, b = (np.unwrap(_angle(points[ring])) for ring in (one, two))
    a, b = np.r_[a, a[0] + 2 * np.pi], np.r_[b, b[0] + 2 * np.pi]
    i, j, faces = 0, 0, []
    while i < len(one) or j < len(two):
        if j == len(two) or (i < len(one) and a[i + 1] <= b[j + 1]):
            faces.append((one[i % len(one)], two[j % len(two)], one[(i + 1) % len(one)]))
            i += 1
        else:
            faces.append((one[i % len(one)], two[j % len(two)], two[(j + 1) % len(two)]))
            j += 1
    faces = np.array(faces)
    corner = points[faces]
    out = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])[:, 0].sum() * sign
    return faces if out > 0 else faces[:, ::-1]


# ---------------------------------------------------------------- the skin

ROOM = {"left": 2150, "right": 3150}               # free part of the texture, beside the chest
SHARP, PLAIN = 0.00012, 0.00026                    # metres per pixel, where the photo sees it and where not


def paint(kulit: skin.Skin, old: Mesh, swap: Swap, frames: dict[str, Frame], to_head, keep_light: float = 0.35, seed: int = 5) -> skin.Skin:
    """The texture with new ears. Their form makes its own shadows now, so the shadows of the photo are mostly taken out.
    `old`: the head before the swap. `keep_light`: how much of those shadows stays."""
    noise = np.random.default_rng(seed)
    points = to_head(swap.part.points)

    # What is left of the old head keeps its place in the texture.
    number = np.full(len(old.points), -1)                       # from a point of the old head to the new one
    number[old.faces[swap.kept]] = swap.part.faces[:len(swap.kept)]
    still, faces = np.unique(kulit.faces[swap.kept], return_inverse=True)
    places, source, faces, count = [kulit.places[still]], [number[kulit.source[still]]], [faces.reshape(-1, 3)], len(still)

    # The even colour of the old skin, per point, and its grain.
    small = 6
    soft = np.log(np.maximum(cv2.resize(kulit.colour, (skin.WIDE // small, skin.HIGH // small), interpolation=cv2.INTER_AREA), 0.002))
    row = ((1 - kulit.places[:, 1]) * soft.shape[0]).astype(int).clip(0, soft.shape[0] - 1)
    column = (kulit.places[:, 0] * soft.shape[1]).astype(int).clip(0, soft.shape[1] - 1)
    logs = np.zeros((len(old.points), 3))
    logs[kulit.source] = soft[row, column]
    grain = _grain(kulit, old, noise)

    colour, rough, height = kulit.colour.copy(), kulit.rough.copy(), kulit.height.copy()
    drawn = np.zeros((skin.HIGH, skin.WIDE), bool)
    for side, (start, end) in swap.ears.items():
        picture, sign = frames[side], SIDES[side]
        lens = picture.view.photo_turn @ picture.view.lens + picture.view.photo_shift
        f = swap.part.faces[start:end]
        shape = np.float32(swap.outlines[side] * 1e3).reshape(-1, 1, 2)
        edge = np.zeros(len(points))
        mine = np.unique(f)
        near_ear = (old.points[:, 0] * sign > 0.03) & (_place(old.points) < 1.5)
        ground = _ground(old.points[near_ear], side, _beyond(old.points[near_ear], swap.outlines[side]), 0.05)
        stands = np.zeros(len(points))                          # how far it stands out from the head
        stands[mine] = points[mine, 0] * sign - ground(points[mine])
        edge[mine] = [-cv2.pointPolygonTest(shape, (float(a), float(b)), True) / 1e3 for a, b in points[mine, 1:] * 1e3]

        chart = _charts(picture, points, f, lens)
        # Right behind the ear head and ear share a line in the photo, so there the head gets its own place.
        q, middle = points[f].mean(1), swap.outlines[side].mean(0)
        low, off = stands[f].mean(1) < 0.0022, edge[f].mean(1)
        chart[(chart == 0) & low & (off > -0.002) & (off < 0.008) & (q[:, 2] < middle[1] + 0.012)] = 1
        chart[(chart > 0)] = np.where(low, 1, 2)[chart > 0]     # hidden: the head on one piece, the ear on the other

        # The skin in front of the ear tells what is colour and what is only the lamp.
        front = (old.points[:, 0] * sign > 0.055) & (np.abs(old.points[:, 1] + 0.005) < 0.022) & (np.abs(old.points[:, 2] - 0.024) < 0.012)
        even = np.median(logs[front], axis=0)
        photo = np.log(np.maximum(picture.colour, 0.003)).astype(np.float32)
        x, y, _ = picture.at(old.points[front])
        photo_even = np.median(_look(photo, x, y), axis=0)
        broad, mid = (np.dstack([picture.soft(photo[..., k], reach) for k in range(3)]) for reach in (6, 0.7))
        around = (old.points[:, 0] * sign > 0.04) & (_place(old.points) > 1.0) & (_place(old.points) < 1.4)
        tree, tree_logs = cKDTree(old.points[around]), logs[around]

        for which, (left, bottom, unit) in enumerate(((ROOM[side], 4120, SHARP), (ROOM[side], 5180, PLAIN), (ROOM[side] + 480, 5180, PLAIN))):
            used, local = np.unique(f[chart == which], return_inverse=True)
            if not len(used):
                continue
            p, local = points[used], local.reshape(-1, 3)
            if which == 0:                                      # laid out exactly as the camera saw it
                x, y, _ = picture.at(p)
                flat = np.column_stack([x, -y]) / picture.scale / 1000
            else:
                flat = np.column_stack([-p[:, 2] * sign, p[:, 1]])
            flat = flat - flat.min(0)
            places.append((flat / unit + [left, bottom]) / [skin.WIDE, skin.HIGH])
            source.append(used)
            faces.append(local + count)
            count += len(used)
            values, there = skin._fill(places[-1], local, np.column_stack([p, edge[used], stands[used]]))
            here = np.flatnonzero(there)
            values = values.reshape(-1, 5)[here]
            q, off, high = values[:, :3], values[:, 3], values[:, 4]
            within = head_scan._step(high, 0.0008, 0.0035)[:, None] * (1 - head_scan._step(off, 0.002, 0.006))[:, None]
            gap, near = tree.query(q, k=12)
            w = 1 / (gap + 0.0015) ** 2
            tone = np.einsum("nk,nkx->nx", w / w.sum(1, keepdims=True), tree_logs[near])
            tone = tone * (1 - within) + (even + [0.05, -0.05, -0.05]) * within        # ears are a little redder
            scale = unit / skin.FINE
            r, c = (here // skin.WIDE * scale).astype(int) % 1024, (here % skin.WIDE * scale).astype(int) % 1024
            rest = 1.0
            if which == 0:
                x, y, _ = picture.at(q)
                sharp, middle, wide = _look(photo, x, y), _look(mid, x, y), _look(broad, x, y)
                grey = lambda a: (a @ LIGHT)[:, None]
                shade = 0.30 * (grey(wide) - photo_even @ LIGHT) + keep_light * grey(middle - wide) + grey(sharp - middle)
                hue = (middle - grey(middle)) - (photo_even - photo_even @ LIGHT)
                fresh = even + np.clip(shade, -0.7, 0.35) + 0.55 * np.clip(hue, -0.20, 0.20)
                safe = (1 - head_scan._step(off, -0.0022, -0.0008))[:, None]           # beyond the edge the photo shows hair
                tone, rest = tone * (1 - safe) + fresh * safe, 1 - 0.6 * safe
            colour.reshape(-1, 3)[here] = np.exp(tone + grain[r, c] * rest)
            rough.reshape(-1)[here] = 0.50
            height.reshape(-1)[here] = 0
            drawn |= there
    box = np.s_[:skin.HIGH - 4096, 2100:]                       # colour a little past the edges, against seams
    colour[box] = skin._bleed(colour[box], drawn[box])
    source = np.concatenate(source)
    return skin.Skin(swap.part.points[source], np.vstack(faces), np.vstack(places), colour, rough, height, source, kulit.tone)


def _look(picture, x, y):
    return np.column_stack([map_coordinates(picture[..., k], [y, x], order=1, mode="nearest") for k in range(3)])


def _grain(kulit: skin.Skin, old: Mesh, noise) -> np.ndarray:
    spots = []
    sheet = np.zeros_like(kulit.colour)
    for side in (-1, 1):
        at = kulit.places[np.argmin(np.linalg.norm(old.points[kulit.source] - [side * 0.045, -0.012, 0.035], axis=1))]
        row, column = int((1 - at[1]) * skin.HIGH), int(at[0] * skin.WIDE)
        box = np.s_[row - 200:row + 200, column - 200:column + 200]
        piece = np.log(np.maximum(kulit.colour[box], 0.002))
        sheet[box] = piece - cv2.GaussianBlur(piece, (0, 0), 0.0045 / skin.FINE / 2)
        spots.append(row * skin.WIDE + column)
    return skin._tile(sheet, spots, noise)


def _charts(picture: Frame, points: np.ndarray, faces: np.ndarray, lens: np.ndarray) -> np.ndarray:
    """Per triangle: 0 the photo sees it, 1 not."""
    corner = points[faces]
    middle = corner.mean(1)
    out = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
    way = lens - middle
    facing = (out * way).sum(1) / np.linalg.norm(way, axis=1)
    depth, _ = _depth(picture, points, faces)
    x, y, far = picture.at(middle)
    seen = (facing > 0.08) & (far - map_coordinates(cv2.erode(depth, np.ones((3, 3))), [y, x], order=0, mode="nearest") < 0.004)
    for _ in range(3):                                          # no single triangles
        total, times = np.zeros(len(points)), np.zeros(len(points))
        np.add.at(total, faces, seen[:, None].astype(float))
        np.add.at(times, faces, 1.0)
        seen = (total[faces] / times[faces]).mean(1) > 0.5
    return np.where(seen, 0, 1)


# ---------------------------------------------------------------- the barber

def comb(strands: np.ndarray, swap: Swap, to_head) -> np.ndarray:
    """Cuts every hair where it would go through an ear. `strands`: (hairs, dots, 3) in avatar space."""
    count, dots, _ = strands.shape
    p = to_head(strands.reshape(-1, 3))
    points = to_head(swap.part.points)
    inside = np.zeros(len(p), bool)
    for side, (start, end) in swap.ears.items():
        sign, outline = SIDES[side], swap.outlines[side]
        low, high = outline.min(0) - 0.002, outline.max(0) + 0.002
        some = np.flatnonzero((p[:, 0] * sign > 0.05) & (p[:, 1] > low[0]) & (p[:, 1] < high[0]) & (p[:, 2] > low[1]) & (p[:, 2] < high[1]))
        shape = np.float32(outline * 1e3).reshape(-1, 1, 2)
        some = some[[cv2.pointPolygonTest(shape, (float(a), float(b)), True) > -1.0 for a, b in p[some, 1:] * 1e3]]
        ear = points[np.unique(swap.part.faces[start:end])]     # the back of the ear: its innermost points
        ear = ear[ear[:, 0] * sign > 0.05]
        _, near = cKDTree(ear[:, 1:]).query(p[some][:, 1:], k=30)
        back = np.percentile(ear[near][:, :, 0] * sign, 30, axis=1)
        inside[some[p[some, 0] * sign > back - 0.0015]] = True
    inside = inside.reshape(count, dots)
    first = np.where(inside.any(1), inside.argmax(1), dots)
    keep = first > 0.15 * dots
    result, first = strands[keep].copy(), first[keep]
    for k in np.flatnonzero(first < dots):                      # the rest of the hair gets all the dots again
        t = np.linspace(0, first[k] - 1, dots)
        result[k] = np.column_stack([np.interp(t, np.arange(first[k]), result[k, :first[k], a]) for a in range(3)])
    return result
