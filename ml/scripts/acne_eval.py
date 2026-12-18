"""Evaluation shared by notebooks 05–06 (acne types): own TP/FP matching, per-class thresholds, reports.

Same logic as notebook 05, moved here so every model is judged the same way.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

IOU_MATCH = 0.5


def read_labels(label_path: Path, width: int, height: int) -> tuple[np.ndarray, np.ndarray]:
    """YOLO label file -> (class ids, xyxy boxes in pixels)."""
    rows = [list(map(float, l.split())) for l in label_path.read_text().splitlines() if l.strip()]
    if not rows:
        return np.zeros(0, int), np.zeros((0, 4))
    arr = np.array(rows)
    cx, cy, w, h = arr[:, 1] * width, arr[:, 2] * height, arr[:, 3] * width, arr[:, 4] * height
    return arr[:, 0].astype(int), np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)


def iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU between every box in a (N×4) and b (M×4)."""
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]); area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (area_a[:, None] + area_b[None, :] - inter + 1e-9)


def match_result(result, label_dir: Path, pred_rows: list, gt_rows: list) -> None:
    """Match one image's predictions to its labels (same class, IoU >= 0.5, most confident first)."""
    path = Path(result.path)
    height, width = result.orig_shape
    gt_cls, gt_box = read_labels(label_dir / f"{path.stem}.txt", width, height)
    p_box = result.boxes.xyxy.cpu().numpy()
    p_conf = result.boxes.conf.cpu().numpy()
    p_cls = result.boxes.cls.cpu().numpy().astype(int)
    matched_gt = np.full(len(gt_cls), -1)
    ious = iou(p_box, gt_box) if len(p_box) and len(gt_box) else np.zeros((len(p_box), len(gt_box)))

    for i in np.argsort(-p_conf):
        candidates = np.where((gt_cls == p_cls[i]) & (matched_gt < 0) & (ious[i] >= IOU_MATCH))[0] if len(gt_cls) else []
        hit = candidates[np.argmax(ious[i, candidates])] if len(candidates) else -1
        if hit >= 0:
            matched_gt[hit] = i
        overlap_cls = int(gt_cls[np.argmax(ious[i])]) if len(gt_cls) and ious[i].max() >= IOU_MATCH else -1
        pred_rows.append({"file": path.name, "cls": p_cls[i], "conf": p_conf[i], "tp": hit >= 0,
                          "overlap_cls": overlap_cls, **dict(zip(["x1", "y1", "x2", "y2"], p_box[i]))})

    for j in range(len(gt_cls)):
        best_conf = p_conf[matched_gt[j]] if matched_gt[j] >= 0 else 0.0
        gt_rows.append({"file": path.name, "cls": gt_cls[j], "matched_conf": best_conf,
                        **dict(zip(["x1", "y1", "x2", "y2"], gt_box[j]))})


def evaluate_images(model, image_dir: Path, label_dir: Path, imgsz: int, device: str,
                    chunk: int = 64) -> tuple[pd.DataFrame, pd.DataFrame]:
    """All predictions (conf >= 0.001, with TP flag) and all labels (with best matched conf)."""
    import torch

    files = [str(f) for f in sorted(image_dir.glob("*.jpg"))]
    pred_rows, gt_rows = [], []
    for start in range(0, len(files), chunk):
        for result in model.predict(source=files[start:start + chunk], imgsz=imgsz, conf=0.001, iou=0.6,
                                    device=device, stream=True, verbose=False, max_det=300):
            match_result(result, label_dir, pred_rows, gt_rows)
        if device == "mps":
            torch.mps.empty_cache()
    return pd.DataFrame(pred_rows), pd.DataFrame(gt_rows)


def f_beta(precision, recall, beta: float):
    return (1 + beta**2) * precision * recall / np.maximum(beta**2 * precision + recall, 1e-9)


def choose_thresholds(preds: pd.DataFrame, gts: pd.DataFrame, classes: list[str], beta: dict) -> dict:
    """Per-class confidence threshold with the best F-beta. Use the val split, never test."""
    thresholds = {}
    for class_id, name in enumerate(classes):
        p = preds[preds["cls"] == class_id].sort_values("conf", ascending=False)
        n_gt = int((gts["cls"] == class_id).sum())
        if p.empty or n_gt == 0:
            thresholds[name] = 0.25
            continue
        tp = p["tp"].cumsum().to_numpy(); fp = (~p["tp"]).cumsum().to_numpy()
        score = f_beta(tp / np.maximum(tp + fp, 1), tp / n_gt, beta.get(name, 1.0))
        thresholds[name] = round(float(p["conf"].to_numpy()[int(np.argmax(score))]), 3)
    return thresholds


def report(preds: pd.DataFrame, gts: pd.DataFrame, classes: list[str], thresholds: dict,
           file_prefix: str | None = None) -> pd.DataFrame:
    """Precision/recall per class after thresholds. `file_prefix` limits to one dataset (e.g. "acnescu")."""
    if file_prefix:
        preds = preds[preds["file"].str.startswith(file_prefix)]
        gts = gts[gts["file"].str.startswith(file_prefix)]
    rows = []
    for class_id, name in enumerate(classes):
        kept = preds[(preds["cls"] == class_id) & (preds["conf"] >= thresholds[name])]
        tp = int(kept["tp"].sum()); fp = len(kept) - tp; n_gt = int((gts["cls"] == class_id).sum())
        rows.append({"kelas": name, "ambang": thresholds[name], "jerawat": n_gt, "ketemu": tp, "tebakan_palsu": fp,
                     "precision": tp / max(tp + fp, 1), "recall": tp / max(n_gt, 1)})
    return pd.DataFrame(rows).set_index("kelas").round(3)


def degrade(image: Image.Image, factor: float) -> Image.Image:
    """Lower the resolution by `factor`, then scale back: same size, less detail (like a farther selfie)."""
    small = image.resize((max(round(image.width * factor), 1), max(round(image.height * factor), 1)), Image.BILINEAR)
    return small.resize(image.size, Image.BILINEAR)


def degraded_dir(source_dir: Path, factor: float, cache_root: Path) -> Path:
    """Folder with every image of `source_dir` degraded by `factor` (made once, then reused)."""
    if factor == 1.0:
        return source_dir
    target = cache_root / f"f{factor}"
    if not target.exists():
        target.mkdir(parents=True)
        for src in sorted(source_dir.glob("*.jpg")):
            degrade(Image.open(src), factor).save(target / src.name, quality=95)
    return target
