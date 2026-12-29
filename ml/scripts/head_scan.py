"""Builds the user's real head from the depth sensor (F2). Used by `ml/notebooks/avatar/18_kepala_dari_sensor.ipynb`.

Five looks at the head (`muka.json` from the app) are lined up and merged into one surface with the colours of the photos.
Everything is in "head space": metres, seen from the middle of the head, x to the user's own left, y up, z out of the face.
"""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from PIL import Image
from scipy.ndimage import binary_erosion, gaussian_filter, map_coordinates, median_filter
from scipy.spatial import cKDTree

NEAR, FAR = 0.15, 0.75                  # metres; the user is in between, the wall is not
NECK = -0.075                           # below this height the neck turns less than the head


@dataclass
class View:
    name: str
    image: np.ndarray                   # (height, width, 3), linear light
    depth: np.ndarray                   # metres along the lens
    points: np.ndarray                  # every depth pixel as a point in head space
    normals: np.ndarray
    solid: np.ndarray                   # pixels that show the user, without the frayed edges
    lens: np.ndarray                    # where the camera was
    _to_picture: np.ndarray
    turn: np.ndarray = field(default_factory=lambda: np.eye(3))     # small correction found by `line_up`
    shift: np.ndarray = field(default_factory=lambda: np.zeros(3))

    def cloud(self, step: int = 2):
        use = self.solid[::step, ::step]
        return (self.points[::step, ::step][use] @ self.turn.T + self.shift, self.normals[::step, ::step][use] @ self.turn.T)

    def look_up(self, points: np.ndarray):
        """Where points of head space are in this photo: across and down (0...1) and how far away."""
        at = ((points - self.shift) @ self.turn - self.lens) @ self._to_picture.T
        far = np.where(np.abs(at[:, 2]) < 1e-6, 1e-6, at[:, 2])
        return at[:, 0] / far, at[:, 1] / far, at[:, 2]

    def lens_place(self):
        return self.turn @ self.lens + self.shift


def read_views(data: dict) -> list[View]:
    order = ["front", "left", "right", "leftFar", "rightFar"]
    return [_read(name, data["shots"][name]) for name in order if name in data["shots"] and data["shots"][name]["depth"]]


def _read(name: str, shot: dict) -> View:
    photo = Image.open(io.BytesIO(base64.b64decode(shot["photo"]))).convert("RGB")
    raw = np.frombuffer(base64.b64decode(shot["depth"]), "<u2").reshape(shot["depthSize"]).astype(np.float32) / 1e4
    depth = _calm(raw)
    head = np.array(shot["head"]).T                         # head space -> world
    corner, right, below = np.array(shot["rays"])
    height, width = depth.shape
    across, down = np.meshgrid((np.arange(width) + 0.5) / width, (np.arange(height) + 0.5) / height)
    rays = corner + across[..., None] * (right - corner) + down[..., None] * (below - corner)
    world = np.array(shot["camera"]) + rays * depth[..., None]
    points = (world - head[:3, 3]) @ head[:3, :3]
    normals = np.cross(np.gradient(points, axis=0), np.gradient(points, axis=1))
    normals /= np.maximum(np.linalg.norm(normals, axis=-1, keepdims=True), 1e-9)

    inside = (depth > NEAR) & (depth < FAR)
    edge = np.zeros_like(inside)
    for axis in (0, 1):
        for step in (-2, 2):
            edge |= np.abs(np.roll(depth, step, axis) - depth) > 0.02
    basis = np.stack([right - corner, below - corner, corner], 1)
    return View(
        name=name, image=(np.asarray(photo).astype(np.float32) / 255) ** 2.2, depth=depth, points=points, normals=normals,
        solid=inside & ~edge, lens=(np.array(shot["camera"]) - head[:3, 3]) @ head[:3, :3],
        _to_picture=np.linalg.inv(basis) @ head[:3, :3],
    )


def _calm(raw: np.ndarray) -> np.ndarray:
    """Takes the noise out of the sensor image but keeps its edges (bilateral filter)."""
    use = (raw > NEAR) & (raw < FAR)
    depth = np.where(use, median_filter(raw, 5), 0)
    for _ in range(3):
        total, weight = np.zeros_like(depth), np.zeros_like(depth)
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                other = np.roll(depth, (dy, dx), (0, 1))
                w = np.exp(-(dx * dx + dy * dy) / 8 - ((other - depth) / 0.006) ** 2) * (other > 0)
                total += w * other
                weight += w
        depth = np.where(use, total / np.maximum(weight, 1e-9), 0)
    return np.where(use, depth, raw)


