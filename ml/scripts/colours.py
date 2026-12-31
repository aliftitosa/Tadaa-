"""Honest colours and what goes with what (F9, F10). Used by `ml/notebooks/avatar/25_warna.ipynb`.

A lamp colours a photo, and the camera picks its own brightness. A sheet of white paper in the picture tells how much, so skin
and clothes can be corrected the same way; only then can they be compared. Colours are linear light, 0...1, sRGB primaries.
Nothing here is learned from people's looks: the rules are a starting point from research on colour pairs, not taste.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

PAPER = 0.86                            # how much light ordinary office paper returns
_TO_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
_WHITE = _TO_XYZ.sum(1)


# ---------------------------------------------------------------- numbers for how a colour looks

def linear(picture: np.ndarray) -> np.ndarray:
    """From the numbers in a JPEG or PNG (0...255) to light."""
    v = np.asarray(picture, float) / 255
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def screen(light: np.ndarray) -> np.ndarray:
    v = np.clip(light, 0, 1)
    return (np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055) * 255).round().astype(np.uint8)


def lab(light: np.ndarray) -> np.ndarray:
    """CIELAB: L is lightness (0 black, 100 white); equal steps look about equally large."""
    t = np.asarray(light, float) @ _TO_XYZ.T / _WHITE
    f = np.where(t > 216 / 24389, np.cbrt(np.maximum(t, 0)), (24389 / 27 * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lch(light: np.ndarray) -> np.ndarray:
    """Lightness, strength (0 is grey) and hue in degrees (0 red-pink, 90 yellow, 180 green, 270 blue)."""
    v = lab(light)
    return np.stack([v[..., 0], np.hypot(v[..., 1], v[..., 2]), np.degrees(np.arctan2(v[..., 2], v[..., 1])) % 360], -1)


def apart(one: np.ndarray, two: np.ndarray) -> float:
    """CIEDE2000: 1 is just visible, 10 is clearly another colour."""
    (l1, a1, b1), (l2, a2, b2) = lab(one), lab(two)
    c7 = ((np.hypot(a1, b1) + np.hypot(a2, b2)) / 2) ** 7
    g = 0.5 * (1 - np.sqrt(c7 / (c7 + 25.0 ** 7)))
    a1, a2 = a1 * (1 + g), a2 * (1 + g)
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    dh = 0 if c1 * c2 == 0 else (h2 - h1 + 180) % 360 - 180
    dH = 2 * np.sqrt(c1 * c2) * np.sin(np.radians(dh / 2))
    l, c = (l1 + l2) / 2, (c1 + c2) / 2
    h = h1 + h2 if c1 * c2 == 0 else (h1 + dh / 2) % 360
    t = 1 - 0.17 * np.cos(np.radians(h - 30)) + 0.24 * np.cos(np.radians(2 * h)) + 0.32 * np.cos(np.radians(3 * h + 6)) - 0.20 * np.cos(np.radians(4 * h - 63))
    sl, sc, sh = 1 + 0.015 * (l - 50) ** 2 / np.sqrt(20 + (l - 50) ** 2), 1 + 0.045 * c, 1 + 0.015 * c * t
    rt = -2 * np.sqrt(c ** 7 / (c ** 7 + 25.0 ** 7)) * np.sin(np.radians(60 * np.exp(-((h - 275) / 25) ** 2)))
    dl, dc = (l2 - l1) / sl, (c2 - c1) / sc
    return float(np.sqrt(max(dl ** 2 + dc ** 2 + (dH / sh) ** 2 + rt * dc * dH / sh, 0)))


# ---------------------------------------------------------------- taking the lamp out

def paper_factors(light: np.ndarray, where: np.ndarray) -> np.ndarray:
    """What to multiply a picture with, so its sheet of white paper is white. `where`: mask of the paper."""
    seen = light[where]
    seen = seen[(seen.max(1) < 0.98)]                           # burnt out spots say nothing
    if len(seen) < 50:
        raise ValueError("kertasnya terlalu terang atau tidak kelihatan; ambil fotonya sekali lagi")
    return PAPER / np.median(seen, axis=0)


def same_lamp(seen_skin: np.ndarray, true_skin: np.ndarray) -> np.ndarray:
    """Without paper: the user's own hand next to the garment is the colour card, because its real colour is known."""
    return np.asarray(true_skin, float) / np.maximum(seen_skin, 1e-4)


def main_colours(light: np.ndarray, most: int = 3, seed: int = 0) -> list[tuple[np.ndarray, float]]:
    """The colours a garment consists of, with their share, largest first. `light`: (n, 3)."""
    from scipy.cluster.vq import kmeans2
    some = light[np.random.default_rng(seed).integers(0, len(light), 6000)]
    space = lab(some)
    _, which = kmeans2(space, 6, minit="++", rng=seed)
    groups = [(np.median(space[which == k], axis=0), np.median(some[which == k], axis=0), float((which == k).mean())) for k in range(6) if (which == k).any()]
    groups.sort(key=lambda g: -g[2])
    kept: list = []
    for place, value, share in groups:                          # shades of one colour are one colour: folds are darker
        for one in kept:
            if np.linalg.norm((place - one[0]) * [0.45, 1, 1]) < 11:
                one[1] = (one[1] * one[2] + value * share) / (one[2] + share)
                one[2] += share
                break
        else:
            kept.append([place, value, share])
    kept.sort(key=lambda g: -g[2])
    return [(value, share) for _, value, share in kept if share > 0.06][:most]


