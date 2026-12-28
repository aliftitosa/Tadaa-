"""Garment engine for F8 (Lemari 3D).

A garment is a piece of the avatar's own skin, cut out and pushed outwards. Every garment vertex is a
fixed mix of body vertices, so the same garment can be rebuilt on any body shape with the same topology.
The difference between two builds is a blend shape.

Coordinates follow RealityKit: metres, y up, the avatar faces +z, feet on y = 0.
Cut names, lengths and sizes are data (CUTS_TOP, CUTS_BOTTOM, LENGTHS, SIZES); the numbers are design choices.
"""
from dataclasses import dataclass, replace

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph
import torch

# ---------------------------------------------------------------- body

BASE = dict(age=0.67, height=0.30, weight=0.34, muscle=0.25)
BODY_SHAPES = {
    "kurus": dict(weight=0.08),
    "berisi": dict(weight=0.74, muscle=0.0),
    "pendek": dict(height=0.19, weight=0.43),
    "tinggi": dict(height=0.43, weight=0.23),
    "feminin": dict(gender=1.0, height=0.31, weight=0.46),
    "maskulin": dict(gender=0.0, height=0.29, weight=0.23),
}


@dataclass
class Body:
    points: np.ndarray  # (N, 3)
    joints: dict        # bone name -> (3,)


def build_body(model, **changes) -> Body:
    sliders = {name: 0.5 for name in model.phenotype_labels}
    sliders.update(BASE)
    sliders.update(changes)
    pose = torch.eye(4).repeat(1, model.bone_count, 1, 1)
    with torch.no_grad():
        out = model(pose_parameters=pose, phenotype_kwargs=sliders)

    def to_apple(p):
        return np.stack([p[:, 0], p[:, 2], -p[:, 1]], axis=1).astype(np.float64)

    points = to_apple(out["vertices"][0].numpy())
    joints = to_apple(out["bone_poses"][0, :, :3, 3].numpy())   # same origin as vertices
    floor = points[:, 1].min()
    points[:, 1] -= floor
    joints[:, 1] -= floor
    return Body(points, dict(zip(model.bone_labels, joints)))


# ---------------------------------------------------------------- styles

@dataclass(frozen=True)
class TopCut:
    ease: float      # room around the torso (m, radius)
    hang: float      # 0 = follows the waist, 1 = falls straight from the chest
    hem: float       # hem below the hip joint (m)
    sleeve_ease: float
    sleeve: float    # sleeve width compared with the upper arm
    sleeve_length: float = 1.0   # multiplies the length of short sleeves


CUTS_TOP = {
    "slim": TopCut(0.008, 0.10, 0.02, 0.006, 1.05),
    "regular": TopCut(0.018, 0.55, 0.04, 0.012, 1.25),
    "boxy": TopCut(0.042, 1.00, -0.01, 0.026, 1.85, 1.12),
    "oversized": TopCut(0.055, 1.00, 0.13, 0.034, 2.10, 1.35),
}


@dataclass(frozen=True)
class BottomCut:
    ease: float                          # room around the hip (m)
    profile: tuple                       # leg width at crotch, knee, ankle, compared with the thigh


CUTS_BOTTOM = {
    "slim": BottomCut(0.006, (1.00, 0.72, 0.55)),
    "regular": BottomCut(0.010, (1.08, 0.95, 0.88)),
    "baggy": BottomCut(0.024, (1.25, 1.30, 1.28)),
    "barrel": BottomCut(0.020, (1.20, 1.50, 0.85)),
}

LENGTHS = {"pendek": 0.40, "3/4": 0.70, "full": 0.97}   # share of the leg, crotch to ankle
SIZES = {"S": -1, "M": 0, "L": 1, "XL": 2}              # steps of SIZE_EASE and SIZE_LENGTH
SIZE_EASE, SIZE_LENGTH = 0.007, 0.012                    # about 4.5 cm girth per size
OVER_BOTTOM = 0.014                                      # tops are worn over trousers

TOPS = {  # type: sleeve length (share of the arm), main colour, trim colour
    "tshirt": dict(sleeve=0.34, color="#F4F0FA", trim="#E3DCEF"),
    "polo": dict(sleeve=0.32, color="#5B8A72", trim="#EDE8DC", collar=0.030, placket=0.13),
    "kemeja": dict(sleeve=0.95, color="#A9C4E8", trim="#8FAFD9", collar=0.038, placket=9.0),
    "sweater": dict(sleeve=0.97, color="#C9785B", trim="#A85F45", cuff=True),
}
BOTTOMS = {
    "jeans": dict(color="#4A6591", trim="#3C5379", back_pockets=True),
    "bahan": dict(color="#3A3640", trim="#2B2830"),
    "jogger": dict(color="#8C8A93", trim="#74727B", cuff=True),
    "cargo": dict(color="#7A7B56", trim="#676848", cargo_pockets=True),
}


