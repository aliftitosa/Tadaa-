"""Puts the user's own face on the avatar (F2). Used by `ml/notebooks/avatar/13_kepala_utuh.ipynb`.

ARKit describes every face with the same 1220 points. Here that mask is fitted onto the avatar's head once; after that
every point of the avatar's face knows its place on the mask, so any scanned face can be copied over.
Points are in metres, y up, facing +z.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from scipy.interpolate import RBFInterpolator
from scipy.sparse.linalg import splu
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

# The same spots on ARKit's average face and on the avatar's head, in millimetres: (x, y mask, x, y avatar).
# Seen from the front; points off the middle count for both sides.
SPOTS = [
    (50, 23, 46, 1513), (31, 12, 30, 1504),                                                         # beside the eye
    (0, 43, 0, 1530), (28, 43, 28, 1526), (54, 34, 50, 1519), (0, 90, 0, 1580),                     # brow, forehead
    (0, 22, 0, 1511), (0, -4, 0, 1478), (18, -12, 17, 1473), (0, -17.5, 0, 1467.5),                 # nose
    (25.5, -41.5, 22.5, 1445.5), (0, -33, 0, 1453), (10, -33.5, 9, 1453), (0, -54, 0, 1434.5),      # mouth
    (0, -76, 0, 1417), (0, -87, 0, 1405),                                                           # chin
]


# ---------------------------------------------------------------- small geometry tools

def corner_normals(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    face = np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]])
    normal = np.zeros_like(points)
    for k in range(3):
        np.add.at(normal, faces[:, k], face)
    return normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)


def closest(points: np.ndarray, surface: np.ndarray, faces: np.ndarray, near: int = 24):
    """Closest place on a triangle surface: triangle number, shares of its three corners, distance."""
    corners = surface[faces]
    _, candidates = cKDTree(corners.mean(1)).query(points, k=min(near, len(faces)))
    a, b, c = (corners[candidates][:, :, k] for k in range(3))
    p = points[:, None]
    ab, ac, ap = b - a, c - a, p - a
    dot = lambda u, v: (u * v).sum(-1)
    d00, d01, d11, d20, d21 = dot(ab, ab), dot(ab, ac), dot(ac, ac), dot(ap, ab), dot(ap, ac)
    size = np.maximum(d00 * d11 - d01 ** 2, 1e-18)
    v, w = (d11 * d20 - d01 * d21) / size, (d00 * d21 - d01 * d20) / size
    inside = np.stack([1 - v - w, v, w], -1)

    def edge(start, end):
        along = end - start
        return np.clip(dot(p - start, along) / np.maximum(dot(along, along), 1e-18), 0, 1)

    s, t, u = edge(a, b), edge(b, c), edge(c, a)
    zero = np.zeros_like(s)
    options = np.stack([inside, np.stack([1 - s, s, zero], -1), np.stack([zero, 1 - t, t], -1),
                        np.stack([u, zero, 1 - u], -1)], 2)                         # (n, near, 4, 3)
    places = np.einsum("nkoc,nkcx->nkox", options, corners[candidates])
    far = np.linalg.norm(places - p[:, :, None], axis=-1)
    far[..., 0] = np.where((inside >= 0).all(-1), far[..., 0], np.inf)
    best = far.reshape(len(points), -1).argmin(1)
    rows, column, option = np.arange(len(points)), best // 4, best % 4
    return candidates[rows, column], options[rows, column, option], far[rows, column, option]


def in_front(points: np.ndarray, faces: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """The frontmost place on a surface behind each (x, y)."""
    a, b, c = (points[faces[:, k]] for k in range(3))
    size = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    size = np.where(np.abs(size) < 1e-14, np.nan, size)
    found = []
    for x, y in xy:
        u = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / size
        v = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / size
        z = u * a[:, 2] + v * b[:, 2] + (1 - u - v) * c[:, 2]
        found.append(np.nanmax(np.where((u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6), z, -np.inf)))
    return np.column_stack([xy, found])


def align(points: np.ndarray, target: np.ndarray, weights: np.ndarray | None = None) -> np.ndarray:
    """Moves, turns and scales `points` onto `target`; the shape itself stays."""
    w = np.ones(len(points)) if weights is None else weights
    w = (w / w.sum())[:, None]
    p, t = points - (w * points).sum(0), target - (w * target).sum(0)
    u, s, vt = np.linalg.svd((w * p).T @ t)
    flip = np.array([1, 1, np.sign(np.linalg.det(u @ vt))])
    turn = u @ np.diag(flip) @ vt
    return p @ turn * ((s * flip).sum() / (w * p ** 2).sum()) + (w * target).sum(0)


def rim(faces: np.ndarray) -> list[np.ndarray]:
    """The open edges of the mask as rings: outer rim, mouth, both eyes; the largest first."""
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    edges, count = np.unique(edges, axis=0, return_counts=True)
    edges = edges[count == 1]
    n = faces.max() + 1
    graph = sp.coo_matrix((np.ones(len(edges)), edges.T), (n, n))
    _, label = sp.csgraph.connected_components(graph, directed=False)
    used = np.unique(edges)
    rings = [used[label[used] == k] for k in np.unique(label[used])]
    return sorted(rings, key=len, reverse=True)


# ---------------------------------------------------------------- the mask on the avatar

@dataclass
class FaceMap:
    mask_faces: np.ndarray      # triangles of the mask
    on_avatar: np.ndarray       # (1220, 3) the mask, pulled onto the avatar's head
    triangle: np.ndarray        # per skin point: the closest mask triangle
    share: np.ndarray           # ... and the share of its corners
    weight: np.ndarray          # 1 on the face, fading to 0 on the rest of the head


def outer_skin(points: np.ndarray, faces: np.ndarray, low: float) -> np.ndarray:
    """Triangles of the head that somebody can see: no mouth cavity, no eye sockets."""
    keep = np.flatnonzero((points[faces][:, :, 1] > low).all(1))
    seen = np.zeros(len(faces), bool)
    middle = points[faces[keep]].mean(1)
    for angle in np.radians([-80, -50, -20, 0, 20, 50, 80]):
        c, s = np.cos(angle), np.sin(angle)
        turn = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
        front = in_front(points @ turn, faces[keep], (middle @ turn)[:, :2])
        seen[keep[front[:, 2] - (middle @ turn)[:, 2] < 5e-4]] = True
    return faces[seen]


def eyelids(skin: np.ndarray, head: np.ndarray, columns: int = 23):
    """Edge of the left eye opening on the avatar (x > 0): for each x the upper and the lower lid."""
    ys = np.arange(1.500, 1.526, 0.00025)
    lids = []
    for x in np.linspace(0.0190, 0.0412, columns):
        z = in_front(skin, head, np.column_stack([np.full(len(ys), x), ys]))[:, 2]
        hole = np.flatnonzero(~np.isfinite(z) | (z < np.nanmax(np.where(np.isfinite(z), z, np.nan)) - 0.012))
        if len(hole) >= 4:
            lids.append([x, ys[hole[-1]] + 4e-4, ys[hole[0]] - 4e-4])
    return np.array(lids)


def eye_pins(mask: np.ndarray, ring: np.ndarray, skin: np.ndarray, head: np.ndarray, side: int) -> np.ndarray:
    """Where the points around one eye of the mask belong on the avatar's eyelids."""
    lids = eyelids(skin, head)
    x = mask[ring, 0] * side
    share = (x - x.min()) / np.ptp(x)
    # The corners of the mask's eye are not level, so "upper" means above the line between them.
    inner, outer = mask[ring[x.argmin()], 1], mask[ring[x.argmax()], 1]
    upper = mask[ring, 1] > inner + (outer - inner) * share
    column = lids[0, 0] + share * (lids[-1, 0] - lids[0, 0])
    y = np.where(upper, np.interp(column, lids[:, 0], lids[:, 1]), np.interp(column, lids[:, 0], lids[:, 2]))
    ends = (share < 0.02) | (share > 0.98)
    y[ends] = np.interp(column[ends], lids[:, 0], lids[:, 1:].mean(1))
    column[share < 0.02] -= 0.0014
    column[share > 0.98] += 0.0024
    place = in_front(skin, head, np.column_stack([column * side, y]))
    return place