# ---------------------------------------------------------------- lining up

def line_up(views: list[View], rounds: int = 25) -> list[tuple[str, float, float, float]]:
    """ARKit's idea of where the head is gets worse when it is turned away. Each look is therefore moved until its surface
    lies on the looks before it (ICP). Returns per look: name, degrees turned, millimetres moved, millimetres left over."""
    by_name = {view.name: view for view in views}
    report = []
    for name, onto in [("left", ["front"]), ("right", ["front"]), ("leftFar", ["front", "left"]), ("rightFar", ["front", "right"])]:
        if name not in by_name:
            continue
        view = by_name[name]
        clouds = [by_name[k].cloud() for k in onto if k in by_name]
        points, normals = (np.concatenate([c[k] for c in clouds]) for k in range(2))
        keep = _is_head(points)
        points, normals = points[keep], normals[keep]
        tree = cKDTree(points)
        for number in range(rounds):
            mine, facing = view.cloud()
            keep = _is_head(mine)
            mine, facing = mine[keep], facing[keep]
            far, match = tree.query(mine)
            pair = (far < max(0.004, 0.015 * 0.85 ** number)) & ((facing * normals[match]).sum(1) > 0.7)
            a, b, n = mine[pair], points[match[pair]], normals[match[pair]]
            miss = ((b - a) * n).sum(1)
            slope = np.hstack([np.cross(a, n), n])
            weight = (1 / (1 + (miss / 0.002) ** 2))[:, None]
            step = np.linalg.solve((slope * weight).T @ slope + 1e-6 * np.eye(6), (slope * weight).T @ miss)
            turn = _turn(step[:3])
            view.turn, view.shift = turn @ view.turn, turn @ view.shift + step[3:]
        angle = np.degrees(np.arccos(np.clip((np.trace(view.turn) - 1) / 2, -1, 1)))
        report.append((name, angle, np.linalg.norm(view.shift) * 1000, np.median(np.abs(miss)) * 1000))
    return report


def _is_head(points):
    return (points[:, 1] > NECK) & (points[:, 1] < 0.2) & (np.abs(points[:, 0]) < 0.12) & (np.abs(points[:, 2] + 0.015) < 0.145)


def _turn(axis):
    angle = np.linalg.norm(axis)
    x, y, z = axis / max(angle, 1e-12)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


# ---------------------------------------------------------------- merging

@dataclass
class Surface:
    points: np.ndarray
    faces: np.ndarray
    normals: np.ndarray
    colours: np.ndarray | None = None   # linear light


def merge(views: list[View], cube: float = 0.002) -> Surface:
    """Fills a box with small cubes. Each cube learns from every look how far it is in front of or behind the surface;
    the surface is where that distance is zero (TSDF fusion)."""
    low, high = np.array([-0.13, -0.15, -0.17]), np.array([0.13, 0.20, 0.13])
    shape = np.ceil((high - low) / cube).astype(int)
    grid = np.stack(np.meshgrid(*[low[k] + np.arange(shape[k]) * cube for k in range(3)], indexing="ij"), -1).reshape(-1, 3)
    total, trust = np.zeros(len(grid)), np.zeros(len(grid))
    band = 4 * cube
    for view in views:
        across, down, far = view.look_up(grid)
        height, width = view.depth.shape
        column, row = np.floor(across * width).astype(int), np.floor(down * height).astype(int)
        hit = np.flatnonzero((far > 0.05) & (column >= 0) & (column < width) & (row >= 0) & (row < height))
        row, column = row[hit], column[hit]
        gap = view.depth[row, column] - far[hit]
        use = view.solid[row, column] & (gap > -band)
        hit, row, column, gap = hit[use], row[use], column[use], gap[use]
        sight = view.points[row, column] - view.lens
        facing = np.abs((view.normals[row, column] * sight).sum(1)) / np.linalg.norm(sight, axis=1)
        weight = (facing / np.maximum(far[hit], 0.1)) ** 2 * _neck_share(view, grid[hit, 1])
        total[hit] += weight * np.clip(gap / band, -1, 1)
        trust[hit] += weight
    seen = (trust > 0.02).reshape(shape)
    soft = lambda values: gaussian_filter(values.reshape(shape), 1.1)
    distance = np.where(seen, soft(total) / np.maximum(soft(trust), 1e-9), 1.0)
    points, faces = _zero_surface(distance, seen)
    points = points * cube + low
    points, faces = _largest_part(points, faces)

    spread = _neighbours(faces, len(points))
    for _ in range(6):                                      # smooths without shrinking (Taubin)
        points = points + 0.55 * (spread @ points - points)
        points = points - 0.57 * (spread @ points - points)
    normals = _normals(points, faces)
    if (normals * (points - points.mean(0))).sum() < 0:
        faces, normals = faces[:, ::-1], -normals
    return Surface(points, faces, normals)