# ---------------------------------------------------------------- mesh helpers

def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def normals(v, f):
    n = np.zeros_like(v)
    t = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for i in range(3):
        np.add.at(n, f[:, i], t)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def cut(field, faces, keep_all=False):
    """Keep the part where field > 0. Returns (W, faces): new vertices = W @ old vertices."""
    rows, index, tris = [], {}, []

    def vertex(a, b=None):
        key = (a,) if b is None else (min(a, b), max(a, b))
        if key not in index:
            index[key] = len(rows)
            if b is None:
                rows.append([(a, 1.0)])
            else:
                i, j = key
                t = field[i] / (field[i] - field[j])
                rows.append([(i, 1 - t), (j, t)])
        return index[key]

    for tri in faces:
        inside = field[tri] > 0
        if not inside.any():
            continue
        poly = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            if inside[a]:
                poly.append(vertex(tri[a]))
            if inside[a] != inside[b]:
                poly.append(vertex(tri[a], tri[b]))
        tris += [[poly[0], poly[k], poly[k + 1]] for k in range(1, len(poly) - 1)]

    r = [i for i, row in enumerate(rows) for _ in row]
    c = [j for row in rows for j, _ in row]
    w = [x for row in rows for _, x in row]
    W = sp.csr_matrix((w, (r, c)), (len(rows), len(field)))
    f = np.array(tris, np.int64).reshape(-1, 3)
    if keep_all or len(f) == 0:
        return W, f
    # keep the largest connected piece only
    A = sp.coo_matrix((np.ones(f.size), (f.ravel(), np.roll(f, 1, 1).ravel())), (len(rows),) * 2)
    label = sp.csgraph.connected_components(A, directed=False)[1]
    keep = label == np.bincount(label).argmax()
    new = np.cumsum(keep) - 1
    return W[keep], new[f[keep[f].all(1)]]


def rim_loops(faces):
    """Boundary edges as ordered closed loops."""
    count = {}
    for t in faces:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            count[(a, b)] = 1
    nxt = {a: b for (a, b) in count if (b, a) not in count}
    loops, seen = [], set()
    for start in nxt:
        if start in seen:
            continue
        loop, v = [], start
        while v not in seen and v in nxt:
            seen.add(v)
            loop.append(v)
            v = nxt[v]
        if len(loop) > 5:
            loops.append(np.array(loop))
    return loops


def smoother(faces, n):
    """Average of neighbours. Rim vertices only average along the rim, so edges stay clean."""
    e = np.sort(np.r_[faces[:, :2], faces[:, 1:], faces[:, [2, 0]]], 1)
    edges, count = np.unique(e, axis=0, return_counts=True)
    rim = edges[count == 1]
    on_rim = np.zeros(n, bool)
    on_rim[rim.ravel()] = True

    def adjacency(ed):
        return sp.coo_matrix((np.ones(ed.size), (ed.ravel(), ed[:, ::-1].ravel())), (n, n)).tocsr()

    A = sp.diags((~on_rim).astype(float)) @ adjacency(edges) + adjacency(rim)
    return sp.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A


def extend(faces, n, loop, steps):
    """Topology for `steps` extra rings hanging off a rim loop."""
    k, rings = len(loop), [loop]
    new = []
    for s in range(steps):
        ring = n + s * k + np.arange(k)
        a, b = rings[-1], ring
        a2, b2 = np.roll(a, -1), np.roll(b, -1)
        new += [np.stack([a2, a, b], 1), np.stack([a2, b, b2], 1)]
        rings.append(ring)
    return np.vstack([faces, *new])


# ---------------------------------------------------------------- tailor

