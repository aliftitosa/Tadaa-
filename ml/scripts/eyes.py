"""Real eyes for the scanned head (F2). Used by `ml/notebooks/avatar/15_mata.ipynb`.

The scan paints the eyes flat on the skin. Here the look from nearby tells where the lids and the iris are; the painted
eye is cut out along the lids, and an eyeball with this person's iris goes behind it.
Head space is the one of `head_scan`: metres, y up, facing +z. "left" is the user's own left (positive x).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.optimize import minimize
from scipy.spatial import cKDTree

import head_scan

BALL = 0.0185                           # metres; flatter than a real eyeball (12 mm), so it also fills the corners
IRIS = 0.0059                           # nearly the same for every adult, which makes it a good ruler
LID = 0.0009                            # how far the edge of the lid stands off the eyeball


@dataclass
class Eye:
    side: str
    outline: np.ndarray                 # the edge of the lids in the near photo, in pixels, starting at one corner
    iris: np.ndarray                    # middle in pixels
    radius: float                       # of the iris, in pixels
    centre: np.ndarray | None = None    # of the eyeball, in head space
    gaze: np.ndarray | None = None      # where it looks
    size: float = IRIS                  # radius of the iris in metres
    upper: np.ndarray | None = None     # the edge of the upper and lower lid in head space
    lower: np.ndarray | None = None


@dataclass
class Mesh:
    points: np.ndarray
    faces: np.ndarray
    colours: np.ndarray                 # linear light


def head_space(data: dict, avatar) -> tuple:
    """Two functions: from the avatar (the file avatar.usdz) to head space, and back. The same step as in notebook 13."""
    import body_join
    import face_fit

    skin = body_join.read_usdz(avatar)[0]
    points, faces = head_scan.weld(skin.points, skin.faces)
    mask, triangles = np.array(data["points"]), np.array(data["triangles"]).reshape(-1, 3)
    fit = face_fit.fit_mask(np.array(data["averagePoints"]), triangles, points, faces)
    back = head_scan.into_head_space(points, mask, fit.on_avatar)[1]
    start = back(np.zeros((1, 3)))
    grid = back(np.eye(3)) - start
    return (lambda p: (p - start) @ np.linalg.inv(grid)), back


# ---------------------------------------------------------------- finding the eyes in the photo

def read_near(data: dict, views: list) -> head_scan.View:
    """The look from nearby, moved to where it belongs on the head. `views` have been through `line_up`."""
    near = head_scan._read("near", data["shots"]["near"])
    others = [view for view in views if view.name in ("front", "left", "right")]
    clouds = [view.cloud() for view in others]
    near.turn, near.shift, _ = head_scan._icp(near, clouds, head_scan._is_head, 25, body=False)
    near.alike = head_scan._match_photo(near, others, clouds)
    return near


def find(data: dict, near: head_scan.View) -> list[Eye]:
    """Lids and iris of both eyes. ARKit gives a first guess; the photo decides."""
    height, width = near.image.shape[:2]
    marks = np.array(data["shots"]["near"]["imagePoints"]) * [width, height]
    shape = np.array(data["points"])
    eyes = []
    nose = marks[np.abs(shape[:, 0]) < 0.01].mean(0)[0]
    for ring in _holes(np.array(data["triangles"]).reshape(-1, 3)):
        middle = shape[ring].mean(0)
        if len(ring) > 30 or middle[1] < 0:
            continue
        guess = marks[ring]
        scale = np.ptp(guess[:, 0])
        outline = _fit_lids(near.image, guess, scale, nose)
        iris, radius = _fit_iris(near.image, outline, scale)
        eyes.append(Eye("left" if middle[0] > 0 else "right", outline, iris, radius))
    return sorted(eyes, key=lambda eye: eye.side)


def _holes(faces: np.ndarray) -> list[list[int]]:
    """The edges of ARKit's mask: around it, and around mouth and eyes."""
    count = Counter(tuple(sorted(edge)) for a, b, c in faces for edge in ((a, b), (b, c), (c, a)))
    beside = defaultdict(list)
    for (a, b), number in count.items():
        if number == 1:
            beside[a].append(b)
            beside[b].append(a)
    left, rings = set(beside), []
    while left:
        ring = [left.pop()]
        while follow := [p for p in beside[ring[-1]] if p in left]:
            ring.append(follow[0])
            left.discard(follow[0])
        rings.append(ring)
    return rings


def _curve(shape: np.ndarray, count: int = 40) -> np.ndarray:
    """Lids from twelve numbers: two corners, and four heights along each lid (Bezier curves)."""
    a, b = shape[:2], shape[2:4]
    along, t = b - a, np.linspace(0, 1, count)[1:-1]
    across = np.array([along[1], -along[0]])                    # up in the picture, as long as the eye is wide
    bows = np.stack([c * t ** k * (1 - t) ** (5 - k) for k, c in ((1, 5), (2, 10), (3, 10), (4, 5))])
    lid = lambda k: a + t[:, None] * along + (k @ bows)[:, None] * across
    return np.concatenate([[a], lid(shape[4:8]), [b], lid(shape[8:12])[::-1]])