def _zero_surface(distance: np.ndarray, seen: np.ndarray):
    """Surface nets: one point in every cube the surface runs through, joined to the points of the cubes next to it."""
    corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    nx, ny, nz = np.array(distance.shape) - 1
    at = lambda grid, c: grid[c[0]:nx + c[0], c[1]:ny + c[1], c[2]:nz + c[2]]
    known = np.logical_and.reduce([at(seen, c) for c in corners])
    outside = sum((at(distance, c) > 0).astype(int) for c in corners)
    cells = known & (outside > 0) & (outside < 8)
    number = np.full(cells.shape, -1)
    number[cells] = np.arange(cells.sum())

    # The point sits in the middle of the places where the edges of its cube cross the surface.
    place, count = np.zeros((cells.sum(), 3)), np.zeros(cells.sum())
    for a in corners:
        for axis in range(3):
            if a[axis]:
                continue
            b = tuple(1 if k == axis else a[k] for k in range(3))
            u, v = at(distance, a)[cells], at(distance, b)[cells]
            cross = (u > 0) != (v > 0)
            spot = np.tile(np.array(a, float), (len(u), 1))
            spot[:, axis] = u / np.where(cross, u - v, 1)
            place[cross] += spot[cross]
            count[cross] += 1
    points = np.argwhere(cells) + place / count[:, None]

    faces = []
    for axis in range(3):                                   # every grid edge that crosses the surface joins four cubes
        one, two = (axis + 1) % 3, (axis + 2) % 3
        ahead = np.roll(distance, -1, axis)
        cross = (distance > 0) != (ahead > 0)
        i = np.argwhere(cross)
        i = i[(i[:, axis] < distance.shape[axis] - 1) & (i[:, one] > 0) & (i[:, two] > 0)
              & (i[:, one] < distance.shape[one] - 1) & (i[:, two] < distance.shape[two] - 1)]
        ring = []
        for da, db in [(-1, -1), (0, -1), (0, 0), (-1, 0)]:
            j = i.copy()
            j[:, one] += da
            j[:, two] += db
            ring.append(number[tuple(j.T)])
        ring = np.stack(ring, 1)
        flip = distance[tuple(i.T)] > 0
        ring[flip] = ring[flip][:, ::-1]
        ring = ring[(ring >= 0).all(1)]
        faces += [ring[:, [0, 1, 2]], ring[:, [0, 2, 3]]]
    return points, np.concatenate(faces)


def _neck_share(view: View, height: np.ndarray) -> np.ndarray:
    """Only the front look knows the neck; in the others it is twisted."""
    return np.ones(len(height)) if view.name == "front" else np.clip((height - NECK + 0.04) / 0.04, 0, 1)


def _neighbours(faces, count):
    a, b = faces[:, [0, 1, 2]].T.ravel(), faces[:, [1, 2, 0]].T.ravel()
    links = sp.coo_matrix((np.ones(len(a)), (a, b)), (count, count)).tocsr()
    links = links + links.T
    return sp.diags(1 / np.maximum(np.asarray(links.sum(1)).ravel(), 1)) @ links


def _largest_part(points, faces):
    links = sp.coo_matrix((np.ones(len(faces) * 2), (np.r_[faces[:, 0], faces[:, 1]], np.r_[faces[:, 1], faces[:, 2]])), (len(points),) * 2)
    _, part = sp.csgraph.connected_components(links, directed=False)
    keep = part == np.bincount(part).argmax()
    return points[keep], (np.cumsum(keep) - 1)[faces[keep[faces].all(1)]]


def _normals(points, faces):
    face = np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]])
    normals = np.zeros_like(points)
    for k in range(3):
        np.add.at(normals, faces[:, k], face)
    return normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)


