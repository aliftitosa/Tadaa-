"""Clothes with their real size, sewn and dropped on the user's own body (F8, F9). Used by `ml/notebooks/avatar/24_baju.ipynb`.

A garment is made the way a tailor makes it: flat pieces, cut to the centimetres somebody measures on the garment lying on
a table, then sewn together. Its weight, stretch and stiffness are those of the fabric. So too tight looks too tight.
Metres, y up. Method: projective dynamics (Bouaziz et al. 2014), quadratic bending (Bergou et al. 2006).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu
from scipy.spatial import Delaunay, cKDTree


# ---------------------------------------------------------------- fabrics

@dataclass(frozen=True)
class Fabric:
    weight: float                       # kg per square metre
    stretch: float                      # N per metre: how much it resists being pulled
    bend: float                         # N times metre: how much it resists folding
    thick: float                        # metres
    grip: float = 0.35                  # how much it sticks to the skin, 0...1


FABRICS = {
    "kaos": Fabric(0.180, 220, 3.0e-5, 0.0009),                 # cotton jersey 30s, 180 gsm
    "kaos_tebal": Fabric(0.240, 300, 6.0e-5, 0.0012),           # heavyweight 24s/16s
    "kemeja": Fabric(0.130, 700, 3.5e-5, 0.0005),               # poplin
    "chino": Fabric(0.280, 900, 1.2e-4, 0.0009, 0.5),           # cotton twill
    "denim": Fabric(0.420, 1100, 3.0e-4, 0.0012, 0.5),
    "olahraga": Fabric(0.140, 350, 0.8e-5, 0.0005, 0.25),       # polyester interlock
}


# ---------------------------------------------------------------- cutting

@dataclass
class Piece:
    """A flat piece. `edges`: name -> points along that edge, in order around the piece (metres)."""
    name: str
    edges: dict[str, np.ndarray]


@dataclass
class Garment:
    """`flat`: every corner of every triangle lies in its own flat piece; `faces` index the sewn points."""
    points: np.ndarray                  # where the simulation starts
    faces: np.ndarray                   # on the sewn points
    corner: np.ndarray                  # the same triangles on the points of the flat pieces
    flat: np.ndarray                    # (n, 2) the flat pieces
    piece: np.ndarray                   # which piece a flat point belongs to
    sewn: np.ndarray                    # flat point -> sewn point
    names: list[str]
    fabric: Fabric
    sizes: dict
    stiff: np.ndarray                   # per triangle: 1, more in a collar or waistband
    hems: dict = field(default_factory=dict)                    # name -> flat points along an open edge
    hold: np.ndarray | None = None      # sewn points of a waistband
    edges: dict = field(default_factory=dict)                   # (piece, edge) -> its flat points in order

    @property
    def is_top(self) -> bool:
        return "belakang" in self.names

    def on(self, *names: str) -> np.ndarray:
        """Which sewn points belong to these pieces; "depan" also means both halves of an open front."""
        names = [n for n in self.names if n in names or n.rsplit("_", 1)[0] in names]
        mine = np.zeros(self.sewn.max() + 1, bool)
        mine[self.sewn[np.isin(self.piece, [k for k, n in enumerate(self.names) if n in names])]] = True
        return mine


def _along(points: np.ndarray, count: int) -> np.ndarray:
    """The same line with `count` even steps."""
    way = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    at = np.linspace(0, way[-1], count + 1)
    return np.column_stack([np.interp(at, way, points[:, k]) for k in range(2)])


def _length(points: np.ndarray) -> float:
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


def _curve(*points, count: int = 60) -> np.ndarray:
    """A Bezier curve."""
    from math import comb
    t = np.linspace(0, 1, count)[:, None]
    n = len(points) - 1
    return sum(comb(n, k) * (1 - t) ** (n - k) * t ** k * np.array(p, float) for k, p in enumerate(points))


def _fill(outline: np.ndarray, size: float) -> tuple[np.ndarray, np.ndarray]:
    """Even triangles inside a closed outline, which keeps its points."""
    from matplotlib.path import Path
    low, high = outline.min(0), outline.max(0)
    rows = np.arange(low[1], high[1], size * np.sqrt(3) / 2)
    grid = np.vstack([np.column_stack([np.arange(low[0], high[0], size) + (k % 2) * size / 2, np.full(len(np.arange(low[0], high[0], size)), y)]) for k, y in enumerate(rows)])
    path = Path(np.vstack([outline, outline[:1]]))
    inside = path.contains_points(grid) & (cKDTree(outline).query(grid)[0] > 0.62 * size)
    points = np.vstack([outline, grid[inside]])
    faces = Delaunay(points).simplices
    faces = faces[path.contains_points(points[faces].mean(1))]
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    faces = faces[np.abs(area) > 1e-9]
    area = area[np.abs(area) > 1e-9]
    faces[area < 0] = faces[area < 0][:, ::-1]
    # Points on the inside find their even place.
    n, fixed = len(points), len(outline)
    links = sp.coo_matrix((np.ones(len(faces) * 6), (faces[:, [0, 1, 2, 1, 2, 0]].T.ravel(), faces[:, [1, 2, 0, 0, 1, 2]].T.ravel())), (n, n)).tocsr()
    links.data[:] = 1
    links = sp.diags(1 / np.asarray(links.sum(1)).ravel()) @ links
    for _ in range(20):
        points[fixed:] = (links @ points)[fixed:]
    return points, faces


FACING = ("depan", "kerahdepan")         # pieces that are drawn the way one sees them


def _sew(pieces: list[Piece], seams: list[tuple], size: float) -> tuple:
    """Triangles for all pieces, with sewn edges as one line of points. `seams`: ((piece, edge), (piece, edge), turned)."""
    steps = {}
    find = {p.name: p for p in pieces}
    for one, two, *_ in seams:
        count = max(2, round((_length(find[one[0]].edges[one[1]]) + _length(find[two[0]].edges[two[1]])) / 2 / size))
        steps[one] = steps[two] = count
    flat, faces, owner, where, start = [], [], [], {}, 0
    for number, piece in enumerate(pieces):
        outline = []
        for name, line in piece.edges.items():
            count = steps.get((piece.name, name)) or max(2, round(_length(line) / size))
            line = _along(line, count)
            where[(piece.name, name)] = (start + sum(map(len, outline)), count)
            outline.append(line[:-1])
        total = sum(map(len, outline))
        points, triangles = _fill(np.vstack(outline), size)
        for name in piece.edges:
            first, count = where[(piece.name, name)]
            where[(piece.name, name)] = start + (first - start + np.arange(count + 1)) % total
        flat.append(points)
        faces.append(triangles + start)
        owner.append(np.full(len(points), number))
        start += len(points)
    flat, faces, owner = np.vstack(flat), np.vstack(faces), np.concatenate(owner)
    # All pieces are drawn as seen from the front, so those behind and around the arm are turned to face outwards.
    away = np.isin(owner[faces[:, 0]], [k for k, p in enumerate(pieces) if not p.name.startswith(FACING)])
    faces[away] = faces[away][:, ::-1]
    pairs = []
    for one, two, turned in seams:
        a, b = where[one], where[two]
        pairs.append(np.column_stack([a, b[::-1] if turned else b]))
    pairs = np.vstack(pairs)
    _, sewn = sp.csgraph.connected_components(sp.coo_matrix((np.ones(len(pairs)), pairs.T), (len(flat),) * 2), directed=False)
    return flat, faces, owner, sewn, where


SIZES_TSHIRT = {                        # centimetres, flat on a table: common Indonesian sizes for a regular cut
    "S": dict(lebar_dada=48, panjang=68, lebar_bahu=43, panjang_lengan=21, lebar_lengan=18.5),
    "M": dict(lebar_dada=50, panjang=70, lebar_bahu=45, panjang_lengan=22, lebar_lengan=19.5),
    "L": dict(lebar_dada=53, panjang=72, lebar_bahu=47, panjang_lengan=23, lebar_lengan=20.5),
    "XL": dict(lebar_dada=56, panjang=74, lebar_bahu=49, panjang_lengan=24, lebar_lengan=21.5),
    "XXL": dict(lebar_dada=59, panjang=76, lebar_bahu=51, panjang_lengan=25, lebar_lengan=22.5),
}
SIZES_SHORTS = {
    "M": dict(lebar_pinggang=40, lebar_pinggul=51, panjang=48, pesak=29, lebar_paha=31, lebar_bawah=27),
    "L": dict(lebar_pinggang=43, lebar_pinggul=54, panjang=50, pesak=30, lebar_paha=33, lebar_bawah=28),
    "XL": dict(lebar_pinggang=46, lebar_pinggul=57, panjang=52, pesak=31, lebar_paha=35, lebar_bawah=29.5),
    "XXL": dict(lebar_pinggang=50, lebar_pinggul=61, panjang=53, pesak=32, lebar_paha=37, lebar_bawah=31),
}


def tshirt(sizes: dict, fabric: str = "kaos", fine: float = 0.010, open_front: bool = False, sleeves: bool = True, collar: float = 0) -> Garment:
    """Everything worn on the upper body: T-shirt, long sleeves, shirt, jacket, vest. `sizes` in centimetres, measured on
    the garment lying flat: lebar_dada (armpit to armpit), panjang (highest point of the shoulder to the hem), lebar_bahu
    (seam to seam), panjang_lengan (shoulder seam to hem), lebar_lengan (upper arm). Optional: lebar_bawah, lebar_kerah,
    turun_kerah, dalam_ketiak (straight down the armhole), bukaan_lengan. `open_front`: a jacket that hangs open;
    `collar`: height of a standing collar in centimetres."""
    c = {k: v / 100 for k, v in sizes.items()}
    half, tall, shoulder = c["lebar_dada"] / 2, c["panjang"], c["lebar_bahu"] / 2
    hem = c.get("lebar_bawah", c["lebar_dada"]) / 2
    neck, drop = c.get("lebar_kerah", 0.17 + 0.05 * (c["lebar_dada"] - 0.5)) / 2, c.get("turun_kerah", 0.095)
    slope = 0.38 * (shoulder - neck)
    arm = c.get("lebar_lengan", 0.38 * c["lebar_dada"])
    pit = tall - slope - c.get("dalam_ketiak", max(0.44 * c["lebar_dada"], 1.12 * arm))     # the armhole, straight down
    opening = c.get("bukaan_lengan", 0.88 * arm)
    line = lambda *p: np.array(p, float)
    other = lambda p: (p * [-1, 1])[::-1]

    def body(name, drop):
        hole = _curve((half, pit), (shoulder - 0.012, pit + 0.005), (shoulder - 0.022, pit + 0.45 * (tall - slope - pit)), (shoulder, tall - slope))
        ring = _curve((neck, tall), (0.92 * neck, tall - 0.95 * drop), (0.45 * neck, tall - drop), (0, tall - drop))
        side, top = line((hem, 0), (half, pit)), line((shoulder, tall - slope), (neck, tall))
        return Piece(name, dict(hem=line((-hem, 0), (hem, 0)), side_l=side, hole_l=hole, top_l=top, collar=np.vstack([ring, other(ring)[1:]]),
                                top_r=other(top), hole_r=other(hole), side_r=other(side)))

    front, back = body("depan", drop), body("belakang", 0.022)
    around = _length(front.edges["hole_l"]) + _length(back.edges["hole_l"])
    fronts, front_of = [front], {"l": "depan", "r": "depan"}
    if open_front:                      # two halves, each with its own edge along the zip
        ring = front.edges["collar"][: len(front.edges["collar"]) // 2 + 1]
        left = Piece("depan_l", dict(hem=line((0.004, 0), (hem, 0)), side_l=front.edges["side_l"], hole_l=front.edges["hole_l"], top_l=front.edges["top_l"],
                                     collar=np.vstack([ring[:-1], line((0.004, tall - drop))]), zip=line((0.004, tall - drop), (0.004, 0))))
        turned = {k.replace("_l", "_r"): other(v) for k, v in reversed(list(left.edges.items()))}
        fronts, front_of = [left, Piece("depan_r", turned)], {"l": "depan_l", "r": "depan_r"}
    wide, long = arm, c.get("panjang_lengan", 0)

    def cap(high):                      # the round top of a sleeve, from the back of the armpit to the front
        one = _curve((-wide, long - high), (-0.62 * wide, long - high), (-0.50 * wide, long), (0, long))
        return np.vstack([one, (one * [-1, 1])[::-1][1:]])
    low, high = 0.01, 0.20
    for _ in range(40):                 # as high as it takes to fit the armhole
        middle = (low + high) / 2
        low, high = (middle, high) if _length(cap(middle)) < around else (low, middle)
    top = min((low + high) / 2, 0.8 * long)
    round_top = cap(top)
    split = np.searchsorted(np.r_[0, np.cumsum(np.linalg.norm(np.diff(round_top, axis=0), axis=1))], _length(round_top) * _length(back.edges["hole_l"]) / around)
    tubes = []
    for side in "lr":
        tubes.append(Piece(f"lengan_{side}", dict(
            hem=np.array([(-opening, 0), (opening, 0)]), under_front=np.array([(opening, 0), (wide, long - top)]),
            cap_front=round_top[split:][::-1], cap_back=round_top[: split + 1][::-1], under_back=np.array([(-wide, long - top), (-opening, 0)]))))
    # On the left of the user the back lies at negative x of the sleeve; on the right the piece is turned over.
    r = tubes[1]
    turn = lambda p: (p * [-1, 1])[::-1]
    r.edges = dict(hem=turn(r.edges["hem"]), under_back=turn(r.edges["under_back"]), cap_back=turn(r.edges["cap_back"]), cap_front=turn(r.edges["cap_front"]), under_front=turn(r.edges["under_front"]))
    seams = [((front_of[s], f"{e}_{s}"), ("belakang", f"{e}_{s}"), False) for e in ("side", "top") for s in "lr"]
    for s in "lr" if sleeves else "":
        # The hole runs from armpit to shoulder on the left and back down on the right.
        up_hole, up_cap = s == "l", s == "r"
        seams.append(((front_of[s], f"hole_{s}"), (f"lengan_{s}", "cap_front"), up_hole != (not up_cap)))
        seams.append((("belakang", f"hole_{s}"), (f"lengan_{s}", "cap_back"), up_hole != up_cap))
        seams.append(((f"lengan_{s}", "under_front"), (f"lengan_{s}", "under_back"), True))
    pieces = [*fronts, back, *(tubes if sleeves else [])]
    if collar:                          # strips that stand on the neckline
        high, strips = collar / 100, []
        for piece in [*fronts, back]:
            wide_ = _length(piece.edges["collar"]) / 2
            strips.append(Piece(piece.name.replace("depan", "kerahdepan").replace("belakang", "kerahbelakang"), dict(
                low=line((-wide_, 0), (wide_, 0)), end_l=line((wide_, 0), (wide_, high)), top=line((wide_, high), (-wide_, high)), end_r=line((-wide_, high), (-wide_, 0)))))
            seams.append(((strips[-1].name, "low"), (piece.name, "collar"), True))
        behind = strips[-1].name
        for s in "lr":
            seams.append(((strips[0 if s == "l" or not open_front else 1].name, f"end_{s}"), (behind, f"end_{s}"), False))
        pieces += strips
    flat, faces, owner, sewn, where = _sew(pieces, seams, fine)
    near = np.full(len(flat), 9.0)
    for k, piece in enumerate(pieces):
        mine = owner == k
        if "collar" in piece.edges:
            near[mine] = cKDTree(flat[where[(piece.name, "collar")]]).query(flat[mine])[0]
        elif piece.name.startswith("kerah"):
            near[mine] = 0
    stiff = np.where((near[faces] < 0.019).all(1), 4.0, 1.0)
    hems = {f"bawah_{p.name}": where[(p.name, "hem")] for p in [*fronts, back]}
    for p in [*fronts, back]:
        if collar:
            hems[f"atas_{p.name}"] = where[(p.name.replace("depan", "kerahdepan").replace("belakang", "kerahbelakang"), "top")]
        else:
            hems[f"kerah_{p.name}"] = where[(p.name, "collar")]
    if open_front:
        hems |= {f"buka_{p.name}": where[(p.name, "zip")] for p in fronts}
    for s in "lr":
        if sleeves:
            hems[f"lengan_{s}"] = where[(f"lengan_{s}", "hem")]
        else:
            hems |= {f"lubang_{n}_{s}": where[(n, f"hole_{s}")] for n in (front_of[s], "belakang")}
    return Garment(np.zeros((sewn.max() + 1, 3)), sewn[faces], faces, flat, owner, sewn, [p.name for p in pieces], FABRICS[fabric], dict(sizes), stiff, hems, edges=where)


def trousers(sizes: dict, fabric: str = "chino", fine: float = 0.011) -> Garment:
    """`sizes` in centimetres, lying flat: lebar_pinggang, lebar_pinggul, panjang (waist to hem along the outside), pesak
    (waist to crotch), lebar_paha (at the crotch), lebar_bawah (hem). Short or long, that is only `panjang`."""
    c = {k: v / 100 for k, v in sizes.items()}
    tall, rise = c["panjang"], c["pesak"]
    waist, hip, thigh, hem = c["lebar_pinggang"] / 2, c["lebar_pinggul"] / 2, c["lebar_paha"], c["lebar_bawah"]
    crotch = tall - rise                                        # height above the hem
    extra = max(thigh * 2 - hip * 2, 0.06)                      # what the crotch needs between front and back
    knee = 0.55 * crotch if tall > 0.75 else None

    def leg(name, side, share, raise_, drop):
        """Half of the front or back. x = 0 is the middle of the body, x grows to the outside."""
        inner = -extra * share
        wide = (thigh * 2) * (0.47 if share < 0.5 else 0.53)
        out_thigh = inner + wide
        half = hem * (0.96 if share < 0.5 else 1.04)
        centre = (inner + out_thigh) / 2
        outside = [(centre + half / 2, 0)] + ([(centre + half / 2 + 0.3 * (wide - half) / 2, knee)] if knee else []) + [(out_thigh, crotch), (hip + 0.004, crotch + 0.42 * rise)]
        outside = np.array(outside + [(waist + 0.35 * (hip - waist), crotch + 0.78 * rise), (waist, tall)])
        smooth = np.column_stack([np.interp(np.linspace(0, tall, 60), outside[:, 1], outside[:, 0]), np.linspace(0, tall, 60)])
        top = np.array([(waist, tall), (0, tall + raise_)])
        middle = _curve((0, tall + raise_), (0, crotch + 0.55 * rise), (0, crotch + drop), (0.35 * inner, crotch), (inner, crotch))
        inside = np.array([(inner, crotch)] + ([(centre - half / 2 - 0.3 * (wide - half) / 2, knee)] if knee else []) + [(centre - half / 2, 0)])
        low = np.array([(centre - half / 2, 0), (centre + half / 2, 0)])
        edges = dict(low=low, outside=smooth, top=top, middle=middle, inside=inside)
        if side == "r":                 # turned over
            edges = {k: (v * [-1, 1])[::-1] for k, v in reversed(list(edges.items()))}
        return Piece(f"{name}_{side}", edges)

    pieces = [leg("depan", s, 0.34, -0.012, 0.01) for s in "lr"] + [leg("belakang", s, 0.66, 0.022, 0.0) for s in "lr"]
    seams = []
    for s in "lr":
        seams += [((f"depan_{s}", "outside"), (f"belakang_{s}", "outside"), False), ((f"depan_{s}", "inside"), (f"belakang_{s}", "inside"), False)]
    seams += [(("depan_l", "middle"), ("depan_r", "middle"), True), (("belakang_l", "middle"), ("belakang_r", "middle"), True)]
    flat, faces, owner, sewn, where = _sew(pieces, seams, fine)
    names = [p.name for p in pieces]
    away = np.full(len(flat), 9.0)
    for k, n in enumerate(names):
        mine = owner == k
        away[mine] = cKDTree(flat[where[(n, "top")]]).query(flat[mine])[0]
    stiff = np.where((away[faces] < 0.036).all(1), 5.0, 1.0)
    hems = {n: where[(n, "low")] for n in names} | {f"pinggang_{n}": where[(n, "top")] for n in names}
    return Garment(np.zeros((sewn.max() + 1, 3)), sewn[faces], faces, flat, owner, sewn, names, FABRICS[fabric], dict(sizes), stiff, hems,
                   hold=np.unique(sewn[away < 0.036]), edges=where)


# ---------------------------------------------------------------- putting it on

class _Hull:
    """How far the skin reaches in every direction, per height, as if a string were tied around it."""

    def __init__(self, skin: np.ndarray, low: float, high: float, band: float = 0.018):
        from scipy.spatial import ConvexHull
        self.high = np.linspace(low, high, 48)
        self.angle = np.linspace(-np.pi, np.pi, 73)
        middle, reach = [], []
        for y in self.high:
            p = skin[np.abs(skin[:, 1] - y) < band][:, [0, 2]]
            if len(p) < 12:
                middle.append([np.nan] * 2)
                reach.append([np.nan] * 73)
                continue
            c = (p.min(0) + p.max(0)) / 2
            hull = ConvexHull(p - c)
            way = np.column_stack([np.sin(self.angle), np.cos(self.angle)])         # 0 is the front, positive to the left
            along = way @ hull.equations[:, :2].T
            far = np.where(along > 1e-6, -hull.equations[:, 2] / np.maximum(along, 1e-6), np.inf).min(1)
            middle.append(c)
            reach.append(far)
        fill = lambda t: np.column_stack([np.interp(self.high, self.high[~np.isnan(t[:, k])], t[~np.isnan(t[:, k]), k]) for k in range(t.shape[1])])
        self.middle, self.reach = fill(np.array(middle)), fill(np.array(reach))

    def turn(self, y: np.ndarray, share: np.ndarray, behind: bool) -> np.ndarray:
        """The angle at which `share` (-1 right side, 0, 1 left side) of the front or back is used up, measured along the
        skin: so nothing starts out stretched over a belly and folded at the sides."""
        from scipy.ndimage import map_coordinates
        side = np.linspace(-np.pi / 2, np.pi / 2, 61)
        angle = np.pi - side if behind else side
        row = np.repeat(np.arange(48.0), 61)
        spots = self.at(self.high[row.astype(int)], np.tile(angle, 48), 0.0)[:, [0, 2]].reshape(48, 61, 2)
        way = np.cumsum(np.pad(np.linalg.norm(np.diff(spots, axis=1), axis=2), ((0, 0), (1, 0))), axis=1)
        way = 2 * way / way[:, -1:] - 1
        even = np.array([np.interp(np.linspace(-1, 1, 61), w, side) for w in way])
        result = map_coordinates(even, [np.interp(y, self.high, np.arange(48)), (np.clip(share, -1, 1) + 1) * 30], order=1, mode="nearest")
        return np.pi - result if behind else result

    def down(self, top: float, way: np.ndarray, angle: np.ndarray) -> np.ndarray:
        """The height one reaches after going `way` metres down along the skin, starting at the height `top`."""
        from scipy.ndimage import gaussian_filter1d, map_coordinates
        slope = np.gradient(gaussian_filter1d(self.reach, 1.0, axis=0), self.high, axis=0)
        step = np.sqrt(1 + np.minimum(slope ** 2, 1)) * (self.high[1] - self.high[0])
        long = np.cumsum(step[::-1], axis=0)
        long -= np.array([np.interp(self.high[-1] - top, self.high[-1] - self.high[::-1], long[:, k]) for k in range(73)])
        even = np.linspace(0, float(way.max()) + 0.01, 80)
        table = np.array([np.interp(even, long[:, k], self.high[::-1]) for k in range(73)]).T
        angle = (angle + np.pi) % (2 * np.pi) - np.pi
        return map_coordinates(table, [np.clip(way, 0, None) / even[-1] * 79, (angle + np.pi) / (2 * np.pi) * 72], order=1, mode="nearest")

    def at(self, y: np.ndarray, angle: np.ndarray, room) -> np.ndarray:
        from scipy.ndimage import map_coordinates
        angle = (angle + np.pi) % (2 * np.pi) - np.pi
        row = np.interp(y, self.high, np.arange(48))
        far = map_coordinates(self.reach, [row, (angle + np.pi) / (2 * np.pi) * 72], order=1, mode="nearest") + room
        c = np.column_stack([np.interp(y, self.high, self.middle[:, k]) for k in range(2)])
        return np.column_stack([c[:, 0] + np.sin(angle) * far, y, c[:, 1] + np.cos(angle) * far])


def put_on_shirt(g: Garment, who: "Wearer", room: float = 0.015) -> None:
    """Wraps the pieces loosely around somebody with the arms a little away from the body."""
    skin, arm, joints = who.poses[0], who.share["arm_l"] + who.share["arm_r"], who.joints
    trunk = skin[arm < 0.5]
    neck = joints["c_neck"]
    trunk_pieces = np.isin(g.piece, [k for k, n in enumerate(g.names) if n.startswith(("depan", "belakang"))])
    tall = g.flat[trunk_pieces, 1].max()
    near = trunk[(np.abs(trunk[:, 0]) > 0.075) & (np.abs(trunk[:, 0]) < 0.095) & (trunk[:, 1] < neck[1] + 0.06)]
    top = near[:, 1].max() + 0.012                              # the shoulder next to the neck
    high = np.linspace(top - tall - 0.05, top + 0.02, 40)
    hull = _Hull(trunk[trunk[:, 1] < top - 0.02], high[0], high[-1])
    place = np.zeros((len(g.flat), 3))
    for number, name in enumerate(g.names):
        mine = g.piece == number
        p = g.flat[mine]
        if name.startswith("kerah"):
            continue                                            # at the end: it stands on the neckline
        if name.startswith(("depan", "belakang")):
            y = p[:, 1] + top - tall
            sign = 1 if name.startswith("depan") else -1
            half = np.interp(y, high, [np.abs(g.flat[(g.piece == number) & (np.abs(g.flat[:, 1] - (h - top + tall)) < 0.03), 0]).max(initial=0.05) for h in high])
            share, start = p[:, 0] / half, top - 0.24           # below the armpits: along the skin, not straight down
            turn = hull.turn(y, share, sign < 0)
            low = np.where(y < start, hull.down(start, start - y, turn), y)
            round_ = hull.at(low, hull.turn(low, share, sign < 0), room)
            close = np.clip((top - y) / 0.12, 0, 1) ** 0.5      # at the shoulders front and back meet
            upper = np.clip((y - (top - 0.24)) / 0.10, 0, 1)    # above the armpits the pieces hang flat in front and behind
            ahead = hull.at(y, np.full(len(y), 0.0 if sign > 0 else np.pi), room)[:, 2]
            flat = np.column_stack([p[:, 0], y, ahead * close + neck[2] * 0.4 * (1 - close)])
            place[mine] = round_ * (1 - upper[:, None]) + flat * upper[:, None]
        else:
            side = name[-1]
            a, b, e = (joints[f"{side}_{n}"] for n in ("uparm", "lowarm", "wrist"))
            near = skin[who.share[f"arm_{side}"] > 0.5]
            place[mine] = _tube(p, a, b, e, near, 0.005 + 0.8 * max(0, g.sizes["lebar_bahu"] / 200 - abs(a[0])), 1 if side == "l" else -1)
    for number, name in enumerate(g.names):
        if name.startswith("kerah"):                            # every point above the spot of the neckline it is sewn to
            mine = np.flatnonzero(g.piece == number)
            p = g.flat[mine]
            low = mine[p[:, 1] < 1e-6]
            low = low[np.argsort(g.flat[low, 0])]
            count = np.bincount(g.sewn[trunk_pieces], minlength=g.sewn.max() + 1)
            at = np.column_stack([np.bincount(g.sewn[trunk_pieces], place[trunk_pieces, k], minlength=g.sewn.max() + 1) for k in range(3)])[g.sewn[low]] / np.maximum(count[g.sewn[low]], 1)[:, None]
            place[mine] = np.column_stack([np.interp(p[:, 0], g.flat[low, 0], at[:, k]) for k in range(3)])
            place[mine] += p[:, 1:] * np.array([[0, 1.0, 0]]) + 0.004 * np.array([0, 1.0, 0])
    _settle(g, place)


def _tube(p: np.ndarray, a, b, e, arm: np.ndarray, late: float, sign: int) -> np.ndarray:
    """A sleeve around an arm that goes from `a` over the elbow `b` to the wrist `e`: its middle and width follow the arm."""
    first, whole = np.linalg.norm(b - a), np.linalg.norm(b - a) + np.linalg.norm(e - b)
    ways = [(b - a) / first, (e - b) / np.linalg.norm(e - b)]
    frames = []
    for way in ways:
        ahead = np.array([0, 0, 1.0]) - way * way[2]
        ahead /= np.linalg.norm(ahead)
        up = np.cross(ahead, way)
        frames.append((up * np.sign(up[1]), ahead))
    rows = np.linspace(0.03, whole - 0.01, 28)
    centre, wide = [], []
    for r in rows:
        k = int(r > first)
        start, d = (a, r) if k == 0 else (b, r - first)
        along = (arm - start) @ ways[k]
        off = arm[np.abs(along - d) < 0.025] - start
        off = off[np.linalg.norm(off - ((off @ ways[k])[:, None] * ways[k]), axis=1) < 0.12]
        u, f = off @ frames[k][0], off @ frames[k][1]
        middle = np.array([(u.max() + u.min()) / 2, (f.max() + f.min()) / 2]) if len(off) > 5 else centre[-1]
        centre.append(middle)
        wide.append(np.hypot(u - middle[0], f - middle[1]).max() + 0.006 if len(off) > 5 else wide[-1])
    centre, wide = np.array(centre), np.array(wide)
    long = p[:, 1].max()
    half = np.interp(p[:, 1], [0, long], [np.abs(p[p[:, 1] < 0.02, 0]).max(), np.abs(p[:, 0]).max()])
    turn = np.clip(p[:, 0] / half, -1, 1) * np.pi * sign
    down = long - p[:, 1] + late
    bend = np.clip((down - first + 0.03) / 0.06, 0, 1)[:, None]                 # around the elbow both directions mix
    at = np.where(down < first, 0, 1)[:, None]
    spot = np.where(at == 0, a + down[:, None] * ways[0], b + (down - first)[:, None] * ways[1])
    up, ahead = (frames[0][k] * (1 - bend) + frames[1][k] * bend for k in range(2))
    radius = np.interp(down, rows, wide)
    return spot + (np.interp(down, rows, centre[:, 0]) + radius * np.cos(turn))[:, None] * up + (np.interp(down, rows, centre[:, 1]) + radius * np.sin(turn))[:, None] * ahead


def put_on_trousers(g: Garment, who: "Wearer", room: float = 0.012) -> None:
    """The waistband starts where its rise puts it, but not above the belly: there trousers do not hold."""
    skin, arm, joints = who.poses[0], who.share["arm_l"] + who.share["arm_r"], who.joints
    waist = joints["root"][1] + min(g.sizes["pesak"] / 100 - 0.115, 0.13)
    trunk = skin[arm < 0.5]
    tall = g.flat[:, 1].max() - 0.01
    low = waist - tall
    crotch = 0.5 * (joints["l_upleg"][1] + joints["r_upleg"][1]) - 0.085
    high = np.linspace(low - 0.03, waist + 0.05, 40)
    hips_, left, right = (_Hull(q, high[0], high[-1]) for q in (trunk, trunk[trunk[:, 0] > 0], trunk[trunk[:, 0] < 0]))
    place = np.zeros((len(g.flat), 3))
    for number, name in enumerate(g.names):
        mine = g.piece == number
        p, side = g.flat[mine], name[-1]
        sign = 1 if side == "l" else -1
        y = p[:, 1] + low
        x = p[:, 0] * sign                                      # to the outside
        rows = np.linspace(p[:, 1].min(), p[:, 1].max(), 60)
        ends = np.array([[q.min(), q.max()] if len(q := x[np.abs(p[:, 1] - r) < 0.012]) else [np.nan, np.nan] for r in rows])
        good = ~np.isnan(ends[:, 0])
        share = (x - np.interp(p[:, 1], rows[good], ends[good, 0])) / np.interp(p[:, 1], rows[good], np.ptp(ends[good], axis=1))      # 0 inside, 1 outside
        face = 1 if name.startswith("depan") else -1
        turn = np.clip(share, 0, 1) * np.pi / 2
        hips = hips_.at(y, sign * (turn if face > 0 else np.pi - turn), room)
        turn = np.clip(share, 0, 1) * np.pi - np.pi / 2         # from the inside of the leg over the front to the outside
        leg = (left if side == "l" else right).at(y, sign * (turn if face > 0 else np.pi - turn), room)
        t = np.clip((y - crotch + 0.01) / 0.07, 0, 1)[:, None]
        place[mine] = leg * (1 - t) + hips * t
    _settle(g, place)


def _settle(g: Garment, place: np.ndarray) -> None:
    count = np.bincount(g.sewn)
    g.points = np.column_stack([np.bincount(g.sewn, place[:, k]) / count for k in range(3)])


# ---------------------------------------------------------------- gravity

class Shape:
    """Something that cloth cannot go through: skin, or a garment underneath. It may move from one pose to another.
    `rules`: pairs (points of the cloth, points of this shape) that can touch. A left trouser leg never meets the right
    thigh; without that knowledge it can end up on the wrong side of it."""

    def __init__(self, faces: np.ndarray, poses: list[np.ndarray], rules: list | None = None):
        self.faces, self.poses, self.rules = faces, poses, rules
        self.at(0.0)

    def at(self, time: float) -> None:
        """`time` 0...1 through the poses."""
        import head_scan
        k = min(int(time * (len(self.poses) - 1)), max(len(self.poses) - 2, 0))
        t = time * (len(self.poses) - 1) - k if len(self.poses) > 1 else 0.0
        last = getattr(self, "points", None)
        points = self.poses[k] * (1 - t) + self.poses[min(k + 1, len(self.poses) - 1)] * t
        if last is not None and np.array_equal(last, points):
            self.moved[:] = 0
            return
        self.points = points
        self.moved = np.zeros_like(points) if last is None else points - last
        self.normals = head_scan._normals(points, self.faces)
        self.parts = []
        for cloth, mine in self.rules or [(None, np.ones(len(points), bool))]:
            mine = np.flatnonzero(mine)
            self.parts.append((cloth, mine, cKDTree(points[mine])))

    def meet(self, points: np.ndarray, room: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """How far every point has to move out, which way, and how the skin below it moves."""
        lack, way, along = np.zeros(len(points)), np.zeros_like(points), np.zeros_like(points)
        for cloth, mine, tree in self.parts:
            some = np.arange(len(points)) if cloth is None else np.flatnonzero(cloth)
            p = points[some]
            far, near = tree.query(p, k=3, workers=-1)
            near = mine[near]
            share = 1 / np.maximum(far, 1e-4) ** 2
            share /= share.sum(1, keepdims=True)
            out = np.einsum("nk,nkx->nx", share, self.normals[near])
            out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
            away = np.einsum("nk,nkx,nkx->n", share, p[:, None] - self.points[near], self.normals[near])
            short = np.where(far[:, 0] < 0.12, np.clip(room - away, 0, 0.12), 0)
            more = short > lack[some]
            lack[some[more]], way[some[more]] = short[more], out[more]
            along[some[more]] = np.einsum("nk,nkx->nx", share, self.moved[near])[more]
        return lack, way, along


class Between:
    """The wall between two legs: each trouser leg stays on its own side. It stands where the legs of the body leave room."""

    def __init__(self, left: np.ndarray, right: np.ndarray, poses: list[np.ndarray], legs: tuple[np.ndarray, np.ndarray], crotch: float):
        self.left, self.right, self.poses, self.legs, self.crotch = left, right, poses, legs, crotch
        self.at(0.0)

    def at(self, time: float) -> None:
        k = min(int(time * (len(self.poses) - 1)), max(len(self.poses) - 2, 0))
        t = time * (len(self.poses) - 1) - k if len(self.poses) > 1 else 0.0
        points = self.poses[k] * (1 - t) + self.poses[min(k + 1, len(self.poses) - 1)] * t
        self.high = np.linspace(0.02, self.crotch, 24)
        a, b = points[self.legs[0]], points[self.legs[1]]
        middle = np.full(24, np.nan)
        for i, y in enumerate(self.high):
            one, two = a[np.abs(a[:, 1] - y) < 0.03, 0], b[np.abs(b[:, 1] - y) < 0.03, 0]
            if len(one) and len(two):
                middle[i] = (one.min() + two.max()) / 2
        good = ~np.isnan(middle)
        self.middle = np.interp(self.high, self.high[good], middle[good])

    def meet(self, points: np.ndarray, room: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        wall = np.interp(points[:, 1], self.high, self.middle)
        low = points[:, 1] < self.crotch - 0.01
        lack = np.where(self.left & ~self.right & low, wall + 0.002 - points[:, 0], 0) + np.where(self.right & ~self.left & low, points[:, 0] - wall + 0.002, 0)
        way = np.zeros_like(points)
        way[:, 0] = np.where(self.left, 1.0, -1.0)
        return np.clip(lack, 0, 0.12), way, np.zeros_like(points)


@dataclass
class Wearer:
    """The body as the cloth meets it."""
    faces: np.ndarray
    poses: list[np.ndarray]             # from arms wide to the pose of the avatar
    joints: dict                        # name -> place in the first pose
    share: dict                         # "arm_l", "arm_r", "leg_l", "leg_r" -> how much a point belongs to it


def wearer(model, person, pose, steps: int = 9) -> Wearer:
    import body
    data = np.load(f"{model.folder}/lod1.npz")
    index, weight, bone = data["skin_indices"], data["skin_weights"], body.bones(model)
    poses, joints = [], None
    for t in np.linspace(0, 1, steps):
        points, at = body.build(model, person, person.stand * (1 - t) + pose * t)
        poses.append(points)
        joints = joints or dict(zip(bone, at))
    arm, leg = ("uparm", "lowarm", "wrist", "thumb", "index", "middle", "ring", "pinky"), ("upleg", "lowleg", "foot", "ball", "talocrural", "subtalar")
    share = {f"{name}_{s}": (weight * np.isin(index, [k for k, n in enumerate(bone) if n.startswith(s) and any(p in n for p in parts)])).sum(1)
             for name, parts in (("arm", arm), ("leg", leg)) for s in "lr"}
    return Wearer(model.faces.numpy(), poses, joints, share)


def skin_of(g: Garment, who: Wearer) -> list:
    """What this garment meets on the body."""
    arms = who.share["arm_l"] + who.share["arm_r"]
    x = who.poses[0][:, 0]
    if g.is_top:
        trunk = g.on("depan", "belakang", "kerahdepan", "kerahbelakang")
        rules = [(trunk, arms < 0.95)]
        for s in "lr" if "lengan_l" in g.names else "":
            rules.append((g.on(f"lengan_{s}") & ~trunk, who.share[f"arm_{s}"] > 0.02))
        return [Shape(who.faces, who.poses, rules)]
    sides = {s: g.on(f"depan_{s}", f"belakang_{s}") for s in "lr"}
    half = {"l": x > -0.012, "r": x < 0.012}
    other = {"l": "r", "r": "l"}
    rules = [(sides[s], (arms < 0.2) & half[s] & (who.share[f"leg_{other[s]}"] < 0.6)) for s in "lr"]
    crotch = float(0.5 * (who.joints["l_upleg"][1] + who.joints["r_upleg"][1]) - 0.085)
    legs = tuple(who.share[f"leg_{s}"] > 0.9 for s in "lr")
    return [Shape(who.faces, who.poses, rules), Between(sides["l"], sides["r"], who.poses, legs, crotch)]


CONTACT = 2500.0                        # N per metre: how hard the body pushes back


def _short(move: np.ndarray, most: float = 0.012) -> np.ndarray:
    """Never so far in one go that cloth jumps through an arm."""
    return move * np.minimum(1, most / np.maximum(np.linalg.norm(move, axis=1, keepdims=True), 1e-9))


def drape(g: Garment, shapes: list[Shape], seconds: float = 3.0, moving: float = 0.45, rate: int = 60, rounds: int = 9, say=print) -> np.ndarray:
    """Lets the garment fall. During the first `moving` part of the time the body goes to its pose. Returns the points and
    keeps the pull in the fabric in `g.pull` (1 = as cut, 1.05 = stretched by 5 %), per triangle: across and along."""
    f, flat = g.faces, g.flat[g.corner]
    n, m = len(g.points), len(f)
    edge = np.stack([flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]], 2)
    area = np.abs(np.linalg.det(edge)) / 2
    good = area > 1e-8
    f, edge, area, stiff = f[good], edge[good], area[good], g.stiff[good]
    m = len(f)
    inverse = np.linalg.inv(edge)                               # F = [x1 - x0, x2 - x0] inverse
    rows = np.repeat(np.arange(2 * m), 3)
    columns = np.repeat(f, 2, axis=0).ravel()
    grow = np.stack([-(inverse[:, 0, :] + inverse[:, 1, :]), inverse[:, 0, :], inverse[:, 1, :]], 2)       # (m, 2, 3)
    G = sp.csr_matrix((grow.ravel(), (rows, columns)), (2 * m, n))
    pull = np.repeat(g.fabric.stretch * stiff * area, 2)
    mass = np.zeros(n)
    np.add.at(mass, f.ravel(), np.repeat(area / 3 * g.fabric.weight, 3))
    # Folding: the squared curvature of the surface, which is constant for cloth that does not stretch.
    corner = [flat[good][:, k] for k in range(3)]
    links = sp.csr_matrix((n, n))
    for k in range(3):
        a, b, c = corner[k], corner[(k + 1) % 3], corner[(k + 2) % 3]
        u, v = b - a, c - a
        cot = np.clip((u * v).sum(1) / np.maximum(np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]), 1e-12), -3, 6) / 2
        i, j = f[:, (k + 1) % 3], f[:, (k + 2) % 3]
        links = links + sp.csr_matrix((np.r_[cot, cot, -cot, -cot], (np.r_[i, j, i, j], np.r_[i, j, j, i])), (n, n))
    size = mass / g.fabric.weight
    rim = np.unique(np.concatenate([g.sewn[h] for h in g.hems.values()]))
    inside = np.ones(n)
    inside[rim] = 0                                             # an open edge may curl as it likes
    pieces = sp.csr_matrix((np.ones(len(g.flat)), (g.sewn, g.piece)), (n, len(g.names))) > 0
    seam = np.asarray(pieces.sum(1)).ravel() > 1                # several layers and thread: a seam is stiffer
    fold = links.T @ sp.diags(inside * np.where(seam, 12.0, 1.0) / np.maximum(size, 1e-9)) @ links * g.fabric.bend
    step = 1 / rate
    g.path = []
    system = (sp.diags(mass / step ** 2 + 1e-9) + G.T @ sp.diags(pull) @ G + fold).tocsc()
    push = G.T @ sp.diags(pull)
    x, speed = g.points.copy(), np.zeros_like(g.points)
    gravity = np.array([0, -9.81, 0])
    room = g.fabric.thick / 2 + 0.0012
    for _ in range(12):
        for shape in shapes:
            lack, way, _ = shape.meet(x, room + 0.004)
            x = x + lack[:, None] * way
    steps = int(seconds * rate)
    held = np.zeros(n, bool)
    if g.hold is not None:
        held[g.hold] = True
    grip = np.where(held, 0.97, g.fabric.grip)
    for number in range(steps):
        t = number / steps
        while t >= 0.12 + moving * len(g.path) / 8 - 1e-9 and len(g.path) < 9:
            g.path.append(x.copy())
        for shape in shapes:
            shape.at(min(1.0, max(0.0, (t - 0.12) / moving)))
        weight = min(1.0, 0.15 + t / 0.12)                      # first the seams find their place
        start = x.copy()
        goal = x + step * speed + step ** 2 * weight * gravity
        x = _short(goal - x) + x
        # Where cloth lies on the body, the body pushes back, inside the same equations: also a garment that is far too
        # tight stays outside. Along the skin it can slide, but not freely.
        near, carried, out = np.zeros(n, bool), np.zeros((n, 3)), np.zeros((n, 3))
        for shape in shapes:
            lack, way, along = shape.meet(x, room + 0.0025)
            near |= lack > 0
            carried[lack > 0] = along[lack > 0]
            out[lack > 0] = way[lack > 0]
            x = x + np.maximum(lack - 0.0025, 0)[:, None] * way
        easy = 1.0 if t < 0.12 else 0.12 if t < 0.8 else 1.0       # while dressing one also shakes it into place
        press = np.where(near, CONTACT * (0.25 + grip) * np.where(held, 1.0, easy), 0.0)
        solver = splu(system + sp.diags(press).tocsc())
        held_at = start + carried
        # Along the skin it stays where it lay, until something pulls; away from the skin it is free.
        lies = lambda x, much: np.where(near[:, None], x - much * ((x - held_at) - ((x - held_at) * out).sum(1, keepdims=True) * out), x)
        x = lies(x, 1.0)
        stay = (np.where(held, 0.02 + 0.4 * min(1, max(0, t - 0.25) / 0.25), 0.10 * grip) if t > 0.12 else np.where(held, 0.02, 0.0))[:, None]
        for k in range(rounds if number > 3 else 40):
            F = (G @ x).reshape(m, 2, 3)
            # The nearest unstretched state: turn away the pull (2 x 2, in closed form).
            aa, bb, ab = (F[:, 0] ** 2).sum(1) + 1e-3, (F[:, 1] ** 2).sum(1) + 1e-3, (F[:, 0] * F[:, 1]).sum(1)
            root = np.sqrt(np.maximum(aa * bb - ab ** 2, 1e-9))
            trace = np.sqrt(aa + bb + 2 * root)
            inv = 1 / (root * trace)
            p, q, r = (bb + root) * inv, (aa + root) * inv, -ab * inv
            P = np.stack([p[:, None] * F[:, 0] + r[:, None] * F[:, 1], r[:, None] * F[:, 0] + q[:, None] * F[:, 1]], 1)
            x = x + _short(solver.solve(mass[:, None] / step ** 2 * goal + push @ P.reshape(2 * m, 3) + press[:, None] * lies(x, stay)) - x, 0.004 if number < 4 else 0.012)
            for shape in shapes:
                lack, way, _ = shape.meet(x, room)
                x = x + lack[:, None] * way
        speed = (x - start) / step
        for shape in shapes:
            lack, way, along = shape.meet(x, room + 0.0008)
            touch = lack > 0
            slide = speed[touch] - along[touch] / step
            speed[touch] -= np.maximum((slide * way[touch]).sum(1, keepdims=True), 0) * way[touch]      # skin does not throw cloth away
        speed *= 0.0 if number < 4 else 0.7 if t < 0.12 else 0.985 if t < 0.75 else 0.93
        most = np.linalg.norm(speed, axis=1, keepdims=True)
        speed *= np.minimum(1, 2.0 / np.maximum(most, 1e-9))
        if number % 30 == 0 or number == steps - 1:
            say(f"{number / rate:4.1f} detik | gerak {np.median(np.linalg.norm(speed, axis=1)) * 100:5.1f} cm/detik")
    F = (G @ x).reshape(m, 2, 3)
    across, along = np.linalg.norm(F[:, 0], axis=1), np.linalg.norm(F[:, 1], axis=1)
    g.pull = np.ones((len(g.faces), 2))
    g.pull[good] = np.column_stack([across, along])
    g.path = (g.path + [x] * 9)[:8] + [x]
    g.points = x
    return x


def dressed(who: Wearer, *worn: Garment) -> Wearer:
    """The body with clothes on, as something worn on top of them feels it: a little thicker, without their folds, because
    what lies on top presses those flat."""
    import head_scan
    links, poses = head_scan._neighbours(who.faces, len(who.poses[0])), []
    limb = who.share["arm_l"] + who.share["arm_r"]
    for k, skin in enumerate(who.poses):
        normal, thick = head_scan._normals(skin, who.faces), np.zeros(len(skin))
        for g in worn:
            cloth = g.path[min(k, len(g.path) - 1)]
            far, near = cKDTree(cloth).query(skin, k=4)
            air = np.clip(((cloth[near] - skin[:, None]) * normal[:, None]).sum(2).mean(1), 0, 0.06)
            mine = (far[:, 0] < 0.07) & ((limb < 0.3) | g.on("lengan_l", "lengan_r")[near[:, 0]])
            thick = np.where(mine, np.maximum(thick, g.fabric.thick + 0.3 * air), thick)
        for _ in range(4):
            thick = 0.5 * thick + 0.5 * (links @ thick)
        poses.append(skin + thick[:, None] * normal)
    return Wearer(who.faces, poses, who.joints, who.share)


def tuck(g: Garment, over: Garment, away: float = 0.04) -> Garment:
    """The same garment, pressed in where `over` lies on it, and with a soft change below the hem of `over`."""
    import copy
    import head_scan
    trunk = over.on("depan", "belakang") if over.is_top else over.on(*over.names)
    outside = head_scan._normals(over.points, over.faces)[trunk]
    points = over.points[trunk]
    far, near = cKDTree(points).query(g.points)
    lack = ((g.points - points[near]) * outside[near]).sum(1) + g.fabric.thick + 0.005
    move = np.where(far < away, np.clip(lack, 0, away), 0)[:, None] * -outside[near]
    push, links = move.copy(), head_scan._neighbours(g.faces, len(g.points))
    fixed = np.linalg.norm(move, axis=1) > 0
    for _ in range(25):
        push = links @ push * 0.98
        push[fixed] = move[fixed]
    result = copy.copy(g)
    result.points = g.points + push
    return result


# ---------------------------------------------------------------- a finished surface

def finish(g: Garment, shapes: list[Shape], skin: tuple | None = None, lift: float = 0, folds: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A finer, thick surface to look at: outside, inside and the turned edges. Returns points, triangles and the point of
    the flat pieces for each, as places in the pattern (metres) with the piece as third number. `skin`: points and triangles of
    the skin that is drawn, which is finer than the one the cloth fell on; so no skin comes through a collar. `lift`: metres kept free for what is worn below."""
    import head_scan
    points, faces, corner = g.points.copy(), g.faces, g.corner
    links = head_scan._neighbours(faces, len(points))
    for _ in range(3):                                          # evens out the last trembling
        points = points + 0.5 * (links @ points - points)
        points = points - 0.52 * (links @ points - points)
    flat = np.column_stack([g.flat, g.piece])
    sewn = g.sewn
    for _ in range(folds):
        normal = head_scan._normals(points, faces)
        sides = np.sort(np.vstack([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]]), axis=1)
        sides, which = np.unique(sides, axis=0, return_inverse=True)
        which = which.reshape(3, -1).T + len(flat)
        ends = np.sort(sewn[sides], axis=1)
        pair, index = np.unique(ends, axis=0, return_inverse=True)
        a, b = pair.T
        d = points[b] - points[a]
        middle = (points[a] + points[b]) / 2 - ((d * normal[a]).sum(1, keepdims=True) * normal[a] - (d * normal[b]).sum(1, keepdims=True) * normal[b]) / 8
        sewn = np.r_[sewn, len(points) + index.ravel()]
        flat = np.vstack([flat, flat[sides].mean(1)])
        points = np.vstack([points, middle])
        c = corner
        corner = np.vstack([np.column_stack(t) for t in ((c[:, 0], which[:, 0], which[:, 2]), (which[:, 0], c[:, 1], which[:, 1]), (which[:, 2], which[:, 1], c[:, 2]), (which[:, 0], which[:, 1], which[:, 2]))])
        faces = sewn[corner]
    if skin is not None:
        same = cKDTree(shapes[0].points).query(skin[0])[1]
        shapes = [*shapes, Shape(skin[1], [skin[0]], [(cloth, mine[same]) for cloth, mine in shapes[0].rules])]
    for shape in shapes * 2:
        if not isinstance(shape, Shape):
            continue
        for cloth, mine in shape.rules:                         # the new points know where they lie from their pieces
            names = np.unique(g.piece[cloth[g.sewn]])
            some = np.zeros(len(points), bool)
            some[sewn[np.isin(flat[:, 2].round().astype(int), names)]] = True
            tree = cKDTree(shape.points[np.flatnonzero(mine)])
            far, near = tree.query(points[some], k=3)
            near = np.flatnonzero(mine)[near]
            share = 1 / np.maximum(far, 1e-4) ** 2
            share /= share.sum(1, keepdims=True)
            way = np.einsum("nk,nkx->nx", share, shape.normals[near])
            way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
            away = np.einsum("nk,nkx,nkx->n", share, points[some][:, None] - shape.points[near], shape.normals[near])
            points[some] += np.where(far[:, 0] < 0.05, np.clip(g.fabric.thick + 0.0015 + lift - away, 0, 0.02), 0)[:, None] * way
    normal = head_scan._normals(points, faces)
    inside = points - g.fabric.thick * normal
    count = len(flat)
    outer, inner = points[sewn], inside[sewn]
    side = np.vstack([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]])
    key = np.sort(sewn[side], axis=1)
    _, index, times = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    rim = side[times[index.ravel()] == 1]
    edge = np.vstack([np.column_stack([rim[:, 1], rim[:, 0], rim[:, 0] + count]), np.column_stack([rim[:, 1], rim[:, 0] + count, rim[:, 1] + count])])
    return np.vstack([outer, inner]), np.vstack([corner, corner[:, ::-1] + count, edge]), np.vstack([flat, flat])


