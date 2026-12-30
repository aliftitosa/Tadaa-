"""Brows and moustache, hair by hair (F2). Used by `ml/notebooks/avatar/19_alis_kumis.ipynb`.

The look from nearby shows single hairs. It tells where they grow, how close together and in which direction. The painted
ones are taken off the skin, and real ones grow in their place. Points are in head space unless it says avatar space.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

import hair
import head_scan
import neck
import skin
from eyes import Mesh

LIGHT = np.array([0.3, 0.59, 0.11], np.float32)
DOTS = 24                               # points per hair, the same as on the head


@dataclass
class Patch:
    """Where one kind of hair grows, in pixels of the near photo."""
    name: str
    amount: np.ndarray                  # 0...1, how close together
    angle: np.ndarray                   # direction in the photo, counted from the right towards the top, without a sign
    sure: np.ndarray


def _at(picture: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return map_coordinates(picture, [y, x], order=1, mode="nearest")


def _pixels(near: head_scan.View, points: np.ndarray):
    x, y, _ = neck._look_up(near, points, photo=True)
    return x * near.image.shape[1] - 0.5, y * near.image.shape[0] - 0.5


def _areas(points: np.ndarray, eyes_at: np.ndarray, lips: np.ndarray) -> dict[str, np.ndarray]:
    """Rough places on the face, 0...1: above the eyes, and between nose and chin but not on the lips."""
    step = head_scan._step
    x, y, z = points.T
    side = np.abs(x)
    eye = np.abs(eyes_at[:, 0]).mean()
    up = y - eyes_at[:, 1].mean()
    up = up + 0.011 * np.clip((side - eye - 0.006) / 0.024, 0, 1)                        # the outer end hangs lower
    brows = step(up, 0.011, 0.015) * (1 - step(up, 0.034, 0.040)) * step(side, eye - 0.027, eye - 0.022) * (1 - step(side, eye + 0.036, eye + 0.043))
    # The mouth: its line, its corners, and how high the upper lip goes.
    left, right = np.percentile(lips[:, 0], [1, 99])
    middle, half = (left + right) / 2, max((right - left) / 2, 0.021)
    line = np.median(lips[:, 1])
    top = np.percentile(lips[np.abs(lips[:, 0] - middle) < 0.4 * half][:, 1], 98) - line
    part = np.abs(x - middle) / half
    border = line + (top + 0.0012) * np.sqrt(np.clip(1 - part ** 2.2, 0, 1)) - 0.010 * np.clip((part - 1) / 0.35, 0, 1)
    ceiling = line + top + 0.0125 - 0.013 * np.clip(part - 0.35, 0, 1)
    lip = step(y - border, 0.0004, 0.0022) * (1 - step(y - ceiling, -0.002, 0.002)) * (1 - step(part, 1.55, 1.85))
    return dict(alis=brows * (z > 0.01), kumis=lip * (z > 0.02))


def _lips(kulit: skin.Skin, head: Mesh) -> np.ndarray:
    """The points of the head that lie on the lips."""
    row = ((1 - kulit.places[:, 1]) * skin.HIGH).astype(int).clip(0, skin.HIGH - 1)
    column = (kulit.places[:, 0] * skin.WIDE).astype(int).clip(0, skin.WIDE - 1)
    points = head.points[kulit.source]
    return points[skin.lips_at(points, kulit.colour[row, column]) > 0.45]


def find(near: head_scan.View, head: Mesh, kulit: skin.Skin, balls: list[np.ndarray]) -> list[Patch]:
    """Hair is darker than the skin around it, and has none of its red."""
    lips = _lips(kulit, head)
    eyes_at = np.array([ball.mean(0) for ball in balls])
    normals = head_scan._normals(head.points, head.faces)
    seen = (hair.visible(near, head.points, normals) > 0.15) & (head.points[:, 2] > 0)
    x, y = _pixels(near, head.points[seen])
    high, wide = near.image.shape[:2]
    areas = _areas(head.points[seen], eyes_at, lips)

    picture = np.maximum(near.image, 0.002)
    light = np.log(picture @ LIGHT)
    red = np.log(picture[..., 0] / picture[..., 2])
    result = []
    for name, area in areas.items():
        some = area > 0
        spots, much = np.zeros((high, wide), np.float32), np.zeros((high, wide), np.float32)
        column, row = np.round(x[some]).astype(int).clip(0, wide - 1), np.round(y[some]).astype(int).clip(0, high - 1)
        np.add.at(spots, (row, column), area[some])
        np.add.at(much, (row, column), 1)
        reach = 5
        spots = cv2.GaussianBlur(spots, (0, 0), reach) / np.maximum(cv2.GaussianBlur(much, (0, 0), reach), 1e-4)
        spots = spots * (cv2.GaussianBlur(much, (0, 0), reach) > 0.004)

        box = np.s_[max(row.min() - 90, 0):row.max() + 90, max(column.min() - 90, 0):column.max() + 90]
        part, tint, there = light[box], red[box], spots[box]
        fine = 1.2 if name == "alis" else 1.0
        part, tint = cv2.GaussianBlur(part, (0, 0), fine), cv2.GaussianBlur(tint, (0, 0), 3.0)
        # The skin around it: what is neither dark nor pale, carried inwards.
        plain = (tint > np.percentile(tint[there > 0.3], 60)).astype(np.float32)
        wide_blur = lambda a: cv2.GaussianBlur(a, (0, 0), 24)
        base = wide_blur(part * plain) / np.maximum(wide_blur(plain), 1e-3)
        base_tint = wide_blur(tint * plain) / np.maximum(wide_blur(plain), 1e-3)
        dark, pale = base - part, base_tint - tint
        shine = head_scan._step(cv2.GaussianBlur(part, (0, 0), 7) - base, 0.15, 0.40)            # light on oily skin is pale too
        if name == "alis":
            amount = np.clip((dark - 0.07) / 0.55, 0, 1) * np.maximum(head_scan._step(pale, 0.0, 0.3), head_scan._step(dark, 0.55, 0.95))
            amount = np.maximum(amount, 0.7 * head_scan._step(pale, 0.4, 0.8)) * (1 - shine)
            amount = _band(amount * there)
        else:
            # Too short to stand out from the shadows of the photo. The texture has no shadows any more: there, skin with
            # stubble is darker and greener than the cheeks.
            beard = np.zeros((high, wide), np.float32)
            np.add.at(beard, (row, column), _stubble(kulit, head)[seen][some])
            beard = cv2.GaussianBlur(beard, (0, 0), 4) / np.maximum(cv2.GaussianBlur(much, (0, 0), 4), 1e-4)
            dots = np.clip((cv2.GaussianBlur(part, (0, 0), 5) - part) / 0.16, -0.5, 1)
            amount = np.clip(beard[box] * (1 + 0.8 * dots), 0, 1)
        amount = np.clip(cv2.GaussianBlur((amount * there).astype(np.float32), (0, 0), 1.5), 0, 1)
        whole = np.zeros((high, wide), np.float32)
        whole[box] = amount
        angle, sure = hair._directions(near.image, (cv2.GaussianBlur(whole, (0, 0), 4) > 0.10).astype(np.float32))
        result.append(Patch(name, whole, angle, sure))
    return result


def _stubble(kulit: skin.Skin, head: Mesh) -> np.ndarray:
    """Per point of the head, 0...1."""
    small = 8
    colour = cv2.resize(kulit.colour, (skin.WIDE // small, skin.HIGH // small), interpolation=cv2.INTER_AREA)
    row = ((1 - kulit.places[:, 1]) * colour.shape[0]).astype(int).clip(0, colour.shape[0] - 1)
    column = (kulit.places[:, 0] * colour.shape[1]).astype(int).clip(0, colour.shape[1] - 1)
    logs = np.zeros((len(head.points), 3))
    logs[kulit.source] = np.log(np.maximum(colour[row, column], 0.002))
    x, y, z = head.points.T
    cheeks = (z > 0.03) & (np.abs(x) > 0.030) & (np.abs(x) < 0.055) & (y > -0.040) & (y < 0.0)
    result = np.zeros(len(x))
    for side in (x < 0, x >= 0):
        usual = np.median(logs[cheeks & side], axis=0)
        green = (usual[0] - usual[1]) - (logs[:, 0] - logs[:, 1])
        dark = (usual - logs) @ LIGHT
        result[side] = (head_scan._step(green, 0.00, 0.15) * head_scan._step(dark, -0.06, 0.24))[side]
    return result


def _band(amount: np.ndarray) -> np.ndarray:
    """A brow is one arch on each side. What lies far from it is something else."""
    y, x = np.mgrid[0:amount.shape[0], 0:amount.shape[1]]
    result = np.zeros_like(amount)
    half = amount.shape[1] / 2
    for outwards, side in ((-1, x < half), (1, x >= half)):
        _, piece = cv2.connectedComponents(((amount > 0.12) & side).astype(np.uint8))
        largest = np.bincount(piece.ravel(), (amount ** 2).ravel() * (piece.ravel() > 0)).argmax()
        side = side & (cv2.dilate((piece == largest).astype(np.uint8), np.ones((13, 13), np.uint8)) > 0)
        weight = np.where(side, amount, 0) ** 2
        for _ in range(8):
            total = weight.sum()
            middle = (weight * x).sum() / total
            wide = np.sqrt((weight * (x - middle) ** 2).sum() / total)
            t = (x - middle) / wide
            use = weight > 1e-4
            arch = np.polyval(np.polyfit(t[use], y[use], 2, w=np.sqrt(weight[use])), np.clip(t, -2.8, 2.8))
            thick = np.sqrt((weight * (y - arch) ** 2).sum() / total)
            thick = min(thick, 0.24 * wide)
            weight = np.where(side, amount, 0) ** 2 * np.exp(-0.5 * ((y - arch) / (1.5 * thick)) ** 2)
        off = np.abs(y - arch) / thick
        result += np.where(side, amount, 0) * (1 - head_scan._step(off, 2.0, 2.9)) * (1 - head_scan._step(np.abs(t), 2.6, 3.1))
        # The last hairs at the outer end are too fine for the photo: there it tapers off.
        go = t * outwards
        end = np.sort(go[weight > 0.02])[-max(1, int(0.02 * (weight > 0.02).sum()))]
        past = (go - end + 0.25) / 0.85
        tip = np.exp(-0.5 * ((y - arch - 0.4 * thick * np.clip(past, 0, 1)) / (thick * np.clip(1.25 - 0.95 * past, 0.2, 1.25))) ** 2)
        result = np.maximum(result, 0.5 * tip * head_scan._step(past, 0.0, 0.15) * (1 - np.clip(past, 0, 1) ** 1.5) * (past < 1))
    return result


def show(near: head_scan.View, patches: list[Patch], width: int = 1100) -> Image.Image:
    """The photo, and what was found: brighter is more hair, short lines show the direction."""
    from PIL import ImageDraw
    photo = (near.image.clip(0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
    rows = []
    for patch in patches:
        y, x = np.nonzero(patch.amount > 0.15)
        left, right, top, bottom = x.min() - 20, x.max() + 20, y.min() - 20, y.max() + 20
        scale = width / (right - left)
        size = (width, int((bottom - top) * scale))
        piece = Image.fromarray(photo[top:bottom, left:right]).resize(size, Image.LANCZOS)
        found = Image.fromarray((patch.amount[top:bottom, left:right] * 255).astype(np.uint8)).resize(size).convert("RGB")
        pen = ImageDraw.Draw(found)
        for b in range(top, bottom, 9):
            for a in range(left, right, 9):
                if patch.amount[b, a] > 0.2:
                    d = 4 * np.array([np.cos(patch.angle[b, a]), -np.sin(patch.angle[b, a])])
                    c = np.array([a - left, b - top])
                    pen.line([tuple((c - d) * scale), tuple((c + d) * scale)], fill=(255, int(255 * patch.sure[b, a]), 60), width=2)
        rows += [piece, found]
    sheet = Image.new("RGB", (width, sum(r.height for r in rows)))
    at = 0
    for r in rows:
        sheet.paste(r, (0, at))
        at += r.height
    return sheet


# ---------------------------------------------------------------- growing

def _usual(name: str, points: np.ndarray, eyes_at: np.ndarray, mouth: np.ndarray) -> np.ndarray:
    """The way these hairs grow on nearly everyone: brows up at the nose, then outwards; a moustache down and outwards."""
    if name == "kumis":
        beside = (points[:, 0] - mouth[0]) / 0.03
        return np.column_stack([1.1 * beside, np.full(len(points), -1.0), np.zeros(len(points))])
    out = np.sign(points[:, 0])
    eye = np.abs(eyes_at[:, 0]).mean()
    along = np.clip((np.abs(points[:, 0]) - (eye - 0.024)) / 0.05, 0, 1)
    rise = 1.5 * (1 - head_scan._step(along, 0.0, 0.35)) + 0.25 - 0.75 * head_scan._step(along, 0.45, 0.95)
    return np.column_stack([out, rise, np.zeros(len(points))])


def grow(patch: Patch, near: head_scan.View, head: Mesh, kulit: skin.Skin, balls: list[np.ndarray], count: int | None = None,
         long: tuple[float, float] | None = None, seed: int = 0) -> np.ndarray:
    """(hairs, 24, 3). `count`: hairs if it were thick everywhere. `long`: shortest and longest, in metres."""
    noise = np.random.default_rng(seed)
    brow = patch.name == "alis"
    count = count or (5200 if brow else 7000)
    long = long or ((0.0045, 0.0095) if brow else (0.0010, 0.0026))
    normals = head_scan._normals(head.points, head.faces)
    lips = _lips(kulit, head)
    eyes_at = np.array([ball.mean(0) for ball in balls])

    # Roots: spread evenly over the skin, and kept as often as the photo is dark there.
    x, y = _pixels(near, head.points)
    seen = (hair.visible(near, head.points, normals) > 0.10) & (head.points[:, 2] > 0)
    soft = cv2.GaussianBlur(patch.amount, (0, 0), 1.0)
    value = np.where(seen, _at(soft, x, y), 0)
    faces = head.faces[(value[head.faces] > 0.02).any(1)]
    corner = head.points[faces]
    size = np.linalg.norm(np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1)
    pick = noise.choice(len(faces), count * 4, p=size / size.sum())
    share = noise.dirichlet([1, 1, 1], len(pick))
    roots = np.einsum("nk,nkx->nx", share, corner[pick])
    out = np.einsum("nk,nkx->nx", share, normals[faces[pick]])
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    x, y = _pixels(near, roots)
    amount = _at(soft, x, y)
    chance = amount ** (1.0 if brow else 1.3) * size.sum() / 2 / (0.0022 if brow else 0.0016) / 4
    keep = noise.random(len(roots)) < np.clip(chance, 0, 1)
    roots, out, amount, x, y = roots[keep], out[keep], amount[keep], x[keep], y[keep]

    # Direction: a line in the photo, laid onto the skin. Which end is the tip, people have in common.
    usual = _usual(patch.name, roots, eyes_at, lips.mean(0))
    usual -= (usual * out).sum(1, keepdims=True) * out
    usual /= np.linalg.norm(usual, axis=1, keepdims=True)
    side = np.cross(out, usual)
    tiny = 0.0005
    a = np.column_stack(_pixels(near, roots + usual * tiny)) - np.column_stack([x, y])
    b = np.column_stack(_pixels(near, roots + side * tiny)) - np.column_stack([x, y])
    angle, sure = _nearest(patch.angle, x, y), _at(patch.sure, x, y)
    want = np.column_stack([np.cos(angle), -np.sin(angle)])
    det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    det = np.where(np.abs(det) < 1e-9, 1e-9, det)
    u, v = (want[:, 0] * b[:, 1] - want[:, 1] * b[:, 0]) / det, (a[:, 0] * want[:, 1] - a[:, 1] * want[:, 0]) / det
    way = u[:, None] * usual + v[:, None] * side
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
    agree = (way * usual).sum(1)
    way *= np.sign(agree)[:, None]
    trust = (sure * np.clip(np.abs(agree) * 1.6 - 0.2, 0, 1) * (1.0 if brow else 0.35))[:, None]
    way = way * trust + usual * (1.0 - trust) * (0.5 if brow else 0.8)
    _, close = cKDTree(roots).query(roots, k=14)
    for _ in range(2):                                          # neighbours lie alike
        way = 0.4 * way + 0.6 * way[close].mean(1)
        way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)

    # Every hair leaves the skin at an angle and bends down along it, following the ones it passes.
    n = len(roots)
    length = noise.uniform(*long, n) * (0.55 + 0.45 * np.clip(amount * 1.4, 0, 1))
    lift = np.radians(noise.normal(30 if brow else 34, 7, n))
    turn = noise.normal(0, 0.16 if brow else 0.34, n)
    way = way * np.cos(turn)[:, None] + np.cross(out, way) * np.sin(turn)[:, None]
    near_skin = cKDTree(head.points)
    field = cKDTree(roots)
    path = np.empty((n, DOTS, 3))
    path[:, 0] = roots - out * 0.0003
    flat, height, now = roots.copy(), np.zeros(n), way
    for k in range(1, DOTS):
        t = k / (DOTS - 1)
        step = length / (DOTS - 1)
        angle_now = lift * (1 - 0.95 * t) - 0.06 * t
        flat = flat + now * (step * np.cos(angle_now))[:, None]
        _, hit = near_skin.query(flat, k=6)
        gap = np.linalg.norm(head.points[hit] - flat[:, None], axis=2)
        w = 1 / np.maximum(gap, 1e-5) ** 2
        w /= w.sum(1, keepdims=True)
        up = np.einsum("nk,nkx->nx", w, normals[hit])
        up /= np.linalg.norm(up, axis=1, keepdims=True)
        flat = flat - ((flat[:, None] - head.points[hit]) * normals[hit]).sum(2)[np.arange(n), 0][:, None] * up
        height = np.maximum(height + step * np.sin(angle_now), 0.00008)
        path[:, k] = flat + up * height[:, None]
        _, other = field.query(flat, k=4)
        lead = way[other].mean(1)
        now = 0.88 * now + 0.12 * lead
        now -= (now * up).sum(1, keepdims=True) * up
        now /= np.maximum(np.linalg.norm(now, axis=1, keepdims=True), 1e-9)
    return path


def _nearest(picture, x, y):
    return picture[np.round(y).astype(int).clip(0, picture.shape[0] - 1), np.round(x).astype(int).clip(0, picture.shape[1] - 1)]


# ---------------------------------------------------------------- the skin below

def clean(kulit: skin.Skin, near: head_scan.View, head: Mesh, patches: list[Patch], left: tuple[float, float] = (0.22, 0.45)) -> skin.Skin:
    """Takes the painted hairs off the skin. `left`: how much of their shade stays, for brows and moustache; skin with
    hair on it is a little darker."""
    normals = head_scan._normals(head.points, head.faces)
    faces = kulit.faces[(head.points[kulit.source][kulit.faces][:, :, 2] > 0).all(1) & (kulit.places[kulit.faces][:, :, 1] < 2560 / skin.HIGH).all(1)]
    values, there = skin._fill(kulit.places, faces, head.points[kulit.source])
    here = np.flatnonzero(there)
    p = values.reshape(-1, 3)[here].copy()
    del values
    some = np.flatnonzero((p[:, 1] > -0.075) & (p[:, 1] < 0.085))
    here, p = here[some], p[some]
    x, y = _pixels(near, p)
    colour, height = kulit.colour.copy(), kulit.height.copy()
    logs = np.log(np.maximum(colour.reshape(-1, 3)[here], 0.002)).astype(np.float32)
    for patch, stays in zip(patches, left):
        grown = cv2.GaussianBlur(cv2.dilate(patch.amount, np.ones((9, 9), np.uint8)), (0, 0), 5)
        much = head_scan._step(_at(grown, x, y), 0.02, 0.30).astype(np.float32)
        near_it = much > 0
        plain = _across(logs, here, much > 0.004)
        soft = skin._blur(_sheet(logs, here), _there(here), 0.0045).reshape(-1, 3)[here]
        grain = skin._like_cheek(logs - soft, here, p, np.random.default_rng(3))
        shade = np.clip((soft - plain) @ LIGHT, -0.9, 0)
        new = plain + grain + (stays * shade)[:, None]
        logs = logs * (1 - much[:, None]) + new * much[:, None]
        height.reshape(-1)[here[near_it]] *= 1 - 0.6 * much[near_it]
    colour.reshape(-1, 3)[here] = np.exp(logs)
    rough = kulit.rough.copy()
    rough.reshape(-1)[here] = np.minimum(rough.reshape(-1)[here], 0.60)
    return replace(kulit, colour=colour, height=height, rough=rough)


def _across(logs: np.ndarray, here: np.ndarray, hole: np.ndarray, small: int = 8) -> np.ndarray:
    """The colour of the skin on both sides, stretched evenly across the hole like a drum."""
    row, column = here // skin.WIDE // small, here % skin.WIDE // small
    top, left = row.min(), column.min()
    row, column = row - top, column - left
    shape = (row.max() + 1, column.max() + 1)
    spot = row * shape[1] + column
    known = np.bincount(spot, ~hole, shape[0] * shape[1])
    all_of_it = np.bincount(spot, minlength=shape[0] * shape[1])
    fixed = (known > 0.95 * np.maximum(all_of_it, 1)).reshape(shape)
    inside = (all_of_it > 0).reshape(shape).astype(np.float32)
    values = np.stack([np.bincount(spot, logs[:, k] * ~hole, shape[0] * shape[1]) for k in range(3)], 1) / np.maximum(known, 1)[:, None]
    values = values.reshape(*shape, 3).astype(np.float32)
    border = cv2.GaussianBlur(values * fixed[..., None], (0, 0), 1.5) / np.maximum(cv2.GaussianBlur(fixed.astype(np.float32), (0, 0), 1.5), 1e-4)[..., None]
    now = np.where(fixed[..., None], border, np.median(values[fixed], axis=0)).astype(np.float32)
    weight = np.maximum(cv2.blur(inside, (3, 3)), 1e-4)[..., None]
    for _ in range(3000):
        now = np.where(fixed[..., None], border, cv2.blur(now * inside[..., None], (3, 3)) / weight)
    r, c = here // skin.WIDE / small - top - 0.5, here % skin.WIDE / small - left - 0.5
    return np.stack([map_coordinates(now[..., k], [r, c], order=1, mode="nearest") for k in range(3)], 1).astype(np.float32)


def _sheet(values, here):
    shape = (skin.HIGH, skin.WIDE) + values.shape[1:]
    sheet = np.zeros(shape, np.float32)
    sheet.reshape((-1,) + values.shape[1:])[here] = values
    return sheet


def _there(here):
    solid = np.zeros((skin.HIGH, skin.WIDE), bool)
    solid.reshape(-1)[here] = True
    return solid
