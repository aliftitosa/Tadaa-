"""Real hair for the scanned head (F2): strand by strand. Used by `ml/notebooks/avatar/16_rambut.ipynb`.

The steps follow the research on hair from several photos (MonoHair 2024, EfficientMonoHair 2026), written anew for this
scan and without a trained model: every photo tells in which direction the hair runs, all photos together give a field of
directions around the head, and strands grow from the scalp along that field.
Head space is the one of `head_scan`: metres, y up, facing +z. "left" is the user's own left (positive x).
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import cv2
import numpy as np
import scipy.sparse as sp
from PIL import Image
from scipy.ndimage import binary_opening, grey_erosion, label, map_coordinates
from scipy.optimize import minimize
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

import head_scan
from eyes import Mesh

LIGHT = np.array([0.3, 0.59, 0.11], np.float32)
CROWN = np.array([0.0, 0.135, -0.125])      # where hair parts at the back of the head


def avatar_head(avatar, to_head) -> tuple[np.ndarray, np.ndarray]:
    """The avatar's own head in head space. `to_head` comes from `eyes.head_space`."""
    import body_join
    import face_fit

    skin = body_join.read_usdz(avatar)[0]
    points, faces = head_scan.weld(skin.points, skin.faces)
    return to_head(points), face_fit.outer_skin(points, faces, low=1.30)


# ---------------------------------------------------------------- the photo of the back of the head

def find_behind(data: dict, head: Mesh) -> head_scan.View:
    """The look from behind, moved to where it belongs. ARKit sees no face there, so where the phone was is only a guess."""
    view = head_scan._read("behind", data["shots"]["behind"])
    close = view.points[::4, ::4][view.solid[::4, ::4] & (view.depth[::4, ::4] < 0.42)]
    middle = close.mean(0)
    ahead = (middle - view.lens) / np.linalg.norm(middle - view.lens)
    starts = []
    for yaw in range(-50, 51, 10):
        for pitch in (-15, 0):
            turn = head_scan._turn(np.array([np.radians(pitch), 0, 0])) @ head_scan._turn(np.array([0, np.radians(yaw) - np.arctan2(ahead[0], ahead[2]), 0]))
            starts.append((turn, np.array([0, 0.02, -0.14]) - turn @ middle))
    return _place(view, head, starts, only_head=True)


def find_down(views: list, head: Mesh) -> head_scan.View | None:
    """The look at the top of the head. ARKit has lost the face there too, but the last place it knew is not far off."""
    view = next((v for v in views if v.name == "down"), None)
    if view is None:
        return None
    pivot = np.array([0, -0.11, -0.05])                     # the bottom of the neck, around which a head nods
    starts = []
    for turn, shift in ((view.turn, view.shift), (np.eye(3), np.zeros(3))):
        for nod in (-30, -15, 0, 15, 30, 45):
            for yaw in (-12, 12):
                more = head_scan._turn(np.array([np.radians(nod), np.radians(yaw), 0]))
                starts.append((more @ turn, more @ (shift - pivot) + pivot))
    return _place(view, head, starts, only_head=False)