class Tailor:
    """Cuts garments on the base body, then rebuilds them on any other body."""

    def __init__(self, model, base: Body):
        self.base = base
        self.shapes = None            # filled by export_garment
        self.faces = model.faces.numpy().astype(np.int64)
        bones = model.bone_labels
        index = model.vertex_bone_indices.numpy()
        weight = model.vertex_bone_weights.detach().numpy()

        def share(prefixes):
            ids = [i for i, b in enumerate(bones) if b.startswith(tuple(prefixes))]
            return (np.isin(index, ids) * weight).sum(1)

        self.arm = share(["upperarm", "lowerarm", "wrist", "finger", "metacarpal"])
        self.head = share(["head", "eye"])
        p = base.points
        mid = (np.abs(p[:, 0]) < 0.008) & (p[:, 1] > 0.3)
        self.crotch_id = int(np.flatnonzero(mid)[p[mid][:, 1].argmin()])

    # -- landmarks that move with the body
    def crotch(self, body):
        return body.points[self.crotch_id, 1]

    @staticmethod
    def _along(p, chain):
        """Position along a joint chain (0..1), nearest axis point."""
        a, b, c = chain
        out_t, out_c = np.zeros(len(p)), np.zeros_like(p)
        best = np.full(len(p), np.inf)
        for k, (s, e) in enumerate(((a, b), (b, c))):
            u = ((p - s) @ (e - s)) / ((e - s) @ (e - s))
            u = np.clip(u, -1 if k == 0 else 0, 1 if k == 0 else 2)
            q = s + u[:, None] * (e - s)
            d = np.linalg.norm(p - q, axis=1)
            better = d < best
            out_t[better], out_c[better], best[better] = (k + u[better]) / 2, q[better], d[better]
        return out_t, out_c

    def _arm_chain(self, body, side):
        return [body.joints[f"{b}.{side}"] for b in ("upperarm01", "lowerarm01", "wrist")]

    def _arm(self, p, body):
        left, lc = self._along(p, self._arm_chain(body, "L"))
        right, rc = self._along(p, self._arm_chain(body, "R"))
        is_left = np.sign(p[:, 0]) == np.sign(body.joints["wrist.L"][0])
        return np.where(is_left, left, right), np.where(is_left[:, None], lc, rc)

    # -- tops
    def cut_top(self, cut_style: TopCut, sleeve, neck_drop=0.0):
        body, p = self.base, self.base.points
        t, _ = self._arm(p, body)
        hip = body.joints["upperleg01.L"][1]
        hem = hip - cut_style.hem
        cut_y = max(hem, self.crotch(body) + 0.03)
        neck = body.joints["neck01"]
        center = neck + [0, 0.03, 0.03 + neck_drop * 0.4]
        ring = np.linalg.norm((p - center) * [1, 1, 1], axis=1) - (0.088 + neck_drop)
        slope = neck[1] + 0.006 - 0.45 * (p[:, 2] - neck[2]) - p[:, 1]
        field = np.minimum.reduce([
            np.where(self.arm > 0.5, (sleeve - t) * 0.5, 9.0),
            np.where(self.arm > 0.5, 9.0, p[:, 1] - cut_y),
            np.where(self.head > 0.5, -1.0, np.minimum(ring, slope)),
        ])
        W, f = cut(field, self.faces)
        steps = int(np.ceil(max(0.0, cut_y - hem) / 0.02))
        q = W @ p
        loop = min(rim_loops(f), key=lambda l: q[l, 1].mean()) if steps else None
        return dict(W=W, f=f, steps=steps, drop=cut_y - hem, loop=loop, arm=W @ self.arm)

    def sew_top(self, pattern, style: TopCut, body: Body, size=0, cuff=False, sleeve_end=1.0, over=OVER_BOTTOM):
        W, f, arm = pattern["W"], pattern["f"], smoothstep((pattern["arm"] - 0.15) / 0.7)
        p = self._proxy(W @ body.points, f, 45 if over else 16)
        n = normals(p, f)
        ease = style.ease + size * SIZE_EASE
        chest = body.joints["upperarm01.L"][1] - 0.09       # armpit level
        shoulder = body.joints["upperarm01.L"][1] + 0.05
        axis_z = p[(arm < 0.1) & (np.abs(p[:, 1] - chest) < 0.05), 2].mean()

        # torso: radius per direction, let it hang from the widest point above
        rel = p[:, [0, 2]] - [0, axis_z]
        r, ang = np.linalg.norm(rel, axis=1), np.arctan2(rel[:, 1], rel[:, 0])
        top = self._hang(r, ang, p[:, 1], arm < 0.3, chest)
        blend = smoothstep((chest + 0.03 - p[:, 1]) / 0.10) * style.hang
        room = 0.004 + ease * (0.25 + 0.75 * smoothstep((shoulder - p[:, 1]) / 0.12))
        waist = body.joints["upperleg01.L"][1] + 0.16
        room += over * smoothstep((waist - p[:, 1]) / 0.08)
        r_new = r + blend * np.maximum(top - r, 0) + room
        torso = p.copy()
        torso[:, [0, 2]] += rel / np.maximum(r, 1e-6)[:, None] * (r_new - r)[:, None]
        torso[:, 1] += 0.4 * room * np.maximum(n[:, 1], 0)

        # sleeve: tube around the arm bones
        t, c = self._arm(p, body)
        d = p - c
        ra = np.linalg.norm(d, axis=1)
        q = body.points[self.arm > 0.9]
        tq, cq = self._arm(q, body)
        upper = np.median(np.linalg.norm(q - cq, axis=1)[np.abs(tq - 0.22) < 0.08])
        width = upper * style.sleeve * (1 - 0.30 * np.clip(t, 0, 1)) + size * SIZE_EASE * 0.6
        if cuff:
            k = smoothstep((t - (sleeve_end - 0.13)) / 0.06)
            width = width * (1 - k) + (ra + 0.006) * k
        ra_new = np.maximum(ra + 0.5 * style.sleeve_ease, width)
        tube = c + d / np.maximum(ra, 1e-6)[:, None] * ra_new[:, None]

        x = torso * (1 - arm)[:, None] + tube * arm[:, None]
        x = self._relax(x, p, n, f, 14, 0.006 if over else 0.003)
        x = self._clear(x, W @ body.points, f, 0.0025)
        if pattern["steps"]:
            loop, k = pattern["loop"], pattern["steps"]
            # the rim does not shrink while smoothing, the cloth above it does: match them
            mid = x[loop].mean(0) * [1, 0, 1]
            polar = lambda q: (np.arctan2(q[:, 2] - mid[2], q[:, 0]), np.hypot(q[:, 0], q[:, 2] - mid[2]))
            gap_y = x[:, 1] - x[loop, 1].mean()
            a_up, r_up = polar(x[(gap_y > 0.03) & (gap_y < 0.07) & (arm < 0.1)])
            order = np.argsort(a_up)
            a_rim, r_rim = polar(x[loop])
            fit = np.interp(a_rim, a_up[order], r_up[order], period=2 * np.pi) / r_rim
            x[loop] = (x[loop] - mid) * np.stack([fit, np.ones_like(fit), fit], 1) + mid
            down = pattern["drop"] + size * SIZE_LENGTH
            rings = [x[loop] - [0, down * (s + 1) / k, 0] for s in range(k)]
            f = extend(f, len(x), loop, k)
            x = np.vstack([x, *rings])
            L = smoother(f, len(x))
            low = smoothstep((x[loop, 1].mean() + 0.10 - x[:, 1]) / 0.06)[:, None]
            for _ in range(12):                 # hide the seam between the two parts
                step = L @ x - x
                step[:, 1] = 0
                x = x + 0.5 * low * step
        return x, f

    @staticmethod
    def _hang(r, ang, y, torso, chest, bins=48, step=0.015):
        """Widest radius at or above each height (below the chest), per direction."""
        a = ((ang + np.pi) / (2 * np.pi) * bins).astype(int) % bins
        level = np.floor((chest - y) / step).astype(int)
        count = max(level.max() + 1, 1)
        table = np.zeros((count, bins))
        ok = torso & (level >= 0)
        np.maximum.at(table, (level[ok], a[ok]), r[ok])
        table = np.maximum.accumulate(table, axis=0)
        kernel = np.array([1, 2, 3, 2, 1]) / 9
        table = sum(w * np.roll(table, s, axis=1) for w, s in zip(kernel, range(-2, 3)))
        # read between directions
        fa = (ang + np.pi) / (2 * np.pi) * bins - 0.5
        lo = np.floor(fa).astype(int)
        w = fa - lo
        row = np.clip(level, 0, count - 1)
        return table[row, lo % bins] * (1 - w) + table[row, (lo + 1) % bins] * w

    @staticmethod
    def _proxy(p, f, rounds=16):
        """Skin without the small details, so cloth does not print them.
        Taubin smoothing: one step in, one step out, so the body does not shrink."""
        L = smoother(f, len(p))
        for _ in range(rounds):
            p = p + 0.50 * (L @ p - p)
            p = p - 0.53 * (L @ p - p)
        return p

    @staticmethod
    def _clear(x, skin, f, gap):
        """Last check against the real skin."""
        n = normals(skin, f)
        push = np.maximum(gap - ((x - skin) * n).sum(1), 0)
        L = smoother(f, len(x))
        for _ in range(8):                      # lift the area around it too, so no sharp bumps
            push = np.maximum(push, 0.97 * (L @ push))
        return x + n * push[:, None]

    @staticmethod
    def _relax(x, skin, n, f, rounds, gap):
        """Cloth does not show every muscle: smooth it, but never let it sink into the skin."""
        L = smoother(f, len(x))
        for _ in range(rounds):
            x = 0.5 * x + 0.5 * (L @ x)
            depth = ((x - skin) * n).sum(1)
            x = x + n * np.maximum(gap - depth, 0)[:, None]
        return x

    # -- bottoms
    def cut_bottom(self, length):
        body, p = self.base, self.base.points
        crotch, ankle = self.crotch(body), body.joints["foot.L"][1]
        waist = body.joints["upperleg01.L"][1] + 0.115
        hem = crotch - length * (crotch - ankle)
        field = np.minimum(np.where(self.arm > 0.2, -1.0, waist - p[:, 1]), p[:, 1] - hem)
        W, f = cut(field, self.faces)
        return dict(W=W, f=f)

    def sew_bottom(self, pattern, style: BottomCut, body: Body, size=0, cuff_at=None):
        W, f = pattern["W"], pattern["f"]
        p = self._proxy(W @ body.points, f)
        n = normals(p, f)
        crotch, ankle = self.crotch(body), body.joints["foot.L"][1]
        t = (crotch - p[:, 1]) / (crotch - ankle)            # 0 crotch, 1 ankle
        side = np.where(p[:, 0] > 0, 1.0, -1.0)
        ease = style.ease + size * SIZE_EASE * 0.8

        joints = np.array([body.joints[b + ".L"] for b in ("upperleg02", "lowerleg01", "foot")])
        order = np.argsort(joints[:, 1])
        ys, js = joints[order, 1], joints[order]
        c = np.stack([np.interp(p[:, 1], ys, np.abs(js[:, 0])) * side, p[:, 1], np.interp(p[:, 1], ys, js[:, 2])], 1)
        near = (t > 0.04) & (t < 0.12)
        c_shift = np.median((p - c)[near & (side > 0)], axis=0) * [1, 0, 1]
        d = p - c
        r = np.linalg.norm(d[:, [0, 2]], axis=1)
        thigh = np.mean(r[near])

        knee = (crotch - body.joints["lowerleg01.L"][1]) / (crotch - ankle)
        width = thigh * np.interp(t, [0, knee, 1], style.profile) + size * SIZE_EASE * 0.7
        if cuff_at is not None:
            k = smoothstep((t - (cuff_at - 0.10)) / 0.05)
            width = width * (1 - k) + (r + 0.006) * k
        r_leg = np.maximum(r + 0.005, width)
        leg = p.copy()
        leg[:, [0, 2]] = c[:, [0, 2]] + d[:, [0, 2]] / np.maximum(r, 1e-6)[:, None] * r_leg[:, None]
        leg[:, 0] = np.where(t > 0.0, side * np.maximum(np.abs(leg[:, 0]), 0.003), leg[:, 0])

        hip = p + n * ease
        k = smoothstep((t + 0.02) / 0.22)[:, None]
        x = hip * (1 - k) + leg * k
        x = self._relax(x, p, n, f, 10, 0.003 if style.ease < 0.005 else 0.005)
        return self._clear(x, W @ body.points, f, 0.0025), f