def fit_mask(mask: np.ndarray, mask_faces: np.ndarray, skin: np.ndarray, skin_faces: np.ndarray) -> FaceMap:
    head = outer_skin(skin, skin_faces, low=1.37)
    spots = np.array(SPOTS) / 1000
    spots = np.vstack([spots, spots[spots[:, 0] > 0] * [-1, 1, -1, 1]])
    from_, to = in_front(mask, mask_faces, spots[:, :2]), in_front(skin, head, spots[:, 2:])
    ok = np.isfinite(from_[:, 2]) & np.isfinite(to[:, 2])
    from_, to = from_[ok], to[ok]
    eyes = rim(mask_faces)[2:4]
    pinned = np.concatenate(eyes)
    lids = np.concatenate([eye_pins(mask, ring, skin, head, int(np.sign(mask[ring, 0].mean()))) for ring in eyes])
    from_, to = np.vstack([from_, mask[pinned]]), np.vstack([to, lids])

    # What is left of the eye sockets would pull the eyelids in.
    middle = skin[head].mean(1)
    edge = lids[cKDTree(lids[:, :2]).query(middle[:, :2])[1]]
    around = np.array([[lids[k:k + len(eyes[0]), 0].min(), lids[k:k + len(eyes[0]), 0].max()] for k in (0, len(eyes[0]))])
    near_eye = ((middle[:, None, 0] > around[:, 0]) & (middle[:, None, 0] < around[:, 1])).any(1) & (np.abs(middle[:, 1] - 1.513) < 0.012)
    head = head[~(near_eye & (middle[:, 2] < edge[:, 2] - 0.004))]

    # First a smooth pull by the spots, then step by step onto the surface while neighbours stay together.
    fitted = mask + RBFInterpolator(from_, to - from_, kernel="linear", smoothing=1e-4)(mask)
    n = len(mask)
    pairs = np.unique(np.sort(np.concatenate([mask_faces[:, [0, 1]], mask_faces[:, [1, 2]], mask_faces[:, [2, 0]]]), 1), axis=0)
    links = sp.coo_matrix((np.ones(len(pairs)), pairs.T), (n, n))
    links = links + links.T
    smooth = sp.eye(n) - sp.diags(1 / np.asarray(links.sum(1)).ravel()) @ links
    tri, share, _ = closest(from_, mask, mask_faces)
    pins = sp.csr_matrix((share.ravel(), (np.repeat(np.arange(len(tri)), 3), mask_faces[tri].ravel())), (len(tri), n))
    for stiffness in np.geomspace(30, 1.0, 14):
        tri, share, _ = closest(fitted, skin, head)
        goal = np.einsum("nc,ncx->nx", share, skin[head[tri]])
        facing = (corner_normals(fitted, mask_faces) * np.cross(
            skin[head[tri, 1]] - skin[head[tri, 0]], skin[head[tri, 2]] - skin[head[tri, 0]])).sum(1) > 0
        facing[pinned] = False
        trust = sp.diags(facing.astype(float))
        system = trust + stiffness * smooth.T @ smooth + 20 * pins.T @ pins
        change = splu(system.tocsc()).solve(trust @ (goal - fitted) + 20 * pins.T @ (to - pins @ fitted))
        fitted = fitted + change

    triangle, share, far = closest(skin, fitted, mask_faces)
    # Points on the open edge belong to the head around the mask; the closer to the rim, the less they follow.
    outer = rim(mask_faces)[0]
    from_rim = cKDTree(fitted[outer]).query(skin)[0]
    place = np.einsum("nc,ncx->nx", share, fitted[mask_faces[triangle]])
    outside = np.isin(mask_faces[triangle], outer).any(1) & (far > 0.003)
    weight = np.where(outside, np.exp(-(np.linalg.norm(skin - place, axis=1) / 0.035) ** 2), 1.0)
    weight[far > 0.09] = 0
    return FaceMap(mask_faces, fitted, triangle, share, weight)


