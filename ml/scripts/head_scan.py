"""Builds the user's real head from the depth sensor (F2). Used by `ml/notebooks/avatar/13_kepala_utuh.ipynb`.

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
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

NEAR, FAR = 0.15, 0.75                  # metres; the user is in between, the wall is not
JAW, SHOULDER = -0.045, -0.125          # in between, the neck twists: at the jaw it moves with the head, below it stays
NECK = -0.070                           # below this height only skin is used, no shirt
COLLAR = -0.128                         # and here the avatar takes over
NAPE = -0.045                           # where the hair ends at the back


@dataclass
class View:
    name: str
    image: np.ndarray                   # (height, width, 3), linear light
    depth: np.ndarray                   # metres along the lens
    points: np.ndarray                  # every depth pixel as a point in head space
    normals: np.ndarray
    solid: np.ndarray                   # pixels that show the user, without the frayed edges
    lens: np.ndarray                    # where the camera was
    skin: np.ndarray                    # pixels with the colour of skin
    _to_picture: np.ndarray
    turn: np.ndarray = field(default_factory=lambda: np.eye(3))     # small correction found by `line_up`
    shift: np.ndarray = field(default_factory=lambda: np.zeros(3))
    photo_turn: np.ndarray = field(default_factory=lambda: np.eye(3))   # and for the photo, taken a blink later
    photo_shift: np.ndarray = field(default_factory=lambda: np.zeros(3))
    body_turn: np.ndarray = field(default_factory=lambda: np.eye(3))    # the same for the shoulders, which stay behind
    body_shift: np.ndarray = field(default_factory=lambda: np.zeros(3))
    world: tuple | None = None                                          # head space -> world
    alike: float = np.nan               # how well the photo matches the others, 1 is the same
    is_lost: bool = False               # ARKit had lost the face: where the head is, is an old guess

    def cloud(self, step: int = 2, body: bool = False):
        use = self.solid[::step, ::step]
        turn, shift = (self.body_turn, self.body_shift) if body else (self.turn, self.shift)
        return self.points[::step, ::step][use] @ turn.T + shift, self.normals[::step, ::step][use] @ turn.T

    def look_up(self, points: np.ndarray, photo: bool = False):
        """Where points of head space are in the depth image or the photo: across and down (0...1) and how far away."""
        at = (self.untwist(points, photo=photo)[0] - self.lens) @ self._to_picture.T
        far = np.where(np.abs(at[:, 2]) < 1e-6, 1e-6, at[:, 2])
        return at[:, 0] / far, at[:, 1] / far, at[:, 2]

    def untwist(self, points: np.ndarray, directions: np.ndarray | None = None, photo: bool = False):
        """From the finished head back to how it stood in this look. The neck is twisted a bit more with every step down."""
        level = np.round(np.clip((JAW - points[:, 1]) / (JAW - SHOULDER), 0, 1) * 24).astype(int)
        moved = np.empty_like(points)
        turned = None if directions is None else np.empty_like(directions)
        pivot = np.array([0, -0.08, -0.04])
        head_turn, head_shift = (self.photo_turn, self.photo_shift) if photo else (self.turn, self.shift)
        full = _axis(self.body_turn @ head_turn.T)
        start, end = head_turn.T @ (pivot - head_shift), self.body_turn.T @ (pivot - self.body_shift)
        for number in np.unique(level):
            part = number / 24
            part = part * part * (3 - 2 * part)
            turn = _turn(full * part) @ head_turn
            here = level == number
            moved[here] = (points[here] - pivot) @ turn + start * (1 - part) + end * part
            if directions is not None:
                turned[here] = directions[here] @ turn
        return moved, turned


def read_views(data: dict) -> list[View]:
    order = ["front", "left", "right", "leftFar", "rightFar", "up", "down"]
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
    picture = (np.asarray(photo.resize((width, height), Image.BILINEAR)).astype(np.float32) / 255) ** 2.2
    skin = (picture[..., 0] > 1.7 * picture[..., 2]) & (picture[..., 0] > 0.02)
    edge = np.zeros_like(inside)
    for axis in (0, 1):
        for step in (-2, 2):
            edge |= np.abs(np.roll(depth, step, axis) - depth) > 0.02
    basis = np.stack([right - corner, below - corner, corner], 1)
    return View(
        name=name, image=(np.asarray(photo).astype(np.float32) / 255) ** 2.2, depth=depth, points=points, normals=normals,
        solid=inside & ~edge, skin=binary_erosion(skin, iterations=4), world=(head[:3, :3], head[:3, 3]),
        is_lost=not shot["imagePoints"], lens=(np.array(shot["camera"]) - head[:3, 3]) @ head[:3, :3],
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

def line_up(views: list[View], rounds: int = 25) -> list[tuple]:
    """ARKit's idea of where the head is gets worse when it is turned away. Each look is therefore moved until its surface
    lies on the looks before it (ICP) and the photos show the same thing in the same spot. Returns per look: name, degrees
    turned, millimetres moved, millimetres left over."""
    by_name = {view.name: view for view in views}
    front = by_name["front"]
    report = []
    for name, onto in [("left", ["front"]), ("right", ["front"]), ("leftFar", ["front", "left"]), ("rightFar", ["front", "right"]),
                       ("up", ["front", "left", "right"]), ("down", ["front", "left", "right"])]:
        if name not in by_name:
            continue
        view = by_name[name]
        clouds = [by_name[k].cloud() for k in onto if k in by_name]
        if view.is_lost:
            _search(view, clouds)
        view.turn, view.shift, _ = _icp(view, clouds, _is_head, rounds, body=False)
        far = cKDTree(np.concatenate([c[0] for c in clouds])).query(view.cloud()[0])[0]
        left = np.median(far[far < 0.01])
        view.alike = _match_photo(view, [by_name[k] for k in onto if k in by_name], clouds)
        # The shoulders did not move in the room, so there the looks fit together the way the camera saw them.
        (r0, t0), (r1, t1) = front.world, view.world
        view.body_turn, view.body_shift = r0.T @ r1, r0.T @ (t1 - t0)
        view.body_turn, view.body_shift, _ = _icp(view, [front.cloud(body=True)], _is_body, 15, body=True)
        angle = np.degrees(np.linalg.norm(_axis(view.turn)))
        report.append((name, angle, np.linalg.norm(view.shift) * 1000, left * 1000))
    return report


def _icp(view: View, clouds, region, rounds: int, body: bool, reach: float = 0.015):
    points, normals = (np.concatenate([c[k] for c in clouds]) for k in range(2))
    keep = region(points)
    points, normals = points[keep], normals[keep]
    turn, shift = (view.body_turn, view.body_shift) if body else (view.turn, view.shift)
    use = view.solid[::2, ::2]
    own, own_normals = view.points[::2, ::2][use], view.normals[::2, ::2][use]
    tree, miss = cKDTree(points), np.zeros(1)
    for number in range(rounds):
        mine, facing = own @ turn.T + shift, own_normals @ turn.T
        keep = region(mine)
        mine, facing = mine[keep], facing[keep]
        far, match = tree.query(mine)
        pair = (far < max(0.004, reach * 0.85 ** number)) & ((facing * normals[match]).sum(1) > 0.7)
        if pair.sum() < 300:
            break
        a, b, n = mine[pair], points[match[pair]], normals[match[pair]]
        miss = ((b - a) * n).sum(1)
        slope = np.hstack([np.cross(a, n), n])
        weight = (1 / (1 + (miss / 0.002) ** 2))[:, None]
        step = np.linalg.solve((slope * weight).T @ slope + 1e-6 * np.eye(6), (slope * weight).T @ miss)
        more = _turn(step[:3])
        turn, shift = more @ turn, more @ shift + step[3:]
    return turn, shift, np.median(np.abs(miss))


def _detail(view: View, blur: float) -> np.ndarray:
    """The photo without its slow changes in brightness: brows, eyes, nostrils and lips stay."""
    light = np.log(view.image @ np.array([0.3, 0.59, 0.11], np.float32) + 0.01)
    return gaussian_filter(light, blur) - gaussian_filter(light, 40)


def _match_photo(view: View, others: list[View], clouds):
    """Finds where the photo belongs by its brows, eyes, nose and lips. When the head was still moving, the photo and the
    depth image show it in slightly different places, so the shape only gives a hint here."""
    points, normals = (np.concatenate([c[k] for c in clouds]) for k in range(2))
    keep = _is_head(points)
    tree = cKDTree(points[keep])
    surface, surface_normals = points[keep], normals[keep]
    use = view.solid[::3, ::3]
    own, own_normals = view.points[::3, ::3][use], view.normals[::3, ::3][use]

    spots = []                                              # places in the middle of the face, as the other looks see them
    for other in others:
        solid = other.solid[::3, ::3]
        place = other.points[::3, ::3][solid] @ other.turn.T + other.shift
        facing = other.normals[::3, ::3][solid] @ other.turn.T
        sight = other.turn @ other.lens + other.shift - place
        good = (place[:, 1] > -0.07) & (place[:, 1] < 0.05) & (place[:, 2] > -0.02)
        good &= (sight / np.linalg.norm(sight, axis=1, keepdims=True) * facing).sum(1) > 0.55
        spots.append((other, place[good], facing[good]))

    def sample(source, picture, place, turn, shift):
        at = ((place - shift) @ turn - source.lens) @ source._to_picture.T
        height, width = picture.shape
        return map_coordinates(picture, [at[:, 1] / at[:, 2] * height - 0.5, at[:, 0] / at[:, 2] * width - 0.5], order=1, mode="nearest")

    def compare(turn, shift, picture, wanted):
        """How far the photo is off per spot, both made equally strong; and how alike they are."""
        off, alike, amount = [], 0.0, 0
        for (other, place, facing), want in zip(spots, wanted):
            sight = view.lens - (place - shift) @ turn
            seen = (sight / np.linalg.norm(sight, axis=1, keepdims=True) * (facing @ turn)).sum(1) > 0.5
            if seen.sum() < 150:
                off.append(np.zeros(len(place)))
                continue
            have = sample(view, picture, place, turn, shift)
            a, b = want - want[seen].mean(), have - have[seen].mean()
            a, b = a / max(a[seen].std(), 1e-6), b / max(b[seen].std(), 1e-6)
            off.append((b - a) * seen)
            alike += (a[seen] * b[seen]).sum()
            amount += seen.sum()
        return np.concatenate(off), alike / max(amount, 1)

    best = (-np.inf, None)
    starts = [(view.turn, view.shift), (np.eye(3), np.zeros(3))]
    for axis, degrees in [((0, 1, 0), 9), ((0, 1, 0), -9), ((1, 0, 0), 8), ((1, 0, 0), -8)]:
        extra = _turn(np.array(axis, float) * np.radians(degrees))
        starts.append((extra @ view.turn, extra @ view.shift))
    pictures = {blur: (_detail(view, blur), [sample(o, _detail(o, blur), p, o.photo_turn, o.photo_shift) for o, p, _ in spots]) for blur in (9, 4)}
    if sum(len(p) for _, p, _ in spots) < 500 or view.name == "down":
        starts = []                                         # nothing to compare, the shape has to do
    for turn, shift in starts:
        for blur, rounds in ((9, 8), (4, 8)):
            picture, wanted = pictures[blur]
            for _ in range(rounds):
                mine, facing = own @ turn.T + shift, own_normals @ turn.T
                inside = _is_head(mine)
                mine, facing = mine[inside], facing[inside]
                far, match = tree.query(mine)
                pair = (far < 0.007) & ((facing * surface_normals[match]).sum(1) > 0.7)
                a, b, n = mine[pair], surface[match[pair]], surface_normals[match[pair]]
                miss = ((b - a) * n).sum(1)
                slope = np.hstack([np.cross(a, n), n])
                weight = 1 / (1 + (miss / 0.002) ** 2) / 0.0015 ** 2 / max(pair.sum(), 1) * 0.1
                matrix, side = (slope * weight[:, None]).T @ slope, (slope * weight[:, None]).T @ miss

                off, _ = compare(turn, shift, picture, wanted)
                change = np.empty((len(off), 6))
                for k in range(6):                          # what every small movement does to the photo
                    tiny = np.zeros(6)
                    tiny[k] = 0.004 if k < 3 else 0.0005
                    more = _turn(tiny[:3])
                    change[:, k] = (compare(more @ turn, more @ shift + tiny[3:], picture, wanted)[0] - off) / tiny[k]
                weight = 1 / (1 + off ** 2) / max((off != 0).sum(), 1) * 1.5
                matrix += (change * weight[:, None]).T @ change
                side -= (change * weight[:, None]).T @ off
                step = np.linalg.solve(matrix + 1e-6 * np.trace(matrix) * np.eye(6), side)
                more = _turn(step[:3])
                turn, shift = more @ turn, more @ shift + step[3:]
        alike = compare(turn, shift, *pictures[4])[1]
        fits = pair.sum() / max(len(pair), 1)
        if alike + 0.5 * fits > best[0]:
            best = (alike + 0.5 * fits, (turn, shift, np.median(np.abs(miss)), alike))
    view.photo_turn, view.photo_shift = view.turn, view.shift
    if best[1] is None or best[1][3] < 0.3:
        return best[1][3] if best[1] else np.nan
    view.photo_turn, view.photo_shift = best[1][:2]
    return best[1][3]


def _search(view: View, clouds) -> None:
    """Without ARKit the head may have turned a lot further. Tries steps in that direction, around the bottom of the
    neck, and keeps the one that fits best."""
    points, normals = (np.concatenate([c[k] for c in clouds]) for k in range(2))
    tree = cKDTree(points)
    pivot = np.array([0, -0.11, -0.05])
    axis, steps = {"down": ((1, 0, 0), range(0, 61, 10)), "up": ((-1, 0, 0), range(0, 41, 10)),
                   "leftFar": ((0, -1, 0), range(0, 41, 8)), "rightFar": ((0, 1, 0), range(0, 41, 8))}.get(view.name, ((0, 1, 0), [0]))
    best = (-1.0, None)
    for sign in (1, -1):
        for degrees in steps:
            extra = _turn(np.array(axis, float) * np.radians(degrees) * sign)
            view.turn, view.shift = extra, pivot - extra @ pivot
            turn, shift, _ = _icp(view, clouds, _is_head, 12, body=False, reach=0.03)
            mine = view.points[::4, ::4][view.solid[::4, ::4]] @ turn.T + shift
            facing = view.normals[::4, ::4][view.solid[::4, ::4]] @ turn.T
            keep = _is_head(mine)
            far, match = tree.query(mine[keep])
            fits = ((far < 0.004) & ((facing[keep] * normals[match]).sum(1) > 0.8)).sum()
            if fits > best[0]:
                best = (fits, (turn, shift))
    view.turn, view.shift = best[1]


def _is_body(points):
    return (points[:, 1] < SHOULDER) & (points[:, 1] > -0.26) & (np.abs(points[:, 0]) < 0.2)


def _axis(turn):
    """The turn as axis times angle."""
    angle = np.arccos(np.clip((np.trace(turn) - 1) / 2, -1, 1))
    axis = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]])
    return axis * (0.5 if angle < 1e-6 else angle / (2 * np.sin(angle)))


def _is_head(points):
    return (points[:, 1] > JAW - 0.02) & (points[:, 1] < 0.2) & (np.abs(points[:, 0]) < 0.12) & (np.abs(points[:, 2] + 0.015) < 0.145)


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
    tone: np.ndarray | None = None      # the colour of this person's skin


def merge(views: list[View], cube: float = 0.002) -> Surface:
    """Fills a box with small cubes. Each cube learns from every look how far it is in front of or behind the surface;
    the surface is where that distance is zero (TSDF fusion)."""
    space = _Space(cube)
    distance, trust = space.measure(views)
    seen = trust > 0.02
    distance = np.where(seen, _soft(distance * trust) / np.maximum(_soft(trust), 1e-9), 1.0)
    return _finish(*_zero_surface(distance, seen), space)


def below_jaw(points: np.ndarray) -> np.ndarray:
    """Metres below the jaw line, which runs from the chin up to the ear lobes and on to the nape. Negative on the head.
    Behind the chin it rises: the skin there is pulled in when the head is lifted for the scan, so it counts as neck."""
    line = np.interp(points[:, 2], [-0.10, -0.06, -0.025, 0.0, 0.04, 0.05, 0.058], [-0.040, -0.042, -0.046, -0.058, -0.064, -0.074, -0.095])
    return line - points[:, 1]


def complete(views: list[View], head: np.ndarray, faces: np.ndarray, cube: float = 0.002) -> Surface:
    """Like `merge`, but closed: where no look has seen anything, the avatar's own head fills in. The neck is always the
    avatar's, pulled smoothly to the jaw (Laplacian deformation): a scanned neck is twisted, folded and half collar.

    `head`, `faces`: the avatar's skin around the head, already moved into head space by `into_head_space`.
    """
    space = _Space(cube)
    distance, trust = space.measure(views)
    trust = trust * (1 - _step(below_jaw(space.grid), -0.004, 0.005)).reshape(space.shape)

    guess = _stretch(merge(views, 0.003), head, faces)
    prior = np.clip(_signed_distance(space.grid, guess, faces) / space.band, -1, 1).reshape(space.shape)
    weight = _soft(trust)
    total = _soft(np.where(trust > 0, distance, 0) * trust) + 0.15 * prior
    distance = total / (weight + 0.15)
    surface = _finish(*_zero_surface(distance, np.ones(space.shape, bool)), space)

    # The place where scan and avatar meet, and the skin of the face, get an extra round of smoothing.
    spread = _neighbours(surface.faces, len(surface.points))
    depth = below_jaw(surface.points)
    soft = np.exp(-((depth - 0.003) / 0.012) ** 2)
    soft = np.maximum(soft, 0.35 * (depth < 0.003) * (surface.points[:, 1] < 0.03) * (surface.points[:, 2] > -0.02)
                      * (np.abs(surface.points[:, 0]) > 0.034))
    # So does the chin: the point that sticks out furthest to the front and the bottom, wherever this person has it.
    middle = surface.points[(np.abs(surface.points[:, 0]) < 0.015) & (surface.points[:, 2] > 0.02) & (surface.points[:, 1] < -0.05)]
    chin = middle[np.argmax(middle[:, 2] - middle[:, 1])]
    away = np.linalg.norm((surface.points - chin) * [0.75, 1, 1], axis=1)
    soft = np.maximum(soft, 1 - _step(away, 0.014, 0.028))
    neck = _step(depth, 0.0, 0.012) * _step(surface.points[:, 1], -0.128, -0.112)
    soft = np.maximum(soft, neck)
    for _ in range(160):                                    # in pairs, so that the neck does not get thinner (Taubin)
        surface.points = surface.points + 0.60 * soft[:, None] * (spread @ surface.points - surface.points)
        surface.points = surface.points - 0.61 * soft[:, None] * (spread @ surface.points - surface.points)
    surface.normals = _normals(surface.points, surface.faces)
    return surface


def _step(x, low, high):
    x = np.clip((x - low) / (high - low), 0, 1)
    return x * x * (3 - 2 * x)


class _Space:
    """The box around the head, cut into small cubes."""

    def __init__(self, cube: float):
        self.cube, self.band = cube, 4 * cube
        self.low, high = np.array([-0.14, -0.15, -0.22]), np.array([0.14, 0.22, 0.13])
        self.shape = tuple(np.ceil((high - self.low) / cube).astype(int))
        steps = [self.low[k] + np.arange(self.shape[k]) * cube for k in range(3)]
        self.grid = np.stack(np.meshgrid(*steps, indexing="ij"), -1).reshape(-1, 3)

    def measure(self, views: list[View]):
        """Per cube: the distance to the surface (-1 behind it ... 1 in front of it) and how sure that is."""
        total, trust = np.zeros(len(self.grid)), np.zeros(len(self.grid))
        for view in views:
            across, down, far = view.look_up(self.grid)
            height, width = view.depth.shape
            column, row = np.floor(across * width).astype(int), np.floor(down * height).astype(int)
            hit = np.flatnonzero((far > 0.05) & (column >= 0) & (column < width) & (row >= 0) & (row < height))
            row, column = row[hit], column[hit]
            gap = view.depth[row, column] - far[hit]
            empty = (view.depth[row, column] > FAR) & (far[hit] < FAR)          # the wall is visible: nothing here
            fine = view.solid[row, column] & (view.skin[row, column] | (self.grid[hit, 1] > NECK))
            use = (fine & (gap > -self.band)) | empty
            hit, row, column, gap, empty = hit[use], row[use], column[use], gap[use], empty[use]
            sight = view.points[row, column] - view.lens
            facing = np.abs((view.normals[row, column] * sight).sum(1)) / np.linalg.norm(sight, axis=1)
            facing = np.where(empty, 0.4, facing)
            weight = (facing / np.maximum(far[hit], 0.1)) ** 2 * _say(view, self.grid[hit])
            total[hit] += weight * np.clip(gap / self.band, -1, 1)
            trust[hit] += weight
        return (total / np.maximum(trust, 1e-9)).reshape(self.shape), trust.reshape(self.shape)


def _say(view: View, points: np.ndarray) -> np.ndarray:
    """Looking down, the hair hangs differently and the neck folds; looking up, the neck is stretched. So these two
    only speak up where the others have seen little. The jaw moves a few millimetres with every turn of the head, so the
    tip of the chin is left to the look from the front; together they would make a fold."""
    height = points[:, 1]
    say = np.ones(len(points))
    if view.name == "down":
        say = 0.08 * (height > 0.06)
    if view.name == "up":
        say = np.where(height < JAW, 0.6, 0.3) * (height < 0.0)
    if view.name == "top":                                   # the same look, once `hair.find_down` knows where it belongs
        say = 0.5 * _step(height, 0.075, 0.105)
    if view.name == "behind":                                # taken later, with the head held differently: only the back
        say = _step(-points[:, 2], 0.045, 0.075) * _step(height, -0.050, -0.030)
    if view.name != "front":
        say = say * (1 - 0.95 * _step(-height, 0.050, 0.066) * _step(points[:, 2], 0.025, 0.042))
    return say


def _soft(values):
    return gaussian_filter(values, 1.1)


def _finish(points, faces, space: _Space) -> Surface:
    points, faces = _largest_part(points * space.cube + space.low, faces)
    spread = _neighbours(faces, len(points))
    for _ in range(6):                                      # smooths without shrinking (Taubin)
        points = points + 0.55 * (spread @ points - points)
        points = points - 0.57 * (spread @ points - points)
    normals = _normals(points, faces)
    if (normals * (points - points.mean(0))).sum() < 0:
        faces, normals = faces[:, ::-1], -normals
    return Surface(points, faces, normals)


# ---------------------------------------------------------------- what no camera has seen

def into_head_space(points: np.ndarray, mask: np.ndarray, mask_on_avatar: np.ndarray):
    """Moves points of the avatar to where they would be on the scanned head. Returns them and the way back:
    a function from head space to the avatar."""
    m, a = mask.mean(0), mask_on_avatar.mean(0)
    u, s, vt = np.linalg.svd((mask - m).T @ (mask_on_avatar - a))
    flip = np.array([1, 1, np.sign(np.linalg.det(u @ vt))])
    turn, scale = u @ np.diag(flip) @ vt, (s * flip).sum() / ((mask - m) ** 2).sum()
    return (points - a) @ turn.T / scale + m, lambda p: (p - m) @ turn * scale + a


def weld(points: np.ndarray, faces: np.ndarray):
    """Joins points that were split for the texture."""
    _, first, same = np.unique(points.round(6), axis=0, return_index=True, return_inverse=True)
    faces = same.ravel()[faces]
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    return points[first], faces


def _stretch(scan: Surface, head: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Pulls the avatar's head out to the scanned surface. Where there is no scan it follows its surroundings, so the
    hair at the sides decides how thick the hair at the back is."""
    normals = _normals(head, faces)
    tree = cKDTree(scan.points)
    move, sure = np.zeros(len(head)), np.zeros(len(head))
    best = np.full(len(head), np.inf)
    for step in np.arange(-0.03, 0.0605, 0.0015):           # walks along the normal until it meets the scan
        far, near = tree.query(head + normals * step)
        cost = far + 0.04 * abs(step) + np.where((scan.normals[near] * normals).sum(1) > 0.3, 0, 1)
        hit = (far < 0.0035) & (cost < best)
        best[hit], move[hit], sure[hit] = cost[hit], step, 1
    sure *= (head[:, 1] > COLLAR + 0.01) & (np.abs(head[:, 0]) < 0.075 + 0.04 * (head[:, 1] > 0.03))    # not the ears
    # The neck only follows. Under the chin the scan is pulled in (most in the middle), so there it counts only in part:
    # that keeps the edge of the jaw and closes the hollow behind the chin.
    below = below_jaw(head)
    under = (below > 0) & (below < 0.035) & (head[:, 2] > -0.005)
    move = move * np.where(under, 0.5 + 0.38 * np.clip(np.abs(head[:, 0]) / 0.03, 0, 1), 1)
    sure *= np.where(under, 0.6, below <= 0)
    n = len(head)
    smooth = sp.eye(n) - _neighbours(faces, n)
    used = np.zeros(n, bool)
    used[faces] = True
    # The bottom of the neck stays where it is, there the body takes over.
    fixed = np.clip((-0.105 - head[:, 1]) / 0.02, 0, 1)
    system = sp.diags(sure + 5 * fixed + 1e-4 + ~used) + 30 * smooth.T @ smooth
    return head + normals * splu(system.tocsc()).solve(sure * move)[:, None]