def follow(pattern, faces, count, skin_move):
    """How cloth moves when the skin under it moves: every vertex goes along with the skin it was cut from.
    Because shirt, trousers and skin all follow the same movement, layers never pass through each other."""
    move = pattern["W"] @ skin_move
    if pattern.get("steps"):
        move = np.vstack([move, *[move[pattern["loop"]]] * pattern["steps"]])
    L = smoother(faces, count)
    for _ in range(3):                          # cloth does not copy small details of the body
        move = 0.5 * move + 0.5 * (L @ move)
    return move


# ---------------------------------------------------------------- parts laid on top (collar, pockets, ...)

def patch(points_ref, faces, field, lift):
    """A raised piece on top of the cloth. Returns a function: garment vertices -> patch vertices."""
    W, f = cut(field, faces, keep_all=True)
    if len(f) == 0:
        return None
    L = smoother(f, W.shape[0])
    edge = np.zeros(W.shape[0])
    e = np.sort(np.r_[f[:, :2], f[:, 1:], f[:, [2, 0]]], 1)
    edges, count = np.unique(e, axis=0, return_counts=True)
    edge[edges[count == 1].ravel()] = 1
    height = np.where(edge > 0, 0.0012, lift)

    def place(x):
        return W @ x + (W @ normals(x, faces)) * height[:, None]

    return place, f