# ---------------------------------------------------------------- shape

def face_move(face: FaceMap, scanned: np.ndarray, skin: np.ndarray, eyeballs: np.ndarray) -> np.ndarray:
    """How far every skin point moves to get the shape of the scanned face. The size of the head stays the avatar's.

    `eyeballs`: True for points of the eyeballs. They move as a whole, so they stay round.
    """
    rings = rim(face.mask_faces)
    inner = np.ones(len(scanned))
    inner[rings[0]] = 0.2                                   # the rim is the least certain part of a scan
    move = align(scanned, face.on_avatar, inner) - face.on_avatar
    result = np.einsum("nc,ncx->nx", face.share, move[face.mask_faces[face.triangle]]) * face.weight[:, None]
    for ring in rings[2:4]:
        side = np.sign(face.on_avatar[ring, 0].mean())
        result[eyeballs & (np.sign(skin[:, 0]) == side)] = move[ring].mean(0)
    return result


def eyeballs(skin: np.ndarray, ids: np.ndarray) -> np.ndarray:
    """Points of the avatar's own eyeballs; `ids` are the numbers in the MakeHuman base mesh."""
    return (ids >= 13380) & (skin[:, 1] > 1.49) & (skin[:, 2] > 0.08)


# ---------------------------------------------------------------- texture