def together(*surfaces: tuple) -> tuple[np.ndarray, np.ndarray]:
    """Several (points, triangles) as one, without the points nobody uses."""
    points, faces, start = [], [], 0
    for p, f in surfaces:
        used, index = np.unique(f, return_inverse=True)
        points.append(p[used])
        faces.append(index.reshape(-1, 3) + start)
        start += len(used)
    return np.vstack(points), np.vstack(faces)


def covered(points: np.ndarray, faces: np.ndarray, over: Garment, who: Wearer | None = None, edge: float = 0.025, near: float = 0.04) -> np.ndarray:
    """Which triangles are left to draw when `over` is worn on top. What nobody can see cannot poke through either.
    `who`: for skin; then a hand next to the hip is not covered by the shirt."""
    rim = over.points[np.unique(over.sewn[np.concatenate(list(over.hems.values()))])]
    inner = cKDTree(rim).query(over.points)[0] > edge           # not the last centimetres at a hem
    inner &= ~over.on("kerahdepan", "kerahbelakang")            # one looks into a collar from above
    pairs = [(np.ones(len(over.points), bool), np.ones(len(points), bool))]
    if who is not None:
        arm = (who.share["arm_l"] + who.share["arm_r"])[cKDTree(who.poses[-1]).query(points)[1]]
        sleeves = over.on("lengan_l", "lengan_r")
        pairs = [(sleeves, arm > 0.05), (~sleeves, arm < 0.9 if sleeves.any() else arm < 0.1)]
    hidden = np.zeros(len(points), bool)
    for cloth, mine in pairs:
        if cloth.any() and (cloth & inner).any():
            p = points[mine]
            all_, middle = cKDTree(over.points[cloth]).query(p)[0], cKDTree(over.points[cloth & inner]).query(p)[0]
            hidden[mine] |= (middle < near) & (middle < all_ + 0.004) & (cKDTree(rim).query(p)[0] > 0.8 * edge)
    return ~hidden[faces].all(1)