# ---------------------------------------------------------------- words

NAMES = {                               # sRGB of common clothes
    "hitam": (24, 24, 26), "abu tua": (72, 74, 78), "abu muda": (170, 172, 174), "putih": (238, 238, 234), "krem": (222, 206, 176),
    "cokelat susu": (166, 128, 92), "cokelat tua": (82, 56, 40), "khaki": (150, 134, 98), "navy": (30, 40, 72), "biru denim": (74, 100, 140),
    "biru langit": (150, 186, 220), "biru terang": (34, 92, 190), "hijau army": (84, 88, 58), "hijau botol": (24, 72, 54), "sage": (152, 168, 142),
    "tosca": (40, 140, 140), "kuning": (240, 200, 60), "mustard": (200, 150, 44), "oranye": (226, 116, 40), "terakota": (178, 86, 60),
    "merah": (186, 32, 38), "marun": (104, 26, 38), "pink": (236, 170, 184), "ungu": (104, 70, 140), "lilac": (190, 172, 214),
}


def name(light: np.ndarray) -> str:
    return min(NAMES, key=lambda n: apart(linear(NAMES[n]), light))


@dataclass
class Verdict:
    """0...100 with the reasons in plain words."""
    score: float
    reasons: list[str]


def _bump(value: float, low: float, best_low: float, best_high: float, high: float) -> float:
    """0 below `low`, 1 between the best ones, 0 above `high`."""
    return float(np.interp(value, [low, best_low, best_high, high], [0, 1, 1, 0]))


def pair(top: np.ndarray, bottom: np.ndarray) -> Verdict:
    """People like outfits that match moderately: neither twins nor strangers (Gray et al. 2014). Related hues are liked more
    than opposite ones, and a difference in lightness helps (Schloss and Palmer 2011)."""
    (l1, c1, h1), (l2, c2, h2) = lch(top), lch(bottom)
    far, light, hue = apart(top, bottom), abs(l1 - l2), abs((h1 - h2 + 180) % 360 - 180)
    reasons = []
    moderate = _bump(far, 4, 16, 48, 90)
    if far < 10:
        reasons.append("atas dan bawah hampir kembar")
    clear = float(np.interp(light, [0, 10, 25], [0.25, 0.6, 1]))
    reasons.append("terang-gelapnya jelas beda" if light > 25 else "terang-gelapnya lumayan beda" if light > 10 else "terang-gelapnya mirip")
    if min(c1, c2) < 14:
        harmony = 1.0
        reasons.append("salah satunya netral, jadi aman")
    else:
        strength = min(1.0, (min(c1, c2) - 14) / 30)            # pale colours never fight
        harmony = 1 - strength * (1 - float(np.interp(hue, [0, 35, 70, 120, 180], [1, 0.9, 0.55, 0.35, 0.5])))
        reasons.append("warnanya satu keluarga" if hue < 45 else "dua warna kuat yang jauh beda" if strength > 0.5 else "warnanya beda tapi kalem")
    return Verdict(100 * (0.35 * moderate + 0.30 * clear + 0.35 * harmony), reasons)


def with_skin(cloth: np.ndarray, skin: np.ndarray) -> Verdict:
    """Next to the face: not the colour of the skin itself, and a warm or cool lean that fits its depth (Perrett and
    Sprengelmeyer 2021: people chose blue with fair skin and orange and red with tanned skin; tested on few faces)."""
    (l1, c1, h1), (l2, _, _) = lch(cloth), lch(skin)
    far = apart(cloth, skin)
    reasons = []
    clear = float(np.interp(far, [4, 12, 24], [0, 0.6, 1]))
    reasons.append("nyaru sama warna kulit" if far < 10 else "kepisah jelas dari kulit" if far > 20 else "agak dekat ke warna kulit")
    warm = np.cos(np.radians(h1 - 50)) * min(1, c1 / 40)        # 1 orange-red, -1 blue
    deep = float(np.interp(ita(skin), [10, 28, 41, 55], [1, 0.5, 0, -1]))
    lean = 0.75 + 0.25 * warm * deep
    if abs(warm * deep) > 0.25:
        reasons.append("arah warnanya searah sama kulitmu" if warm * deep > 0 else "arah warnanya berlawanan sama kulitmu, jadi lebih kontras")
    return Verdict(100 * (0.7 * clear + 0.3 * lean), reasons)


def ita(skin: np.ndarray) -> float:
    """Individual typology angle: how light a skin is, as in skin research. Higher is lighter; only used to compare."""
    l, _, b = lab(skin)
    return float(np.degrees(np.arctan2(l - 50, b)))


def outfit(top: np.ndarray, bottom: np.ndarray, skin: np.ndarray) -> Verdict:
    one, two = pair(top, bottom), with_skin(top, skin)
    return Verdict(0.6 * one.score + 0.4 * two.score, one.reasons + two.reasons)


def recolour(sheet, light: np.ndarray):
    """The same fabric, dyed: for trying out colours without making the texture again."""
    from dataclasses import replace
    change = (np.asarray(light) / np.maximum(sheet.tone, 1e-3)).astype(np.float16)
    return replace(sheet, colour=np.clip(sheet.colour * change, 0, 1), tone=np.asarray(light, float))
