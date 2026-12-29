"""Dotted outline of a turning body, shown on screen during the body scan (F2).

Makes `ios/Tadaa/Resources/Avatar/panduan_putar.json`: one outline per 5 degrees of turning to the left,
seen in a mirror like the scan preview. Coordinates are per mille of the body height, x from the middle, y from the top.
"""
import json
from pathlib import Path

import cv2
import numpy as np

STEP = 5
POINTS = 120


def lower_arms(points: np.ndarray, share: float) -> np.ndarray:
    """Arms a little away from the body seen from the front (share 0), straight down seen from the side (share 1)."""
    points = points.copy()
    tall = points[:, 1].max()
    for side in (-1, 1):
        x, y = points[:, 0] * side / tall, points[:, 1] / tall
        weight = np.clip((x - 0.08) / 0.05, 0, 1) * (y > 0.76 - 0.8 * x) * (y < 0.86)
        arm = weight > 0
        shoulder = np.array([0.105 * side * tall, 0.815 * tall, points[arm & (x < 0.12), 2].mean()])
        reach = points[arm] - shoulder
        down, back = np.radians(42) * share * side, np.radians(28) * share
        c, s = np.cos(-down), np.sin(-down)
        turned = np.stack([reach[:, 0] * c - reach[:, 1] * s, reach[:, 0] * s + reach[:, 1] * c, reach[:, 2]], 1)
        c, s = np.cos(back), np.sin(back)
        turned = np.stack([turned[:, 0], turned[:, 1] * c - turned[:, 2] * s, turned[:, 1] * s + turned[:, 2] * c], 1)
        points[arm] += (turned - reach) * weight[arm, None]
    return points


def outline(points: np.ndarray, faces: np.ndarray, degrees: float) -> list[list[int]]:
    """`points`: x to the left hand of the body, y up, z to the front."""
    angle = np.radians(degrees)
    x = -(points[:, 0] * np.cos(angle) + points[:, 2] * np.sin(angle))      # minus: a mirror
    height = points[:, 1].max() - points[:, 1].min()
    flat = np.stack([x / height, (points[:, 1].max() - points[:, 1]) / height], 1)

    size = 1000
    canvas = np.zeros((size + 200, size + 400), np.uint8)
    pixels = np.round(flat * size + [size / 2 + 200, 100]).astype(np.int32)
    for face in pixels[faces]:
        cv2.fillConvexPoly(canvas, face, 255)
    canvas = cv2.GaussianBlur(canvas, (0, 0), 7)                            # fingers and toes only make noise
    contours, _ = cv2.findContours((canvas > 127).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    line = max(contours, key=len)[:, 0].astype(float)

    line = np.roll(line, -int(line[:, 1].argmin()), axis=0)                 # always start at the top of the head
    closed = np.vstack([line, line[:1]])
    travelled = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
    stops = np.linspace(0, travelled[-1], POINTS, endpoint=False)
    even = np.stack([np.interp(stops, travelled, closed[:, k]) for k in range(2)], 1)
    return (even - [size / 2 + 200, 100]).round().astype(int).tolist()


def write(path: Path, points: np.ndarray, faces: np.ndarray) -> int:
    frames = [outline(lower_arms(points, abs(np.sin(np.radians(degrees)))), faces, degrees) for degrees in range(0, 360, STEP)]
    path.write_text(json.dumps({"step": STEP, "outlines": frames}, separators=(",", ":")))
    return len(frames)
