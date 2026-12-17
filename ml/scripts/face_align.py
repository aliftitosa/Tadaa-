"""Face crop + alignment shared by training, golden files and the apps.

The iOS `FaceAligner` implements exactly the same maths (with Apple Vision pupils instead of MediaPipe irises). If you change anything here, change it there too
and bump the model card versions.

Usage:
    python face_align.py --image photo.jpg --task ../../ios/Tadaa/Resources/MLModels/face_landmarker.task \
        --size 256 --out crop.png
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import cv2
import numpy as np

LEFT_IRIS, RIGHT_IRIS = 468, 473  # MediaPipe iris centres

# Presets, identical to `FaceAligner` in Swift.
FACE_PARSING = dict(size=256, scale=3.6, drop=0.45)
ACNE = dict(size=1024, scale=3.0, drop=0.45)


def alignment_matrix(eye_a, eye_b, size: int = 256, scale: float = 3.6, drop: float = 0.45) -> np.ndarray:
    """2x3 affine matrix that maps image pixels to crop pixels (both origin top-left).

    Uses only the two eye centres, so crops from MediaPipe (here, for training data) and from Apple Vision
    (on the phone) line up:
    - the line between the eyes becomes horizontal,
    - the crop centre sits `drop` eye-distances below the eye midpoint,
    - the crop side is `scale` eye-distances.
    """
    (ax, ay), (bx, by) = eye_a, eye_b
    (lx, ly), (rx, ry) = ((ax, ay), (bx, by)) if ax <= bx else ((bx, by), (ax, ay))
    dx, dy = rx - lx, ry - ly
    eye_distance = max(math.hypot(dx, dy), 1.0)
    angle = math.atan2(dy, dx)

    cx = (lx + rx) / 2 - math.sin(angle) * drop * eye_distance
    cy = (ly + ry) / 2 + math.cos(angle) * drop * eye_distance

    s = size / (scale * eye_distance)
    cos_a, sin_a = math.cos(angle) * s, math.sin(angle) * s
    # crop = s * R(-angle) * (p - c) + size / 2
    return np.array(
        [
            [cos_a, sin_a, size / 2 - (cos_a * cx + sin_a * cy)],
            [-sin_a, cos_a, size / 2 - (-sin_a * cx + cos_a * cy)],
        ],
        dtype=np.float64,
    )


def crop_image(image_rgb: np.ndarray, matrix: np.ndarray, size: int) -> np.ndarray:
    return cv2.warpAffine(image_rgb, matrix, (size, size), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def crop_mask(mask: np.ndarray, matrix: np.ndarray, size: int) -> np.ndarray:
    """Labels must never be interpolated: nearest neighbour only."""
    return cv2.warpAffine(mask, matrix, (size, size), flags=cv2.INTER_NEAREST,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def landmarks_px(image_rgb: np.ndarray, task_path: Path) -> np.ndarray | None:
    """Runs MediaPipe Face Landmarker; returns (478, 2) pixel coordinates or None if no face."""
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    options = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(task_path)), num_faces=1)
    with vision.FaceLandmarker.create_from_options(options) as landmarker:
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb))
    if not result.face_landmarks:
        return None
    h, w = image_rgb.shape[:2]
    return np.array([[p.x * w, p.y * h] for p in result.face_landmarks[0]], dtype=np.float64)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--task", type=Path, required=True, help="face_landmarker.task")
    ap.add_argument("--size", type=int, default=256)
    ap.add_argument("--scale", type=float, default=FACE_PARSING["scale"])
    ap.add_argument("--drop", type=float, default=FACE_PARSING["drop"])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rgb = cv2.cvtColor(cv2.imread(str(args.image)), cv2.COLOR_BGR2RGB)
    pts = landmarks_px(rgb, args.task)
    if pts is None:
        raise SystemExit("no face found")
    m = alignment_matrix(pts[LEFT_IRIS], pts[RIGHT_IRIS], args.size, args.scale, args.drop)
    cv2.imwrite(str(args.out), cv2.cvtColor(crop_image(rgb, m, args.size), cv2.COLOR_RGB2BGR))
    print("matrix:", m.round(4).tolist())


if __name__ == "__main__":
    main()
