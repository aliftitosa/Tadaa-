"""From photos of a garment lying flat to the same garment as pattern, sizes and real print (F9). Used by
`ml/notebooks/avatar/26_scan_barang.ipynb`.

Soft things are photographed from straight above, front and back. The outline gives the seams' corners, the scale of the
photo gives centimetres, and the photo itself becomes the fabric. `cloth.py` then sews and drapes it. Stiff things (shoes,
bags, glasses) are scanned all around by the phone; `load_thing` and the `wear_...` functions put those on the body.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

import cloth


@dataclass
class Flat:
    """One photo from above. `light`: linear light, the garment upright. `scale`: metres per pixel."""
    light: np.ndarray
    mask: np.ndarray
    scale: float
    marks: dict = field(default_factory=dict)                   # name -> (x, y) in pixels
    outline: np.ndarray | None = None


# ---------------------------------------------------------------- one item, as the app sends it

KINDS = {                               # what one taps in the app -> how it is cut, its fabric and how that looks
    "kaos": dict(cut="atasan", fabric="kaos", look="kaos"),
    "sweater": dict(cut="atasan", fabric="kaos_tebal", look="kaos_tebal"),
    "kemeja": dict(cut="atasan", fabric="kemeja", look="kemeja", collar=4),
    "jaket": dict(cut="atasan", fabric="chino", look="chino", collar=5, open_front=True),
    "rompi": dict(cut="atasan", fabric="chino", look="chino", open_front=True, sleeves=False),
    "celana": dict(cut="celana", fabric="chino", look="chino"),
    "jeans": dict(cut="celana", fabric="denim", look="denim"),
    "celana_olahraga": dict(cut="celana", fabric="olahraga", look="olahraga"),
}


@dataclass
class Item:
    """`barang.json` with its photos: `jenis` (see `KINDS`), `skala` (metres per pixel), `putih` (what the camera saw of a
    sheet of white paper, 0...255, if there was one) and `ukuran` (only when somebody filled in sizes himself)."""
    name: str
    kind: str
    front: Flat
    back: Flat | None
    sizes: dict
    honest: bool                        # whether the lamp could be taken out

    def garment(self) -> cloth.Garment:
        k = KINDS[self.kind]
        if k["cut"] == "celana":
            return cloth.trousers(self.sizes, k["fabric"])
        return cloth.tshirt(self.sizes, k["fabric"], open_front=k.get("open_front", False), sleeves=k.get("sleeves", True), collar=k.get("collar", 0))

    def worn(self, g: cloth.Garment) -> tuple:
        """What `cloth.scene` wants: the garment, its main colour, the look of its fabric and its print."""
        return g, self.colour(), KINDS[self.kind]["look"], prints(g, self.front, self.back)

    def colour(self) -> np.ndarray:
        import colours
        return colours.main_colours(self.front.light[self.front.mask])[0][0]


def unpack(file: Path, wardrobe: Path) -> Path:
    """The single file the app sends (`ItemExport.swift`) as a folder in the wardrobe."""
    import base64
    import json
    files = json.loads(Path(file).read_text())
    folder = Path(wardrobe) / Path(file).stem
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / Path(name).name).write_bytes(base64.b64decode(data))
    return folder


def read(folder: Path) -> Item:
    """One folder of the wardrobe: `barang.json`, `depan.jpg`, `depan_masker.png` and, if made, the same for `belakang`."""
    import json

    import colours
    from PIL import Image
    folder = Path(folder)
    about = json.loads((folder / "barang.json").read_text())
    cut = KINDS[about["jenis"]]["cut"]
    lamp = np.ones(3) if about.get("putih") is None else colours.PAPER / np.maximum(colours.linear(np.array(about["putih"])), 0.02)
    flats = []
    for side in ("depan", "belakang"):
        if not (folder / f"{side}.jpg").exists():
            flats.append(None)
            continue
        picture = np.asarray(Image.open(folder / f"{side}.jpg").convert("RGB"))
        mask = np.asarray(Image.open(folder / f"{side}_masker.png").convert("L").resize(picture.shape[1::-1])) > 127
        flat = upright(np.clip(colours.linear(picture) * lamp, 0, 1), only_garment(mask), about["skala"])
        mark(flat, cut)
        flats.append(flat)
    front, back = flats
    sizes = about.get("ukuran") or measure(front, cut)
    if not KINDS[about["jenis"]].get("sleeves", True):
        sizes = {k: v for k, v in sizes.items() if "lengan" not in k}
    return Item(about["nama"], about["jenis"], front, back, sizes, about.get("putih") is not None)


def dress(who: cloth.Wearer, items: list[Item], shoes=None, say=print) -> list[tuple[cloth.Garment, Item]]:
    """Puts items on one after the other, from the inside out: trousers, shirt, jacket. `shoes`: from `things.wear_shoes`."""
    layer, worn = who, []
    for one in items:
        g = one.garment()
        (cloth.put_on_shirt if g.is_top else cloth.put_on_trousers)(g, layer)
        meets = cloth.skin_of(g, layer) + ([] if g.is_top or shoes is None else shoes.shapes(g, who))
        cloth.drape(g, meets, seconds=1.6, say=lambda *_: None)
        say("dipakai:", one.name)
        worn.append((g, one))
        layer = cloth.dressed(layer, g)
    return worn


# ---------------------------------------------------------------- the garment without the floor

MODEL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"      # DIS, Apache 2.0, 179 MB


def cut_out(picture: np.ndarray, model: Path) -> np.ndarray:
    """What is garment and what is floor. The app does this itself (Vision) and sends the mask along; this is for photos
    from elsewhere. `model`: the file from `MODEL`, fetched once."""
    import onnxruntime
    if not Path(model).exists():
        import urllib.request
        Path(model).parent.mkdir(parents=True, exist_ok=True)
        part = Path(model).with_suffix(".part")
        urllib.request.urlretrieve(MODEL, part)
        part.rename(model)
    small = cv2.resize(picture, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32) / max(picture.max(), 1) - 0.5
    session = onnxruntime.InferenceSession(str(model), providers=["CPUExecutionProvider"])
    seen = session.run(None, {session.get_inputs()[0].name: small.transpose(2, 0, 1)[None]})[0][0, 0]
    seen = (seen - seen.min()) / (seen.max() - seen.min())
    return only_garment(cv2.resize(seen, picture.shape[1::-1], interpolation=cv2.INTER_CUBIC) > 0.5)


def only_garment(mask: np.ndarray) -> np.ndarray:
    """The largest part, without holes and without threads or straps that stick out."""
    size = max(3, max(mask.shape) // 90) | 1
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
    count, which, info, _ = cv2.connectedComponentsWithStats(mask)
    mask = (which == 1 + np.argmax(info[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
    return cv2.floodFill(np.pad(mask, 1), None, (0, 0), 2)[1][1:-1, 1:-1] != 2


def upright(light: np.ndarray, mask: np.ndarray, scale: float) -> Flat:
    """Turns the photo until left and right of the garment mirror each other best, and cuts off the floor around it."""
    h, w = mask.shape
    tiny = cv2.resize(mask.astype(np.float32), (w * 200 // max(h, w), h * 200 // max(h, w)))
    y, x = np.nonzero(tiny > 0.5)
    middle = np.array([(x.min() + x.max()) / 2, (y.min() + y.max()) / 2])

    def off(angle):
        turned = cv2.warpAffine(tiny, _turn(middle, angle, (150, 150)), (300, 300))
        columns = turned.sum(0)
        c = (columns * np.arange(300)).sum() / columns.sum()
        turned = cv2.warpAffine(turned, np.float32([[1, 0, 149.5 - c], [0, 1, 0]]), (300, 300))
        return np.abs(turned - turned[:, ::-1]).sum()
    angle = min(np.arange(-14, 14.1, 1), key=off)
    angle = min(np.arange(angle - 1, angle + 1.01, 0.25), key=off)
    y, x = np.nonzero(mask)
    side = int(1.5 * max(np.ptp(x), np.ptp(y)))
    M = _turn(((x.min() + x.max()) / 2, (y.min() + y.max()) / 2), angle, (side / 2, side / 2))
    light = cv2.warpAffine(light.astype(np.float32), M, (side, side), flags=cv2.INTER_CUBIC)
    mask = cv2.warpAffine(mask.astype(np.float32), M, (side, side)) > 0.5
    y, x = np.nonzero(mask)
    box = slice(max(y.min() - 12, 0), y.max() + 13), slice(max(x.min() - 12, 0), x.max() + 13)
    return Flat(np.clip(light[box], 0, 1), mask[box], scale)


def _turn(middle, angle, to) -> np.ndarray:
    M = cv2.getRotationMatrix2D((float(middle[0]), float(middle[1])), float(angle), 1.0)
    M[:, 2] += np.array(to) - middle
    return M


# ---------------------------------------------------------------- finding the corners

def _outline(mask: np.ndarray) -> np.ndarray:
    line = max(cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=len)[:, 0].astype(float)
    from scipy.ndimage import gaussian_filter1d
    return gaussian_filter1d(line, max(1.0, len(line) / 900), axis=0, mode="wrap")


def _way(line: np.ndarray, a: int, b: int, over: int | None = None, low: bool = False) -> np.ndarray:
    """The outline from point a to b: the way over the point `over`, the lowest way, or else the shortest."""
    n = len(line)
    one = np.arange(a, a + (b - a) % n + 1) % n
    two = np.arange(a, a - (a - b) % n - 1, -1) % n
    if over is not None:
        return one if over in one else two
    if low:
        return one if line[one, 1].mean() > line[two, 1].mean() else two
    return one if len(one) <= len(two) else two


def _bend(line: np.ndarray, way: np.ndarray) -> int:
    """The point of this part of the outline that lies farthest from the straight line between its ends."""
    a, b = line[way[0]], line[way[-1]]
    d = (b - a) / max(np.linalg.norm(b - a), 1e-9)
    off = line[way] - a
    return int(way[np.argmax(np.abs(off[:, 0] * d[1] - off[:, 1] * d[0]))])


def _corner(line: np.ndarray, way: np.ndarray, along, aside, most: float) -> int:
    """The other corner of a cuff or trouser leg: from its first corner across, still far along the sleeve or leg."""
    along = np.array(along, float) / np.linalg.norm(along)
    across = np.array(aside, float) - along * (np.array(aside, float) @ along)
    across /= np.linalg.norm(across)
    off = line[way] - line[way[0]]
    value = off @ across + 1.2 * np.minimum(off @ along, 0.25 * most)
    value[np.linalg.norm(off, axis=1) > most] = -np.inf
    return int(way[np.argmax(value)])


def _notches(line: np.ndarray, most: float) -> list[tuple[int, int, int, float]]:
    """Where the outline goes inwards: start and end on the hull, the deepest point, and how deep."""
    from scipy.spatial import ConvexHull
    hull, found, n = np.sort(ConvexHull(line).vertices), [], len(line)
    for a, b in zip(hull, np.roll(hull, -1)):
        way = np.arange(a, b if b > a else b + n) % n
        if len(way) < 3:
            continue
        d = (line[b] - line[a]) / max(np.linalg.norm(line[b] - line[a]), 1e-9)
        off = line[way] - line[a]
        deep = np.abs(off[:, 0] * d[1] - off[:, 1] * d[0])
        if deep.max() > most:
            found.append((int(a), int(b), int(way[np.argmax(deep)]), float(deep.max())))
    return found


def mark(flat: Flat, kind: str) -> None:
    """`kind`: "atasan" or "celana"; whoever scans it taps which one it is."""
    flat.outline = _outline(flat.mask)
    (_mark_trousers if kind == "celana" else _mark_top)(flat)


def _mark_top(flat: Flat) -> None:
    """_l is the left side of who wears it: on the right in the photo of the front."""
    line, (h, w) = flat.outline, flat.mask.shape
    middle = np.median(np.nonzero(flat.mask[int(0.6 * h):int(0.9 * h)])[1])
    notches = [n for n in _notches(line, 0.015 * h) if line[n[2], 1] > 0.12 * h]
    at = {}
    for side, sign in (("l", 1), ("r", -1)):
        mine = [n for n in notches if (line[n[2], 0] - middle) * sign > 0.08 * w and max(line[n[0], 1], line[n[1], 1]) > 0.6 * h]
        if not mine:
            raise ValueError("lengannya nempel ke badan baju; renggangkan sedikit lalu foto lagi")
        a, b, pit, _ = max(mine, key=lambda n: n[3])
        # Of the two ends of the gap the low one is the hem; with long sleeves the one closest to the middle.
        far = abs(line[a, 1] - line[b, 1]) > 0.25 * h
        hem, cuff = sorted((a, b), key=lambda k: -line[k, 1] if far else abs(line[k, 0] - middle))
        at[f"ketiak_{side}"], at[f"bawah_{side}"], at[f"lengan_dalam_{side}"] = pit, hem, cuff
    chest = abs(line[at["ketiak_l"], 0] - line[at["ketiak_r"], 0])
    n = len(line)
    top = np.flatnonzero(line[:, 1] < line[at["ketiak_l"], 1])
    for side, sign in (("l", 1), ("r", -1)):
        near = top[((line[top, 0] - middle) * sign > 0.10 * chest) & ((line[top, 0] - middle) * sign < 0.30 * chest)]
        value = -line[near, 1] + 0.25 * np.abs(line[near, 0] - middle)
        at[f"leher_{side}"] = int(near[np.argmax(value)])
    for side, sign in (("l", 1), ("r", -1)):
        pit, neck = at[f"ketiak_{side}"], at[f"leher_{side}"]
        way = _way(line, pit, neck, over=at[f"lengan_dalam_{side}"])
        x = line[pit, 0] - sign * 0.035 * chest
        high = way[line[way, 1] < line[pit, 1]]
        at[f"bahu_{side}"] = int(high[np.argmin(np.abs(line[high, 0] - x))])
        if line[at[f"bahu_{side}"], 1] - line[neck, 1] > 0.28 * chest:        # a hood on top: the neck is where it begins
            rise = _way(line, at[f"bahu_{side}"], neck)
            neck = at[f"leher_{side}"] = int(rise[np.argmax(np.abs(line[rise, 0] - middle) < 0.18 * chest)])
        # The two corners of the cuff: farthest along the sleeve, and to either side.
        root = (line[pit] + line[at[f"bahu_{side}"]]) / 2
        along = line[at[f"lengan_dalam_{side}"]] - root
        for _ in range(3):
            along /= np.linalg.norm(along)
            across = np.array([along[1], -along[0]]) * sign     # to the outside of the arm
            off = line[way] - root
            inner, outer = (int(way[np.argmax(off @ along + 1.2 * k * (off @ across))]) for k in (-1, 1))
            along = (line[inner] + line[outer]) / 2 - root
        at[f"lengan_dalam_{side}"], at[f"lengan_luar_{side}"] = inner, outer
        # The notch ends on the hull; the hem corner is where the outline really turns.
        way = _way(line, pit, at["bawah_l" if side == "r" else "bawah_r"], low=True)
        at[f"bawah_{side}"] = _bend(line, way)
    flat.marks = {k: line[v] for k, v in at.items()}
    flat.index = at


def _mark_trousers(flat: Flat) -> None:
    line, (h, w) = flat.outline, flat.mask.shape
    gaps = [n for n in _notches(line, 0.02 * h) if abs(line[n[2], 0] - w / 2) < 0.2 * w and min(line[n[0], 1], line[n[1], 1]) > 0.6 * h]
    if not gaps:
        raise ValueError("kedua kaki celananya nempel; renggangkan sedikit lalu foto lagi")
    a, b, crotch, _ = max(gaps, key=lambda n: n[3])
    at = {"pesak": crotch}
    at["bawah_dalam_r"], at["bawah_dalam_l"] = sorted((a, b), key=lambda k: line[k, 0])
    for side, sign in (("l", 1), ("r", -1)):
        near = np.flatnonzero((line[:, 1] < 0.12 * h) & ((line[:, 0] - line[crotch, 0]) * sign > 0))
        at[f"pinggang_{side}"] = int(near[np.argmax((line[near, 0] - line[crotch, 0]) * sign - 1.5 * line[near, 1])])
        at[f"bawah_luar_{side}"] = _corner(line, _way(line, at[f"bawah_dalam_{side}"], at[f"pinggang_{side}"]), (0, 1), (sign, 0), 0.5 * w)
        # The gap between the legs ends on the lowest point; seen from the other corner the cuff ends where it really turns.
        at[f"bawah_dalam_{side}"] = _corner(line, _way(line, at[f"bawah_luar_{side}"], crotch, over=at[f"bawah_dalam_{side}"]), (0, 1), (-sign, 0), 0.5 * w)
    flat.marks = {k: line[v] for k, v in at.items()}
    flat.index = at


# ---------------------------------------------------------------- centimetres

def measure(flat: Flat, kind: str) -> dict:
    """The sizes `cloth.tshirt` or `cloth.trousers` needs, in centimetres."""
    m, cm = flat.marks, 100 * flat.scale
    far = lambda a, b: float(np.linalg.norm(m[a] - m[b])) * cm
    both = lambda f: (f("l") + f("r")) / 2
    if kind == "celana":
        middle = (m["pinggang_l"] + m["pinggang_r"]) / 2
        rise = (m["pesak"][1] - middle[1]) * cm
        row = int(middle[1] + 0.68 * (m["pesak"][1] - middle[1]))
        low = int(m["pesak"][1] + 0.02 / flat.scale)
        thigh = lambda s: abs(_reach(flat, low, s, m["pesak"][0]) - m["pesak"][0]) * cm
        return dict(lebar_pinggang=far("pinggang_l", "pinggang_r"), lebar_pinggul=float(flat.mask[row].sum()) * cm, panjang=both(lambda s: far(f"pinggang_{s}", f"bawah_luar_{s}")),
                    pesak=rise, lebar_paha=both(thigh), lebar_bawah=both(lambda s: far(f"bawah_dalam_{s}", f"bawah_luar_{s}")))
    hem = (m["bawah_l"][1] + m["bawah_r"][1]) / 2

    def sleeve(s):                      # straight across at the armpit
        way = m[f"lengan_luar_{s}"] - m[f"bahu_{s}"]
        way = way / np.linalg.norm(way)
        path = flat.outline[_way(flat.outline, flat.index[f"bahu_{s}"], flat.index[f"lengan_luar_{s}"])]
        along = (path - m[f"ketiak_{s}"]) @ way
        return float(np.linalg.norm(path[np.argmin(np.abs(along))] - m[f"ketiak_{s}"])) * cm
    wide = both(sleeve)                 # a crumpled cuff is easily misread, so it stays within what sleeves can be
    cuff = float(np.clip(both(lambda s: far(f"lengan_dalam_{s}", f"lengan_luar_{s}")), 0.45 * wide, 1.05 * wide))
    return dict(lebar_dada=far("ketiak_l", "ketiak_r"), panjang=both(lambda s: (hem - m[f"leher_{s}"][1]) * cm), lebar_bahu=far("bahu_l", "bahu_r"),
                panjang_lengan=both(lambda s: far(f"bahu_{s}", f"lengan_luar_{s}")), lebar_lengan=wide,
                bukaan_lengan=cuff, lebar_bawah=far("bawah_l", "bawah_r"), lebar_kerah=far("leher_l", "leher_r"),
                dalam_ketiak=both(lambda s: (m[f"ketiak_{s}"][1] - m[f"bahu_{s}"][1]) * cm))


def _reach(flat: Flat, row: int, side: str, x: float) -> int:
    inside = np.flatnonzero(flat.mask[row])
    inside = inside[inside > x] if side == "l" else inside[inside < x]
    return int(inside.max() if side == "l" else inside.min())


def show(flat: Flat) -> np.ndarray:
    """The photo with its corners, to check with your own eyes."""
    import colours
    picture = colours.screen(np.where(flat.mask[..., None], flat.light, 0.85)).copy()
    size = max(3, flat.mask.shape[0] // 90)
    cv2.polylines(picture, [flat.outline.round().astype(np.int32).reshape(-1, 1, 2)], True, (20, 160, 90), max(1, size // 3))
    for name, (x, y) in flat.marks.items():
        cv2.circle(picture, (round(x), round(y)), size, (230, 40, 60) if name.endswith("_l") else (40, 90, 230), -1)
    return picture


# ---------------------------------------------------------------- the photo becomes the fabric

def _same_steps(points: np.ndarray, count: int = 14) -> np.ndarray:
    return cloth._along(np.asarray(points, float), count)


def _warp(flat: Flat, pattern: np.ndarray, photo: np.ndarray, low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """The part of the photo that belongs to a piece, bent into the shape of that piece."""
    from scipy.interpolate import RBFInterpolator
    _, keep = np.unique((pattern * 2000).round(), axis=0, return_index=True)
    bend = RBFInterpolator(pattern[keep], photo[keep], kernel="thin_plate_spline", smoothing=1e-5)
    step = 24                                                   # a coarse grid is enough for a smooth bend
    x, y = np.arange(low[0], high[0] + step * cloth.FINE, step * cloth.FINE), np.arange(low[1], high[1] + step * cloth.FINE, step * cloth.FINE)
    grid = np.stack(np.meshgrid(x, y), -1)
    spots = bend(grid.reshape(-1, 2)).reshape(*grid.shape).astype(np.float32)
    size = np.ceil((high - low) / cloth.FINE).astype(int)
    u, v = np.meshgrid(np.arange(size[0], dtype=np.float32) / step, np.arange(size[1], dtype=np.float32) / step)
    spots = cv2.remap(spots, u, v, cv2.INTER_LINEAR)
    return cv2.remap(_spread(flat), spots[..., 0], spots[..., 1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)[::-1]


def _spread(flat: Flat) -> np.ndarray:
    """Lets the colour at the edge of the garment run outwards, so no floor gets onto a seam."""
    if getattr(flat, "spread", None) is None:
        inside = cv2.erode(flat.mask.astype(np.uint8), np.ones((3, 3)), iterations=max(4, round(0.005 / flat.scale)))
        _, label = cv2.distanceTransformWithLabels(1 - inside, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        y, x = np.nonzero(inside)
        where = np.zeros(label.max() + 1, int)
        where[label[y, x]] = np.arange(len(y))
        flat.spread = flat.light[y, x][where[label]].astype(np.float32)
    return flat.spread


def prints(g: cloth.Garment, front: Flat, back: Flat | None = None) -> dict:
    """Piece -> picture for `cloth.sheet`. Without a photo of the back the front is used there too: right for stripes and
    plain fabric, not for a print. Pictures are centred on the origin of the piece, `cloth.FINE` metres per pixel."""
    result = {}
    for number, name in enumerate(g.names):
        behind = name.startswith(("belakang", "kerahbelakang"))
        flat = back if behind and back is not None else front
        points = g.flat[g.piece == number]
        half = np.abs(points[:, 0]).max() + 0.004
        low, high = np.array([-half, 0.0]), np.array([half, points[:, 1].max() + 0.004])
        if name.startswith("kerah"):
            spots = flat.light[flat.mask]
            result[name] = np.tile(np.median(spots, axis=0).astype(np.float32), (*np.ceil((high - low) / cloth.FINE).astype(int)[::-1], 1))
            continue
        if name.startswith("lengan"):
            other = back if back is not None else front
            halves = [_warp(f, *_sleeve_pairs(g, f, name, part, f is back), low, high) for f, part in ((front, "depan"), (other, "belakang"))]
            wide = halves[0].shape[1]
            left_front = name.endswith("_r")                    # the piece of the right arm is turned over
            half_mask = (np.arange(wide) < wide / 2) == left_front
            soft = cv2.GaussianBlur(half_mask.astype(np.float32)[None], (0, 0), 12)[0][None, :, None]
            result[name] = halves[0] * soft + halves[1] * (1 - soft)
        else:
            pairs = _trunk_pairs(g, flat, name, flat is back) if g.is_top else _leg_pairs(g, flat, name, flat is back)
            result[name] = _warp(flat, *pairs, low, high)
    return {name: picture.astype(np.float16) for name, picture in result.items()}


def _edge(g: cloth.Garment, piece: str, edge: str) -> np.ndarray:
    return g.flat[g.edges[(piece, edge)]]


def _path(flat: Flat, a: str, b: str) -> np.ndarray:
    low = a.startswith("bawah") and b.startswith("bawah")
    return flat.outline[_way(flat.outline, flat.index[a], flat.index[b], low=low)]


def _side(flat_is_back: bool):
    """In a photo of the back, left and right have changed places."""
    return (lambda s: {"l": "r", "r": "l"}[s]) if flat_is_back else (lambda s: s)


def _hole(flat: Flat, s: str, sign: int) -> np.ndarray:
    a, b = flat.marks[f"ketiak_{s}"], flat.marks[f"bahu_{s}"]
    inwards = np.array([-sign * 0.10 * abs(b[1] - a[1]), 0.0])
    return cloth._curve(a, 0.35 * a + 0.65 * np.array([b[0], a[1]]) + 0.6 * inwards, 0.5 * (a + b) + inwards, b)


def _trunk_pairs(g, flat, name, turned) -> tuple[np.ndarray, np.ndarray]:
    of, one, two = _side(turned), [], []
    m = flat.marks
    add = lambda a, b: (one.append(_same_steps(a)), two.append(_same_steps(b)))
    sides = [name[-1]] if name[-2:] in ("_l", "_r") else ["l", "r"]
    for s in sides:
        q = of(s)
        sign = 1 if m[f"bahu_{q}"][0] > m["pesak" if "pesak" in m else f"bahu_{'l' if q == 'r' else 'r'}"][0] else -1
        side, hole, top = (_edge(g, name, f"{e}_{s}") for e in ("side", "hole", "top"))
        if s == "r":                    # on this side the pattern goes the other way round
            side, hole, top = side[::-1], hole[::-1], top[::-1]
        add(side, _path(flat, f"bawah_{q}", f"ketiak_{q}"))
        add(hole, _hole(flat, q, sign))
        add(top, _path(flat, f"bahu_{q}", f"leher_{q}"))
    middle_top, middle_low = (m["leher_l"] + m["leher_r"]) / 2, (m["bawah_l"] + m["bawah_r"]) / 2
    ring = _edge(g, name, "collar")
    drop = np.ptp(ring[:, 1]) / flat.scale
    collar_photo = lambda x: np.column_stack([middle_top[0] + x / flat.scale * (-1 if turned else 1), middle_top[1] + (ring[:, 1].max() - ring[:, 1]) / flat.scale])
    add(ring, collar_photo(ring[:, 0]))
    hem = _edge(g, name, "hem")
    hem = hem[np.argsort(hem[:, 0])]
    low = _path(flat, f"bawah_{of('r')}", f"bawah_{of('l')}")
    share = np.linspace(0, 1, 15) if len(sides) == 2 else (np.linspace(0.5, 1, 15) if sides[0] == "l" else np.linspace(0, 0.5, 15))
    even = cloth._along(low, 28)
    one.append(cloth._along(hem, 14))
    two.append(np.column_stack([np.interp(share, np.linspace(0, 1, 29), even[:, k]) for k in range(2)]))
    t = np.linspace(0.08, 0.92, 9)[:, None]                     # the middle front stays straight
    a, b = np.array([0, 0.0]), np.array([0, ring[:, 1].min()])
    one.append(a * (1 - t) + b * t)
    two.append(middle_low * (1 - t) + (middle_top + [0, drop]) * t)
    return np.vstack(one), np.vstack(two)


def _sleeve_pairs(g, flat, name, part, turned) -> tuple[np.ndarray, np.ndarray]:
    s = name[-1]
    q = _side(turned)(s)
    m, one, two = flat.marks, [], []
    add = lambda a, b: (one.append(_same_steps(a)), two.append(_same_steps(b)))
    edge = "front" if part == "depan" else "back"
    points = g.flat[g.piece == g.names.index(name)]
    cap, under, hem = _edge(g, name, f"cap_{edge}"), _edge(g, name, f"under_{edge}"), _edge(g, name, "hem")
    top = points[:, 1].max()
    cap = cap if cap[0, 1] < cap[-1, 1] else cap[::-1]          # from the armpit up
    under = under if under[0, 1] < under[-1, 1] else under[::-1]                            # from the cuff to the armpit
    sign = 1 if m[f"bahu_{q}"][0] > m[f"bahu_{'l' if q == 'r' else 'r'}"][0] else -1
    add(cap, _hole(flat, q, sign))
    add(under, _path(flat, f"lengan_dalam_{q}", f"ketiak_{q}"))
    add(np.array([(0, 0.0), (0, top)]), _path(flat, f"lengan_luar_{q}", f"bahu_{q}"))
    add(np.array([(0, 0.0), under[0]]), np.array([m[f"lengan_luar_{q}"], m[f"lengan_dalam_{q}"]]))
    return np.vstack(one), np.vstack(two)


def _leg_pairs(g, flat, name, turned) -> tuple[np.ndarray, np.ndarray]:
    s = name[-1]
    q = _side(turned)(s)
    m, one, two = flat.marks, [], []
    add = lambda a, b: (one.append(_same_steps(a)), two.append(_same_steps(b)))
    up = lambda e: e if e[0, 1] < e[-1, 1] else e[::-1]
    outside, inside, middle = (up(_edge(g, name, e)) for e in ("outside", "inside", "middle"))
    waist = (m["pinggang_l"] + m["pinggang_r"]) / 2
    add(outside, _path(flat, f"bawah_luar_{q}", f"pinggang_{q}"))
    add(inside, _path(flat, f"bawah_dalam_{q}", "pesak"))
    add(middle, np.array([m["pesak"], waist]))
    top, low = _edge(g, name, "top"), _edge(g, name, "low")
    by = lambda e: e[np.argsort(np.abs(e[:, 0]))]
    add(by(top), np.array([waist, m[f"pinggang_{q}"]]))
    low = low if np.linalg.norm(low[0] - inside[0]) < np.linalg.norm(low[-1] - inside[0]) else low[::-1]
    add(low, np.array([m[f"bawah_dalam_{q}"], m[f"bawah_luar_{q}"]]))
    return np.vstack(one), np.vstack(two)
