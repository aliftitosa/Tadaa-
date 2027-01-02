"""Head and neck at the size they really have (F2). Used by `calm.py`.

On the way to the body the head was put on an example body, whose own shape made it larger. And the neck came out of photos
from nearby, where the jaw hides most of it. Here both are measured again: the head by the depth camera, which saw it from
30 centimetres, and the neck by the photo of the whole body, where it is in plain sight. The head also looks straight ahead:
from two metres the photos of the body cannot tell how far it nods, so their guess does not count.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import body_join
import eyes
import head_scan
import shape

_step = head_scan._step
JOINT = np.array([0, -0.045, -0.045])   # where the skull turns on the neck, between the ear lobes, in head space


def neck_width(folder_body, height: float) -> float | None:
    """The narrowest place between ears and shoulders in the photo from the front, in metres. None if it cannot be seen."""
    file = Path(folder_body) / "badan.json"
    if not file.exists():
        return None
    views, _ = shape.read_scan(json.loads(file.read_text()), say=lambda *_: None)
    views, _ = shape.straighten(views, height + 0.02)                                   # and the hair
    view = next(v for v in views if v.name == "front")
    seen = shape._biggest(view.mask)
    high, wide = seen.shape
    top, bottom = np.flatnonzero(seen.any(1))[[0, -1]]
    size = bottom - top
    rows = np.arange(top + int(0.07 * size), top + int(0.20 * size))
    width = np.array([view.mask[y][seen[y]].sum() for y in rows])                       # soft edges count for their share
    at = width.argmin()
    if at in (0, len(rows) - 1) or width[at] > 0.85 * width[: at + 1].max():
        return None
    # The depth of the face, and the neck a hand's breadth behind it.
    part = np.zeros(view.depth.shape, bool)
    rows_d, columns = (np.linspace(0, n - 1, m).round().astype(int) for n, m in zip((high, wide), view.depth.shape))
    part[:] = seen[rows_d][:, columns]
    part[: int((top + 0.03 * size) / high * len(part))] = False
    part[int((top + 0.10 * size) / high * len(part)):] = False
    far = np.median(view.depth[part & (view.depth > 0.3)]) + 0.07
    return float(width[at] / wide * np.linalg.norm(np.linalg.inv(view.lens)[:, 0]) * far)


@dataclass
class Proportion:
    """Moves points of the avatar, in the pose it stands in. Skin, eyes and hair all go through the same `move`."""
    turn: np.ndarray                    # rows: right, up and ahead of the head
    middle: np.ndarray                  # where head space begins
    size: float                         # how large the head is now, 1 = right
    base: np.ndarray                    # in the middle of the neck, where it stays as it is
    wider: float = 1.0                  # how much the neck grows sideways
    lift: float = 0.0                   # how far the head nods now, in radians; it is turned back by this

    def below(self, points: np.ndarray) -> np.ndarray:
        """Metres below the jaw line, which rises to the nape."""
        return head_scan.below_jaw((points - self.middle) @ self.turn.T / self.size)

    def move(self, points: np.ndarray) -> np.ndarray:
        flat = points.reshape(-1, 3)
        low = self.below(flat)
        smaller = 1 - _step(low, 0.0, 0.085)
        moved = flat + smaller[:, None] * (1 / self.size - 1) * (flat - self.base)
        # The neck bends over its whole length, most of it right below the skull.
        joint = self.middle + self.size * JOINT @ self.turn
        joint = joint + (1 / self.size - 1) * (joint - self.base)
        part = (1 - _step(low, -0.020, 0.075)) * self.lift
        ahead, up = (moved - joint)[:, 2], (moved - joint)[:, 1]
        moved[:, 1] += np.sin(part) * ahead + (np.cos(part) - 1) * up
        moved[:, 2] += (np.cos(part) - 1) * ahead - np.sin(part) * up
        # A neck widens towards the jaw and towards the shoulders, so the growing fades out on both sides.
        much = _step(low, -0.002, 0.030) * (1 - _step(low, 0.050, 0.110)) * (self.wider - 1)
        side = self.turn[0]
        moved += (much * ((moved - self.base) @ side))[:, None] * side
        return moved.reshape(points.shape)


def _width(points: np.ndarray, how: Proportion) -> float:
    """The narrowest place of the neck, straight from the front."""
    low = how.below(points)
    near = points[(low > 0.0) & (low < 0.10)]
    side = near @ how.turn[0]
    levels = np.arange(near[:, 1].min(), near[:, 1].max(), 0.003)
    found = [np.ptp(side[np.abs(near[:, 1] - y) < 0.003]) for y in levels if (np.abs(near[:, 1] - y) < 0.003).sum() > 40]
    return float(min(found[3:-3]))


def find(bust, folder_face, folder_avatar, folder_body) -> Proportion:
    """`bust`: from `body.reopen`."""
    data = json.loads((Path(folder_face) / "muka.json").read_text())
    to_head, _ = eyes.head_space(data, Path(folder_avatar) / "avatar.usdz")
    head = to_head(body_join.load_parts(Path(folder_face) / "avatar_telinga.npz")["kepala"].points) * [-1, 1, 1]
    solid = head_scan.below_jaw(head) < -0.015
    one, two = head[solid], bust.posed[solid]
    u, s, v = np.linalg.svd((one - one.mean(0)).T @ (two - two.mean(0)))
    size = s.sum() / ((one - one.mean(0)) ** 2).sum()
    turn = u @ v                                                # rows: the directions of head space on the avatar
    how = Proportion(turn, two.mean(0) - size * one.mean(0) @ turn, size, np.zeros(3), lift=float(np.arcsin(-turn[2, 1])))
    low = how.below(bust.posed)
    ring = bust.posed[np.abs(low - 0.085) < 0.006]
    ring = ring[np.abs((ring - how.middle) @ turn[0]) < 0.09]
    how.base = (ring.min(0) + ring.max(0)) / 2
    wanted = neck_width(folder_body, bust.points[:, 1].max())
    if wanted is not None:
        for _ in range(4):
            how.wider *= wanted / _width(how.move(bust.posed), how)
        how.wider = float(np.clip(how.wider, 0.9, 1.4))
    return how