def scene(who: Wearer, skin: np.ndarray, faces: np.ndarray, sheet_body, neck: tuple, worn: list, small: bool = False) -> list:
    """Everything `studio.portrait` needs to draw somebody with clothes on. `skin`, `faces`: the fine skin of the body in the
    pose of the avatar; `neck`: what `body.reopen` returned and the skin of the head. `worn`: (garment, colour, look) or
    (garment, colour, look, photos), from the inside out. The last one ends up last. `small`: textures of half the size, for several garments at once."""
    import studio
    ready = studio.lean if small else (lambda parts: parts)
    collar, head = neck
    top = collar.posed[head.source]
    fine = together((skin, faces), (top, head.faces))
    parts, layers, base = [], [], who
    clothes = [w[0] for w in worn]
    for k, (g, colour, look, *photos) in enumerate(worn):
        shapes = skin_of(g, base)
        for shape in shapes:
            shape.at(1.0)
        flat = g
        for later in clothes[k + 1:]:
            flat = tuck(flat, later)                            # what is worn on top presses it in
        points, triangles, pattern = finish(flat, shapes, fine, lift=0.0035 * k)
        look_ = sheet(flat, pattern, triangles, points, colour, look, *photos)
        for later in clothes[k + 1:]:
            triangles = triangles[covered(points, triangles, later)]
        layers += ready([(points, triangles, look_, "fabric")])
        base = dressed(base, g)
    for surface, f, texture in ((top, head.faces, head), (skin, faces, sheet_body)):
        for g in clothes:
            f = f[covered(surface, f, g, who)]
        parts += ready([(surface, f, texture, "textured")])
    return parts + layers