# ---------------------------------------------------------------- colours

def colour(surface: Surface, views: list[View]) -> None:
    """Every point takes its colour from the look that sees it best, with soft changes from one look to the next."""
    points = surface.points
    spread = _neighbours(surface.faces, len(points))
    normals = surface.normals
    for _ in range(25):                                     # little bumps should not decide which photo is used
        normals = spread @ normals
    normals = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)

    found, trust = [], []
    for view in views:
        across, down, far = view.look_up(points)
        rows, columns = view.image.shape[:2]
        found.append(np.stack([map_coordinates(view.image[..., c], [down * rows - 0.5, across * columns - 0.5], order=1, mode="nearest")
                               for c in range(3)], 1))
        height, width = view.depth.shape
        place = [down * height - 0.5, across * width - 0.5]
        solid = map_coordinates(binary_erosion(view.solid, iterations=2).astype(float), place, order=1)
        gap = map_coordinates(view.depth, place, order=0, mode="nearest") - far
        sight = view.lens_place() - points
        facing = np.clip((sight / np.linalg.norm(sight, axis=1, keepdims=True) * normals).sum(1), 0, 1)
        weight = facing ** 3 * np.exp(-(gap / 0.008) ** 2) * solid * np.maximum(_neck_share(view, points[:, 1]), 1e-3)
        trust.append(weight * (1.6 if view.name == "front" else 1.0))
    trust = np.stack(trust, 1)
    for _ in range(40):
        trust = 0.5 * trust + 0.5 * (spread @ trust) * (trust > 0)

    names = [view.name for view in views]                   # the exposure changes a little from photo to photo
    for number, name in enumerate(names):
        if name == "front":
            continue
        base = names.index("left" if name == "leftFar" else "right" if name == "rightFar" else "front")
        both = (trust[:, number] > 0.15) & (trust[:, base] > 0.15)
        if both.sum() > 300:
            found[number] = found[number] * np.clip(np.median(found[base][both] / np.maximum(found[number][both], 1e-3), axis=0), 0.6, 1.6)

    trust = trust ** 5
    total = trust.sum(1)
    result = sum(f * trust[:, [k]] for k, f in enumerate(found)) / np.maximum(total, 1e-12)[:, None]
    empty = total < 1e-9
    for _ in range(80):                                     # spots nobody saw well borrow from their neighbours
        if not empty.any():
            break
        share = spread @ sp.diags((~empty).astype(float))
        amount = np.asarray(share.sum(1)).ravel()
        fill = empty & (amount > 0)
        result[fill] = (share @ result)[fill] / amount[fill, None]
        empty &= ~fill
    surface.colours = np.clip(result, 0, 1)


# ---------------------------------------------------------------- looking at it

def draw(surface: Surface, degrees: float, plain: bool = False, size=(520, 640), scale: float = 1650) -> Image.Image:
    """`plain` shows only the shape."""
    width, height = size
    angle = np.radians(degrees)
    c, s = np.cos(angle), np.sin(angle)
    turn = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    points, normals = surface.points @ turn, surface.normals @ turn
    if plain or surface.colours is None:
        shade = 0.06 + 0.8 * np.clip(normals @ [-0.4, 0.4, 0.82], 0, 1)
        colours = np.repeat(shade[:, None], 3, axis=1)
    else:
        colours = surface.colours
    faces = surface.faces[normals[surface.faces].mean(1)[:, 2] > 0]
    steps = 5                                               # many dots per triangle, the nearest one wins
    dots = np.array([(i, j, steps - i - j) for i in range(steps + 1) for j in range(steps + 1 - i)]) / steps
    place = np.einsum("dk,fkx->fdx", dots, points[faces]).reshape(-1, 3)
    paint = np.einsum("dk,fkx->fdx", dots, colours[faces]).reshape(-1, 3)
    x = np.round(width / 2 + place[:, 0] * scale).astype(int)
    y = np.round(height * 0.6 - place[:, 1] * scale).astype(int)
    use = (x >= 0) & (x < width) & (y >= 0) & (y < height)
    x, y, z, paint = x[use], y[use], place[use, 2], paint[use]
    order = np.argsort(z, kind="stable")
    picture = np.full((height, width, 3), 0.027)
    picture[y[order], x[order]] = paint[order]
    return Image.fromarray((np.clip(picture, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8))