def collar(faces, x_ref, height):
    """Shirt collar: stands up from the neck rim, folds over, and stays open at the front."""
    loop = max(rim_loops(faces), key=lambda l: x_ref[l, 1].mean())
    ref = x_ref[loop]
    front = int(ref[:, 2].argmax())
    loop = np.roll(loop, -front)                          # start and end at the front
    k = len(loop)
    rows = 7
    f = []
    for s in range(rows - 1):
        for i in range(1, k - 1):                         # leaves a gap at the front
            a, b, c, d = s * k + i, s * k + i + 1, (s + 1) * k + i, (s + 1) * k + i + 1
            f += [[b, a, c], [b, c, d]]
    f = np.array(f, np.int64)

    def place(x):
        ring = x[loop]
        for _ in range(8):
            ring = 0.5 * ring + 0.25 * (np.roll(ring, 1, 0) + np.roll(ring, -1, 0))
        out = (ring - ring.mean(0)) * [1, 0, 1]
        out /= np.linalg.norm(out, axis=1, keepdims=True)
        tip = smoothstep((out[:, 2] - 0.55) / 0.45)[:, None]      # collar points at the front
        up = np.array([0, 1.0, 0])
        steps = [(0.003, 0.0), (0.003, 0.45), (0.005, 0.85), (0.010, 0.95), (0.016, 0.70), (0.022, 0.15), (0.027, -0.35)]
        layers = []
        for j, (o, h) in enumerate(steps):
            fall = tip * max(0, j - 3) / 3
            layers.append(ring + out * (o + 0.006 * fall) + up * height * (h * (1 - 0.45 * tip) - 0.55 * fall))
        return np.vstack(layers)

    return place, f