# ---------------------------------------------------------------- how it fits

ROOMY = {                               # centimetres of room around the body: too tight below the first, loose above the last
    "kaos": dict(dada=(-2, 3, 14, 24), perut=(-3, 1, 14, 26), pinggul=(-3, 1, 14, 26)),
    "celana": dict(pinggang_celana=(-5, -1, 4, 9), pinggul=(-1, 3, 12, 22), paha=(-1, 3, 12, 22)),
}
WORDS = ("kesempitan", "ngepas ketat", "pas", "longgar", "kedodoran")


def fit(g: Garment, body_sizes: dict, who: Wearer) -> list[tuple]:
    """Per place: name, body, garment, room (cm) and a word for it."""
    c = g.sizes
    if "lebar_dada" in c:
        low = 2 * c.get("lebar_bawah", c["lebar_dada"])
        rows = [("dada", body_sizes["dada"], 2 * c["lebar_dada"]), ("perut", body_sizes["perut"], low), ("pinggul", body_sizes["pinggul"], low)]
        limits = ROOMY["kaos"]
    else:
        band = g.points[g.hold]
        skin = who.poses[-1][who.share["arm_l"] + who.share["arm_r"] < 0.3]
        from scipy.spatial import ConvexHull
        ring = skin[np.abs(skin[:, 1] - np.median(band[:, 1])) < 0.012][:, [0, 2]]
        rows = [("pinggang_celana", 100 * ConvexHull(ring).area, 2 * c["lebar_pinggang"]), ("pinggul", body_sizes["pinggul"], 2 * c["lebar_pinggul"]), ("paha", body_sizes["paha"], 2 * c["lebar_paha"])]
        limits = ROOMY["celana"]
    return [(name, float(b), float(k), float(k - b), WORDS[int(np.searchsorted(limits[name], k - b))]) for name, b, k in rows]


