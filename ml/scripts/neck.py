"""Gives the avatar the user's own neck (F2). Used by `ml/notebooks/avatar/17_kulit.ipynb`.

Head, neck and the top of the chest become one fine surface. Its lower half starts as the avatar's and is then pulled to
what the depth sensor saw between jaw and collar. Points are in the space of the avatar, unless it says head space.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

import head_scan
from body_join import HEAD, Part, _as_one, _cut, _links, _step
from eyes import Mesh

RING, TILT = 1.392, 0.22                # height of the cut through the neck, and how much it rises towards the back
CHEST = 0.175                           # how far from the bottom of the neck the fine surface goes on, in metres
FINE = 0.0036                           # longest edge of the fine surface
LIGHT = np.array([0.3, 0.59, 0.11])


# ---------------------------------------------------------------- one surface

def one_piece(body: Part, head: Mesh) -> tuple[Part, Part, np.ndarray]:
    """`head`: in avatar space. Returns what is left of the body, the new part, and which of its faces lie on the chest."""
    middle = np.array([0.0, 1.37, body.points[(np.abs(body.points[:, 1] - 1.39) < 0.01) & (np.abs(body.points[:, 0]) < 0.08), 2].mean()])
    above = lambda p: p[:, 1] - (RING - TILT * (p[:, 2] - middle[2]))

    # The top of the body, with points that were split for the texture joined again, in much smaller triangles.
    near = np.linalg.norm(body.points - middle, axis=1) < CHEST
    mine = near[body.faces].all(1)
    neck_only = mine & (above(body.points) < 0.03)[body.faces].all(1)
    _, first, same = np.unique(body.points.round(5), axis=0, return_index=True, return_inverse=True)
    faces = same.ravel()[body.faces[neck_only]]
    used, faces = np.unique(faces, return_inverse=True)
    faces, weave = faces.reshape(-1, 3), sp.identity(len(used), format="csr")
    corner = body.points[first[used]]
    border = _rim(faces)
    while np.linalg.norm(np.diff((weave @ corner)[faces[:, [0, 1, 2, 0]]], axis=1), axis=2).max() > FINE * 2:
        faces, weave, border = _halve(faces, weave, border)
    points = weave @ corner
    spread = _links(faces, len(points))
    held = np.zeros(len(points), bool)
    held[border] = True
    for _ in range(60):                                         # rounds off the corners of the big triangles
        points = np.where(held[:, None], points, points + 0.60 * (spread @ points - points))
        points = np.where(held[:, None], points, points - 0.58 * (spread @ points - points))

    # Both are cut along the ring, and the gap is sewn shut.
    keep = above(points) < -0.0015
    keep_faces = _clean(faces[keep[faces].all(1)], len(points))
    chest, number = _pack(keep_faces, len(points))
    low = points[chest]
    low_faces = number[keep_faces]
    top_faces = _clean(head.faces[(above(head.points) > 0.0015)[head.faces].all(1)], len(head.points))
    top, number = _pack(top_faces, len(head.points))
    high, top_faces = head.points[top], number[top_faces]
    ring_high = _loop(top_faces, high, middle, lambda p: np.abs(above(p)) < 0.012)
    ring_low = _loop(low_faces, low, middle, lambda p: np.abs(above(p)) < 0.012) + len(high)
    points = np.vstack([high, low])
    sewn = _sew(points, ring_high, ring_low, middle)
    faces = np.vstack([top_faces, low_faces + len(high), sewn])
    is_chest = np.r_[np.zeros(len(top_faces), bool), np.ones(len(low_faces) + len(sewn), bool)]

    tone = np.median(head.colours[top][above(high) < 0.02], axis=0)
    part = Part(points, faces, np.vstack([head.colours[top], np.tile(tone, (len(low), 1))]))
    spread = _links(faces, len(points))
    soft = np.exp(-(above(points) / 0.012) ** 2)[:, None]
    for _ in range(80):
        part.points = part.points + 0.60 * soft * (spread @ part.points - part.points)
        part.points = part.points - 0.61 * soft * (spread @ part.points - part.points)

    # How it moves with the shapes of the body: exactly on the edge, softly in between, and as one from the jaw up.
    solid = body.points[:, 1] > HEAD
    far, near = cKDTree(body.points).query(points, k=4)
    share = 1 / np.maximum(far, 1e-5) ** 2
    share /= share.sum(1, keepdims=True)
    blend = _step(points[:, 1], RING + 0.006, HEAD)[:, None]
    woven = weave[chest]
    known = np.zeros(len(points), bool)
    known[len(high):] = True
    away = cKDTree(points[_rim(faces)][points[_rim(faces), 1] < RING]).query(points)[0]
    free = np.clip(away / 0.020, 0, 1)[:, None]
    for name, move in body.moves.items():
        neck = np.einsum("nk,nkx->nx", share, move[near])
        neck[known] = woven @ move[first[used]]
        for _ in range(60):
            neck = neck + free * (spread @ neck - neck)
        part.moves[name] = neck * (1 - blend) + _as_one(body.points[solid], move[solid], points) * blend

    rest = np.ones(len(body.points), bool)
    left = Part(body.points, body.faces[~mine], body.colours, body.moves)
    left = _cut(left, rest)
    tall = _biggest(left.faces, len(left.points), same=left.points)      # what was left of the avatar's own head goes
    left.faces = tall
    return _cut(left, rest), part, is_chest


def _halve(faces, weave, border):
    """Four triangles out of every one."""
    sides = np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    sides, where, times = np.unique(sides, axis=0, return_inverse=True, return_counts=True)
    count, new = weave.shape[0], weave.shape[0] + np.arange(len(sides))
    a, b, c = faces.T
    ab, bc, ca = new[where.ravel()].reshape(3, -1)
    faces = np.vstack([np.stack(t, 1) for t in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
    rows = np.repeat(np.arange(len(sides)), 2)
    halves = sp.csr_matrix((np.full(len(rows), 0.5), (rows, sides.ravel())), (len(sides), count))
    return faces, sp.vstack([weave, halves @ weave]).tocsr(), np.r_[border, new[times == 1]]


def _rim(faces):
    sides = np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    sides, times = np.unique(sides, axis=0, return_counts=True)
    return np.unique(sides[times == 1])


def _pack(faces, count):
    used = np.unique(faces)
    number = np.full(count, -1)
    number[used] = np.arange(len(used))
    return used, number


def _biggest(faces, count, same=None):
    """Only the triangles that hang together with most of the others."""
    names = np.arange(count) if same is None else np.unique(same.round(5), axis=0, return_inverse=True)[1].ravel()
    f = names[faces]
    links = sp.coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), (count, count))
    _, piece = sp.csgraph.connected_components(links, directed=False)
    return faces[piece[f[:, 0]] == np.bincount(piece[f[:, 0]]).argmax()]


def _open_sides(faces):
    """The sides that belong to one triangle only, in the direction of that triangle."""
    sides = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    _, where, times = np.unique(np.sort(sides, axis=1), axis=0, return_inverse=True, return_counts=True)
    return sides[times[where.ravel()] == 1]


def _clean(faces, count):
    """Without points where the edge touches itself, so that every edge can be walked along in one round."""
    while True:
        faces = _biggest(faces, count)
        twice = np.bincount(_open_sides(faces)[:, 0], minlength=count) > 1
        if not twice.any():
            return faces
        faces = faces[~twice[faces].any(1)]


def _loop(faces, points, middle, here):
    """The open edge along the cut, in order around the neck, starting at the back."""
    after = dict(_open_sides(faces).tolist())
    best = []
    while after:
        walk = [next(iter(after))]
        while walk[-1] in after:
            walk.append(after.pop(walk[-1]))
        if here(points[walk]).mean() > 0.9 and len(walk) > len(best):
            best = walk
    ring = np.array(best[:-1])
    angle = np.unwrap(np.arctan2(points[ring, 0] - middle[0], points[ring, 2] - middle[2]))
    if angle[-1] < angle[0]:
        ring, angle = ring[::-1], angle[::-1]
    return np.roll(ring, -np.argmin(np.mod(angle + np.pi, 2 * np.pi)))


def _sew(points, one, two, middle):
    """Triangles between two rings: always the next step on the ring that is behind."""
    angle = lambda ring: np.unwrap(np.arctan2(points[ring, 0] - middle[0], points[ring, 2] - middle[2]))
    a, b = angle(one), angle(two)
    a, b = np.r_[a, a[0] + 2 * np.pi], np.r_[b, b[0] + 2 * np.pi]
    i, j, faces = 0, 0, []
    while i < len(one) or j < len(two):
        if j == len(two) or (i < len(one) and a[i + 1] <= b[j + 1]):
            faces.append((one[i % len(one)], two[j % len(two)], one[(i + 1) % len(one)]))
            i += 1
        else:
            faces.append((one[i % len(one)], two[j % len(two)], two[(j + 1) % len(two)]))
            j += 1
    return np.array(faces)


# ---------------------------------------------------------------- the shape

def _look_up(view, points, photo=False, levels: int = 24):
    """Like `View.look_up`, but the twist of the neck runs evenly instead of in steps."""
    level = np.clip((head_scan.JAW - points[:, 1]) / (head_scan.JAW - head_scan.SHOULDER), 0, 1)
    pivot = np.array([0, -0.08, -0.04])
    head_turn, head_shift = (view.photo_turn, view.photo_shift) if photo else (view.turn, view.shift)
    full = head_scan._axis(view.body_turn @ head_turn.T)
    start, end = head_turn.T @ (pivot - head_shift), view.body_turn.T @ (pivot - view.body_shift)
    moved = np.zeros_like(points)
    for k in range(levels + 1):
        share = np.clip(1 - np.abs(level * levels - k), 0, 1)
        here = share > 0
        part = (k / levels) ** 2 * (3 - 2 * k / levels)
        turn = head_scan._turn(full * part) @ head_turn
        moved[here] += share[here, None] * ((points[here] - pivot) @ turn + start * (1 - part) + end * part)
    at = (moved - view.lens) @ view._to_picture.T
    far = np.where(np.abs(at[:, 2]) < 1e-6, 1e-6, at[:, 2])
    return at[:, 0] / far, at[:, 1] / far, at[:, 2]


SAY = dict(front=1.0, left=0.6, right=0.6, leftFar=0.35, rightFar=0.35, up=0.35)


def measure(view, points: np.ndarray, normals: np.ndarray, reach: float = 0.035, step: float = 0.0015) -> tuple[np.ndarray, np.ndarray]:
    """How far every point has to go along its normal to lie on what this look saw, and how sure that is. Head space."""
    height, width = view.depth.shape
    use = view.solid & view.skin
    calm = np.clip(distance_transform_edt(use) / 22, 0, 1)      # less sure towards the collar
    walk = np.arange(-reach, reach + step / 2, step)
    gaps, sure = np.empty((len(walk), len(points)), np.float32), np.empty((len(walk), len(points)), np.float32)
    for k, s in enumerate(walk):
        x, y, far = _look_up(view, points + normals * s)
        place = [y * height - 0.5, x * width - 0.5]
        gaps[k] = map_coordinates(view.depth, place, order=1, mode="constant", cval=9) - far
        sure[k] = map_coordinates(calm, place, order=1, mode="constant") * (map_coordinates(use.astype(np.float32), place, order=1, mode="constant") > 0.98)
    good = (gaps[:-1] < 0) & (gaps[1:] >= 0) & (gaps[1:] - gaps[:-1] < 3 * step) & (sure[:-1] > 0) & (sure[1:] > 0)
    cost = np.where(good, np.abs(walk[:-1])[:, None], 9)
    k, i = cost.argmin(0), np.arange(len(points))
    hit = cost[k, i] < 9
    behind, before = gaps[k, i], gaps[k + 1, i]
    steep = np.clip((before - behind) / step, 0, 1)             # 1 when looked at straight, 0 along the surface
    offset = np.where(hit, walk[k] - step * behind / np.maximum(before - behind, 1e-6), 0)
    return offset, np.where(hit, sure[k, i] * steep ** 2, 0) * SAY.get(view.name, 0)


def shape(part: Part, views: list, to_head, to_avatar, even: float = 200.0) -> np.ndarray:
    """Pulls neck and chest to the scan. The looks do not agree on where the neck is, it moves with every turn of the
    head. They do agree on its form, so their slopes are joined, not their places (Poisson). `even`: how smooth.
    Returns how much of every point was really seen, 0...1."""
    points, faces = to_head(part.points), part.faces
    normals = head_scan._normals(points, faces)
    spread = head_scan._neighbours(faces, len(points))
    wide = normals.copy()
    for _ in range(40):                                         # walks along calm normals, so paths do not cross
        wide = spread @ wide
    wide /= np.maximum(np.linalg.norm(wide, axis=1, keepdims=True), 1e-9)

    depth = head_scan.below_jaw(points)
    area = np.flatnonzero(depth > -0.006)
    number = np.full(len(points), -1)
    number[area] = np.arange(len(area))
    sides = np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    sides = np.unique(number[sides[(number[sides] >= 0).all(1)]], axis=0)
    a, b = sides.T
    long = np.linalg.norm(points[area][a] - points[area][b], axis=1)

    rim = _rim(faces)
    rim = points[rim][points[rim, 1] < points[:, 1].min() + 0.16]
    edge = 1 - _step(cKDTree(rim).query(points[area])[0], 0.015, 0.060)         # the edge of the chest stays on the body
    n = len(area)
    slope, slope_sure = np.zeros(len(sides)), np.zeros(len(sides))
    place, place_sure = np.zeros(n), np.zeros(n)
    for view in views:
        if view.name not in SAY:
            continue
        offset, sure = measure(view, points[area], wide[area])
        both = np.minimum(sure[a], sure[b]) * (np.abs(offset[a] - offset[b]) < 0.9 * long)
        slope += both * (offset[b] - offset[a])
        slope_sure += both
        place += sure * offset
        place_sure += sure
    slope /= np.maximum(slope_sure, 1e-9)
    place /= np.maximum(place_sure, 1e-9)

    difference = sp.csr_matrix((np.r_[-np.ones(len(a)), np.ones(len(a))], (np.r_[np.arange(len(a)), np.arange(len(a))], np.r_[a, b])), (len(a), n))
    weight = np.minimum(slope_sure, 1.0)
    links = head_scan._neighbours(number[faces[(number[faces] >= 0).all(1)]], n)
    bend = sp.identity(n) - links
    jaw = 5.0 * (1 - _step(depth[area], -0.006, 0.004))
    anchor = 0.02 * np.minimum(place_sure, 1.0) * (1 - edge)
    system = difference.T @ sp.diags(weight + 0.01) @ difference + sp.diags(anchor + jaw + 4.0 * edge ** 2 + 1e-5) + even * bend.T @ bend
    go = splu(system.tocsc()).solve(difference.T @ (weight * slope) + anchor * place)
    moved = points.copy()
    moved[area] += wide[area] * go[:, None]
    part.points = np.where((depth > -0.006)[:, None], to_avatar(moved), part.points)
    seen = np.zeros(len(points))
    seen[area] = np.minimum(place_sure, 1.0)
    return seen