# ---------------------------------------------------------------- catalogue

def moved(pattern, faces, x, moves):
    """The same garment on every body in `moves` (body name -> movement of the skin)."""
    return {name: x + follow(pattern, faces, len(x), move) for name, move in (moves or {}).items()}


def make_top(tailor, kind="tshirt", cut_name="regular", size="M", bodies=None, sleeve=None, moves=None):
    """Returns parts: list of dict(name, color, faces, points={body name: vertices})."""
    spec, style, step = TOPS[kind], CUTS_TOP[cut_name], SIZES[size]
    if sleeve is None:
        sleeve = spec["sleeve"] * (style.sleeve_length if spec["sleeve"] < 0.5 else 1)
    pattern = tailor.cut_top(style, sleeve)
    bodies = bodies or {"dasar": tailor.base}
    sew = {name: tailor.sew_top(pattern, style, b, step, spec.get("cuff", False), sleeve) for name, b in bodies.items()}
    # pieces on top are always cut on size M, so every size has the same vertices
    x0, f = tailor.sew_top(pattern, style, tailor.base, 0, spec.get("cuff", False), sleeve)
    parts = [("kain", spec["color"], lambda x: x, f)]

    neck = rim_loops(f)
    top_loop = max(neck, key=lambda l: x0[l, 1].mean())
    low_y = x0[top_loop][x0[top_loop][:, 2].argmax()]
    if "placket" in spec:
        length = min(spec["placket"], low_y[1] - x0[:, 1].min() - 0.002)
        field = np.minimum.reduce([0.016 - np.abs(x0[:, 0]), x0[:, 2] - low_y[2] + 0.10, x0[:, 1] - (low_y[1] - length)])
        made = patch(x0, f, field, 0.0025)
        if made:
            parts.append(("plaket", spec["trim"], *made))
    if "collar" in spec:
        parts.append(("kerah", spec["trim"], *collar(f, x0, spec["collar"])))
    else:
        near = np.min(np.linalg.norm(x0[:, None] - x0[top_loop][None], axis=2), axis=1)
        parts.append(("rib", spec["trim"], *patch(x0, f, 0.018 - near, 0.002)))
    if spec.get("cuff"):
        low = 0.05 - (x0[:, 1] - x0[np.abs(x0[:, 0]) < 0.1, 1].min())
        arm = np.zeros(len(x0)); arm[:len(pattern["arm"])] = pattern["arm"]
        t, _ = tailor._arm(x0, tailor.base)
        field = np.where(arm > 0.5, (t - (sleeve - 0.11)) * 0.5, low)
        parts.append(("rib bawah", spec["trim"], *patch(x0, f, field, 0.002)))
    points = {k: v[0] for k, v in sew.items()} | moved(pattern, f, sew["dasar"][0], moves)
    return [dict(name=n, color=c, faces=fc, points={k: place(v) for k, v in points.items()}) for n, c, place, fc in parts]