def room_colours(g: Garment, shapes: list) -> np.ndarray:
    """Per sewn point a colour (linear light): red where the fabric is pulled, green where it lies close, blue where there is air."""
    skin = shapes[0]
    far = cKDTree(skin.points).query(g.points)[0]
    pull = np.zeros(len(g.points))
    count = np.zeros(len(g.points))
    much = np.clip(g.pull.max(1), 1, 1.4) - 1
    for k in range(3):
        np.add.at(pull, g.faces[:, k], much)
        np.add.at(count, g.faces[:, k], 1)
    pull = pull / np.maximum(count, 1)
    air = np.clip((far - 0.010) / 0.05, 0, 1)[:, None]
    tight = np.clip((pull - 0.045) / 0.08, 0, 1)[:, None]
    green, blue, red = np.array([0.10, 0.42, 0.12]), np.array([0.05, 0.16, 0.60]), np.array([0.70, 0.05, 0.03])
    return (green * (1 - air) + blue * air) * (1 - tight) + red * tight


# ---------------------------------------------------------------- what the fabric looks like

FINE = 0.0003                           # metres per pixel


def sheet(g: Garment, flat: np.ndarray, faces: np.ndarray, points: np.ndarray, colour, look: str = "kaos", photos: dict | None = None, seed: int = 3):
    """The fabric as a texture on the pattern: knit or weave, hems, ribs, stitches. `flat`: from `finish`. `colour`: linear
    light. `photos`: piece -> (height, width, 3) picture of the real garment, straight from above, `FINE` metres per pixel,
    with the origin of the piece at the bottom middle; then prints and shades are the real ones."""
    import cv2
    import skin as skins
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    wide = skins.WIDE
    # Every piece gets its place on the sheet.
    place, x, y, row = {}, 12, 12, 0
    for number, name in enumerate(g.names):
        p = g.flat[g.piece == number]
        size = np.ceil(np.ptp(p, axis=0) / FINE).astype(int) + 40
        if x + size[0] > wide:
            x, y, row = 12, y + row, 0
        place[number] = np.array([x, y]) + 20 - p.min(0) / FINE
        x, row = x + size[0], max(row, size[1])
    high = 2 * ((y + row + 12) // 2 + 1)                        # no taller than needed
    if high > 2 * skins.HIGH:
        raise ValueError("this garment does not fit on one sheet")
    origin = np.array([place[k] for k in range(len(g.names))])
    number = flat[:, 2].round().astype(int)
    at = flat[:, :2] / FINE + origin[number]
    places = at / [wide, high]
    base = np.array(colour, np.float32)
    column, line = np.meshgrid(np.arange(wide, dtype=np.float32), np.arange(high, dtype=np.float32))       # line counts from the bottom here
    relief, shade = np.zeros((high, wide), np.float32), np.zeros((high, wide), np.float32)
    if look in ("kaos", "kaos_tebal", "olahraga"):              # columns of little v's
        step = {"kaos": 3.4, "kaos_tebal": 4.6, "olahraga": 3.0}[look]
        wale = np.cos(2 * np.pi * column / step)
        course = np.cos(2 * np.pi * (line + 0.9 * np.abs(((column / step) % 1) - 0.5) * step) / (step * 0.8))
        relief += 0.000035 * (0.6 * wale + 0.4 * course)
        shade += 0.035 * (0.6 * wale + 0.4 * course)
    elif look == "denim":
        twill = np.cos(2 * np.pi * (column + line) / 4.2)
        relief += 0.00006 * twill
        shade += 0.16 * twill
    else:                                                       # chino, shirt: fine twill or plain weave
        twill = np.cos(2 * np.pi * (column + 0.6 * line) / (3.6 if look == "chino" else 2.6))
        relief += 0.00003 * twill
        shade += 0.045 * twill
    small = lambda sigma, n: cv2.resize(gaussian_filter(rng.normal(size=(high // n, wide // n)), sigma).astype(np.float32), (wide, high), interpolation=cv2.INTER_LINEAR)
    for sigma, n, much in ((0.7, 2, 0.030), (2.0, 4, 0.020), (6.0, 16, 0.014)):       # no yarn is like the other
        spots = small(sigma, n)
        shade += much * spots / spots.std()
    colour_ = np.repeat(base[None, None], high, 0).repeat(wide, 1)
    if photos:
        for k, name in enumerate(g.names):
            picture = photos.get(name)
            if picture is None:
                continue
            h, w = picture.shape[:2]
            left, low = np.round(origin[k] + [-w / 2, 0]).astype(int)
            mine = g.flat[g.piece == k] / FINE + origin[k]      # not over the neighbours on the sheet
            (x0, y0), (x1, y1) = np.floor(mine.min(0)).astype(int) - 16, np.ceil(mine.max(0)).astype(int) + 16
            a, b = max(left, 0, x0), min(left + w, wide, x1)
            c, d = max(low, 0, y0), min(low + h, high, y1)
            colour_[c:d, a:b] = picture[::-1][c - low:d - low, a - left:b - left]
        shade *= 0.35                                           # the photo has its own
    # Distances to the edges, drawn as lines on the sheet.
    pixel = g.flat / FINE + origin[g.piece]

    def away(index):
        canvas = np.full((high, wide), 255, np.uint8)
        for one in index:
            cv2.polylines(canvas, [np.round(pixel[one]).astype(np.int32).reshape(-1, 1, 2)], False, 0, 1)
        return cv2.distanceTransform(canvas, cv2.DIST_L2, 5) * FINE
    stitch = np.zeros((high, wide), np.float32)
    dash = (0.5 + 0.5 * np.cos(2 * np.pi * (column + 0.31 * line) * FINE / 0.0028)).astype(np.float32)
    band = lambda d, where, thin=0.00045: np.exp(-((d - where) / thin) ** 2)
    if g.is_top and any(n.startswith(("atas", "buka", "lubang")) for n in g.hems):      # shirt or jacket: turned edges, no ribs
        edge = away([v for n, v in g.hems.items()])
        for d in (0.004, 0.022):
            stitch += band(edge, d) * dash
        relief += 0.0003 * (edge < 0.024)
    elif g.is_top:
        collar = away([v for n, v in g.hems.items() if n.startswith("kerah")])
        rib = collar < 0.019
        angle = np.zeros((high, wide), np.float32)
        for k, name in enumerate(("depan", "belakang")):        # ribs run away from the neck
            top = g.flat[g.piece == k, 1].max()
            c = np.array([0, top + (0.02 if name == "depan" else 0.12)]) / FINE + origin[k]
            near = (np.abs(column - c[0]) < 0.2 / FINE) & (np.abs(line - c[1]) < 0.3 / FINE)
            angle[near] = np.arctan2(column[near] - c[0], c[1] - line[near])
            ribs = np.cos(angle * (0.105 if name == "depan" else 0.20) / 0.0026 * 2 * np.pi)
            relief[near & rib] = 0.00016 * ribs[near & rib]
            shade[near & rib] = 0.09 * ribs[near & rib]
        relief += 0.00045 * (1 / (1 + np.exp(np.clip((collar - 0.019) / 0.0003, -40, 40))))
        shade -= 0.25 * band(collar, 0.0192)
        stitch += band(collar, 0.0215) * dash
        hem = away([v for n, v in g.hems.items() if n.startswith(("bawah", "lengan"))])
        for d in (0.021, 0.0255):
            stitch += band(hem, d) * dash
        relief += 0.00025 * (hem < 0.023)
    else:
        top, low = away([v for n, v in g.hems.items() if n.startswith("pinggang")]), away([v for n, v in g.hems.items() if not n.startswith("pinggang")])
        relief += 0.0005 * (top < 0.036) + 0.0003 * (low < 0.028)
        shade -= 0.22 * band(top, 0.0365, 0.0007)
        for d in (0.002, 0.0345):
            stitch += band(top, d) * dash
        stitch += band(low, 0.027) * dash
    relief += 0.00016 * stitch
    shade += (0.10 if base.mean() < 0.25 else -0.12) * stitch
    colour_ = np.clip(colour_ * np.exp(shade)[..., None], 0, 1).astype(np.float32)
    rough = np.full((high, wide), {"olahraga": 0.62, "denim": 0.92}.get(look, 0.88), np.float32)
    return skins.Skin(points, faces, places, colour_[::-1].astype(np.float16), rough.astype(np.float16), relief[::-1].astype(np.float16), np.arange(len(points)), base)