def _place(view: head_scan.View, head: Mesh, starts: list, only_head: bool) -> head_scan.View:
    """Tries to lay the head over a photo by three things at once: its outline, the distances, and where skin is.
    `only_head`: nothing but the head is close to the camera, so all of it has to be covered."""
    wide, high = 180, 240
    photo = np.asarray(Image.fromarray((view.image.clip(0, 1) ** (1 / 2.2) * 255).astype(np.uint8)).resize((wide, high), Image.BOX)) / 255.0
    photo = photo ** 2.2
    far = np.asarray(Image.fromarray(view.depth.astype(np.float32)).resize((wide, high), Image.NEAREST))
    person = binary_opening((far > 0.1) & (far < 0.42))
    pieces, _ = label(person)
    person = pieces == np.bincount(pieces[pieces > 0]).argmax()
    skin = person & (photo[..., 0] > 1.7 * photo[..., 2]) & (photo[..., 0] > 0.05)
    rows, columns = np.mgrid[0:high, 0:wide]

    keep = head.points[:, 1] > -0.12
    points, normals = head.points[keep], head_scan._normals(head.points, head.faces)[keep]
    is_skin = (head.colours @ LIGHT > 0.09)[keep]

    def picture(turn, shift):
        mine, facing = (points - shift) @ turn, normals @ turn
        at = (mine - view.lens) @ view._to_picture.T
        x, y = np.floor(at[:, 0] / at[:, 2] * wide).astype(int), np.floor(at[:, 1] / at[:, 2] * high).astype(int)
        ok = (at[:, 2] > 0.05) & (x >= 0) & (x < wide) & (y >= 0) & (y < high) & (((view.lens - mine) * facing).sum(1) > 0)
        order = np.argsort(-at[ok, 2])
        spot = (y[ok] * wide + x[ok])[order]
        depth, colour = np.full(high * wide, 9.0), np.zeros(high * wide, bool)
        depth[spot], colour[spot] = at[ok, 2][order], is_skin[ok][order]
        return depth.reshape(high, wide), colour.reshape(high, wide)

    def cost(x, base):
        turn, shift = head_scan._turn(x[:3]) @ base, x[3:6] * 0.1
        depth, colour = picture(turn, shift)
        depth = grey_erosion(depth, (3, 3))
        mine = depth < 5
        both = mine & person
        size = person.sum() if only_head else max(mine.sum(), 2000)
        over = (mine & ~person).sum() / size
        deep = np.clip(np.abs(depth - far)[both], 0, 0.03).mean() / 0.03 if both.sum() > 300 else 1
        if not only_head:
            top = person & ~mine & (rows < np.nonzero(person)[0].min() + 45)
            wrong = (((colour ^ skin) & both).sum() + 0.3 * (skin & ~mine).sum()) / max(skin.sum(), 1)
            return 2 * over + 2 * deep + 2 * top.sum() / size + 0.6 * wrong + 0.10 * (x[:3] ** 2).sum()
        ends = ((np.array([[-0.05, -0.10, -0.06], [0.05, -0.10, -0.06]]) - shift) @ turn - view.lens) @ view._to_picture.T
        across, down = ends[:, 0] / ends[:, 2] * wide, ends[:, 1] / ends[:, 2] * high
        order = np.argsort(across)
        neck = np.interp(columns, across[order], down[order])               # below it the model of the head ends
        under = (person & ~mine & (rows < neck - 2)).sum() / size
        wrong = (((colour ^ skin) & both).sum() + (skin & ~mine & (rows < neck - 2)).sum()) / max(skin.sum(), 1)
        lost = 0 if (neck < high * 1.15).any() else 1
        return 2 * over + 2 * under + deep + 0.6 * wrong + 0.15 * (x[:3] ** 2).sum() + lost

    to_photo = np.linalg.inv(view._to_picture)
    tops = np.nonzero(person)
    best = (np.inf, None, None)
    for base, shift in starts:
        for _ in range(4 if only_head else 0):              # first roughly at the right place and distance
            mine = picture(base, shift)[0]
            here = np.nonzero(mine < 5)
            both = (mine < 5) & person
            if len(here[0]) < 100 or both.sum() < 100:
                break
            right = np.median(tops[1][tops[0] < tops[0].min() + 90]) - np.median(here[1][here[0] < here[0].min() + 90])
            move = to_photo @ np.array([right / wide, (tops[0].min() - here[0].min()) / high, 0]) * np.median(mine[both])
            away = np.median((far - mine)[both])
            ahead = to_photo @ np.array([0.5, 0.6, 1.0])
            shift = shift - base @ (move + ahead / np.linalg.norm(ahead) * away)
        start = np.r_[0, 0, 0, shift * 10]
        simplex = np.vstack([start] + [start + e for e in np.diag([0.15, 0.15, 0.12, 0.12, 0.12, 0.12])])
        found = minimize(cost, start, args=(base,), method="Nelder-Mead", options=dict(maxiter=160, initial_simplex=simplex))
        if found.fun < best[0]:
            best = (found.fun, found.x, base)
    simplex = np.vstack([best[1]] + [best[1] + e for e in np.eye(6) * 0.08])
    found = minimize(cost, best[1], args=(best[2],), method="Nelder-Mead", options=dict(maxiter=500, initial_simplex=simplex))
    turn, shift = head_scan._turn(found.x[:3]) @ best[2], found.x[3:6] * 0.1
    # Nobody turned only the head for this one, so the neck goes along.
    return replace(view, turn=turn, shift=shift, photo_turn=turn, photo_shift=shift, body_turn=turn, body_shift=shift, alike=1 - found.fun)


# ---------------------------------------------------------------- where is hair, and in which direction does it run

@dataclass
class Look:
    """What one photo knows about the hair."""
    view: head_scan.View
    mask: np.ndarray                    # 0...1
    angle: np.ndarray                   # direction of the hair in the picture, radians, 0 is to the right, half a turn
    sure: np.ndarray                    # 0...1


def read(view: head_scan.View, head: Mesh) -> Look:
    mask = _mask(view, head)
    angle, sure = _directions(view.image, mask)
    return Look(view, mask, angle, sure)


def pixels(view: head_scan.View, points: np.ndarray):
    """Where points are in the photo, in pixels, and how far away."""
    across, down, far = view.look_up(points, photo=True)
    height, width = view.image.shape[:2]
    return across * width - 0.5, down * height - 0.5, far


def visible(view: head_scan.View, points: np.ndarray, normals: np.ndarray, slack: float = 0.006) -> np.ndarray:
    """0...1, how squarely the photo sees each point; 0 when something else is in front."""
    lens = view.photo_turn @ view.lens + view.photo_shift
    way = lens - points
    square = np.clip((way / np.linalg.norm(way, axis=1, keepdims=True) * normals).sum(1), 0, 1)
    x, y, far = pixels(view, points)
    height, width = view.image.shape[:2]
    cell = 5
    column, row = np.floor(x / cell).astype(int), np.floor(y / cell).astype(int)
    wide, high = width // cell, height // cell
    ok = (far > 0.05) & (column >= 0) & (column < wide) & (row >= 0) & (row < high)
    nearest = np.full(wide * high, 9.0)
    np.minimum.at(nearest, row[ok] * wide + column[ok], far[ok])
    nearest = grey_erosion(nearest.reshape(high, wide), (3, 3)).ravel()
    seen = np.zeros(len(points), bool)
    seen[ok] = far[ok] < nearest[row[ok] * wide + column[ok]] + slack
    return square * seen