def make_bottom(tailor, kind="jeans", cut_name="regular", length="full", size="M", bodies=None, moves=None):
    spec, style, step = BOTTOMS[kind], CUTS_BOTTOM[cut_name], SIZES[size]
    share = LENGTHS[length]
    pattern = tailor.cut_bottom(share)
    cuff_at = share if spec.get("cuff") else None
    bodies = bodies or {"dasar": tailor.base}
    sew = {name: tailor.sew_bottom(pattern, style, b, step, cuff_at) for name, b in bodies.items()}
    # pieces on top are always cut on size M, so every size has the same vertices
    x0, f = tailor.sew_bottom(pattern, style, tailor.base, 0, cuff_at)
    body = tailor.base
    crotch, ankle = tailor.crotch(body), body.joints["foot.L"][1]
    t = (crotch - x0[:, 1]) / (crotch - ankle)
    parts = [("kain", spec["color"], lambda x: x, f)]
    parts.append(("ban pinggang", spec["trim"], *patch(x0, f, x0[:, 1] - (x0[:, 1].max() - 0.034), 0.002)))
    if spec.get("cuff"):
        parts.append(("rib bawah", spec["trim"], *patch(x0, f, (t - (share - 0.055)) * 0.7, 0.002)))
    if spec.get("back_pockets"):
        y = crotch + 0.075
        field = np.minimum.reduce([0.058 - np.abs(np.abs(x0[:, 0]) - 0.082), 0.062 - np.abs(x0[:, 1] - y), -x0[:, 2] - 0.02])
        made = patch(x0, f, field, 0.0025)
        if made:
            parts.append(("saku belakang", spec["trim"], *made))
    if spec.get("cargo_pockets"):
        y = crotch - min(0.30, share * 0.62) * (crotch - ankle)
        outer = np.abs(x0[:, 0]) - np.abs(np.interp(x0[:, 1], *self_axis(body)))
        field = np.minimum.reduce([0.075 - np.abs(x0[:, 1] - y), 0.062 - np.abs(x0[:, 2] - np.interp(x0[:, 1], *self_axis(body, 2))), outer - 0.02])
        parts.append(("saku kargo", spec["trim"], *patch(x0, f, field, 0.012)))
    points = {k: v[0] for k, v in sew.items()} | moved(pattern, f, sew["dasar"][0], moves)
    return [dict(name=n, color=c, faces=fc, points={k: place(v) for k, v in points.items()}) for n, c, place, fc in parts]


def self_axis(body, column=0):
    j = np.array([body.joints[b + ".L"] for b in ("foot", "lowerleg01", "upperleg02")])
    j = j[np.argsort(j[:, 1])]
    return j[:, 1], j[:, column]


def make_innerwear(tailor, bodies=None, moves=None):
    """Always worn, so the avatar is never undressed."""
    bodies = bodies or {"dasar": tailor.base}
    top = replace(CUTS_TOP["slim"], ease=0.003, hang=0.0, hem=-0.05, sleeve_ease=0.002, sleeve=0.0)
    pt, pb = tailor.cut_top(top, 0.02, neck_drop=0.035), tailor.cut_bottom(0.16)
    bottom = BottomCut(0.003, (0.0, 0.0, 0.0))
    x_top, f_top = tailor.sew_top(pt, top, tailor.base, over=0.0)
    x_bottom, f_bottom = tailor.sew_bottom(pb, bottom, tailor.base)
    tops = {k: tailor.sew_top(pt, top, b, over=0.0)[0] for k, b in bodies.items()} | moved(pt, f_top, x_top, moves)
    bottoms = {k: tailor.sew_bottom(pb, bottom, b)[0] for k, b in bodies.items()} | moved(pb, f_bottom, x_bottom, moves)
    return [
        dict(name="atasan dalam", color="#4B4458", faces=f_top, points=tops),
        dict(name="celana dalam", color="#4B4458", faces=f_bottom, points=bottoms),
    ]