def _signed_distance(grid: np.ndarray, points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    normals = _normals(points, faces)
    dots = np.array([(1, 0, 0), (0, 1, 0), (0, 0, 1), (.5, .5, 0), (0, .5, .5), (.5, 0, .5), (1 / 3, 1 / 3, 1 / 3)])
    places = np.einsum("dk,fkx->fdx", dots, points[faces]).reshape(-1, 3)
    facing = np.einsum("dk,fkx->fdx", dots, normals[faces]).reshape(-1, 3)
    _, near = cKDTree(places).query(grid, k=4, workers=-1)
    return ((grid[:, None] - places[near]) * facing[near]).sum(-1).mean(1)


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
        across, down, _ = view.look_up(points, photo=True)
        rows, columns = view.image.shape[:2]
        found.append(np.stack([map_coordinates(view.image[..., c], [down * rows - 0.5, across * columns - 0.5], order=1, mode="nearest")
                               for c in range(3)], 1))
        across, down, far = view.look_up(points)
        height, width = view.depth.shape
        place = [down * height - 0.5, across * width - 0.5]
        solid = map_coordinates(binary_erosion(view.solid, iterations=4).astype(float), place, order=1)
        solid = solid * np.where(points[:, 1] > NECK, 1, map_coordinates(view.skin.astype(float), place, order=1))
        gap = map_coordinates(view.depth, place, order=0, mode="nearest") - far
        there, outward = view.untwist(points, normals)
        sight = view.lens - there
        facing = np.clip((sight / np.linalg.norm(sight, axis=1, keepdims=True) * outward).sum(1), 0, 1)
        # Shine is bright and has lost the colour of the skin; another look may see the same spot without it.
        light, warm = found[-1] @ [0.3, 0.59, 0.11], found[-1][:, 0] / np.maximum(found[-1][:, 2], 1e-4)
        usual = np.median(light[(solid > 0.5) & (warm > 1.8)])
        solid = solid * (1 - 0.97 * np.clip(light / usual / 0.7 - 2.2, 0, 1) * np.clip((2.2 - warm) / 0.5, 0, 1))
        weight = facing ** 3 * np.exp(-(gap / 0.008) ** 2) * solid
        trust.append(weight * (1.6 if view.name == "front" else 1.0) * (0.25 if view.name in ("up", "down") else 1.0))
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

    best = trust.max(1)
    trust = trust ** 5
    total = trust.sum(1)
    result = sum(f * trust[:, [k]] for k, f in enumerate(found)) / np.maximum(total, 1e-12)[:, None]
    light = result @ [0.3, 0.59, 0.11]
    known = (best > 0.05) & (points[:, 1] > COLLAR + 0.01)

    # Hair or skin? Hair is dark over a wider area, brows and eyes only in one spot. Behind the ears it ends at the nape.
    around = np.where(known, np.minimum(light, 0.3), 0)
    amount = known.astype(float)
    for _ in range(60):
        around, amount = spread @ around, spread @ amount
    around = around / np.maximum(amount, 1e-9)
    nape = np.interp(points[:, 2], [-0.08, -0.03], [NAPE, 0.01])        # rises towards the ears
    nape = nape + 0.004 * _noise(points, (0.004, 0.02, 0.004), 5) + 0.002 * _noise(points, (0.0012, 0.02, 0.0012), 6)
    warm = result[:, 0] / np.maximum(result[:, 2], 1e-4)        # skin is far more red than blue, shiny hair is not
    hair = np.where(known & (amount > 0.05), (around < 0.075) | ((warm < 1.8) & (points[:, 1] > 0.03) & (around < 0.12)) | ((warm < 1.8) & (points[:, 1] > 0.075)), points[:, 1] > nape)
    hair &= points[:, 1] > np.minimum(nape, -0.015) - 0.01
    hair &= ~((points[:, 2] > 0.02) & (points[:, 1] < 0.056))   # brows, eyes, beard
    hair &= ~(known & (warm > 2.2) & (light > 0.02))            # shadows on skin, and the short hair at the temples
    share = hair.astype(float)
    for _ in range(12):
        share = spread @ share
    hair = share > 0.5                                          # no single specks

    # Light on dark hair turns grey-blue and changes with every step, so it is toned down.
    strands = hair & known
    usual = np.median(light[strands])
    top = usual * 1.4
    calm = np.where(light > top, top + usual * 1.2 * np.tanh((light - top) / (usual * 4)), light)
    tone = np.median(result[strands] / np.maximum(light[strands], 1e-4)[:, None], axis=0)
    tone = tone * 0.25 + 0.75 * np.array([1.12, 0.96, 0.90])    # the sky and the screen make dark hair blue
    result[hair] = calm[hair, None] * tone

    # Hair nobody has seen gets made-up strands and curls, as strong as the ones that were seen, and fades in at the edge.
    level, amount, smooth = np.where(strands, calm, 0), strands.astype(float), points.copy()
    for _ in range(25):
        level, amount, smooth = spread @ level, spread @ amount, spread @ smooth
    sure = strands & (best > 0.15)
    grain = np.std((calm / np.maximum(level / np.maximum(amount, 1e-9), 1e-4))[sure].clip(0, 3))
    bump = np.std(((points - smooth) * surface.normals).sum(1)[sure].clip(-0.004, 0.004))
    open_hair = (hair & ~known).astype(float)
    fade = open_hair.copy()
    for _ in range(12):
        fade = np.minimum(fade, spread @ fade)
    strand, curl = _noise(points, (0.0012, 0.006, 0.0012), 1), _noise(points, (0.004, 0.005, 0.004), 2)
    made = usual * np.clip(1 + grain * (0.7 * strand + 0.5 * curl), 0.35, 2.5)
    result = np.where((open_hair > 0)[:, None], made[:, None] * tone, result)

    for _ in range(60):
        points = points + fade[:, None] * (spread @ points - points)
    points = points + surface.normals * (1.3 * bump * curl * fade)[:, None]
    surface.points, surface.normals = points, _normals(points, surface.faces)

    # The skin tone of this person: from the whole face, without shine, brows, lips and shadows.
    depth = below_jaw(points)
    face = ~hair & known & (depth < -0.01) & (points[:, 2] > 0.0) & (points[:, 1] < 0.04)
    low, high = np.percentile(light[face], [35, 75])
    tone = np.median(result[face & (light > low) & (light < high)], axis=0)

    # Slow changes in brightness on the lower face are light, not skin. Half of them are taken out.
    skin = (~hair & known).astype(float)
    slow, amount = np.log(np.maximum(result, 1e-4)) * skin[:, None], skin.copy()
    for _ in range(260):
        slow, amount = spread @ slow, spread @ amount
    slow = slow / np.maximum(amount, 1e-6)[:, None]
    even = np.log(np.maximum(result, 1e-4)) - 0.55 * (slow - np.log(tone)) * (~hair)[:, None]

    # The neck is blended like a retouched photo (Poisson): the fine detail of the photos on a tone that runs evenly from
    # the jaw to the body. So no shadow, stain or change of exposure gets through, and there is no line at the jaw.
    neck = (~hair & ((depth > 0.0) | ~known)) | (depth > 0.02)
    cheek = ~hair & known & (depth > -0.05) & (depth < -0.012) & (np.abs(points[:, 0]) > 0.03) & (points[:, 2] > 0.0)
    hue = np.median(even[cheek], axis=0) - np.log(tone)         # same brightness, but the hue of the cheeks above it
    tone = tone * np.exp(hue - hue @ [0.3, 0.59, 0.11])
    detail = np.log(np.maximum(result, 1e-4))
    near = detail.copy()
    for _ in range(14):
        near = spread @ near
    seen = _step(best, 0.08, 0.3) * known * (depth < 0.055)
    fine = np.clip((detail - near).mean(1), -0.07, 0.07) * seen
    fine = fine + (1 - seen) * 0.03 * _noise(points, (0.0014, 0.0014, 0.0014), 3)
    base = np.where(neck[:, None], np.log(tone), even)
    border = neck & (depth < 0.02)
    held = ~neck & ~hair
    fixed = np.log(tone) * np.ones((len(points), 3))
    for _ in range(700):                                        # heat spreads from the jaw down and cools to the body tone
        base = np.where(neck[:, None], spread @ np.where(hair[:, None], fixed, base), base)
        cool = np.clip(depth / 0.035, 0, 1)[:, None] * 0.02
        base = np.where(neck[:, None], base * (1 - cool) + np.log(tone) * cool, base)
    shade = -0.16 * np.exp(-((depth - 0.012) / 0.014) ** 2) * (points[:, 2] > -0.03) * np.clip(-surface.normals[:, 1] + 0.2, 0, 1)
    skin_now = np.where(neck[:, None], base + (fine + shade)[:, None], even)
    result = np.where(hair[:, None], result, np.exp(skin_now))
    share = hair.astype(float)
    for _ in range(5):
        share = spread @ share
    edge = (4 * share * (1 - share))[:, None]                   # hair does not begin like a cap
    for _ in range(5):
        result = result + 0.8 * edge * (spread @ result - result)
    for _ in range(4):                                          # the last trace of the border
        line = np.exp(-(depth / 0.004) ** 2) * ~hair * 0.5
        result = result + line[:, None] * (spread @ result - result)
    surface.colours = np.clip(result, 0, 1)
    surface.tone = tone


def _noise(points: np.ndarray, size: tuple, seed: int) -> np.ndarray:
    """Soft random values in space; `size` is how far they reach in each direction, in metres."""
    cell = min(size) * 0.8
    low = points.min(0) - 0.01
    shape = np.ceil((points.max(0) + 0.01 - low) / cell).astype(int) + 1
    grid = gaussian_filter(np.random.default_rng(seed).normal(size=shape).astype(np.float32), [s / cell for s in size], mode="wrap")
    return map_coordinates(grid / grid.std(), ((points - low) / cell).T, order=1)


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
    steps = max(5, int(np.ceil(scale / 330)))               # many dots per triangle, the nearest one wins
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