def _mask(view: head_scan.View, head: Mesh) -> np.ndarray:
    """Hair against wall, skin and shirt (GrabCut). What is already known from the head gives the first guess."""
    height, width = view.image.shape[:2]
    small = (width // 2, height // 2)
    photo = cv2.resize((view.image.clip(0, 1) ** (1 / 2.2) * 255).astype(np.uint8), small, interpolation=cv2.INTER_AREA)
    normals = head_scan._normals(head.points, head.faces)
    seen = visible(view, head.points, normals) > 0.12
    x, y, _ = pixels(view, head.points)
    x, y = (x / 2).round().astype(int), (y / 2).round().astype(int)
    seen &= (x >= 0) & (x < small[0]) & (y >= 0) & (y < small[1])
    dark = head.colours @ LIGHT < 0.075
    face = (head.points[:, 2] > 0.02) & (head.points[:, 1] < 0.056)

    def spots(which, size):
        there = np.zeros((small[1], small[0]), np.uint8)
        there[y[which], x[which]] = 1
        return cv2.morphologyEx(there, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)) if size == 0 else cv2.dilate(there, np.ones((size, size), np.uint8))

    hair, skin = spots(seen & dark & ~face, 0), spots(seen & (~dark | face), 0)
    whole = cv2.morphologyEx(cv2.dilate(hair | skin, np.ones((3, 3), np.uint8)), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    room = cv2.dilate(whole, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (91, 91)))
    light = photo.astype(np.float32) @ LIGHT
    guess = np.full((small[1], small[0]), cv2.GC_BGD, np.uint8)
    guess[room > 0] = cv2.GC_PR_BGD
    guess[(room > 0) & (light < 70)] = cv2.GC_PR_FGD
    guess[cv2.erode(skin, np.ones((9, 9), np.uint8)) > 0] = cv2.GC_BGD
    guess[(cv2.erode(hair, np.ones((13, 13), np.uint8)) > 0) & (light < 90)] = cv2.GC_FGD
    if view.name == "down":                                                 # a black shirt is not hair
        guess[cv2.dilate(hair, np.ones((25, 25), np.uint8)) == 0] = cv2.GC_BGD
    else:
        guess[_below(view, small)] = cv2.GC_BGD
    if view.name == "behind":                                               # neither is a dark cupboard
        far = cv2.resize(view.depth.astype(np.float32), small, interpolation=cv2.INTER_NEAREST)
        guess[cv2.dilate(((far > 0.1) & (far < 0.45)).astype(np.uint8), np.ones((9, 9), np.uint8)) == 0] = cv2.GC_BGD
    cv2.grabCut(photo, guess, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    found = np.isin(guess, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    pieces, names, sizes, _ = cv2.connectedComponentsWithStats(found)
    for name in range(1, pieces):
        if sizes[name, cv2.CC_STAT_AREA] < 150:
            found[names == name] = 0
    return cv2.resize(cv2.GaussianBlur(found.astype(np.float32), (0, 0), 1.0), (width, height), interpolation=cv2.INTER_LINEAR)


def _below(view: head_scan.View, small) -> np.ndarray:
    """Pixels further down than the nape and the jaw."""
    ring = np.array([[0.085 * np.sin(a), -0.075 if np.cos(a) < 0.3 else -0.10, -0.05 + 0.10 * np.cos(a)] for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)])
    x, y, far = pixels(view, ring)
    x, y = x / 2, y / 2
    columns = np.arange(small[0])
    line = np.full(small[0], np.inf)
    lens = view.photo_turn @ view.lens + view.photo_shift
    for k in range(48):                                                     # only the side of the neck that is in view
        if (lens - ring[k]) @ np.array([ring[k][0], 0, ring[k][2] + 0.05]) > 0:
            near = np.abs(columns - x[k]) < 25
            line[near] = np.minimum(line[near], y[k])
    known = np.isfinite(line)
    line = np.interp(columns, columns[known], line[known]) if known.any() else np.full(small[0], small[1])
    return np.arange(small[1])[:, None] > line[None]


def _directions(image: np.ndarray, mask: np.ndarray, count: int = 32):
    """Direction of the strands at every pixel: thin lines turned to `count` angles are laid over the photo (Gabor
    filters), and the one that fits best wins. Done at two sizes, for single strands and for locks."""
    light = np.sqrt(image.astype(np.float32) @ LIGHT + 0.002)     # so the noise in the dark stays small
    solid = np.clip(mask, 0, 1).astype(np.float32)
    fill = cv2.GaussianBlur(light * solid, (0, 0), 25) / np.maximum(cv2.GaussianBlur(solid, (0, 0), 25), 1e-3)
    light = light * solid + fill * (1 - solid)                              # the edge of the hair is not a strand
    angles = np.arange(count) / count * np.pi
    total = np.zeros(light.shape, np.complex64)
    strong = np.zeros(light.shape, np.float32)
    for shrink, part in ((1, 0.6), (2, 1.0)):
        picture = cv2.resize(light, None, fx=1 / shrink, fy=1 / shrink, interpolation=cv2.INTER_AREA)
        picture = picture - cv2.GaussianBlur(picture, (0, 0), 6)
        answers = np.stack([np.abs(cv2.filter2D(picture, -1, _line(angle, 1))) + np.abs(cv2.filter2D(picture, -1, _line(angle, 0))) for angle in angles])
        double = np.exp(2j * angles).astype(np.complex64)
        power = answers ** 4
        sums = np.tensordot(double, power, (0, 0))                          # the mean direction, strong answers count more
        clear = np.abs(sums) / np.maximum(power.sum(0), 1e-12)
        level = answers.max(0)
        level = level / max(np.percentile(level[cv2.resize(solid, level.shape[::-1]) > 0.5], 80), 1e-6)
        pull = clear * np.clip(level, 0, 1.5)
        size = (light.shape[1], light.shape[0])
        grown = lambda a: cv2.resize(a.astype(np.float32), size, interpolation=cv2.INTER_LINEAR)
        unit = sums / np.maximum(np.abs(sums), 1e-12)
        total += part * grown(pull) * (grown(unit.real) + 1j * grown(unit.imag))
        strong += part * grown(pull)
    inside = cv2.erode(solid, np.ones((5, 5), np.uint8))
    total = total * inside
    soft = lambda a, s: cv2.GaussianBlur(a.real, (0, 0), s) + 1j * cv2.GaussianBlur(a.imag, (0, 0), s)
    total = soft(total, 2.0)
    sure = np.abs(total) / np.maximum(cv2.GaussianBlur(strong * inside, (0, 0), 2.0), 1e-3) * np.clip(cv2.GaussianBlur(strong, (0, 0), 2.0) / 0.8, 0, 1) * inside
    return (np.angle(total) / 2) % np.pi, np.clip(sure, 0, 1)


def _line(angle: float, even: int, size: int = 17, wave: float = 5.0, thin: float = 1.6, long: float = 4.5) -> np.ndarray:
    """A Gabor filter for a line in direction `angle` (counted from the right towards the top)."""
    y, x = np.mgrid[-(size // 2):size // 2 + 1, -(size // 2):size // 2 + 1].astype(np.float32)
    along, across = x * np.cos(angle) - y * np.sin(angle), x * np.sin(angle) + y * np.cos(angle)
    kernel = np.exp(-0.5 * ((across / thin) ** 2 + (along / long) ** 2)) * (np.cos if even else np.sin)(2 * np.pi * across / wave)
    kernel -= kernel.mean()
    return kernel / np.abs(kernel).sum()


def show(looks: list[Look], width: int = 420) -> Image.Image:
    """Every photo with the directions as colours: red lies flat, cyan stands upright."""
    sheet = []
    for look in looks:
        colour = np.stack([look.angle / np.pi * 180, np.full_like(look.angle, 255), 255 * np.clip(0.25 + look.sure, 0, 1)], -1).astype(np.uint8)
        colour = cv2.cvtColor(colour, cv2.COLOR_HSV2RGB)
        photo = (look.view.image.clip(0, 1) ** (1 / 2.2) * 255)
        both = photo * (1 - 0.75 * look.mask[..., None]) + colour * 0.75 * look.mask[..., None]
        sheet.append(cv2.resize(both.astype(np.uint8), (width, int(width * photo.shape[0] / photo.shape[1])), interpolation=cv2.INTER_AREA))
    rows = [np.hstack(sheet[k:k + 5] + [np.zeros_like(sheet[0])] * (5 - len(sheet[k:k + 5]))) for k in range(0, len(sheet), 5)]
    return Image.fromarray(np.vstack(rows))


# ---------------------------------------------------------------- the field of directions

@dataclass
class Field:
    """The room between scalp and the outside of the hair, and the way the hair runs in it."""
    scalp: Mesh                         # the bald head
    scalp_normals: np.ndarray
    room: np.ndarray                    # metres of hair above every point of the scalp
    grows: np.ndarray                   # how densely hair grows there, 0...1
    flow: np.ndarray                    # direction near the scalp
    outside: np.ndarray                 # points of the outside of the hair
    outside_normals: np.ndarray
    ways: np.ndarray                    # direction of the hair there
    sure: np.ndarray                    # how much the photos say about it, 0...1


def surface(looks: list[Look], avatar: np.ndarray, faces: np.ndarray) -> head_scan.Surface:
    """The outside of head and hair, now with the looks from behind and from above as well."""
    views = [replace(look.view, name="top") if look.view.name == "down" else look.view for look in looks]
    return head_scan.complete(views, avatar, faces)


def bald(looks: list[Look], outer: head_scan.Surface, avatar: np.ndarray, faces: np.ndarray) -> Mesh:
    """The head without hair: the avatar's head, pulled to where the scan shows skin, and well below the hair elsewhere."""
    scan = head_scan.merge([look.view for look in looks if look.view.name not in ("down", "behind")], 0.003)
    hairy = hairiness(looks, scan.points, scan.normals)
    bare = (hairy < 0.1) & (np.abs(scan.points[:, 0]) < 0.078)
    skin = head_scan.Surface(scan.points[bare], np.zeros((0, 3), int), scan.normals[bare])
    points = head_scan._stretch(skin, avatar, faces)

    # How thick a head of hair at least is: most on top, little at the sides and at the nape.
    shell = _shell(outer.points)
    outside, hairy = outer.points[shell], np.nan_to_num(hairiness(looks, outer.points, outer.normals)[shell], nan=1.0)
    normals = head_scan._normals(points, faces)
    _, near = cKDTree(outside).query(points, k=6)
    there = ((outside[near] - points[:, None]) * normals[:, None]).sum(-1).mean(1)
    least = 0.007 + 0.011 * head_scan._step(normals[:, 1], 0.3, 0.9) + 0.003 * head_scan._step(-normals[:, 2], 0.3, 0.8)
    least *= 0.35 + 0.65 * head_scan._step(points[:, 1], -0.045, 0.02)
    low = np.interp(points[:, 2], [-0.08, -0.03], [head_scan.NAPE, 0.01])
    down = np.maximum(least - there, 0) * (hairy[near].mean(1) > 0.6) * (points[:, 1] > low)
    spread = head_scan._neighbours(faces, len(points))
    for _ in range(3):
        down = 0.5 * down + 0.5 * (spread @ down)
    return Mesh(points - normals * down[:, None], faces, np.zeros((len(points), 3)))


def _shell(points: np.ndarray, deep: float = 0.012) -> np.ndarray:
    """The outermost points, seen from the middle of the head. Inside are walls that belong to nobody."""
    out = points - np.array([0, 0.05, -0.05])
    far = np.linalg.norm(out, axis=1)
    tree = cKDTree(out / far[:, None])
    _, beside = tree.query(out / far[:, None], k=24)
    return far > far[beside].max(1) - deep


def hairiness(looks: list[Look], points: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """0...1 per point: how much of it is hair, according to every photo that sees it."""
    total, weight = np.zeros(len(points)), np.zeros(len(points))
    for look in looks:
        square = visible(look.view, points, normals) ** 2
        x, y, _ = pixels(look.view, points)
        total += square * map_coordinates(look.mask, [y, x], order=1, mode="nearest")
        weight += square
    return np.where(weight > 0.02, total / np.maximum(weight, 1e-6), np.nan)


def field(looks: list[Look], outer: head_scan.Surface, scalp: Mesh, grows: np.ndarray) -> Field:
    """`scalp` and `grows` come from `shave`."""
    points, normals = outer.points, outer.normals
    spread = head_scan._neighbours(outer.faces, len(points))
    for _ in range(12):                                     # the direction should not follow every bump
        normals = spread @ normals
    normals = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)

    hairy = hairiness(looks, points, normals)
    known = np.isfinite(hairy)
    nape = np.interp(points[:, 2], [-0.08, -0.03], [head_scan.NAPE, 0.01])
    hairy = np.where(known, hairy, points[:, 1] > nape)
    for _ in range(10):
        hairy = 0.5 * hairy + 0.5 * (spread @ hairy)

    # Every photo gives a line in the picture. Together with the surface it lies on, that is a line in space.
    tensor, weight = np.zeros((len(points), 3, 3)), np.zeros(len(points))
    for look in looks:
        view = look.view
        square = visible(view, points, normals)
        x, y, _ = pixels(view, points)
        at = [y, x]
        double = map_coordinates(look.sure * np.cos(2 * look.angle), at, order=1, mode="nearest"), map_coordinates(look.sure * np.sin(2 * look.angle), at, order=1, mode="nearest")
        angle = np.arctan2(double[1], double[0]) / 2
        trust = np.hypot(*double) * square ** 1.5 * (0.4 if view.name in ("down", "up") else 1.0)
        first, second = _sight(view, x, y), _sight(view, x + 6 * np.cos(angle), y - 6 * np.sin(angle))
        line = np.cross(np.cross(first, second), normals)
        line /= np.maximum(np.linalg.norm(line, axis=1, keepdims=True), 1e-12)
        tensor += trust[:, None, None] * line[:, :, None] * line[:, None, :]
        weight += trust
    for _ in range(3):
        tensor = (spread @ tensor.reshape(-1, 9)).reshape(-1, 3, 3) * 0.6 + tensor * 0.4
        weight = 0.6 * (spread @ weight) + 0.4 * weight
    values, vectors = np.linalg.eigh(tensor)
    line = vectors[:, :, 2]
    sure = np.clip((values[:, 2] - values[:, 1]) / np.maximum(values.sum(1), 1e-9), 0, 1) * np.clip(weight / 0.35, 0, 1)

    # Which of the two ways along the line is from root to tip? Away from the crown, and down.
    usual = _usual(points, normals)
    sign = np.sign((line * usual).sum(1))
    line = line * np.where(sign == 0, 1, sign)[:, None]
    for _ in range(4):                                      # neighbours agree
        around = line * sure[:, None] + 0.15 * usual
        for _ in range(12):
            around = spread @ around
        line = line * np.where((line * around).sum(1) < 0, -1, 1)[:, None]
    n = len(points)
    strong = sure ** 1.5 + 0.004
    system = sp.diags(strong) + 1.2 * (sp.eye(n) - spread)
    solve = splu(system.tocsc())
    ways = solve.solve(strong[:, None] * (line * sure[:, None] + usual * (1 - sure[:, None])))
    ways -= (ways * normals).sum(1, keepdims=True) * normals
    ways /= np.maximum(np.linalg.norm(ways, axis=1, keepdims=True), 1e-9)

    keep = (hairy > 0.45) & _shell(points) & (points[:, 1] > -0.075)
    skin = scalp.faces[(grows[scalp.faces] > 0.02).all(1) & _shell(scalp.points, 0.003)[scalp.faces].all(1)]     # only where hair grows
    corner = scalp.points[skin]
    facing = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    skin = skin[(facing * (corner.mean(1) - np.array([0, 0.05, -0.05]))).sum(1) > 0]
    scalp = Mesh(scalp.points, skin, scalp.colours)
    used = np.unique(skin)
    scalp_normals = head_scan._normals(scalp.points, skin)
    scalp_normals /= np.maximum(np.linalg.norm(scalp_normals, axis=1, keepdims=True), 1e-9)
    _, near = cKDTree(points[keep]).query(scalp.points[used], k=8)
    out = points[keep][near] - scalp.points[used][:, None]
    room = np.zeros(len(scalp.points))
    room[used] = np.maximum((out * scalp_normals[used][:, None]).sum(-1).mean(1), 0.0025)
    spread = head_scan._neighbours(skin, len(scalp.points))
    for _ in range(10):
        room = spread @ room
    return Field(scalp, scalp_normals, room, grows, _usual(scalp.points, scalp_normals), points[keep], normals[keep], ways[keep], sure[keep])


def _sight(view: head_scan.View, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    height, width = view.image.shape[:2]
    at = np.stack([(x + 0.5) / width, (y + 0.5) / height, np.ones(len(x))], 1)
    return at @ np.linalg.inv(view._to_picture).T @ view.photo_turn.T


def _usual(points: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """How hair usually lies: away from the crown and downwards."""
    away = points - CROWN
    away = away / np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-6)
    way = away + np.array([0, -0.75, 0]) * np.clip(1.2 - normals[:, 1:2], 0, 1)
    way = way - (way * normals).sum(1, keepdims=True) * normals
    return way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-6)


# ---------------------------------------------------------------- growing

@dataclass
class Strands:
    """Every strand is a row of the same number of points, from root to tip."""
    points: np.ndarray                  # (strands, points, 3)
    lock: np.ndarray                    # which small lock a strand belongs to


def grow(field: Field, count: int = 100000, seed: int = 0, step: float = 0.002, longest: int = 64, dots: int = 24) -> Strands:
    """Strands start in the scalp, rise to a layer of their own in the room of the hair, and run along the field."""
    noise = np.random.default_rng(seed)
    roots, normals, rooms, flows = _roots(field, count, noise)
    n = len(roots)
    layer = noise.beta(1.6, 1.0, n) * 0.97 + 0.03                          # more hair near the outside, where it is seen
    scalp_tree, outside_tree = cKDTree(field.scalp.points[np.unique(field.scalp.faces)]), cKDTree(field.outside)
    used = np.unique(field.scalp.faces)
    # Longer where there is more room: on top several centimetres, at the nape one.
    around = _soft_near(roots, rooms, 0.012)
    length = np.clip(0.010 + 5.5 * around, 0.012, 0.12) * noise.uniform(0.72, 1.12, n)
    # No scissors cut a straight line: every strand ends a bit higher or lower, and the sides get shorter towards the edge.
    uneven = noise.normal(0, 0.0035, n)
    edge = _cut_line(roots[:, 2])
    side = head_scan._step(np.abs(roots[:, 0]), 0.045, 0.065) + head_scan._step(-roots[:, 2], 0.08, 0.11)
    length = np.minimum(length, np.where(side > 0.5, 0.009 + 0.75 * np.maximum(roots[:, 1] - edge, 0), length))
    path = np.repeat(roots[:, None], longest + 1, 1)
    here = roots.copy()
    lean = 0.35 + 0.35 * noise.random(n)
    way = normals * lean[:, None] + flows
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    alive, grown = np.ones(n, bool), np.zeros(n)
    for number in range(1, longest + 1):
        k = np.flatnonzero(alive)
        if not len(k):
            path[:, number:] = here[:, None]
            break
        p = here[k]
        far, near = outside_tree.query(p, k=5, workers=-1)
        weight = 1 / (far + 0.002) ** 2
        weight /= weight.sum(1, keepdims=True)
        mean = lambda values: np.einsum("nk,nkx->nx", weight, values[near])
        out, spot, along = mean(field.outside_normals), mean(field.outside), mean(field.ways)
        out /= np.linalg.norm(out, axis=1, keepdims=True)
        above = ((spot - p) * out).sum(1)                                   # to the outside of the hair
        _, below = scalp_tree.query(p, k=3, workers=-1)
        foot, up = field.scalp.points[used][below].mean(1), field.scalp_normals[used][below].mean(1)
        up /= np.linalg.norm(up, axis=1, keepdims=True)
        high = ((p - foot) * up).sum(1)                                     # above the scalp
        room = np.maximum(above + high, 0.0015)
        now = high / room
        # Steer to the layer of this strand, the more the further away it is.
        steer = np.clip((layer[k] - now) * room / 0.006, -0.7, 0.9)
        young = np.exp(-grown[k] / 0.006)
        want = along * (1 - 0.6 * young)[:, None] + out * steer[:, None] + 0.5 * young[:, None] * way[k]
        want += np.maximum(0.0008 - high, 0)[:, None] / 0.0008 * up         # never through the skin
        want /= np.maximum(np.linalg.norm(want, axis=1, keepdims=True), 1e-9)
        turn = 0.5 * way[k] + 0.5 * want                                    # hair is stiff
        way[k] = turn / np.maximum(np.linalg.norm(turn, axis=1, keepdims=True), 1e-9)
        here[k] = p + way[k] * step
        grown[k] += step
        path[k, number:] = here[k][:, None]
        q = here[k]                                                         # the barber: free ears and a clean nape
        cut = _cut_line(q[:, 2]) + uneven[k]
        lost = (far[:, 0] > 0.030) | ((q[:, 1] < cut) & (np.abs(q[:, 0]) > 0.045) & (q[:, 2] < 0.05)) | (q[:, 1] < head_scan.NAPE - 0.014 + uneven[k])
        alive[k] = (grown[k] < length[k]) & ~lost
    points = _even(path, grown / step, dots)
    lock = cKDTree(roots[noise.permutation(n)[: max(n // 70, 1)]]).query(roots)[1]
    return Strands(points[grown > 0.004], lock[grown > 0.004])


def _cut_line(z: np.ndarray) -> np.ndarray:
    """How low hair may hang at the sides: the nape, behind the ears, over the ears, the sideburns."""
    return np.interp(z, [-0.10, -0.060, -0.045, -0.005, 0.004, 0.03], [head_scan.NAPE - 0.014, -0.030, 0.026, 0.024, 0.004, 0.0])


def _roots(field: Field, count: int, noise):
    """Spread evenly over the part of the scalp where hair grows, thinner towards the hairline."""
    faces = field.scalp.faces
    corner = field.scalp.points[faces]
    size = np.linalg.norm(np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1)
    dense = head_scan._step(field.grows, 0.10, 0.75)
    dense = dense * (1 + 2.0 * np.exp(-((np.linalg.norm(field.scalp.points - CROWN, axis=1) / 0.035) ** 2)))     # hair parts at the crown
    chance = size * dense[faces].mean(1)
    pick = noise.choice(len(faces), count, p=chance / chance.sum())
    a, b = np.sqrt(noise.random(count)), noise.random(count)
    share = np.stack([1 - a, a * (1 - b), a * b], 1)
    mix = lambda values: np.einsum("nk,nkx->nx", share, values[faces[pick]])
    unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    room = (share * field.room[faces[pick]]).sum(1)
    return mix(field.scalp.points), unit(mix(field.scalp_normals)), room, unit(mix(field.flow))


def _soft_near(points, values, reach):
    some = np.random.default_rng(1).permutation(len(points))[:6000]
    far, near = cKDTree(points[some]).query(points, k=24)
    weight = np.exp(-(far / reach) ** 2) + 1e-9
    return (weight * values[some][near]).sum(1) / weight.sum(1)


def _even(path: np.ndarray, last: np.ndarray, dots: int) -> np.ndarray:
    """The same number of points on every strand, evenly spaced."""
    at = np.linspace(0, 1, dots)[None] * last[:, None]
    low = np.floor(at).astype(int)
    high = np.minimum(low + 1, path.shape[1] - 1)
    share = (at - low)[..., None]
    row = np.arange(len(path))[:, None]
    return path[row, low] * (1 - share) + path[row, high] * share


# ---------------------------------------------------------------- styling

def style(strands: Strands, wave: float = 0.0030, turn: float = 0.040, clump: float = 0.62, wild: float = 0.025, loops: float = 0.035, seed: int = 0) -> Strands:
    """What makes hair look real: strands stick together in locks, locks are wavy, no two strands are alike, and a few
    go their own way. `wave`: how far the waves swing out, `turn`: metres per wave, `clump`: how much locks stick,
    `loops`: share of the long locks on top that rise in an arch of their own."""
    noise = np.random.default_rng(seed)
    points, lock = strands.points.copy(), strands.lock
    n, dots = points.shape[:2]
    t = np.linspace(0, 1, dots)
    long = np.linalg.norm(np.diff(points, axis=1), axis=2).sum(1)
    along = t[None] * long[:, None]

    # Small locks inside big ones.
    count = lock.max() + 1
    middle = np.stack([[np.bincount(lock, points[:, k, x], count) for k in range(dots)] for x in range(3)], -1).transpose(1, 0, 2)
    middle /= np.maximum(np.bincount(lock, minlength=count), 1)[:, None, None]
    big = cKDTree(middle[noise.permutation(count)[: max(count // 14, 1)], 0]).query(middle[:, 0])[1]
    centre = np.stack([[np.bincount(big, middle[:, k, x], big.max() + 1) for k in range(dots)] for x in range(3)], -1).transpose(1, 0, 2)
    centre /= np.maximum(np.bincount(big, minlength=big.max() + 1), 1)[:, None, None]
    fits = np.exp(-np.linalg.norm(middle[:, -1] - centre[big, -1], axis=1) / 0.02)
    middle = middle + (centre[big] - middle) * (0.35 * clump * fits[:, None] * t ** 1.5)[..., None]
    own = np.linalg.norm(points[:, -1] - middle[lock, -1], axis=1)
    pull = clump * noise.uniform(0.5, 1.25, n) * np.exp(-own / 0.015)
    points += (middle[lock] - points) * np.clip(pull[:, None] * t ** 1.2, 0, 0.92)[..., None]

    # Waves: the whole lock swings together, every strand a little differently.
    way = np.gradient(points, axis=1)
    way /= np.maximum(np.linalg.norm(way, axis=2, keepdims=True), 1e-9)
    side = np.cross(way, np.array([0.13, 0.97, 0.21]))
    side /= np.maximum(np.linalg.norm(side, axis=2, keepdims=True), 1e-9)
    lift = np.cross(side, way)
    phase = noise.uniform(0, 2 * np.pi, count)[lock] + noise.normal(0, 0.22, n)
    rate = 2 * np.pi / (turn * noise.uniform(0.75, 1.35, count)[lock] * noise.uniform(0.985, 1.015, n))
    grows = (np.clip(along / 0.03, 0, 1) ** 1.3 * (0.6 + 1.1 * head_scan._step(along, 0.03, 0.08))) * (wave * noise.uniform(0.5, 1.5, count)[lock] * noise.uniform(0.8, 1.2, n))[:, None]
    swing = rate[:, None] * along + phase[:, None]
    points += grows[..., None] * (np.cos(swing)[..., None] * side + 0.8 * np.sin(swing)[..., None] * lift)

    # Arches: whole locks that spring up on top, thin enough to look through.
    tall = np.bincount(lock, long, count) / np.maximum(np.bincount(lock, minlength=count), 1)
    top = head_scan._step(middle[:, 0, 1], 0.105, 0.125) * (tall > 0.045)
    rise = np.where(noise.random(count) < loops * top, noise.uniform(0.008, 0.020, count), 0)[lock] * noise.uniform(0.75, 1.25, n)
    away = points[:, 0] - np.array([0, 0.03, -0.05])
    away /= np.linalg.norm(away, axis=1, keepdims=True)
    points += (rise[:, None] * np.sin(np.pi * np.clip(t * 1.05, 0, 1) ** 0.85))[..., None] * away[:, None]

    # Fine unevenness, and the strands that stand off.
    rough = noise.normal(0, 1, (n, 5, 3))
    points += _bend(rough, t) * (0.00030 * np.clip(along / 0.02, 0, 1))[..., None]
    free = noise.random(n) < wild
    points[free] += _bend(noise.normal(0, 1, (free.sum(), 4, 3)), t) * (0.0045 * np.clip(along[free] / 0.03, 0, 1.4))[..., None]
    points[free] += lift[free] * (0.004 * noise.random(free.sum())[:, None] * t ** 1.5)[..., None] * np.sign(lift[free][..., 1:2] + 1e-9)
    return Strands(points, lock)


def _bend(knots: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Smooth random curves through `knots`, starting at zero."""
    knots = knots.copy()
    knots[:, 0] = 0
    at = t * (knots.shape[1] - 1)
    low = np.minimum(np.floor(at).astype(int), knots.shape[1] - 2)
    share = at - low
    share = (share * share * (3 - 2 * share))[None, :, None]
    return knots[:, low] * (1 - share) + knots[:, low + 1] * share


def above_skin(strands: Strands, scalp: Mesh, gap: float = 0.0005) -> Strands:
    """Lifts whatever went through the skin back out."""
    normals = head_scan._normals(scalp.points, scalp.faces)
    used = np.unique(scalp.faces)
    points = strands.points.reshape(-1, 3)
    _, near = cKDTree(scalp.points[used]).query(points, k=3, workers=-1)
    foot, up = scalp.points[used][near].mean(1), normals[used][near].mean(1)
    up /= np.linalg.norm(up, axis=1, keepdims=True)
    low = np.maximum(gap - ((points - foot) * up).sum(1), 0)
    low = np.where(low < 0.012, low, 0).reshape(strands.points.shape[:2])
    low[:, 0] = 0
    return Strands((points + up * low.reshape(-1, 1)).reshape(strands.points.shape), strands.lock)


# ---------------------------------------------------------------- the head under the hair

def shave(head: Mesh, looks: list[Look], scalp: Mesh, tone: np.ndarray) -> tuple[Mesh, np.ndarray]:
    """The scanned head with its painted hair taken off: there the skin of the bald head takes over. Also returns how much
    hair grows at every point, 0...1."""
    normals = head_scan._normals(head.points, head.faces)
    spread = head_scan._neighbours(head.faces, len(head.points))
    dark = head.colours @ LIGHT < 0.42 * (tone @ LIGHT)
    x, y, z = head.points.T
    seen = np.nan_to_num(hairiness(looks, head.points, normals), nan=0.0)
    line = np.interp(z, [-0.08, -0.03, 0.0, 0.05], [head_scan.NAPE - 0.010, 0.0, 0.035, 0.062])    # nape, over the ears, temples, brows
    ear = (np.abs(x) > 0.066) & (y < 0.056) & (z > -0.052) & (z < 0.03) & ~dark
    ear = spread @ (spread @ (spread @ ear.astype(float))) > 0.4                # the shadows in an ear are dark too
    hairy = np.maximum(seen, 1.0 * dark) * (y > line) * ~ear
    hairy = np.where((y > line + 0.075) | ((z < -0.075) & (y > line + 0.012)), 1.0, hairy)          # crown and back of the head
    for _ in range(16):
        hairy = np.maximum(spread @ hairy, hairy * 0.985) * (y > line - 0.004)
    share = head_scan._step(hairy, 0.15, 0.5)[:, None]
    # Around the hairline the photo has roots and shadows on the skin; they would look like a line.
    near_hair = hairy.copy()
    for _ in range(40):
        near_hair = spread @ near_hair
    shadow = head_scan._step(near_hair, 0.02, 0.25) * head_scan._step(-(head.colours @ LIGHT), -0.95 * (tone @ LIGHT), -0.55 * (tone @ LIGHT)) * (y > line - 0.004) * ~ear
    used = np.unique(scalp.faces)
    up = head_scan._normals(scalp.points, scalp.faces)[used]
    far, near = cKDTree(scalp.points[used]).query(head.points, k=4)
    weight = 1 / (far + 1e-4) ** 2
    weight /= weight.sum(1, keepdims=True)
    away = np.einsum("nkx,nkx->nk", head.points[:, None] - scalp.points[used][near], up[near])
    onto = head.points - np.einsum("nk,nk,nkx->nx", weight, away, up[near])
    points = head.points * (1 - share) + onto * share
    for _ in range(25):
        points = points + 0.5 * share * (spread @ points - points)
    even = np.maximum(share, 0.9 * shadow[:, None])
    colours = head.colours * (1 - even) + tone * (0.88 - 0.38 * share) * even    # roots make the skin a little darker
    for _ in range(12):
        colours = colours + 0.5 * np.maximum(share, shadow[:, None]) * (spread @ colours - colours)
    grows = np.maximum(seen, 1.0 * dark) * (y > line) * ~ear
    grows = np.where((y > line + 0.075) | ((z < -0.075) & (y > line + 0.012)), 1.0, grows)
    for _ in range(3):
        grows = 0.5 * grows + 0.5 * (spread @ grows)
    return Mesh(points, head.faces, colours), grows * _shell(points)