# ---------------------------------------------------------------- export

def export_garment(make, path, tailor, model=None, moves=None):
    """Writes one garment as USDZ. `make(size, bodies, moves)` returns its parts.
    `moves`: blend shape name -> movement of every skin point, the same ones the avatar file has.
    Without it the garment gets the 6 body shapes of notebook 03.
    "ukuran_s" and "ukuran_xl" come on top of that (M is 0, L is half of XL)."""
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdSkel, UsdUtils, Vt

    if moves is None:
        if tailor.shapes is None:
            tailor.shapes = {name: build_body(model, **change) for name, change in BODY_SHAPES.items()}
        moves = {name: body.points - tailor.base.points for name, body in tailor.shapes.items()}
    parts = make("M", None, moves)
    small, large = make("S", None, None), make("XL", None, None)
    vec = lambda a: Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(a, dtype=np.float32))

    path.parent.mkdir(parents=True, exist_ok=True)
    layer = path.with_suffix(".usdc")
    layer.unlink(missing_ok=True)
    stage = Usd.Stage.CreateNew(str(layer))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.SetDefaultPrim(UsdSkel.Root.Define(stage, "/Baju").GetPrim())
    names = [*moves, "ukuran_s", "ukuran_xl"]
    still = Vt.Matrix4dArray([Gf.Matrix4d(1.0)])
    skeleton = UsdSkel.Skeleton.Define(stage, "/Baju/Rangka")
    skeleton.CreateJointsAttr(["akar"])
    skeleton.CreateBindTransformsAttr(still)
    skeleton.CreateRestTransformsAttr(still)
    motion = UsdSkel.Animation.Define(stage, "/Baju/Rangka/Gerak")
    motion.CreateBlendShapesAttr(names)
    motion.CreateBlendShapeWeightsAttr([0.0] * len(names))
    UsdSkel.BindingAPI.Apply(skeleton.GetPrim()).CreateAnimationSourceRel().SetTargets([motion.GetPath()])

    for i, part in enumerate(parts):
        x, f = part["points"]["dasar"], part["faces"]
        n = normals(x, f)
        mesh = UsdGeom.Mesh.Define(stage, f"/Baju/Bagian{i}")
        mesh.CreatePointsAttr(vec(x))
        mesh.CreateFaceVertexCountsAttr([3] * len(f))
        mesh.CreateFaceVertexIndicesAttr(f.ravel().tolist())
        mesh.CreateNormalsAttr(vec(n))
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
        mesh.CreateSubdivisionSchemeAttr("none")
        mesh.CreateDoubleSidedAttr(True)
        material = UsdShade.Material.Define(stage, f"/Baju/Bahan{i}")
        shader = UsdShade.Shader.Define(stage, f"/Baju/Bahan{i}/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        srgb = np.array([int(part["color"][k:k + 2], 16) for k in (1, 3, 5)]) / 255
        linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*linear.tolist()))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.9)
        material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)

        targets = {name: part["points"][name] for name in moves}
        targets["ukuran_s"], targets["ukuran_xl"] = small[i]["points"]["dasar"], large[i]["points"]["dasar"]
        paths = []
        for name in names:
            shape = UsdSkel.BlendShape.Define(stage, f"/Baju/Bagian{i}/{name}")
            offset, turn = targets[name] - x, normals(targets[name], f) - n
            offset[np.abs(offset) < 0.0001] = 0             # zeros and rounded numbers compress well
            turn[np.abs(turn) < 0.01] = 0
            shape.CreateOffsetsAttr(vec(offset.round(4)))
            shape.CreateNormalOffsetsAttr(vec(turn.round(2)))
            paths.append(shape.GetPath())
        bind = UsdSkel.BindingAPI.Apply(mesh.GetPrim())
        bind.CreateSkeletonRel().SetTargets([skeleton.GetPath()])
        bind.CreateBlendShapesAttr(names)
        bind.CreateBlendShapeTargetsRel().SetTargets(paths)
        bind.CreateJointIndicesPrimvar(False, 1).Set([0] * len(x))
        bind.CreateJointWeightsPrimvar(False, 1).Set([1.0] * len(x))
    stage.Save()
    ok = UsdUtils.CreateNewUsdzPackage(str(layer), str(path))
    layer.unlink()
    return ok