def _inside(outline: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    """Share of every pixel of `box` (left, top, right, bottom) that is inside, with soft edges."""
    fine = 3
    mask = Image.new("L", ((box[2] - box[0]) * fine, (box[3] - box[1]) * fine))
    ImageDraw.Draw(mask).polygon([tuple(p) for p in (outline - box[:2]) * fine], fill=255)
    return np.asarray(mask.resize((box[2] - box[0], box[3] - box[1]), Image.BOX), float) / 255


def _fit_lids(image: np.ndarray, guess: np.ndarray, scale: float, nose: float) -> np.ndarray:
    middle = guess.mean(0)
    box = tuple(np.round([middle[0] - 0.8 * scale, middle[1] - 0.5 * scale, middle[0] + 0.8 * scale, middle[1] + 0.5 * scale]).astype(int))
    part = image[box[1]:box[3], box[0]:box[2]]
    # Skin is far more red than blue. The white of the eye, the iris and what they reflect are not.
    warm = gaussian_filter(np.log((part[..., 0] + 0.003) / (part[..., 2] + 0.003)), scale / 150)
    edge = np.ones(warm.shape, bool)
    edge[int(0.2 * scale):-int(0.2 * scale), int(0.2 * scale):-int(0.2 * scale)] = False
    skin = np.median(warm[edge])
    core = _inside(middle + (guess - middle) * 0.6, box) > 0.5
    eye = np.median(warm[core])
    limit = 0.72 * skin + 0.28 * eye                                    # the white is pinkish, so closer to skin
    vote = np.clip((limit - warm) / max(0.28 * (skin - eye), 1e-3), -1, 1)                 # 1 is eye, -1 is skin
    # The inner corner is as red as skin, but darker, just like the edge of the lids.
    light = gaussian_filter(np.log(part @ np.array([0.3, 0.59, 0.11]) + 0.004), scale / 100)
    slow = gaussian_filter(np.where(edge, light, np.median(light[edge])), scale / 4)
    dark = np.clip((slow - light - 0.55) / 0.35, -1, 1)
    inner = guess[np.argmin(np.abs(guess[:, 0] - nose)), 0]
    corner = np.abs(np.arange(box[0], box[2]) - inner) < 0.26 * scale
    vote = np.where(corner[None], np.maximum(vote, 0.8 * dark), vote) - 0.08

    # ARKit knows roughly where the corners are.
    first, last = guess[np.argmin(guess[:, 0])], guess[np.argmax(guess[:, 0])]
    start = np.concatenate([first, last, [0.22] * 4, [-0.14] * 4])
    unit = np.concatenate([[0.05 * scale] * 4, [0.05] * 8])

    def cost(x):
        inside = _inside(_curve(start + x * unit), box)
        bend = np.diff(x[4:8], 2), np.diff(x[8:], 2)
        return -(vote * inside).sum() / scale ** 2 * 60 + 0.008 * (x ** 2).sum() + 0.02 * sum((b ** 2).sum() for b in bend)

    seeds = [np.zeros(12)] + [np.array([dx, dy, dx, dy] + [0] * 8, float) for dx, dy in ((0.8, 1), (-0.8, 1), (0, 1.5))]
    best = min((minimize(cost, seed, method="Powell", options=dict(maxiter=20, xtol=5e-3, ftol=1e-5)) for seed in seeds), key=lambda r: r.fun)
    return _curve(start + best.x * unit)


def _fit_iris(image: np.ndarray, outline: np.ndarray, scale: float) -> tuple[np.ndarray, float]:
    """The circle with the strongest step from dark to white, looking left, right and down, where the upper lid is not in the way."""
    light = gaussian_filter(np.log(image @ np.array([0.3, 0.59, 0.11]) + 0.004), scale / 100)
    angles = np.radians(np.concatenate([np.arange(-30, 36, 5), np.arange(145, 211, 5), np.arange(45, 136, 10)]))
    way = np.stack([np.cos(angles), np.sin(angles)], 1)
    box = (int(outline[:, 0].min()), int(outline[:, 1].min()), int(outline[:, 0].max()) + 1, int(outline[:, 1].max()) + 1)
    inside = np.zeros(light.shape)
    inside[box[1]:box[3], box[0]:box[2]] = _inside(outline, box)
    at = lambda picture, p: map_coordinates(picture, [p[:, 1], p[:, 0]], order=1, mode="nearest")
    middle, best = outline.mean(0), (-np.inf, None, None)
    for radius in np.arange(0.165, 0.25, 0.005) * scale:
        for dx in np.arange(-0.16, 0.161, 0.01) * scale:
            for dy in np.arange(-0.10, 0.101, 0.01) * scale:
                centre = middle + [dx, dy]
                seen = at(inside, centre + way * radius * 1.08) > 0.5
                if seen.sum() < 9 or seen[:14].sum() < 3 or seen[14:28].sum() < 3:
                    continue
                step = at(light, centre + way * radius * 1.10) - at(light, centre + way * radius * 0.88)
                score = np.clip(step[seen], -1, 1.0).mean()
                if score > best[0]:
                    best = (score, centre, radius)
    return best[1], best[2]


def show(near: head_scan.View, eyes: list[Eye], width: int = 700) -> Image.Image:
    """The near photo with what was found drawn on top."""
    photo = Image.fromarray((near.image.clip(0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
    pictures = []
    for eye in eyes[::-1]:                                      # the user's right eye is on the left of the picture
        x, y = eye.outline.mean(0)
        reach = np.ptp(eye.outline[:, 0]) * 0.75
        crop = photo.crop((int(x - reach), int(y - reach * 0.6), int(x + reach), int(y + reach * 0.6))).resize((width, int(width * 0.6)), Image.LANCZOS)
        place = lambda p: [tuple(q) for q in (p - [int(x - reach), int(y - reach * 0.6)]) * width / (2 * reach)]
        pen = ImageDraw.Draw(crop)
        pen.line(place(np.vstack([eye.outline, eye.outline[:1]])), fill=(80, 255, 120), width=2)
        turn = np.linspace(0, 2 * np.pi, 60)
        pen.line(place(eye.iris + eye.radius * np.stack([np.cos(turn), np.sin(turn)], 1)), fill=(255, 190, 60), width=2)
        pictures.append(crop)
    sheet = Image.new("RGB", (width * len(pictures), pictures[0].height))
    for number, picture in enumerate(pictures):
        sheet.paste(picture, (number * width, 0))
    return sheet


# ---------------------------------------------------------------- opening the lids

def open_lids(head: Mesh, near: head_scan.View, eyes: list[Eye]) -> Mesh:
    """Cuts the painted eyes out of the head, along the lids, and gives the skin around them the detail of the near photo.
    Also finds out where the eyeballs sit (`eye.centre`)."""
    gaze = -sum(_ray(near, eye.iris) for eye in eyes)            # both look ahead, side by side
    for eye in eyes:
        eye.gaze = gaze / np.linalg.norm(gaze)
        head = _open(head, near, eye)
    return head


def _pixels(near: head_scan.View, points: np.ndarray) -> np.ndarray:
    across, down, _ = near.look_up(points, photo=True)
    height, width = near.image.shape[:2]
    return np.stack([across * width - 0.5, down * height - 0.5], 1)


def _lens(near: head_scan.View) -> np.ndarray:
    return near.photo_turn @ near.lens + near.photo_shift


def _off(outline: np.ndarray, at: np.ndarray) -> np.ndarray:
    """Pixels to the outline, negative inside."""
    a, b = outline, np.roll(outline, -1, 0)
    along = b - a
    share = np.clip(((at[:, None] - a) * along).sum(-1) / np.maximum((along ** 2).sum(-1), 1e-9), 0, 1)
    far = np.linalg.norm(at[:, None] - a - share[..., None] * along, axis=-1).min(1)
    crossed = (a[:, 1] > at[:, None, 1]) != (b[:, 1] > at[:, None, 1])
    where = a[:, 0] + (at[:, None, 1] - a[:, 1]) * along[:, 0] / np.where(along[:, 1] == 0, 1e-9, along[:, 1])
    return np.where((crossed & (at[:, None, 0] < where)).sum(1) % 2 == 1, -far, far)


def _open(head: Mesh, near: head_scan.View, eye: Eye) -> Mesh:
    lens = _lens(near)
    normals = head_scan._normals(head.points, head.faces)

    # In the dark the camera of the phone sees purple, but brows and lids are brown.
    light = head.colours @ [0.3, 0.59, 0.11]
    face = (head.points[:, 2] > 0.02) & (head.points[:, 1] > 0.015) & (head.points[:, 1] < 0.062)
    blue = face * _step(-light, -0.55 * np.median(light[face]), -0.30 * np.median(light[face]))
    blue = blue * (1 - _step(head.colours[:, 0] / np.maximum(head.colours[:, 2], 1e-4), 1.5, 2.1))
    head = Mesh(head.points, head.faces, head.colours * (1 - blue[:, None]) + (light * blue)[:, None] * [1.30, 0.93, 0.62])

    # The skin that the camera sees around this eye.
    at = _pixels(near, head.points)
    front = ((lens - head.points) * normals).sum(1) > 0
    wide = np.ptp(eye.outline[:, 0])
    around = (head.points[:, 2] > -0.01) & (np.linalg.norm(at - eye.outline.mean(0), axis=1) < wide)
    # Behind the painted eye the avatar has walls of its own, left from its eye sockets.
    depth = np.linalg.norm(head.points - lens, axis=1)
    local = np.flatnonzero(around)
    _, beside = cKDTree(at[local]).query(at[local], k=16)
    hidden = np.zeros(len(head.points), bool)
    aside = np.linalg.norm(at[local] - eye.outline.mean(0), axis=1) / wide
    hidden[local] = (depth[local] > depth[local][beside].min(1) + 0.0045 + 0.010 * _step(aside, 0.45, 0.65)) & (aside < 0.8)
    around &= ~hidden
    head = Mesh(head.points, head.faces[~hidden[head.faces].any(1)], head.colours)

    middle = head.points[around & front & (np.linalg.norm(at - eye.outline.mean(0), axis=1) < 0.15 * wide)].mean(0)
    metres = np.linalg.norm(middle - lens) * _metres_per_pixel(near, middle)            # one pixel at the eye
    eye.size = np.clip(eye.radius * metres, 0.0056, 0.0063)

    # Smaller triangles, so the edge of the lid and its lashes can be drawn.
    for reach in (0.036, 0.034):
        head = _refine(head, (np.linalg.norm(head.points - middle, axis=1) < reach) & (head.points[:, 2] > middle[2] - 0.022))
    points = head.points.copy()
    spread = head_scan._neighbours(head.faces, len(points))
    close = (np.linalg.norm(points - middle, axis=1) < 0.036) & (points[:, 2] > middle[2] - 0.022)
    off = np.full(len(points), 1.0)
    off[close] = _off(eye.outline, _pixels(near, points[close])) * metres

    # The eyeball sits behind the iris, as deep as the lids allow.
    ring = close & (np.abs(off) < 0.0008)
    first, last = eye.outline[np.argmin(eye.outline[:, 0])], eye.outline[np.argmax(eye.outline[:, 0])]
    along = (last - first) / np.linalg.norm(last - first)
    ring = points[ring][np.abs((_pixels(near, points[ring]) - (first + last) / 2) @ along) < 0.28 * wide]    # not the corners
    sight = _ray(near, eye.iris)
    deep = np.linspace(0, 0.03, 301)
    base = np.linalg.norm(middle - lens)
    centre = lens + sight * (base + deep - BALL)[:, None] - eye.gaze * BALL     # the iris stays where the photo has it
    gaps = np.linalg.norm(ring[None] - centre[:, None], axis=2)
    eye.centre = centre[np.argmin(np.abs(np.percentile(gaps, 30, axis=1) - (BALL + LID)))]

    edge = _onto(lens, np.stack([lens + _ray(near, p) * base for p in eye.outline]), eye.centre, BALL + LID)
    half = len(edge) // 2 + 1
    eye.upper, eye.lower = edge[:half], np.vstack([edge[half - 1:], edge[:1]])

    # The lids lie on the eyeball; the skin further away stays as it was scanned, only smoother. Everything moves along
    # the line of sight, so it stays where it is in the photo.
    place = _pixels(near, points[close])
    calm = (1 - _step(off, 0.004, 0.012)) * close
    even = points.copy()
    for _ in range(60):
        even = even + 0.5 * calm[:, None] * (spread @ even - even)
    sight = points - lens
    sight = sight / np.linalg.norm(sight, axis=1, keepdims=True)
    move = ((even - points) * sight).sum(1)
    onto = _onto(lens, points[close], eye.centre, BALL + LID + 0.12 * np.maximum(off[close], 0))
    pull = np.zeros(len(points))
    pull[close] = ((onto - points[close]) * sight[close]).sum(1)
    pull = np.where(pull < move, np.maximum(1 - _step(off, 0.001, 0.009), 0.0), 1 - _step(off, 0.001, 0.007)) * (np.clip(pull, -0.012, 0.012) - move)
    move = move + pull * close
    for _ in range(12):
        move = move + 0.5 * close * (spread @ move - move)
    points = points + sight * move[:, None]

    # Colour: the detail of the near photo on the tone of the head.
    normals = head_scan._normals(points, head.faces)
    seen = (((lens - points) * normals).sum(1) > 0)[close]
    fresh, place = head.colours.copy(), place[seen]
    seen = np.isin(np.arange(len(points)), np.flatnonzero(close)[seen])
    fresh[seen] = np.stack([map_coordinates(near.image[..., k], [place[:, 1], place[:, 0]], order=1, mode="nearest") for k in range(3)], 1)
    bright = fresh @ [0.3, 0.59, 0.11]
    skin = ((off > 0.0035) & seen & (bright > 0.6 * np.median(bright[seen]))).astype(float)     # no brows, no lashes
    tone, now, much = head.colours * skin[:, None], fresh * skin[:, None], skin.copy()
    for _ in range(500):
        tone, now, much = spread @ tone, spread @ now, spread @ much
    same = np.where(much[:, None] > 1e-4, tone / np.maximum(now, 1e-9), np.median(head.colours[skin > 0] / np.maximum(fresh[skin > 0], 1e-3), 0))
    share = (seen * (1 - _step(np.linalg.norm(points - middle, axis=1), 0.026, 0.035)))[:, None]
    colours = head.colours * (1 - share) + np.clip(fresh * np.clip(same, 0.3, 4), 0, 1) * share

    points, faces, colours, edge = _cut(points, head.faces, colours, np.where(close, off, 1.0))
    return _rim(points, faces, colours, edge, eye, lens)


def _onto(lens: np.ndarray, points: np.ndarray, centre: np.ndarray, radius) -> np.ndarray:
    """Moves points along the line of sight until they are `radius` away from `centre`, or as close as they get."""
    way = points - lens
    way = way / np.linalg.norm(way, axis=1, keepdims=True)
    ahead = ((centre - lens) * way).sum(1)
    aside = np.linalg.norm(lens + ahead[:, None] * way - centre, axis=1)
    return lens + (ahead - np.sqrt(np.maximum(radius ** 2 - aside ** 2, 0)))[:, None] * way


def _step(x, low, high):
    return head_scan._step(x, low, high)


def _ray(near: head_scan.View, pixel: np.ndarray) -> np.ndarray:
    height, width = near.image.shape[:2]
    across, down = (pixel + 0.5) / [width, height]
    way = near.photo_turn @ np.linalg.solve(near._to_picture, np.array([across, down, 1.0]))
    return way / np.linalg.norm(way)


def _metres_per_pixel(near: head_scan.View, point: np.ndarray) -> float:
    """At one metre."""
    middle = _pixels(near, point[None])[0]
    return float(np.linalg.norm(_ray(near, middle + [1, 0]) - _ray(near, middle)))


def _refine(mesh: Mesh, close: np.ndarray) -> Mesh:
    """Splits every triangle with a corner in `close` into four. Its neighbours are split to match, so nothing gapes."""
    split = close[mesh.faces].any(1)
    edges = np.sort(mesh.faces[:, [[0, 1], [1, 2], [2, 0]]], axis=2)
    key = edges[..., 0].astype(np.int64) * len(mesh.points) + edges[..., 1]
    wanted, _ = np.unique(key[split], return_inverse=True)
    a, b = wanted // len(mesh.points), wanted % len(mesh.points)
    points = np.vstack([mesh.points, (mesh.points[a] + mesh.points[b]) / 2])
    colours = np.vstack([mesh.colours, (mesh.colours[a] + mesh.colours[b]) / 2])
    where = np.searchsorted(wanted, key)
    has = (where < len(wanted)) & (wanted[np.minimum(where, len(wanted) - 1)] == key)
    middle = where + len(mesh.points)
    faces = [mesh.faces[~has.any(1)]]
    f, m, h = mesh.faces, middle, has.sum(1)
    full = h == 3
    A, B, C = f[full].T
    x, y, z = m[full].T
    faces += [np.stack(t, 1) for t in ((A, x, z), (x, B, y), (z, y, C), (x, y, z))]
    for k in range(3):
        i, j, l = k, (k + 1) % 3, (k + 2) % 3
        one = (h == 1) & has[:, k]
        faces += [np.stack([f[one, i], m[one, k], f[one, l]], 1), np.stack([m[one, k], f[one, j], f[one, l]], 1)]
        two = (h == 2) & ~has[:, k]                             # the edge i-j is whole; j-l and l-i are split
        faces += [np.stack([m[two, l], m[two, j], f[two, l]], 1), np.stack([f[two, i], f[two, j], m[two, j]], 1),
                  np.stack([f[two, i], m[two, j], m[two, l]], 1)]
    return Mesh(points, np.concatenate(faces), colours)


def _cut(points, faces, colours, off):
    """Takes away everything where `off` is negative and makes a clean edge at zero. Also returns the pairs of points
    along that edge."""
    off = np.where(np.abs(off) < 1e-6, 1e-6, off)
    low = off[faces] < 0
    count = low.sum(1)
    crossing = faces[(count == 1) | (count == 2)]
    pairs = np.sort(crossing[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1)
    pairs = np.unique(pairs[(off[pairs[:, 0]] < 0) != (off[pairs[:, 1]] < 0)], axis=0)
    share = (off[pairs[:, 0]] / (off[pairs[:, 0]] - off[pairs[:, 1]]))[:, None]
    number = {tuple(p): len(points) + k for k, p in enumerate(pairs)}
    points = np.vstack([points, points[pairs[:, 0]] * (1 - share) + points[pairs[:, 1]] * share])
    colours = np.vstack([colours, colours[pairs[:, 0]] * (1 - share) + colours[pairs[:, 1]] * share])
    at = lambda a, b: number[(min(a, b), max(a, b))]
    more, edge = [], []
    for a, b, c in crossing:
        while (off[a] < 0) == (off[b] < 0) or (off[a] < 0) == (off[c] < 0):        # a becomes the one on its own side
            a, b, c = b, c, a
        x, y = at(a, b), at(a, c)
        if off[a] > 0:
            more.append((a, x, y))
            edge.append((x, y))
        else:
            more += [(x, b, c), (x, c, y)]
            edge.append((y, x))
    return points, np.vstack([faces[count == 0], np.array(more)]), colours, np.array(edge)


def _rim(points, faces, colours, edge, eye: Eye, lens) -> Mesh:
    """The thickness of the lid: a moist, pink strip from its edge back to the eyeball. In the corners it goes deeper."""
    used = np.unique(edge)
    inward = eye.centre - points[used]
    far = np.linalg.norm(inward, axis=1)
    back = points[used] + inward / far[:, None] * np.clip(far - BALL + 0.0004, 0.0008, 0.009)[:, None]
    middle = (points[used] + back) / 2
    ring = np.linalg.norm(points - eye.centre, axis=1)
    skin = np.percentile(colours[: len(points) - len(used)][(ring < BALL + 0.006)[: len(points) - len(used)]], 60, axis=0)
    pink = skin * [0.95, 0.62, 0.62]
    first, second = len(points), len(points) + len(used)
    where = np.full(len(points), -1)
    where[used] = np.arange(len(used))
    a, b = where[edge[:, 0]], where[edge[:, 1]]
    strips = [(edge[:, 1], edge[:, 0], first + a), (edge[:, 1], first + a, first + b), (first + b, first + a, second + a), (first + b, second + a, second + b)]
    colours = np.vstack([colours, 0.25 * colours[used] + 0.75 * pink, np.repeat(pink[None] * 0.55, len(used), 0)])
    return Mesh(np.vstack([points, middle, back]), np.vstack([faces, *[np.stack(s, 1) for s in strips]]), colours)


# ---------------------------------------------------------------- the eyeball

def eyeball(head: Mesh, near: head_scan.View, eye: Eye, seed: int = 0) -> Mesh:
    """Looks straight ahead. The colour of the iris and of the white come from the near photo, without its reflections."""
    around = 128
    edge = np.arcsin(eye.size / BALL)
    rings = np.concatenate([np.linspace(0, edge * 1.12, 44), np.linspace(edge * 1.12, np.pi * 0.62, 34)[1:]])
    turn = np.arange(around) / around * 2 * np.pi
    slope, angle = [g.ravel() for g in np.meshgrid(rings, turn, indexing="ij")]
    way = np.stack([np.sin(slope) * np.cos(angle), np.sin(slope) * np.sin(angle), np.cos(slope)], 1)
    part = slope / edge                                         # 0 is the middle of the pupil, 1 the edge of the iris
    bulge = 0.0011 * np.sqrt(np.clip(1 - (part / 1.08) ** 2, 0, 1)) * _step(1.08 - part, 0, 0.5)       # the cornea
    side = np.cross([0, 1, 0], eye.gaze)
    side = side / np.linalg.norm(side)
    way = way @ np.stack([side, np.cross(eye.gaze, side), eye.gaze])
    points = eye.centre + way * (BALL + bulge)[:, None]
    a = (np.arange(len(rings) - 1)[:, None] * around + np.arange(around)).ravel()
    b = (np.arange(len(rings) - 1)[:, None] * around + (np.arange(around) + 1) % around).ravel()
    faces = np.vstack([np.stack([a, a + around, b], 1), np.stack([b, a + around, b + around], 1)])

    white, brown = _colours(head, near, eye)
    noise = np.random.default_rng(seed)
    # Fibres that run from the pupil outwards, a dark ring at the edge, and a lighter ring around the pupil.
    waves = sum(noise.normal() * np.cos(k * angle + noise.uniform(0, 6.3) + noise.normal() * 2 * part) / np.sqrt(k)
                for k in range(5, 60, 2))
    waves = waves / waves.std()
    glow = 0.75 + 0.55 * np.exp(-((part - 0.55) / 0.16) ** 2) + 0.16 * waves
    glow *= 1 - 0.72 * _step(part, 0.78, 1.0)
    iris = brown * np.clip(glow, 0.15, 2)[:, None]
    pupil = 1 - _step(part, 0.34, 0.41)
    iris = iris * (1 - pupil)[:, None] + 0.0025 * pupil[:, None]
    ball = np.repeat(white[None], len(points), 0)
    veins = np.clip(_step(slope, edge * 1.3, 1.25), 0, 1)[:, None]
    ball = ball * (1 - veins * [0.10, 0.27, 0.30])              # more pink towards the corners
    outer = _step(part, 0.94, 1.09)[:, None]
    colours = iris * (1 - outer) + ball * outer

    # The little pink corner next to the nose.
    inner = eye.upper[np.argmin(np.abs(eye.upper[:, 0]))]
    pink = (1 - _step(np.linalg.norm(points - inner, axis=1), 0.0022, 0.0052))[:, None]
    colours = colours * (1 - pink) + white * [0.72, 0.30, 0.28] * pink

    # The lids keep light away, most of all the upper one with its lashes.
    for lid, strong, reach in ((eye.upper, 0.60, 0.0017), (eye.lower, 0.25, 0.0008)):
        gap, _ = cKDTree(_dense(lid)).query(points)
        colours = colours * (1 - strong * np.exp(-np.maximum(gap - LID, 0) / reach))[:, None]
    return Mesh(points, faces, np.clip(colours, 0, 1))


def _dense(line: np.ndarray, count: int = 400) -> np.ndarray:
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    return np.stack([np.interp(np.linspace(0, along[-1], count), along, line[:, k]) for k in range(3)], 1)


def _colours(head: Mesh, near: head_scan.View, eye: Eye):
    """White and brown as they are in the photo, brought to the light of the head."""
    height, width = near.image.shape[:2]
    left, top = np.floor(eye.outline.min(0)).astype(int)
    right, bottom = np.ceil(eye.outline.max(0)).astype(int)
    box = (left, top, right, bottom)
    pixels = near.image[top:bottom, left:right].reshape(-1, 3)
    across, down = np.meshgrid(np.arange(left, right), np.arange(top, bottom))
    at = np.stack([across.ravel(), down.ravel()], 1).astype(float)
    inside = _off(eye.outline, at) < -0.02 * (right - left)
    far = np.linalg.norm(at - eye.iris, axis=1) / eye.radius
    light = pixels @ [0.3, 0.59, 0.11]

    out = np.linalg.norm(head.points - eye.centre, axis=1)
    skin = (out > BALL + 0.006) & (out < BALL + 0.014) & (head.points[:, 2] > eye.centre[2])
    place = _pixels(near, head.points[skin])
    photo = np.stack([map_coordinates(near.image[..., k], [place[:, 1], place[:, 0]], order=1, mode="nearest") for k in range(3)], 1)
    same = np.median(head.colours[skin], 0) / np.maximum(np.median(photo, 0), 1e-3)

    white = inside & (far > 1.18)
    low, high = np.percentile(light[white], [45, 85])
    white = np.median(pixels[white & (light >= low) & (light <= high)], 0) * same
    level = white @ [0.3, 0.59, 0.11]
    white = level * (0.55 * white / level + 0.45 * np.array([1.05, 0.99, 0.94]))
    dark = inside & (far > 0.45) & (far < 0.85)
    low, high = np.percentile(light[dark], [15, 60])            # above that: windows and lamps
    brown = np.median(pixels[dark & (light >= low) & (light <= high)], 0) * same
    level = np.clip(brown @ [0.3, 0.59, 0.11], 0.008, 0.25)
    hue = brown / max(brown @ [0.3, 0.59, 0.11], 1e-6)
    if level < 0.08:                                            # dark eyes mirror whatever is in front of them
        hue = 0.15 * hue + 0.85 * np.array([1.75, 0.80, 0.38])
    # Eyes that are half open lie in their own shadow, yet their white looks brighter than the skin.
    white = white * max(1.1, 1.35 * (np.median(head.colours[skin], 0) @ [0.3, 0.59, 0.11]) / (white @ [0.3, 0.59, 0.11]))
    return white, level * 1.4 * hue


# ---------------------------------------------------------------- lashes

def lashes(eye: Eye, seed: int = 0, count: int = 85) -> Mesh:
    """Fine hairs along the upper lid and short ones along the lower."""
    noise = np.random.default_rng(seed)
    outer = 1 if eye.side == "left" else -1
    points, faces = [], []
    for lid, upper, number, length in ((eye.upper, True, count, 0.0052), (eye.lower, False, count // 3, 0.0017)):
        line = _dense(lid)
        middle, broadness = line[:, 0].mean(), np.ptp(line[:, 0])
        for spot in np.linspace(24, 376, number) + noise.normal(0, 4, number):
            root = line[int(np.clip(spot, 0, 399))]
            side = (root[0] - middle) / broadness * 2                   # -1 ... 1
            grow = length * (0.62 + 0.38 * side * outer) * noise.uniform(0.6, 1.1)
            out = root - eye.centre
            out = out / np.linalg.norm(out)
            way = out * 0.9 + np.array([side * 0.45 + noise.normal(0, 0.16), -0.25 if upper else -0.45, 0.25])
            way = way / np.linalg.norm(way)
            lift = np.array([0, 1.0 if upper else -0.3, 0])
            root = root + out * 0.0002
            steps = np.linspace(0, 1, 5)
            path = root + grow * (steps[:, None] * way + 0.32 * steps[:, None] ** 2 * lift)
            broad = np.cross(way, [0, 0.3, 1.0])
            broad = broad / np.linalg.norm(broad) * 0.000075
            wide = (1 - 0.85 * steps)[:, None] * broad
            first = len(points) * 10
            points.append(np.vstack([path - wide, path + wide]))
            for k in range(4):
                faces += [(first + k, first + k + 5, first + k + 1), (first + k + 1, first + k + 5, first + k + 6)]
    points = np.vstack(points)
    return Mesh(points, np.array(faces), np.repeat([[0.012, 0.009, 0.008]], len(points), 0))


# ---------------------------------------------------------------- looking at it

def draw(head: Mesh, eyes: list[Mesh], hairs: list[Mesh], degrees: float, middle=(0.0, 0.0), high: float = 0.25, size=(900, 900)) -> Image.Image:
    """With light from the upper left, so the eyes shine. `middle` (x, y) and `high`: what is in view, in metres."""
    width, height = size
    scale = 2 * height / high                                   # drawn twice as large, then made smaller: smooth edges
    angle = np.radians(degrees)
    c, s = np.cos(angle), np.sin(angle)
    turn = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    sun = np.array([-0.40, 0.50, 0.77])
    half = np.array([-0.10, 0.03, 0.99])                        # a window next to the camera
    half = half / np.linalg.norm(half)
    picture, deep = np.full((2 * height * 2 * width, 3), 0.027), np.full(2 * height * 2 * width, -np.inf)
    for mesh, kind in [(head, "skin"), *[(e, "eye") for e in eyes], *[(h, "hair") for h in hairs]]:
        points = (mesh.points - [0, middle[1], 0]) @ turn - [middle[0], 0, 0]
        normals = head_scan._normals(points, mesh.faces)
        light = (0.55 + 0.55 * np.clip(normals @ sun, 0, 1)) if kind != "hair" else np.ones(len(points))
        corners = points[mesh.faces]
        long = np.linalg.norm(corners[:, [1, 2, 0]] - corners, axis=2).max(1) * scale
        visible = (normals[mesh.faces, 2].max(1) > -0.05) & (np.abs(corners[..., 0]).min(1) < width / scale * 1.05) & (np.abs(corners[..., 1]).min(1) < height / scale * 1.05)
        for low, top in ((0, 2), (2, 5), (5, 11), (11, 23), (23, 60), (60, 140)):
            some = mesh.faces[visible & (long >= low) & (long < top)]
            if not len(some):
                continue
            n = int(top * 0.9) + 1
            grid = np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)]) / n
            for piece in np.array_split(some, max(1, len(some) * len(grid) // 6_000_000)):
                place = np.einsum("dk,fkx->fdx", grid, points[piece]).reshape(-1, 3)
                paint = np.einsum("dk,fkx->fdx", grid, mesh.colours[piece] * light[piece][..., None]).reshape(-1, 3)
                if kind == "eye":                               # the reflection on the wet eye
                    facing = np.einsum("dk,fkx->fdx", grid, normals[piece]).reshape(-1, 3)
                    facing = facing / np.maximum(np.linalg.norm(facing, axis=1, keepdims=True), 1e-9)
                    paint = paint + (1.0 * np.clip(facing @ half, 0, 1) ** 1500 + 0.010 * np.clip(facing @ half, 0, 1) ** 40)[:, None]
                x = np.round(width + place[:, 0] * scale).astype(int)
                y = np.round(height - place[:, 1] * scale).astype(int)
                use = np.flatnonzero((x >= 0) & (x < 2 * width) & (y >= 0) & (y < 2 * height))
                spot, z = y[use] * 2 * width + x[use], place[use, 2]
                order = np.argsort(z, kind="stable")
                spot, z, use = spot[order], z[order], use[order]
                last = np.unique(spot[::-1], return_index=True)
                spot, pick = last[0], len(z) - 1 - last[1]
                front = z[pick] > deep[spot]
                deep[spot[front]] = z[pick][front]
                picture[spot[front]] = paint[use[pick[front]]]
    picture = picture.reshape(2 * height, 2 * width, 3).reshape(height, 2, width, 2, 3).mean((1, 3))
    return Image.fromarray((np.clip(picture, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8))
