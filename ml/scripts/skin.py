"""Sharp skin for the scanned head (F2). Used by `ml/notebooks/avatar/17_kulit.ipynb`.

Until here the head has one colour per point, every 2 mm. The photos know ten times more. Here the head gets a texture: the
even tone stays the one of the head, all fine detail (pores, lips, moles, brows) comes from the photo that sees each spot
best. From the same detail follow small bumps, and how oily the skin shines.
Head space is the one of `head_scan`: metres, y up, facing +z.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

import hair
import head_scan
import neck
from eyes import Mesh

LIGHT = np.array([0.3, 0.59, 0.11], np.float32)
WIDE, HIGH = 4096, 6144                 # pixels of the texture; the chest is above the head
FINE = 0.00015                          # metres per pixel


@dataclass
class Skin:
    """The head as a mesh with a texture. Points at the edge of a patch are there twice, once per patch."""
    points: np.ndarray
    faces: np.ndarray
    places: np.ndarray                  # where each point is in the texture, 0...1 from the bottom left
    colour: np.ndarray                  # (HIGH, WIDE, 3), linear light
    rough: np.ndarray                   # 0 is a mirror, 1 is chalk
    height: np.ndarray                  # bumps in metres
    source: np.ndarray                  # which point of the head each point was
    tone: np.ndarray                    # the even colour of the neck, for the rest of the body


# ---------------------------------------------------------------- the outside only

def outside(head: Mesh, eyeballs: list[np.ndarray], directions: int = 90, cell: float = 0.0012) -> Mesh:
    """Leaves out everything that cannot be seen from any side: the walls inside the head. The eyeballs, and a lid on the
    neck, keep the looks out of the openings."""
    floor = head.points[:, 1].min()
    ring = head.points[head.points[:, 1] < floor + 0.004]
    spots = np.random.default_rng(0).random((40000, 2)) * np.ptp(ring[:, [0, 2]], axis=0) + ring[:, [0, 2]].min(0)
    lid = np.column_stack([spots[:, 0], np.full(len(spots), floor + 0.001), spots[:, 1]])
    plugs = np.vstack([lid, *eyeballs])
    middle = head.points[head.faces].mean(1)
    corner = head.points[head.faces]
    facing = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    seen = np.zeros(len(head.faces), bool)
    k = np.arange(directions) + 0.5                             # evenly spread over a ball
    slope, turn = np.arccos(1 - 2 * k / directions), np.pi * (1 + 5 ** 0.5) * k
    for way in np.stack([np.sin(slope) * np.cos(turn), np.cos(slope), np.sin(slope) * np.sin(turn)], 1):
        side = np.cross(way, [0.3, 0.9, 0.1])
        side /= np.linalg.norm(side)
        up = np.cross(way, side)
        dots = np.concatenate([middle, head.points, plugs])
        x, y = ((dots @ side + 0.3) / cell).astype(int), ((dots @ up + 0.3) / cell).astype(int)
        spot, far = y * 600 + x, dots @ way
        nearest = np.full(600 * 600, -9.0)
        np.maximum.at(nearest, spot, far)
        nearest = cv2.dilate(nearest.reshape(600, 600), np.ones((3, 3), np.uint8)).ravel()
        seen |= (far[: len(middle)] > nearest[spot[: len(middle)]] - 0.0025) & (facing @ way > 0)
    ring = np.zeros(len(head.points), bool)                     # and their neighbours, so there are no holes
    ring[head.faces[seen]] = True
    keep = ring[head.faces].sum(1) >= 2
    links = head.faces[keep]                                    # crumbs that hang together with nothing go too
    a, b = links[:, [0, 1, 2]].ravel(), links[:, [1, 2, 0]].ravel()
    _, name = connected_components(coo_matrix((np.ones(len(a)), (a, b)), (len(head.points),) * 2), directed=False)
    main = np.bincount(name[links[:, 0]]).argmax()
    keep[keep] = name[links[:, 0]] == main
    used = np.unique(head.faces[keep])
    number = np.full(len(head.points), -1)
    number[used] = np.arange(len(used))
    return _patched(Mesh(head.points[used], number[head.faces[keep]], head.colours[used]))


def _patched(head: Mesh, widest: float = 0.008) -> Mesh:
    """Closes the small holes, each with a fan of faces around its middle. The eyes and the neck are wider and stay open."""
    faces = head.faces
    sides = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    known = set(map(tuple, sides.tolist()))
    rim = np.array([(a, b) for a, b in known if (b, a) not in known])
    if not len(rim):
        return head
    count = len(head.points)
    _, name = connected_components(coo_matrix((np.ones(len(rim)), (rim[:, 0], rim[:, 1])), (count, count)), directed=False)
    points, colours, more = [head.points], [head.colours], [faces]
    for hole in np.unique(name[rim[:, 0]]):
        edge = rim[name[rim[:, 0]] == hole]
        around = np.unique(edge)
        if np.ptp(head.points[around], axis=0).max() > widest:
            continue
        points.append(head.points[around].mean(0, keepdims=True))
        colours.append(head.colours[around].mean(0, keepdims=True))
        more.append(np.column_stack([edge[:, 1], edge[:, 0], np.full(len(edge), count)]))
        count += 1
    return Mesh(np.vstack(points), np.vstack(more), np.vstack(colours))


# ---------------------------------------------------------------- laying the head flat

def unfold(head: Mesh, chest: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cuts the head into patches that lie flat with little stretch: around the head like a label on a bottle, under the
    chin, the crown, the front and back of each ear, and the chest like a paper collar. Returns the old number of every point, the faces, the places."""
    points, faces = head.points, head.faces
    corner = points[faces]
    normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    smooth = head_scan._normals(points, faces)
    spread = head_scan._neighbours(faces, len(points))
    for _ in range(20):
        smooth = spread @ smooth
    broad = smooth[faces].mean(1)
    broad /= np.maximum(np.linalg.norm(broad, axis=1, keepdims=True), 1e-9)
    middle = corner.mean(1)

    around, chin, crown, ears = 0, 1, 2, (3, 4, 5, 6)
    patch = np.full(len(faces), around)
    patch[(broad[:, 1] < -0.62) & (middle[:, 1] < -0.045) & (middle[:, 2] > -0.05)] = chin
    patch[(broad[:, 1] > 0.72) & (middle[:, 1] > 0.09)] = crown
    ear = (np.abs(middle[:, 0]) > 0.072) & (middle[:, 1] > -0.05) & (middle[:, 1] < 0.060) & (middle[:, 2] > -0.060) & (middle[:, 2] < 0.012)
    outer = normal[:, 0] * np.sign(middle[:, 0]) > -0.1
    left = middle[:, 0] > 0
    for number, which in zip(ears, (ear & left & outer, ear & left & ~outer, ear & ~left & outer, ear & ~left & ~outer)):
        patch[which] = number
    if chest is not None:
        patch[chest] = 7

    axis = np.array([0.0, -0.035])
    old, new_faces, places = [], np.empty_like(faces), []
    first = 0
    #        left, bottom of the patch in the texture, and pixels per metre
    room = {around: (0, 0, 1 / FINE), chin: (0, 2560, 1 / FINE), crown: (1150, 2560, 0.6 / FINE), 3: (2300, 2560, 1 / FINE),
            4: (2800, 2560, 0.7 / FINE), 5: (3250, 2560, 1 / FINE), 6: (3750, 2560, 0.7 / FINE), 7: (0, 4096, 0.68 / FINE)}
    for number, (left_edge, bottom, scale) in room.items():
        mine = np.flatnonzero(patch == number)
        if not len(mine):
            continue
        if number == around:                                    # the cut is at the back; faces across it get their own points
            angle = np.arctan2(points[:, 0] - axis[0], points[:, 2] - axis[1])
            a = angle[faces[mine]]
            across = np.ptp(a, axis=1) > np.pi
            a[across] = np.where(a[across] < 0, a[across] + 2 * np.pi, a[across])
            key = faces[mine] + len(points) * (a > np.pi)
            used, where = np.unique(key, return_inverse=True)
            real = used % len(points)
            turn = angle[real] + 2 * np.pi * (used >= len(points))
            flat = np.stack([(turn + np.pi) * 0.090, points[real, 1] + 0.150], 1)
        else:
            used, where = np.unique(faces[mine], return_inverse=True)
            real = used
            p = points[real]
            if number == 7:                                     # further from the neck is further from the middle
                ring = points[np.intersect1d(used, faces[patch == around])]
                down = cKDTree(ring).query(p)[0] + 0.057
                turn = np.arctan2(p[:, 0] - ring[:, 0].mean(), p[:, 2] - ring[:, 2].mean())
                p = np.stack([np.sin(turn) * down, 0 * down, np.cos(turn) * down], 1)
            flat = {chin: np.stack([p[:, 0], p[:, 2]], 1), 7: np.stack([p[:, 0], p[:, 2]], 1), crown: np.stack([p[:, 0], -p[:, 2]], 1)}.get(number, np.stack([p[:, 2] * (1 if number in (4, 5) else -1), p[:, 1]], 1))
            flat = flat - flat.min(0)
        place = np.array([left_edge + 12, bottom + 12]) + flat * scale
        new_faces[mine] = where.reshape(-1, 3) + first
        old.append(real)
        places.append(place)
        first += len(real)
    places = np.concatenate(places)
    return np.concatenate(old), new_faces, places / [WIDE, HIGH]


