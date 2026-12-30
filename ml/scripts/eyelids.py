"""Eyelids that can close (F2). Used by `ml/notebooks/avatar/17_kulit.ipynb` (corners) and `18_kelopak.ipynb` (blinking).

A lid turns around the eyeball like the visor of a helmet. The photo with closed eyes tells where the lids meet and what
the skin looks like that is folded away while the eye is open.
Points are in head space unless it says avatar space. "left" is the user's own left.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace

import numpy as np
import scipy.sparse as sp
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

import head_scan
import neck
import skin
from eyes import BALL, LID, Mesh, _ray

LIGHT = np.array([0.3, 0.59, 0.11])
UP, DOWN = 0.62, 0.40                   # radians above and below the eye that move along
SIDES = ("left", "right")


@dataclass
class Lids:
    """One eye, seen from the middle of its eyeball: `along` runs from the nose outwards, angles go up."""
    side: str
    centre: np.ndarray
    along: np.ndarray
    up: np.ndarray
    ahead: np.ndarray
    where: np.ndarray                   # metres along the eye
    upper: np.ndarray                   # angle of the edge of both lids, and of the line where they meet
    lower: np.ndarray
    shut: np.ndarray | None = None
    gaze: np.ndarray | None = None      # where the middle of the iris is

    def see(self, points: np.ndarray):
        """Along the eye, angle, and distance to the axis."""
        d = points - self.centre
        y, z = d @ self.up, d @ self.ahead
        return d @ self.along, np.arctan2(y, z), np.hypot(y, z)

    def turn(self, points: np.ndarray, angle: np.ndarray) -> np.ndarray:
        x, a, far = self.see(points)
        a = a + angle
        return self.centre + np.outer(x, self.along) + np.outer(np.sin(a) * far, self.up) + np.outer(np.cos(a) * far, self.ahead)


def _openings(head: Mesh, balls: list[np.ndarray]) -> list[np.ndarray]:
    """The points around both eyes where the skin ends, in order."""
    after = dict(neck._open_sides(head.faces).tolist())
    loops = []
    while after:
        walk = [next(iter(after))]
        while walk[-1] in after:
            walk.append(after.pop(walk[-1]))
        loops.append(np.array(walk[:-1] if walk[0] == walk[-1] else walk))
    found = []
    for ball in balls:
        centre = ball.mean(0) if len(ball) == 1 else _centre(ball)
        fits = [loop for loop in loops if len(loop) > 40 and np.linalg.norm(head.points[loop].mean(0) - centre) < BALL + 0.004]
        found.append(max(fits, key=len))
    return found


def _centre(ball: np.ndarray) -> np.ndarray:
    """The middle of an eyeball from its points (least squares)."""
    a = np.column_stack([2 * ball, np.ones(len(ball))])
    return np.linalg.lstsq(a, (ball ** 2).sum(1), rcond=None)[0][:3]


# ---------------------------------------------------------------- the corners

def smooth_corners(head: Mesh, balls: list[np.ndarray], outer: float = 0.0105, inner: float = 0.0055) -> Mesh:
    """At the corners of the eyes the lids lie on the eyeball and the skin beside them does not: a small step that looks
    like a dark line. There the skin is stretched anew between its surroundings, as smooth as it goes."""
    points, colours = head.points.copy(), head.colours.copy()
    links = head_scan._neighbours(head.faces, len(points))
    used = np.unique(head.faces)
    for loop in _openings(head, balls):
        edge = points[loop]
        sign = np.sign(edge[:, 0].mean())
        rim = cKDTree(edge).query(points)[0]
        for corner, reach in ((edge[np.argmax(edge[:, 0] * sign)], outer), (edge[np.argmin(edge[:, 0] * sign)], inner)):
            way = np.sign(corner[0] - edge[:, 0].mean())
            beside = corner + [way * 0.55 * reach, 0, 0]
            away = np.linalg.norm((points - beside) * [1, 1, 0.7], axis=1)
            free = (away < reach) & (rim > 0.0016) & (points[:, 2] > corner[2] - 0.016)
            some = np.flatnonzero(free[used])
            some = used[some]
            near = np.unique((links[some] != 0).nonzero()[1])
            near = np.unique((links[near] != 0).nonzero()[1])   # two rings around it stay as they are
            number = np.full(len(points), -1)
            number[near] = np.arange(len(near))
            part = links[near][:, near]
            bend = sp.identity(len(near)) - sp.diags(1 / np.maximum(np.asarray(part.sum(1)).ravel(), 1e-9)) @ part
            hold = np.where(free[near], 1e-5, 1e3)
            solver = splu((sp.diags(hold) + bend.T @ bend).tocsc())
            points[near] = solver.solve(hold[:, None] * points[near])
            soft = np.log(np.maximum(colours[near], 1e-4))      # its colour comes from the skin around it, not from lashes
            light = soft @ LIGHT
            hold = hold * np.where((light > np.median(light) - 0.10) & (light < np.median(light) + 0.35), 1, 1e-8)
            much = head_scan._step(-away[near], -reach, -0.55 * reach)[:, None] * free[near][:, None]
            smooth = splu((sp.diags(hold) + bend).tocsc()).solve(hold[:, None] * soft)
            colours[near] = np.exp(soft * (1 - much) + smooth * much)
    return Mesh(points, head.faces, colours)


# ---------------------------------------------------------------- where the lids are, open and closed

def read_closed(data: dict, views: list) -> head_scan.View:
    """The look with closed eyes, moved to where it belongs."""
    closed = head_scan._read("closed", data["shots"]["closed"])
    others = [view for view in views if view.name in ("front", "left", "right", "near")]
    clouds = [view.cloud() for view in others]
    closed.turn, closed.shift, _ = head_scan._icp(closed, clouds, head_scan._is_head, 25, body=False)
    closed.alike = head_scan._match_photo(closed, others, clouds)
    return closed


def find(head: Mesh, balls: list[np.ndarray], closed: head_scan.View) -> list[Lids]:
    lids = []
    for side, ball, loop in zip(SIDES, balls, _openings(head, balls)):
        centre, edge = _centre(ball), head.points[loop]
        sign = 1 if side == "left" else -1
        a, b = edge[np.argmin(edge[:, 0] * sign)], edge[np.argmax(edge[:, 0] * sign)]
        along = (b - a) / np.linalg.norm(b - a)
        ahead = edge.mean(0) - centre
        ahead = ahead - along * (ahead @ along)
        ahead /= np.linalg.norm(ahead)
        up = np.cross(ahead, along) * sign
        eye = Lids(side, centre, along, up, ahead, np.empty(0), np.empty(0), np.empty(0))
        x, angle, _ = eye.see(edge)
        first, last = np.argmin(x), np.argmax(x)
        ring = np.roll(np.arange(len(loop)), -first)
        cut = np.flatnonzero(ring == last)[0]
        one, two = ring[:cut + 1], np.r_[ring[cut:], ring[0]]
        if angle[one].mean() < angle[two].mean():
            one, two = two, one
        out = np.linalg.norm(ball - centre, axis=1)             # the cornea stands out from the ball
        eye.gaze = (ball - centre)[out > out.max() - 0.0002].mean(0)
        eye.gaze /= np.linalg.norm(eye.gaze)
        eye.where = np.linspace(x.min(), x.max(), 81)
        lid = lambda k: np.interp(eye.where, np.sort(x[k]), angle[k][np.argsort(x[k])])
        eye.upper, eye.lower = lid(one), lid(two)
        eye.shut = _meet(eye, closed)
        lids.append(eye)
    return lids


def _meet(eye: Lids, closed: head_scan.View) -> np.ndarray:
    """Where the lashes of the upper lid lie when the eye is closed: the darkest line in the photo, as a smooth curve."""
    grey = np.log(closed.image @ LIGHT + 0.004)
    grey = gaussian_filter(grey, 2.0) - gaussian_filter(grey, 22)
    tries = np.linspace(-0.55, 0.45, 101)
    part = np.linspace(0, 1, len(eye.where))
    middle = 0.5 * (eye.upper + eye.lower)
    bow = (4 * part * (1 - part))
    score = np.empty((len(tries), len(part)))
    for k, t in enumerate(tries):
        angle = middle + t * np.maximum(bow ** 0.5, 0.2)
        across, down, _ = closed.look_up(_place(eye, eye.where, angle, BALL + LID), photo=True)
        score[k] = map_coordinates(grey, [down * grey.shape[0] - 0.5, across * grey.shape[1] - 0.5], order=1, mode="nearest")
    best, line = np.inf, None
    inside = (part > 0.12) & (part < 0.96)
    for low in np.linspace(-0.5, 0.3, 33):                      # a bow that may lean to one side, and a corner that drops
        for lean in np.linspace(-0.25, 0.25, 11):
            for drop in np.linspace(-0.55, 0, 12):
                t = low + lean * (2 * part - 1)
                fan = t * bow ** 0.7 + drop * part ** 3
                share = fan / np.maximum(bow ** 0.5, 0.2)
                cost = map_coordinates(score, [np.interp(share, tries, np.arange(len(tries))), np.arange(len(part))], order=1)[inside].mean()
                cost += 0.15 * lean ** 2 + 0.05 * drop ** 2
                if cost < best:
                    best, line = cost, middle + fan
    return line


def _place(eye: Lids, x, angle, far) -> np.ndarray:
    """Points at `far` from the middle of the eyeball."""
    side = np.sqrt(np.maximum(far ** 2 - x ** 2, 1e-8))
    return eye.centre + np.outer(x, eye.along) + np.outer(np.sin(angle) * side, eye.up) + np.outer(np.cos(angle) * side, eye.ahead)


def show(closed: head_scan.View, lids: list[Lids]) -> Image.Image:
    """The photo with closed eyes. Orange: the edge of the upper lid when the eye is open. Green: where the lids meet."""
    photo = Image.fromarray((closed.image.clip(0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
    photo = photo.resize((photo.width * 2, photo.height * 2), Image.LANCZOS)
    pen, spots = ImageDraw.Draw(photo), []
    for eye in lids:
        for line, colour in ((eye.upper, (255, 190, 60)), (eye.shut, (80, 255, 120))):
            across, down, _ = closed.look_up(_place(eye, eye.where, line, BALL + LID), photo=True)
            spots.append(np.stack([across * photo.width, down * photo.height], 1))
            pen.line([tuple(p) for p in spots[-1]], fill=colour, width=2)
    spots = np.vstack(spots)
    return photo.crop((*(spots.min(0) - 120).astype(int).tolist(), *(spots.max(0) + 120).astype(int).tolist()))


# ---------------------------------------------------------------- closing

def _fall(x):
    """1 at the edge of the lid, softly to 0 where the skin no longer moves."""
    x = np.clip(x, 0, 1)
    return (1 - x) ** 2 * (1 + 2 * x)


def angles(eye: Lids, points: np.ndarray) -> np.ndarray:
    """How far every point turns when the eye closes, in radians."""
    x, angle, far = eye.see(points)
    get = lambda line: np.interp(x, eye.where, line)
    upper, lower, shut = get(eye.upper), get(eye.lower), get(eye.shut)
    above = angle > 0.5 * (upper + lower)
    go = np.where(above, (shut - upper) * _fall((angle - upper) / UP), (shut - lower) * _fall((lower - angle) / DOWN))
    beside = np.maximum(eye.where[0] - x, x - eye.where[-1])
    near = (np.linalg.norm(points - eye.centre, axis=1) < BALL + 0.022) & (points @ eye.ahead > eye.centre @ eye.ahead)
    return go * near * _fall(np.maximum(beside, 0) / 0.009)


def close(eye: Lids, points: np.ndarray, share: float = 1.0, angle: np.ndarray | None = None) -> np.ndarray:
    """The points with the eye closed by `share` (0...1)."""
    angle = angles(eye, points) if angle is None else angle
    before = np.linalg.norm(points - eye.centre, axis=1)
    points = eye.turn(points, share * angle)
    way = points - eye.centre                                   # and over the bulge of the cornea
    far = np.linalg.norm(way, axis=1)
    aside = np.arccos(np.clip(way @ eye.gaze / far, -1, 1))
    need = BALL + LID + 0.0014 * np.sqrt(np.clip(1 - (aside / 0.42) ** 2, 0, 1))
    push = np.maximum(need - far, 0) * head_scan._step(before, BALL + 0.0002, BALL + 0.0007) * head_scan._step(np.abs(share * angle), 0, 0.06)
    return points + way / far[:, None] * push[:, None]


def lash_angles(eye: Lids, lashes: Mesh) -> np.ndarray:
    """Every lash turns as one, together with the lid it grows on."""
    links = sp.coo_matrix((np.ones(len(lashes.faces) * 2), (np.r_[lashes.faces[:, 0], lashes.faces[:, 1]], np.r_[lashes.faces[:, 1], lashes.faces[:, 2]])),
                          (len(lashes.points),) * 2)
    _, hair = sp.csgraph.connected_components(links, directed=False)
    x, angle, _ = eye.see(lashes.points)
    x = np.clip(x, eye.where[0], eye.where[-1])
    edges = [_place(eye, eye.where, line, BALL + LID) for line in (eye.upper, eye.lower)]
    gaps = np.stack([cKDTree(e).query(lashes.points)[0] for e in edges])
    result = np.empty(len(x))
    for number in np.unique(hair):
        mine = np.flatnonzero(hair == number)
        which, root = np.unravel_index(np.argmin(gaps[:, mine]), (2, len(mine)))
        line = (eye.upper, eye.lower)[which]
        result[mine] = np.interp(x[mine[root]], eye.where, eye.shut - line)
    return result


def add_blink(part, eye: Lids, angle: np.ndarray, to_head, to_avatar) -> None:
    """Two shapes per eye: `merem_left` closes it, and `merem_left_tengah` keeps the lid on the eyeball halfway, because a
    straight line from open to closed would go through it. Use `weights`."""
    here = np.flatnonzero(np.abs(angle) > 1e-5)
    points = to_head(part.points[here])
    full, half = np.zeros_like(part.points), np.zeros_like(part.points)
    full[here] = to_avatar(close(eye, points, 1.0, angle[here])) - part.points[here]
    half[here] = to_avatar(close(eye, points, 0.5, angle[here])) - part.points[here]
    part.moves[f"merem_{eye.side}"] = full
    part.moves[f"merem_{eye.side}_tengah"] = half - 0.5 * full


def weights(left: float, right: float | None = None) -> dict[str, float]:
    """The body shapes for eyes that are closed this far: 0 open, 1 closed."""
    result = {}
    for side, w in zip(SIDES, (left, left if right is None else right)):
        result |= {f"merem_{side}": w, f"merem_{side}_tengah": 4 * w * (1 - w)}
    return result


# ---------------------------------------------------------------- the skin of a closed lid

@dataclass
class Closed:
    """The piece of the texture around the eyes, for closed eyes."""
    top: int
    left: int
    colour: np.ndarray
    amount: np.ndarray                  # per eye and pixel, how much of it is used, 0...1


def paint_closed(kulit: skin.Skin, head: Mesh, shut_points: np.ndarray, lids: list[Lids], closed: head_scan.View) -> Closed:
    """From the photo with closed eyes."""
    normals = head_scan._normals(shut_points, head.faces)
    faces = kulit.faces[(kulit.places[kulit.faces][:, :, 1] < 2560 / skin.HIGH).all(1)]
    middle = shut_points[kulit.source][faces].mean(1)
    faces = faces[np.min([np.linalg.norm(middle - eye.centre, axis=1) for eye in lids], axis=0) < 0.052]
    values, there = skin._fill(kulit.places, faces, np.hstack([shut_points, normals, head.points])[kulit.source])
    here = np.flatnonzero(there)
    values = values.reshape(-1, 9)[here]
    p, n, before = values[:, :3].copy(), values[:, 3:6].copy(), values[:, 6:].copy()
    del values
    x, y, _ = closed.look_up(p, photo=True)
    high, wide = closed.image.shape[:2]
    photo = np.stack([map_coordinates(closed.image[..., k], [y * high - 0.5, x * wide - 0.5], order=1, mode="nearest") for k in range(3)], 1)
    photo = np.log(np.maximum(photo, 0.002)).astype(np.float32)
    now = np.log(np.maximum(kulit.colour.reshape(-1, 3)[here], 0.002))

    share = np.zeros((len(here), 2), np.float32)
    for k, eye in enumerate(lids):
        a, angle, _ = eye.see(before)
        up, low = np.interp(a, eye.where, eye.upper), np.interp(a, eye.where, eye.lower)
        off = np.where(angle > 0.5 * (up + low), (angle - up) / UP, (low - angle) / DOWN)
        beside = np.maximum(eye.where[0] - a, a - eye.where[-1])
        close_by = np.linalg.norm(before - eye.centre, axis=1) < BALL + 0.018
        share[:, k] = (1 - skin.head_scan._step(off, 0.55, 1.0)) * (1 - skin.head_scan._step(beside, 0.002, 0.009)) * close_by
    any_eye = share.max(1)

    # The photo gets the light and tone of the head: what differs around the eyes is carried inwards.
    ring = (any_eye < 0.05) & (np.abs(photo @ LIGHT - np.median(photo @ LIGHT)) < 0.7)
    sheet, solid = np.zeros((skin.HIGH, skin.WIDE, 3), np.float32), np.zeros((skin.HIGH, skin.WIDE), bool)
    sheet.reshape(-1, 3)[here[ring]] = (now - photo)[ring]
    solid.reshape(-1)[here[ring]] = True
    gap = sum(skin._blur(sheet, solid, reach).reshape(-1, 3)[here] * w for reach, w in ((0.009, 0.5), (0.018, 0.5)))
    fresh = photo + gap
    grey = (fresh @ LIGHT)[:, None]
    fresh = grey + (fresh - grey) * 0.6 + 0.4 * (np.median(now[ring], axis=0) - np.median(now[ring], axis=0) @ LIGHT)
    fresh = np.log(skin.brown(np.exp(fresh), before)[0])
    rows, columns = here // skin.WIDE, here % skin.WIDE
    used = any_eye > 0
    top, left = rows[used].min(), columns[used].min()
    bottom, right = rows[used].max() + 1, columns[used].max() + 1
    place = (rows[used] - top) * (right - left) + columns[used] - left
    colour, amount = kulit.colour[top:bottom, left:right].copy(), np.zeros((2, bottom - top, right - left), np.float32)
    colour.reshape(-1, 3)[place] = np.exp(fresh[used])
    for k in range(2):
        amount[k].reshape(-1)[place] = share[used, k]
    return Closed(int(top), int(left), colour, amount)


def save(closed: Closed, folder) -> None:
    """`kulit_merem.png` goes over the skin at `top`, `left` (pixels, from `kulit_merem.json`). `kulit_merem_batas.png`
    says how much: red for the left eye, green for the right."""
    colour = (np.clip(closed.colour, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8)
    much = np.dstack([*closed.amount, np.zeros_like(closed.amount[0])])
    Image.fromarray(colour).save(folder / "kulit_merem.png")
    Image.fromarray((much * 255).round().astype(np.uint8)).save(folder / "kulit_merem_batas.png")
    (folder / "kulit_merem.json").write_text(json.dumps(dict(top=closed.top, left=closed.left, wide=skin.WIDE, high=skin.HIGH)))


def blend(kulit: skin.Skin, closed: Closed, left: float, right: float | None = None) -> skin.Skin:
    """The skin for eyes that are closed this far."""
    much = np.maximum(closed.amount[0] * left, closed.amount[1] * (left if right is None else right))[..., None]
    box = np.s_[closed.top:closed.top + much.shape[0], closed.left:closed.left + much.shape[1]]
    colour, height = kulit.colour.copy(), kulit.height.copy()
    colour[box] = colour[box] * (1 - much) + closed.colour * much
    height[box] *= 1 - 0.6 * much[..., 0]
    return replace(kulit, colour=colour, height=height)