@dataclass
class TextureMap:
    """For every pixel of the skin texture that lies on the face: its place on the mask."""
    size: int
    pixels: np.ndarray          # (n, 2) row, column
    triangle: np.ndarray
    share: np.ndarray
    blend: np.ndarray           # 1 = only the photo, 0 = only the standard skin
    inward: np.ndarray          # metres to the edge of the mask


def map_texture(face: FaceMap, points: np.ndarray, faces: np.ndarray, uv: np.ndarray, size: int = 2048) -> TextureMap:
    """`points`, `faces`, `uv`: the skin as it is in the avatar file."""
    head = {tuple(np.sort(f)) for f in _positions(points, outer_skin(points, faces, 1.37))}
    keep = np.array([tuple(np.sort(f)) in head for f in _positions(points, faces)])
    rows, places = [], []
    for f in faces[keep]:
        x, y = uv[f, 0] * size - 0.5, (1 - uv[f, 1]) * size - 0.5
        x0, x1, y0, y1 = int(np.floor(x.min())) - 1, int(np.ceil(x.max())) + 1, int(np.floor(y.min())) - 1, int(np.ceil(y.max())) + 1
        area = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(area) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        u = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / area
        v = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / area
        inside = (u >= -0.05) & (v >= -0.05) & (u + v <= 1.05)
        rows.append(np.column_stack([gy[inside], gx[inside]]))
        places.append(np.stack([u, v, 1 - u - v], -1)[inside] @ points[f])
    pixels, first = np.unique(np.concatenate(rows).clip(0, size - 1), axis=0, return_index=True)
    places = np.concatenate(places)[first]

    parts = [closest(part, face.on_avatar, face.mask_faces) for part in np.array_split(places, len(places) // 20000 + 1)]
    triangle, share, far = (np.concatenate([p[k] for p in parts]) for k in range(3))
    from_rim = cKDTree(_dense(face.on_avatar, face.mask_faces)).query(places)[0]
    blend = np.clip((from_rim - 0.003) / 0.026, 0, 1) * (far < 0.004)
    keep = blend > 0
    return TextureMap(size, pixels[keep], triangle[keep], share[keep], (blend * blend * (3 - 2 * blend))[keep], from_rim[keep])


def _positions(points, faces):
    _, same = np.unique(points.round(6), axis=0, return_inverse=True)
    return same.ravel()[faces]


def _dense(points, faces):
    """The outer rim of the mask as many close points."""
    ring = set(rim(faces)[0].tolist())
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    edges, count = np.unique(edges, axis=0, return_counts=True)
    edges = np.array([e for e, c in zip(edges, count) if c == 1 and e[0] in ring])
    steps = np.linspace(0, 1, 8)[:, None, None]
    return (points[edges[:, 0]] * (1 - steps) + points[edges[:, 1]] * steps).reshape(-1, 3)


def face_texture(where: TextureMap, face: FaceMap, scanned: np.ndarray, photos: list[tuple[Image.Image, np.ndarray]],
                 standard: Image.Image, room: float = 1.35):
    """The skin texture with the photographed face in it, plus the colour of the skin (linear light).

    `photos`: the front photo first; each with the places of the 1220 mask points in it, 0...1.
    `standard`: the texture of notebook 12, already divided by its own skin colour.
    """
    faces = face.mask_faces
    solid = np.linalg.norm(np.cross(scanned[faces[:, 1]] - scanned[faces[:, 0]], scanned[faces[:, 2]] - scanned[faces[:, 0]]), axis=1)
    corners = faces[where.triangle]
    size, rows, columns = where.size, where.pixels[:, 0], where.pixels[:, 1]
    cheeks = np.isin(where.triangle, _cheeks(face))

    def spread(values, wide):                               # blurs over the face in the texture
        grid = np.zeros((size, size))
        grid[rows, columns] = values
        return gaussian_filter(grid, wide * size)[rows, columns]

    looks, trusts, skin = [], [], None
    for number, (photo, spots) in enumerate(photos):
        image = (np.asarray(photo.convert("RGB")).astype(float) / 255) ** 2.2
        spot = spots * [image.shape[1], image.shape[0]]
        a, b = spot[faces[:, 1]] - spot[faces[:, 0]], spot[faces[:, 2]] - spot[faces[:, 0]]
        flat = -(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])     # shrinks when a part of the face turns away from the camera
        seen = flat * np.sign(flat.sum()) / np.maximum(solid, 1e-12)        # either way round, in case the photo is a mirror image
        seen = np.clip(seen / np.percentile(seen, 95), 0, 1)
        amount = np.zeros((len(scanned), 2))
        for k in range(3):
            np.add.at(amount, faces[:, k], np.column_stack([seen * solid, solid]))
        seen = amount[:, 0] / np.maximum(amount[:, 1], 1e-12)
        trust = np.clip((np.einsum("nc,nc->n", where.share, seen[corners]) - 0.3) / 0.7, 0, 1)
        at = np.einsum("nc,ncx->nx", where.share, spot[corners]) - 0.5
        colour = np.stack([map_coordinates(image[..., c], [at[:, 1], at[:, 0]], order=1, mode="nearest") for c in range(3)], 1)
        light = colour @ [0.3, 0.59, 0.11]

        # Shine is much brighter than the skin around it and has lost its colour. Another photo may know better.
        usual = np.median(light[(trust > 0.4) & cheeks]) if ((trust > 0.4) & cheeks).any() else np.median(light)
        shiny = _step(light / usual, 1.7, 2.6) * _step(colour.min(1) / np.maximum(colour.max(1), 1e-6), 0.35, 0.7)
        shiny = np.maximum(shiny, _step(colour.max(1), 0.85, 0.97))
        trust = trust * (1 - np.clip(spread(shiny, 0.006) * 4, 0, 1))

        # Light from one side would stay on the avatar whichever way it turns, so most of the slow changes are taken out.
        # Done for every photo by itself: after that they match wherever they meet.
        known = (trust > 0.05) * 1.0
        slow = spread(light * known, 0.03) / np.maximum(spread(known, 0.03), 1e-3)
        even = colour / np.maximum(slow, usual * 0.2)[:, None] ** 0.85
        good = (trust > 0.3) & cheeks
        middle = np.median(even[good if good.sum() > 200 else trust > 0.2], axis=0)
        looks.append(even / middle)
        trusts.append(trust)
        if number == 0:
            # The colour of the whole body: from all over the face, without shine (the brightest part) and without
            # brows, eyes, lips and shadows (the darkest part).
            face_light = light[trust > 0.3]
            low, high = np.percentile(face_light, [30, 65])
            skin = np.median(colour[(trust > 0.3) & (light > low) & (light < high)], axis=0)

    # Two photos never match to the pixel, and mixing them doubles every edge. So the front photo decides wherever it
    # sees the face well, and the sides only fill in the rest.
    front = _step(trusts[0], 0.1, 0.5)
    trusts = [trusts[0] * front + 1e-6] + [t ** 2 * (1 - front) for t in trusts[1:]]
    total = np.sum(trusts, axis=0)
    relative = sum(l * t[:, None] for l, t in zip(looks, trusts)) / total[:, None]
    # Back to "1 is the skin colour", with the same choice of pixels as above.
    bright = relative @ [0.3, 0.59, 0.11]
    low, high = np.percentile(bright[total > 0.1], [30, 65])
    relative = relative / np.median(relative[(total > 0.1) & (bright > low) & (bright < high)], axis=0)
    bright = relative @ [0.3, 0.59, 0.11]
    calm = np.where(bright > 1.06, 1.06 + 0.2 * np.tanh((bright - 1.06) / 0.5), bright)     # shine belongs to the light
    place = np.einsum("nc,ncx->nx", where.share, face.on_avatar[corners])
    lips = 1 - _step(np.hypot(place[:, 0] / 0.027, (place[:, 1] - 1.4445) / 0.0125), 0.9, 1.3)
    pale = (_step(bright, 1.0, 1.35) * 0.8 * (1 - lips))[:, None]                           # and it washes the colour out
    relative = relative * (calm / np.maximum(bright, 1e-6))[:, None] * (1 - pale) + calm[:, None] * pale

    # Hair over the forehead is not skin: above the brows dark pixels, and what is close to them, are left out.
    height = np.einsum("nc,nc->n", where.share, face.on_avatar[corners][:, :, 1])
    hair = np.zeros((size, size))
    hair[rows, columns] = (height > 1.538) & (bright < 0.55)
    hair = np.clip(gaussian_filter(hair, size * 0.004) * 4, 0, 1)[rows, columns]

    texture = (np.asarray(standard.convert("RGB").resize((size, size), Image.LANCZOS)).astype(float) / 255) ** 2.2
    texture = texture / np.median(texture[rows, columns][cheeks], axis=0)       # the standard cheek becomes the skin colour
    grey = texture @ [0.3, 0.59, 0.11]
    texture = texture * 0.4 + grey[..., None] * 0.6         # its pink ears and neck belong to somebody else

    # Face and head have to meet in the same tone. The slow difference between them is taken away: completely at the edge
    # of the face, fading out towards the middle, so the features stay as they are.
    here = texture[rows, columns]
    usable = (total > 0.05) * (1 - hair)
    wide = 0.02
    mass = np.maximum(spread(usable, wide), 1e-3)
    ours = np.stack([spread(relative[:, c] * usable, wide) for c in range(3)], 1) / mass[:, None]
    theirs = np.stack([spread(here[:, c] * usable, wide) for c in range(3)], 1) / mass[:, None]
    edge = 1 - _step(where.inward, 0.006, 0.045)
    relative = relative * np.clip(theirs / np.maximum(ours, 1e-3), 0.5, 2.0) ** edge[:, None]
    texture = np.clip(texture / room, 0, 1)
    share = (where.blend * np.clip(total / 0.05, 0, 1) * (1 - hair))[:, None]
    texture[rows, columns] = texture[rows, columns] * (1 - share) + np.clip(relative / room, 0, 1) * share
    return Image.fromarray((texture ** (1 / 2.2) * 255).round().astype(np.uint8)), skin


def dark_eyes(image: Image.Image) -> Image.Image:
    """The MakeHuman eye with a nearly black-brown iris and a white that is less bright."""
    colour = (np.asarray(image.convert("RGB")).astype(float) / 255) ** 2.2
    light = colour @ [0.3, 0.59, 0.11]
    white = _step(colour.min(-1) / np.maximum(colour.max(-1), 1e-6), 0.55, 0.85)[..., None]
    iris = light[..., None] * np.array([1.0, 0.72, 0.52]) * 0.75
    result = np.where(light[..., None] > 0, colour * 0.5 * white + iris * (1 - white), 0)
    return Image.fromarray((np.clip(result, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8))


def _step(x, low, high):
    x = np.clip((x - low) / (high - low), 0, 1)
    return x * x * (3 - 2 * x)


def _cheeks(face: FaceMap) -> np.ndarray:
    middle = face.on_avatar[face.mask_faces].mean(1) * 1000
    return np.flatnonzero((np.abs(np.abs(middle[:, 0]) - 36) < 12) & (np.abs(middle[:, 1] - 1487) < 11))


# ---------------------------------------------------------------- looking at the result

def paint(pieces: list, degrees: float, middle=(0.0, 1.51), scale: float = 2400, size=(600, 700)) -> Image.Image:
    """A simple picture of textured pieces: [(points, faces, uv, texture, tint in linear light), ...]."""
    width, height = size
    angle = np.radians(degrees)
    c, s = np.cos(angle), np.sin(angle)
    turn = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    picture = np.full((height, width, 3), 0.03)
    depth = np.full((height, width), -np.inf)
    sun = np.array([-0.35, 0.4, 0.85])
    for points, faces, uv, texture, tint in pieces:
        turned = points @ turn
        _, same = np.unique(points.round(5), axis=0, return_inverse=True)
        same = same.ravel()
        normal = corner_normals(_first(turned, same), same[faces])[same]
        image = np.asarray(texture.convert("RGBA")).astype(float) / 255
        rows, columns = image.shape[:2]
        x = width / 2 + (turned[:, 0] - middle[0]) * scale
        y = height / 2 - (turned[:, 1] - middle[1]) * scale
        for f in faces:
            a, b = x[f], y[f]
            x0, x1 = max(0, int(a.min())), min(width - 1, int(a.max()) + 1)
            y0, y1 = max(0, int(b.min())), min(height - 1, int(b.max()) + 1)
            area = (b[1] - b[2]) * (a[0] - a[2]) + (a[2] - a[1]) * (b[0] - b[2])
            if x1 < x0 or y1 < y0 or abs(area) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
            u = ((b[1] - b[2]) * (gx - a[2]) + (a[2] - a[1]) * (gy - b[2])) / area
            v = ((b[2] - b[0]) * (gx - a[2]) + (a[0] - a[2]) * (gy - b[2])) / area
            share = np.stack([u, v, 1 - u - v], -1)
            z = share @ turned[f, 2]
            hit = (share >= -1e-3).all(-1) & (z > depth[y0:y1 + 1, x0:x1 + 1])
            if not hit.any():
                continue
            place = share[hit] @ uv[f]
            pixel = image[((1 - place[:, 1] % 1) * rows).astype(int).clip(0, rows - 1), (place[:, 0] % 1 * columns).astype(int).clip(0, columns - 1)]
            facing = share[hit] @ normal[f]
            facing *= np.where(facing[:, 2:] < 0, -1, 1)
            light = 0.55 + 0.6 * np.clip(facing @ sun, 0, 1)
            solid = pixel[:, 3] > 0.45
            gy, gx = gy[hit][solid], gx[hit][solid]
            picture[gy, gx] = (pixel[solid, :3] ** 2.2 * tint * light[solid, None]).clip(0, 1)
            depth[gy, gx] = z[hit][solid]
    return Image.fromarray((picture ** (1 / 2.2) * 255).round().astype(np.uint8))


def _first(points, same):
    merged = np.zeros((same.max() + 1, 3))
    merged[same] = points
    return merged