# ---------------------------------------------------------------- painting

def _fill(places: np.ndarray, faces: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Spreads values of points over the texture. Also returns which pixels belong to a face."""
    at = places * [WIDE, HIGH]
    corner = at[faces]
    long = np.linalg.norm(corner[:, [1, 2, 0]] - corner, axis=2).max(1)
    canvas = np.zeros((HIGH * WIDE, values.shape[1]), np.float32)
    there = np.zeros(HIGH * WIDE, bool)
    for low, high in ((0, 3), (3, 6), (6, 11), (11, 18), (18, 30), (30, 60), (60, 140)):
        some = faces[(long >= low) & (long < high)]
        if not len(some):
            continue
        n = int(high * 1.45) + 1
        grid = (np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)]) / n).astype(np.float32)
        for piece in np.array_split(some, max(1, len(some) * len(grid) // 4_000_000)):
            spot = np.einsum("dk,fkx->dfx", grid, at[piece].astype(np.float32)).reshape(-1, 2).astype(int)
            index = (HIGH - 1 - np.clip(spot[:, 1], 0, HIGH - 1)) * WIDE + np.clip(spot[:, 0], 0, WIDE - 1)
            canvas[index] = np.einsum("dk,fkx->dfx", grid, values[piece].astype(np.float32)).reshape(-1, values.shape[1])
            there[index] = True
    return canvas.reshape(HIGH, WIDE, -1), there.reshape(HIGH, WIDE)


def _blur(picture: np.ndarray, there: np.ndarray, metres: float) -> np.ndarray:
    """Blurs inside the patches only. Done on a smaller picture, which looks the same and is much faster."""
    sigma = metres / FINE
    shrink = max(1, int(sigma / 4))
    size = (WIDE // shrink, HIGH // shrink)
    solid = cv2.resize(there.astype(np.float32), size, interpolation=cv2.INTER_AREA)
    small = cv2.resize(picture * there[..., None] if picture.ndim == 3 else picture * there, size, interpolation=cv2.INTER_AREA)
    small, solid = cv2.GaussianBlur(small, (0, 0), sigma / shrink), cv2.GaussianBlur(solid, (0, 0), sigma / shrink)
    small = small / np.maximum(solid, 1e-4)[..., None] if small.ndim == 3 else small / np.maximum(solid, 1e-4)
    return cv2.resize(small, (WIDE, HIGH), interpolation=cv2.INTER_LINEAR)


def paint(head: Mesh, views: list, haired: Mesh, eyeballs: list[np.ndarray], chest: np.ndarray | None = None, coarse: float = 0.0045,
          crisp: float = 1.0, seed: int = 0) -> Skin:
    """`head`: without hair, from notebook 16. `haired`: the head with its painted hair from notebook 15, to know where in
    the photos hair is in the way. `chest`: which faces lie on the chest, from `neck.one_piece`. `coarse`: detail smaller than this comes from the photos. `crisp`: how strong it is."""
    old, faces, places = unfold(head, chest)
    points, normals = head.points[old], head_scan._normals(head.points, head.faces)[old]
    values, there = _fill(places, faces, np.hstack([points, normals, head.colours[old]]))
    here = np.flatnonzero(there)
    values = values.reshape(-1, 9)[here]
    p, n, base = (values[:, k:k + 3].copy() for k in (0, 3, 6))
    del values
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)

    is_neck = head_scan._step(head_scan.below_jaw(p), 0.0, 0.014).astype(np.float32)

    # Every photo: its detail in logarithms, and how well it sees each spot.
    best, total = np.zeros((len(here), 3), np.float32), np.zeros(len(here), np.float32)
    middle, middle_total = np.zeros((len(here), 3), np.float32), np.zeros(len(here), np.float32)
    for view in views:
        if view.name in ("down", "behind"):
            continue
        seen = hair.visible(view, head.points, head_scan._normals(head.points, head.faces), slack=0.005) > 0
        square, x, y, across = np.concatenate([_sees(view, p[k:k + 1_000_000], n[k:k + 1_000_000], head, seen)
                                               for k in range(0, len(p), 1_000_000)], axis=1)
        x, y = x * view.image.shape[1] - 0.5, y * view.image.shape[0] - 0.5
        free = 1 - cv2.dilate((hair._mask(view, haired) > 0.3).astype(np.uint8), np.ones((31, 31), np.uint8)).astype(np.float32)
        free = cv2.GaussianBlur(free, (0, 0), 8)
        weight = np.clip((square - 0.25) / 0.6, 0, 1) ** 2 * map_coordinates(free, [y, x], order=1, mode="nearest")
        weight = weight * (0.22 / across) ** 3 * {"near": 1.6, "up": 0.25}.get(view.name, 1.0)
        clear = np.clip((distance_transform_edt(view.skin) - 8) / 22, 0, 1).astype(np.float32)          # not the shadow of the collar
        ratio = view.skin.shape[0] / view.image.shape[0]
        weight = weight * np.where(p[:, 1] < head_scan.NECK, map_coordinates(clear, [y * ratio, x * ratio], order=1), 1)
        good = np.flatnonzero(weight > 0.004)
        colour = np.stack([map_coordinates(view.image[..., k], [y[good], x[good]], order=1, mode="nearest") for k in range(3)], 1)
        colour = np.log(np.maximum(colour, 0.002)).astype(np.float32)
        sheet, solid = np.zeros((HIGH, WIDE, 3), np.float32), np.zeros((HIGH, WIDE), bool)
        sheet.reshape(-1, 3)[here[good]] = colour
        solid.reshape(-1)[here[good]] = True
        soft = _blur(sheet, solid, coarse)
        detail = (sheet - soft).reshape(-1, 3)[here]
        broad = (soft - _blur(sheet, solid, 0.020)).reshape(-1, 3)[here]
        edge = np.clip(distance_transform_edt(cv2.resize(solid.astype(np.uint8), (WIDE // 4, HIGH // 4), interpolation=cv2.INTER_AREA)) / 12, 0, 1)
        weight = weight * cv2.resize(edge.astype(np.float32), (WIDE, HIGH)).reshape(-1)[here]
        middle += weight[:, None] * broad
        middle_total += weight
        weight = weight ** 5                                    # nearly only the best one, so nothing is seen double
        best += weight[:, None] * detail
        total += weight
    best /= np.maximum(total, 1e-12)[:, None]
    middle /= np.maximum(middle_total, 1e-6)[:, None]
    trust = np.clip(total / 1e-6, 0, 1)

    # Shine is not a colour of the skin: bright and without the red of the skin around it.
    light = best @ LIGHT
    pale = best[:, 0] - best[:, 2]
    shine = np.clip((light - 0.10) / 0.25, 0, 1) * np.clip((0.02 - pale) / 0.12, 0, 1)
    best = best * (1 - 0.85 * shine)[:, None]
    best = np.where(best > 0, 0.45 * np.tanh(best / 0.45), 1.6 * np.tanh(best / 1.6)) * trust[:, None] * crisp

    # The camera is out of focus on the neck and has not seen the nape. There the skin goes on like on the cheeks.
    noise = np.random.default_rng(seed)
    best = best * (1 - 0.5 * is_neck)[:, None] + (_like_cheek(best, here, p, noise) * is_neck[:, None]) * crisp
    sure = np.clip(middle_total / 0.02, 0, 1)[:, None]
    grey = (middle @ LIGHT)[:, None]                            # most of its light and dark is shadow, its hue is skin
    middle = 0.06 * np.tanh((0.45 * (middle - grey) + 0.40 * grey) / 0.06) * sure + _blotches(noise).reshape(-1, 3)[here] * (1 - 0.6 * sure)

    # Next to the eyes the skin turns away so fast that the photo slips off it.
    for ball in eyeballs:
        centre = (ball.min(0) + ball.max(0)) / 2
        round_eye = np.linalg.norm((p - centre)[:, :2] / [0.022, 0.012], axis=1) < 1
        inner = np.abs(p[:, 0]) < np.abs(centre[0]) - 0.011
        steep = round_eye & inner & (np.abs(p[:, 0]) > 0.010)
        best[steep] = np.clip(best[steep], -0.30, 0.30)

    sheet = np.zeros((HIGH, WIDE, 3), np.float32)
    flat = sheet.reshape(-1, 3)
    flat[here] = np.log(np.maximum(base, 0.002))
    even = _blur(sheet, there, coarse).reshape(-1, 3)[here]
    # Lamps, screen and wall leave yellow and pink patches. The hue of skin changes slowly, its brightness may stay.
    wide = _blur(sheet, there, 0.016).reshape(-1, 3)[here]
    hue, slow = even - (even @ LIGHT)[:, None], wide - (wide @ LIGHT)[:, None]
    lips = lips_at(p, np.exp(even))[:, None]
    even = (even @ LIGHT)[:, None] + hue + 0.65 * (1 - lips) * (slow - hue)
    lid = np.clip((np.abs(np.log(np.maximum(base, 0.002)) - even) @ LIGHT - 0.5) / 0.3, 0, 1)[:, None] * (1 - trust)[:, None]     # the pink rim of the eyes
    tone = even * trust[:, None] + np.log(np.maximum(base, 0.002)) * (1 - trust)[:, None]
    # The neck gets the hue of the face; the lamp made them differ.
    face = (p[:, 2] > 0.02) & (np.abs(p[:, 0]) > 0.022) & (np.abs(p[:, 0]) < 0.060) & (p[:, 1] > -0.055) & (p[:, 1] < 0.0) & (trust > 0.5)
    change = np.median(tone[face], axis=0) - np.median(tone[is_neck > 0.99], axis=0)
    change = change - 0.7 * (change @ LIGHT)
    tone = tone + (middle + change) * is_neck[:, None]
    body_tone = np.exp(np.median(tone[is_neck > 0.99], axis=0))
    tone = tone * (1 - lid) + np.log(np.maximum(base, 0.002)) * lid
    flat[here], hairy = brown(np.exp(tone + best), p)

    # Pores: what the photo shows as small dark dots, and finer ones it cannot show.
    grey = np.zeros((HIGH, WIDE), np.float32)
    grey.reshape(-1)[here] = best @ LIGHT
    small = grey - _blur(grey, there, 0.0007)
    fine = _pores(noise)
    bare = np.ones((HIGH, WIDE), np.float32)                    # brows are hairs, not furrows
    bare.reshape(-1)[here] = 1 - 0.85 * hairy
    calm = np.zeros((HIGH, WIDE), np.float32)                   # towards the shoulders the patch is stretched, and the pores with it
    outward = (p[:, [0, 2]] + [0.0, 0.035]) / np.maximum(np.linalg.norm(p[:, [0, 2]] + [0.0, 0.035], axis=1, keepdims=True), 1e-6)
    upright = np.maximum(np.abs((outward * n[:, [0, 2]]).sum(1)), head_scan._step(p[:, 1], -0.065, -0.050))
    calm.reshape(-1)[here] = np.where(here < (HIGH - 4096) * WIDE, 1, head_scan._step(upright, 0.35, 0.7))
    fine = fine * calm
    bump = 0.00006 * np.clip(small / 0.12, -1.5, 1.0) * bare + 0.000022 * fine
    height = np.where(there, bump * calm, 0).astype(np.float32)

    # Oily on the nose and the forehead, moist lips, dry cheeks.
    nose = np.exp(-((p[:, 0] / 0.017) ** 2 + ((p[:, 1] + 0.004) / 0.028) ** 2)) * (p[:, 2] > 0.05)
    brow = np.exp(-((p[:, 0] / 0.045) ** 2 + ((p[:, 1] - 0.072) / 0.022) ** 2)) * (p[:, 2] > 0.02)
    lips = lips[:, 0]
    rough = np.full((HIGH, WIDE), 0.52, np.float32)
    rough.reshape(-1)[here] = 0.52 - 0.10 * nose - 0.06 * brow - 0.14 * lips - 0.05 * np.clip(shine, 0, 1)
    rough.reshape(-1)[here] += 0.38 * hairy
    rough += 0.035 * fine * there

    colour = _bleed(sheet, there)
    return Skin(points, faces, places, colour, np.clip(_bleed(rough, there), 0.25, 0.9), _bleed(height, there), old, body_tone)


def brown(colours: np.ndarray, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """In the dark the camera sees purple, but brows, lashes and the shade of the lids are brown. Also returns where."""
    light = colours @ LIGHT
    face = (points[:, 2] > 0.02) & (points[:, 1] > 0.012) & (points[:, 1] < 0.066)
    usual = np.median(light[face])
    dark = face * head_scan._step(-light, -0.92 * usual, -0.50 * usual)
    hue = dark * (1 - head_scan._step(colours[:, 0] / np.maximum(colours[:, 2], 1e-4), 2.0, 3.2))
    wanted = light[:, None] * np.array([1.42, 0.90, 0.52], np.float32)
    return (colours * (1 - hue[:, None]) + wanted * hue[:, None]).astype(np.float32), dark


def lips_at(points: np.ndarray, colours: np.ndarray) -> np.ndarray:
    """0...1: lips are redder than the skin around them, and in the middle of the lower face."""
    near = np.exp(-((points[:, 0] / 0.026) ** 4 + ((points[:, 1] + 0.043) / 0.012) ** 4)) * (points[:, 2] > 0.04)
    red = np.log(np.maximum(colours[:, 0], 1e-3) / np.maximum(colours[:, 1], 1e-3))
    usual = np.median(red[(points[:, 2] > 0.03) & (np.abs(points[:, 1]) < 0.03)])
    return near * np.clip((red - usual - 0.02) / 0.12, 0, 1)


def _sees(view, points, normals, head: Mesh, seen: np.ndarray) -> np.ndarray:
    """How squarely a photo sees each pixel of the texture, where that is in the photo (0...1), and from how far.
    `seen`: which points of the head have nothing in front of them."""
    there, outward = view.untwist(points, normals, photo=True)
    way = view.lens - there
    far = np.linalg.norm(way, axis=1)
    square = np.clip((way * outward).sum(1) / far, 0, 1)
    _, near = cKDTree(head.points).query(points, k=1, workers=-1)
    x, y, _ = neck._look_up(view, points, photo=True)
    return np.stack([square * seen[near], x, y, far]).astype(np.float32)


def _like_cheek(detail: np.ndarray, here: np.ndarray, p: np.ndarray, noise) -> np.ndarray:
    """New skin with the grain of this person's own cheek: the same frequencies and colours, shuffled (random phase)."""
    sheet = np.zeros((HIGH, WIDE, 3), np.float32)
    sheet.reshape(-1, 3)[here] = detail
    tile = _tile(sheet, [here[np.argmin(np.linalg.norm(p - [side * 0.045, -0.012, 0.035], axis=1))] for side in (-1, 1)], noise)
    row, column = here // WIDE, here % WIDE
    scale = np.where(row < HIGH - 4096, 1 / 0.68, 1)
    return tile[(row * scale).astype(int) % 1024, (column * scale).astype(int) % 1024]


def _tile(sheet: np.ndarray, middles: list[int], noise) -> np.ndarray:
    """1024 x 1024 pixels of new skin that repeats without a seam, like the skin around one of the `middles`."""
    pieces, n = [], 256
    for k in middles:
        row, column = divmod(int(k), WIDE)
        pieces.append(sheet[row - n // 2:row + n // 2, column - n // 2:column + n // 2])
    piece = max(pieces, key=lambda x: np.abs(x).mean())         # the cheek in better focus
    limit = 3 * piece.std((0, 1))
    piece = np.clip(piece - piece.mean((0, 1)), -limit, limit)
    window = np.hanning(n)[:, None] * np.hanning(n)[None]
    tile = np.zeros((1024, 1024, 3))
    for quarter in range(2):                                    # upright and lying, so it has no direction of its own
        big = np.zeros((1024, 1024, 3))
        big[:n, :n] = np.rot90(piece * window[..., None], quarter)
        shuffle = np.fft.rfft2(noise.normal(0, 1, (1024, 1024)))[..., None]
        tile += np.fft.irfft2(np.fft.rfft2(big, axes=(0, 1)) * shuffle, s=(1024, 1024), axes=(0, 1))
    return (tile * piece.std() / tile.std()).astype(np.float32)


def _blotches(noise) -> np.ndarray:
    """Skin is never one colour: spots of 5 to 15 mm that are a little redder or a little darker."""
    total = np.zeros((HIGH // 8, WIDE // 8, 3), np.float32)
    for size, dark, red in ((0.005, 0.016, 0.012), (0.014, 0.028, 0.018)):
        for strong, way in ((dark, (1, 1, 1)), (red, (0.5, -0.4, -0.5))):
            soft = cv2.GaussianBlur(noise.normal(0, 1, total.shape[:2]).astype(np.float32), (0, 0), size / (8 * FINE) / 2)
            total += (strong * soft / soft.std())[..., None] * np.array(way, np.float32)
    return cv2.resize(total, (WIDE, HIGH), interpolation=cv2.INTER_LINEAR)


def _pores(noise) -> np.ndarray:
    """Tiny pits and furrows, 0.4 to 1 mm apart, the same kind everywhere on the skin."""
    total = np.zeros((HIGH // 2, WIDE // 2), np.float32)
    for apart, part in ((0.0009, 0.6), (0.0005, 0.6), (0.0003, 0.35)):
        dots = noise.normal(0, 1, total.shape).astype(np.float32)
        sigma = apart / (2 * FINE) / 2.2
        soft = cv2.GaussianBlur(dots, (0, 0), sigma) - cv2.GaussianBlur(dots, (0, 0), sigma * 1.8)
        soft /= soft.std()
        total += part * -np.abs(soft)
    total -= total.mean()
    return cv2.resize(total / total.std(), (WIDE, HIGH), interpolation=cv2.INTER_CUBIC)


def _bleed(sheet: np.ndarray, there: np.ndarray) -> np.ndarray:
    """Lets the edge of every patch run out a little, so no background shows at the seams."""
    far, (row, column) = distance_transform_edt(~there, return_indices=True)
    out = sheet.copy()
    ring = (far > 0) & (far < 24)
    out[ring] = sheet[row[ring], column[ring]]
    middle = np.median(sheet[there], axis=0)
    out[far >= 24] = middle
    return out


def save(skin: Skin, folder, name: str = "kulit") -> None:
    """Three pictures for the app: colour, shine, and the bumps as a normal map. And `kulit.npz` for the next notebooks."""
    from PIL import Image
    Image.fromarray((np.clip(skin.colour, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8)).save(folder / f"{name}_warna.png")
    Image.fromarray((np.clip(skin.rough, 0, 1) * 255).round().astype(np.uint8)).save(folder / f"{name}_kilap.png")
    down, right = np.gradient(skin.height / FINE)
    way = np.dstack([-right, down, np.ones_like(skin.height)])
    way /= np.linalg.norm(way, axis=2, keepdims=True)
    Image.fromarray(((way * 0.5 + 0.5) * 255).round().astype(np.uint8)).save(folder / f"{name}_normal.png")
    np.savez_compressed(folder / f"{name}.npz", points=skin.points, faces=skin.faces, places=skin.places, source=skin.source, tone=skin.tone,
                        height=(skin.height * 1e6).round(1).astype(np.float16))


def load(folder, name: str = "kulit", small: bool = False) -> Skin:
    """`small`: half as precise and half the memory; enough for looking at it, not for painting on it."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    kind = np.float16 if small else np.float32
    data = np.load(folder / f"{name}.npz")
    colour = ((np.arange(256) / 255) ** 2.2).astype(kind)[np.asarray(Image.open(folder / f"{name}_warna.png"))]
    rough = (np.arange(256) / 255).astype(kind)[np.asarray(Image.open(folder / f"{name}_kilap.png"))]
    return Skin(data["points"], data["faces"], data["places"], colour, rough, data["height"].astype(np.float32) / 1e6, data["source"], data["tone"])
