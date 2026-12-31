"""The user's own body from the four photos of the body scan (F2). Used by `ml/notebooks/avatar/22_bentuk_badan.ipynb`.

One person in MHR has to explain all photos at once: the outline in each of them, the distances the TrueDepth sensor saw,
and the height. Form and posture are the same in every photo; arms and legs may move a little when somebody turns.
Metres, y up. "l" is the user's own left.
"""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field, replace

import cv2
import numpy as np
import torch
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.spatial import ConvexHull, cKDTree

import body
from body import CONTROLS, SHAPES, Person

TURNS = dict(front=0, right=90, back=180, left=270)             # how far the body has turned to its own left, in degrees

BONES = ["scale_spine_length", "scale_neck_length", "scale_shoulder_width", "scale_uparms", "scale_lowarms", "scale_hip_width",
         "scale_uplegs", "scale_lowlegs", "scale_foot_length"]
POSTURE = ["root_rx", "spine_bend0", "spine_bend1", "spine_lean0", "spine_lean1", "neck_bend", "neck_lean", "head_bend",
           "l_clavicle_ry", "l_clavicle_rz", "r_clavicle_ry", "r_clavicle_rz"]
LIMBS = [f"{s}_{n}" for s in "lr" for n in ("uparm_twist", "uparm_ry", "uparm_rz", "elbow_bend", "lowarm_twist",
                                           "upleg_twist", "upleg_ry", "upleg_rz", "knee_bend", "lowleg_twist", "foot_bend")]
# What Vision calls the joints, and the nearest bones of MHR.
WAVE = 0.05                             # how hard it is for a body to differ from every body in MHR
JOINTS = {f"{side}{name}": f"{side[0]}_{bone}" for side in ("left", "right") for name, bone in
          (("Shoulder", "uparm"), ("Elbow", "lowarm"), ("Wrist", "wrist"), ("Hip", "upleg"), ("Knee", "lowleg"), ("Ankle", "foot"))}


@dataclass
class View:
    """One photo. `lens` turns a place in the room, seen from the camera, into (x, y, 1) times the distance; x and y run
    from 0 to 1 from the top left of the photo."""
    name: str
    mask: np.ndarray                    # 0...1, how surely a pixel is the person
    depth: np.ndarray                   # metres along the lens, 0 = unknown
    camera: np.ndarray
    lens: np.ndarray
    joints: dict = field(default_factory=dict)                  # name -> (x, y, how sure)
    photo: np.ndarray | None = None
    turn: float | None = None           # degrees to the own left; by default what the name says


def lens_from(rays: np.ndarray) -> np.ndarray:
    """`rays`: line of sight through the top left, top right and bottom left corner, for one metre of distance."""
    a, b, c = np.asarray(rays, float)
    return np.linalg.inv(np.column_stack([b - a, c - a, a]))


def _unmirror(shot: dict, mask, depth, photo):
    """ARKit's front camera delivers a mirror image, and with it a mirrored room. Here both are turned back, so that left
    is left again."""
    flip = np.array([1.0, 1.0, -1.0])                           # any upright mirror will do: nobody knows where north is
    left_top, right_top, left_bottom = np.array(shot["rays"], float) * flip
    rays = np.array([right_top, left_top, right_top + left_bottom - left_top])
    other = lambda n: n.replace("left", "right") if n.startswith("left") else n.replace("right", "left")
    joints = {other(name): (1 - x, y, sure) for name, (x, y, sure) in shot["joints"].items()}
    return mask[:, ::-1].copy(), depth[:, ::-1].copy(), photo[:, ::-1].copy(), np.array(shot["camera"], float) * flip, rays, joints


def _looks(joints: dict) -> str | None:
    """To which side of the photo somebody looks: the nose lies in front of the ears."""
    ears = [joints[n] for n in ("leftEar", "rightEar") if n in joints and joints[n][2] > 0.3]
    nose = joints.get("nose")
    if nose is None or nose[2] < 0.3 or not ears:
        return None
    ear = max(ears, key=lambda e: e[2])
    return "right" if nose[0] > ear[0] else "left"


def read_scan(data: dict, say=print) -> tuple[list[View], float]:
    """`badan.json` from the app. Returns the four photos and the height in metres."""
    from PIL import Image
    views = []
    for name in TURNS:
        shot = data["shots"][name]
        picture = lambda key: np.asarray(Image.open(io.BytesIO(base64.b64decode(shot[key]))))
        high, wide = shot["depthSize"]
        depth = np.frombuffer(base64.b64decode(shot["depth"]), np.uint16).reshape(high, wide) / 10_000
        mask, depth, photo, camera, rays, joints = _unmirror(shot, picture("mask").astype(np.float32) / 255, depth, picture("photo"))
        turn = TURNS[name]
        if name in ("right", "left"):                           # what the photo shows counts, not what was asked
            looks = _looks(joints)
            turn = {"right": 90, "left": 270, None: turn}[looks]
            if turn != TURNS[name]:
                say(f"foto {name}: madep ke sisi yang lain dari yang diminta, hitungannya menyesuaikan")
        else:
            for part in ("Shoulder", "Elbow", "Wrist", "Hip", "Knee", "Ankle", "Ear"):      # from behind, left and right get mixed up
                left, right = joints.get(f"left{part}"), joints.get(f"right{part}")
                if left and right and (left[0] > right[0]) != (name == "front"):
                    joints[f"left{part}"], joints[f"right{part}"] = right, left
        if mask.shape[0] > 960:
            mask = cv2.resize(mask, (round(mask.shape[1] * 960 / mask.shape[0]), 960), interpolation=cv2.INTER_AREA)
        views.append(View(name, mask, depth, camera, lens_from(rays), joints, photo, turn))
    return views, data["height"] / 100


# ---------------------------------------------------------------- finding the person

def _biggest(mask: np.ndarray) -> np.ndarray:
    count, label, stats, _ = cv2.connectedComponentsWithStats((mask > 0.5).astype(np.uint8))
    return label == 1 + stats[1:, cv2.CC_STAT_AREA].argmax() if count > 1 else mask > 0.5


class _Seen:
    """What a photo asks of the body."""

    def __init__(self, view: View, dots: int = 2500, seed: int = 0):
        rng = np.random.default_rng(seed)
        self.view = view
        body_ = _biggest(view.mask)
        self.high, self.wide = body_.shape
        self.outside = distance_transform_edt(~body_).astype(np.float32)
        # The outline between the pixels, where the mask is one half.
        soft = np.where(cv2.dilate(body_.astype(np.uint8), np.ones((5, 5))) > 0, view.mask, 0).astype(np.float32)
        lines, _ = cv2.findContours(body_.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        lines = [l[:, 0].astype(float) for l in lines if len(l) > 60]
        soft = cv2.GaussianBlur(soft, (0, 0), 1.0)
        edge, out = [], []
        slope = np.gradient(cv2.GaussianBlur(body_.astype(np.float32), (0, 0), 3.0))
        for line in lines:
            row, column = line[:, 1].astype(int), line[:, 0].astype(int)
            normal = -np.column_stack([slope[1][row, column], slope[0][row, column]])
            normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
            steps = np.linspace(-3, 3, 25)
            along = np.array([map_coordinates(soft, [line[:, 1] + s * normal[:, 1], line[:, 0] + s * normal[:, 0]], order=1) for s in steps])
            move = steps[np.abs(along - 0.5).argmin(0)]
            edge.append(line + move[:, None] * normal)
            out.append(normal)
        edge, out = np.vstack(edge), np.vstack(out)
        inside = (edge[:, 0] > 3) & (edge[:, 0] < self.wide - 4) & (edge[:, 1] > 3) & (edge[:, 1] < self.high - 4)
        edge, out = edge[inside], out[inside]
        some = np.arange(0, len(edge), max(1, len(edge) // 900))
        self.edge, self.out = edge[some] + 0.5, out[some]
        self.top, self.bottom = np.flatnonzero(body_.any(1))[[0, -1]] / self.high

        # Distances, away from the edge where the sensor mixes the person with the wall.
        small = cv2.resize(body_.astype(np.uint8), view.depth.shape[::-1], interpolation=cv2.INTER_AREA) > 0
        small = cv2.erode(small.astype(np.uint8), np.ones((11, 11))) > 0
        smooth = cv2.medianBlur(view.depth.astype(np.float32), 5)
        # Next to an edge the sensor sees the wall, or nothing. Such places stick out from what is around them.
        wide = cv2.medianBlur((np.clip(smooth, 0, 5) * 51).astype(np.uint8), 41) / 51.0
        good = small & (smooth > 0.3)
        middle = np.median(smooth[good]) if good.any() else 2.0
        good &= (np.abs(smooth - middle) < 0.45) & (np.abs(smooth - wide) < 0.09)
        row, column = np.nonzero(good)
        some = rng.permutation(len(row))[:dots]
        row, column = row[some], column[some]
        far = smooth[row, column]
        self.at = np.column_stack([(column + 0.5) / view.depth.shape[1], (row + 0.5) / view.depth.shape[0]])
        self.rays = np.column_stack([self.at, np.ones(len(row))]) @ np.linalg.inv(view.lens).T
        self.places = view.camera + self.rays * far[:, None]
        self.middle = float(middle)


def landmarks(rest: np.ndarray) -> dict[str, int]:
    """Points of the head that Vision finds too: they tell how somebody holds the head, whatever the hair looks like."""
    head = np.flatnonzero((rest[:, 1] > 1.56) & (rest[:, 1] < 1.66))
    return {"leftEar": int(head[rest[head, 0].argmax()]), "rightEar": int(head[rest[head, 0].argmin()]), "nose": int(head[rest[head, 2].argmax()])}


def _depth_inside(points: np.ndarray, faces: np.ndarray, sides: np.ndarray, size: np.ndarray) -> np.ndarray:
    """How deep every place lies inside the outline of the model, in pixels of a picture half as large."""
    dots = np.vstack([points, points[sides].mean(1), points[faces].mean(1)]) / 2
    wide, high = (size / 2).astype(int)
    column, row = dots.astype(int).T
    picture = np.zeros((high, wide), np.uint8)
    seen = (row >= 0) & (row < high) & (column >= 0) & (column < wide)
    picture[row[seen], column[seen]] = 1
    return distance_transform_edt(cv2.morphologyEx(picture, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)))


def _waves(points: np.ndarray, sides: np.ndarray, calm: np.ndarray, count: int = 110) -> tuple[np.ndarray, np.ndarray]:
    """The slowest waves that fit on the body, like the tones of a drum: sums of them are always smooth. Also their
    frequency. The same left and right, and zero where `calm` is 1."""
    import scipy.sparse as sp
    from scipy.sparse.linalg import eigsh
    n = len(points)
    strong = 1 / np.maximum(np.linalg.norm(points[sides[:, 0]] - points[sides[:, 1]], axis=1), 0.003)
    links = sp.coo_matrix((np.r_[strong, strong], (np.r_[sides[:, 0], sides[:, 1]], np.r_[sides[:, 1], sides[:, 0]])), (n, n)).tocsr()
    laplace = sp.diags(np.asarray(links.sum(1)).ravel()) - links
    size = sp.diags(np.asarray(links.power(-1).sum(1)).ravel() ** 2 / 24)       # skin that belongs to a point
    level, wave = eigsh(laplace.tocsc(), count, size.tocsc(), sigma=-1.0, which="LM")
    other = cKDTree(points).query(points * [-1, 1, 1])[1]
    even = (wave + wave[other]) / 2
    even = even * (1 - calm)[:, None]
    big = np.sqrt((even ** 2).mean(0))
    keep = big > 0.3 * np.sqrt((wave ** 2).mean(0))
    return even[:, keep] / big[keep], np.sqrt(np.maximum(level[keep], 0))


def floor_level(views: list[View]) -> float | None:
    """The floor in front of and around the feet, from the distances of all photos together. The phone stands still, so
    it is the same in each of them."""
    levels = []
    for view in views:
        high, wide = view.depth.shape
        body_ = cv2.dilate(cv2.resize(view.mask, (wide, high)), np.ones((21, 21))) > 0.3
        row, column = np.nonzero(~body_ & (view.depth > 0.6) & (view.depth < 4))
        some = row > 0.75 * high
        row, column = row[some], column[some]
        rays = np.column_stack([(column + 0.5) / wide, (row + 0.5) / high, np.ones(len(row))]) @ np.linalg.inv(view.lens).T
        levels.append((view.camera + rays * view.depth[row, column][:, None])[:, 1])
    levels = np.concatenate(levels)
    levels = levels[levels < views[0].camera[1] - 0.2]
    if len(levels) < 3000:
        return None
    count, edge = np.histogram(levels, np.arange(levels.min(), levels.max() + 0.02, 0.02))
    middle = edge[count.argmax()] + 0.01
    near = levels[np.abs(levels - middle) < 0.05]
    return float(np.median(near)) if len(near) > 0.3 * len(levels) else None


def straighten(views: list[View], height: float) -> tuple[list[View], float]:
    """The TrueDepth sensor is made for faces nearby. Further away it reads too short: a fixed amount is missing in one
    divided by the distance, so 1 % at 20 cm becomes 13 % at two metres. How much, follows from the real height of the
    person. Returns the photos with straight distances, and that amount (per metre). It belongs to the phone."""
    def tall(amount: float) -> float:
        found = []
        for view in views:
            seen = _biggest(view.mask)
            rows = np.flatnonzero(seen.any(1)) / seen.shape[0]
            top, bottom = rows[0], rows[-1]
            high, wide = view.depth.shape
            small = cv2.erode(cv2.resize(seen.astype(np.uint8), (wide, high), interpolation=cv2.INTER_NEAREST), np.ones((3, 3))) > 0
            rays = np.linalg.inv(view.lens)
            ends = []
            for low, up, at, behind in ((top + 0.03, top + 0.10, top, 0.08), (bottom - 0.03, bottom, bottom, 0.0)):
                part = small.copy()
                part[: int(low * high)], part[int(up * high):] = False, False
                near = view.depth[part & (view.depth > 0.3)]
                near = near[near < np.median(near) + 0.15]
                far = 1 / (1 / np.median(near) - amount) + behind
                ends.append((rays @ [np.nonzero(small[int(np.clip(at, 0, 0.99) * high) - 4: int(at * high) + 5])[1].mean() / wide, at, 1])[1] * far)
            found.append(ends[0] - ends[1])
        return float(np.median(found))
    low, high = -0.10, 0.25
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (middle, high) if tall(middle) < height else (low, middle)
    amount = (low + high) / 2
    fixed = [replace(v, depth=np.where(v.depth > 0, 1 / np.maximum(1 / np.maximum(v.depth, 1e-3) - amount, 0.05), 0)) for v in views]
    return fixed, amount


def fit(model, views: list[View], height: float, rounds: int = 500, seed: int = 0, hair: float = 0.02, correct: bool = False, say=print) -> tuple[Person, dict]:
    """The person who explains all photos. `height`: the real one, in metres, without shoes; everything else is measured
    against it. `hair`: how much the hair adds to that in the photos. Also returns where the body stood in
    every photo, for `show`."""
    label = {n: k for k, n in enumerate(body.names(model))}
    bone = {n: k for k, n in enumerate(body.bones(model))}
    views, amount = straighten(views, height + hair)
    seen = [_Seen(v, seed=seed) for v in views]
    say(f"sensor kependekan {100 * amount * np.median([x.middle for x in seen]):.0f}% di jarak ini, sudah dikoreksi")
    count = len(views)
    faces = model.faces.numpy()
    sides = np.unique(np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1), axis=0)
    zero = Person(torch.zeros(SHAPES), torch.zeros(CONTROLS), torch.zeros(CONTROLS))
    rest, _ = body.build(model, zero, correct=False)
    marks = landmarks(rest)
    crown, heel = int(rest[:, 1].argmax()), int(rest[:, 1].argmin())
    character = model.character_torch
    index, weight = (np.load(f"{model.folder}/lod1.npz")[k] for k in ("skin_indices", "skin_weights"))
    share = lambda part: (weight * np.isin(index, [k for n, k in bone.items() if part(n)])).sum(1)
    hand = share(lambda n: any(f in n for f in ("thumb", "index", "middle", "ring", "pinky", "wrist"))) > 0.4
    foot = share(lambda n: any(f in n for f in ("foot", "ball", "talocrural", "subtalar"))) > 0.4
    head = (share(lambda n: "head" in n or "jaw" in n or "eye" in n) > 0.3)
    trusted = torch.tensor(np.where(head, 0.0, np.where(hand | foot, 0.3, 1.0)), dtype=torch.float32)

    # Where everything starts: standing upright, turned as asked.
    lenses = torch.tensor(np.array([v.lens for v in views]), dtype=torch.float32)
    cameras = torch.tensor(np.array([v.camera for v in views]), dtype=torch.float32)
    yaw, place = [], []
    for v, s in zip(views, seen):
        ray = np.linalg.inv(v.lens) @ [0.5, 0.5, 1]
        yaw.append(np.arctan2(-ray[0], -ray[2]) + np.radians(TURNS[v.name] if v.turn is None else v.turn))
        middle = s.places.mean(0) if len(s.places) else v.camera + ray * 2
        away = np.array([ray[0], 0, ray[2]]) / np.hypot(ray[0], ray[2])
        place.append(middle + 0.10 * away)
    yaw = torch.tensor(yaw, dtype=torch.float32, requires_grad=True)
    floors = [float((v.camera + (np.linalg.inv(v.lens) @ [0.5, s.bottom, 1]) * s.middle)[1]) for v, s in zip(views, seen)]
    level = floor_level(views)
    ground = torch.tensor(np.median(floors) if level is None else level, dtype=torch.float32, requires_grad=True)
    flat = torch.tensor(np.array(place)[:, [0, 2]], dtype=torch.float32, requires_grad=True)
    form = torch.zeros(20, requires_grad=True)
    bones_ = torch.zeros(len(BONES), requires_grad=True)
    posture = torch.zeros(len(POSTURE), requires_grad=True)
    limbs = torch.zeros(count, len(LIMBS))
    # Front and back with the arms a little away, sides with the arms down.
    for k, v in enumerate(views):
        for side in "lr":
            limbs[k, LIMBS.index(f"{side}_uparm_rz")] = -0.25
    start = limbs.clone()
    limbs.requires_grad_()
    sway = torch.zeros(count, len(POSTURE), requires_grad=True)
    bias = torch.zeros(count, requires_grad=True)               # the sensor is off by a centimetre or two at this range

    limit = character.parameter_limits
    low, high = torch.full((CONTROLS,), -2.0), torch.full((CONTROLS,), 2.0)
    for i, a, b in zip(limit.minmax_parameter_index.tolist(), limit.minmax_min.tolist(), limit.minmax_max.tolist()):
        if i < CONTROLS:
            low[i], high[i] = a, b
    at = lambda some: torch.tensor([label[n] for n in some])
    at_bones, at_posture, at_limbs = at(BONES), at(POSTURE), at(LIMBS)
    optimiser = torch.optim.Adam([dict(params=[yaw], lr=0.01), dict(params=[flat, ground], lr=0.01), dict(params=[form], lr=0.04),
                                  dict(params=[bones_], lr=0.015), dict(params=[posture, limbs], lr=0.015), dict(params=[sway, bias], lr=0.003)])
    thigh = share(lambda n: "upleg" in n) > 0.3
    calm = np.clip(share(lambda n: "head" in n or "jaw" in n or "eye" in n) + hand + foot, 0, 1)
    for _ in range(30):
        calm = np.maximum(calm, body.head_scan._neighbours(faces, len(rest)) @ calm)
    waves, tone = _waves(rest, sides, calm)
    waves, tone = torch.tensor(waves, dtype=torch.float32), torch.tensor(tone / tone.max(), dtype=torch.float32)
    own = torch.zeros(waves.shape[1], requires_grad=True)       # millimetres
    optimiser.add_param_group(dict(params=[own], lr=0.12, initial_lr=0.12))
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, rounds, 0.0003)
    normals = torch.zeros(count, len(rest), 3)
    huber = lambda x, d: torch.nn.functional.huber_loss(x, torch.zeros_like(x), delta=d, reduction="none") / d
    pairs = None
    for step in range(rounds):
        full_form = torch.cat([form, torch.zeros(SHAPES - 20)])
        control = torch.zeros(count, CONTROLS)
        control = control.index_add(1, at_bones, bones_[None].expand(count, -1))
        control = control.index_add(1, at_posture, posture[None] + sway)
        control = control.index_add(1, at_limbs, limbs)
        kept = torch.minimum(torch.maximum(control, low), high)
        points, state = model(full_form[None].expand(count, -1), kept, None, apply_correctives=correct)
        joints = state[:, :, :3]
        c, s = torch.cos(yaw), torch.sin(yaw)
        turn = torch.stack([torch.stack([c, 0 * c, s], -1), torch.stack([0 * c, 1 + 0 * c, 0 * c], -1), torch.stack([-s, 0 * c, c], -1)], 1)
        feet = points[:, :, 1].detach().argmin(1)
        lift = points[torch.arange(count), feet, 1]
        put = lambda p: torch.einsum("vab,vnb->vna", turn, p - torch.stack([0 * lift, lift, 0 * lift], -1)[:, None]) / 100 \
            + torch.stack([flat[:, 0], ground.expand(count), flat[:, 1]], -1)[:, None]
        world, skeleton = put(points), put(joints)
        base = world.detach()
        if step > 0.4 * rounds:
            world = world + ((waves @ own) / 1000)[None, :, None] * normals.clone()
        look = torch.einsum("vab,vnb->vna", lenses, world - cameras[:, None])
        far = look[:, :, 2].clamp(min=0.3)
        picture = look[:, :, :2] / far[..., None]

        if step % 4 == 0 or pairs is None:                      # who belongs to whom
            pixel_now = [float(far[k].detach().median()) * np.linalg.norm(np.linalg.inv(v.lens)[:, 1]) / seen[k].high for k, v in enumerate(views)]
            pairs = []
            for k, s_ in enumerate(seen):
                size = np.array([s_.wide, s_.high])
                now = picture[k].detach().numpy() * size
                neck = (torch.einsum("ab,b->a", lenses[k], skeleton[k, bone["c_neck"]].detach() - cameras[k])).numpy()
                chin = (neck[1] / neck[2] - 0.012) * s_.high
                use = s_.edge[:, 1] > chin
                three = world[k].detach().numpy()
                normal = body.head_scan._normals(three, faces)
                normals[k] = torch.tensor(body.outwards(base[k].numpy(), faces), dtype=torch.float32)
                back = cameras[k].numpy() - three
                # The rim: where the skin turns away from the camera, halfway between two points of the mesh.
                towards = (normal * back).sum(1)
                rim = sides[(np.sign(towards[sides[:, 0]]) != np.sign(towards[sides[:, 1]])) & ~head[sides].any(1)]
                t = (towards[rim[:, 0]] / (towards[rim[:, 0]] - towards[rim[:, 1]]))[:, None]
                out = normal[rim[:, 0]] * (1 - t) + normal[rim[:, 1]] * t
                along = three[rim[:, 1]] - three[rim[:, 0]]
                swell = ((normal[rim[:, 1]] - normal[rim[:, 0]]) * along).sum(1, keepdims=True) * t * (1 - t) / 2      # skin is round, triangles are flat
                spots = three[rim[:, 0]] * (1 - t) + three[rim[:, 1]] * t + swell * out
                flat_ = (spots - cameras[k].numpy()) @ lenses[k].numpy().T
                flat_ = flat_[:, :2] / flat_[:, 2:] * size
                # Only what is really the edge of the whole body: not an arm in front of the chest.
                outer = np.flatnonzero(_depth_inside(now, faces, sides, size)[tuple((flat_ / 2).astype(int).clip(0, (size / 2 - 1).astype(int))[:, ::-1].T)] < 0.010 / (pixel_now[k] * 2))
                rim, t, swell, out, flat_ = rim[outer], t[outer], swell[outer], out[outer], flat_[outer]
                _, near = cKDTree(flat_).query(s_.edge[use], workers=-1)
                hold = [torch.tensor(x, dtype=torch.float32) for x in (t[near], (swell * out)[near])]
                visible = np.flatnonzero(((normal * back).sum(1) > 0.25 * np.linalg.norm(back, axis=1)) & ~head & ~hand)
                dots = s_.places[s_.at[:, 1] * s_.high > chin + 0.01 * s_.high]
                rays = s_.rays[s_.at[:, 1] * s_.high > chin + 0.01 * s_.high]
                gap3, near3 = cKDTree(three[visible]).query(dots + float(bias[k].detach()) * rays, workers=-1)
                pairs.append((torch.tensor(rim[near]), hold, torch.tensor(s_.edge[use], dtype=torch.float32), torch.tensor(s_.out[use], dtype=torch.float32),
                              torch.tensor(size, dtype=torch.float32), torch.tensor(visible[near3]), torch.tensor(dots, dtype=torch.float32),
                              torch.tensor(rays, dtype=torch.float32), torch.tensor(normal[visible[near3]], dtype=torch.float32), torch.tensor(gap3 < 0.12, dtype=torch.float32)))
        loss, report = 0.0, [0.0, 0.0]
        early = max(0.0, 1 - step / (0.35 * rounds))
        for k, (near, (t, swell), edge, out, size, near3, dots, rays, normal, sure3) in enumerate(pairs):
            pixel = far[k].detach() * float(np.linalg.norm(np.linalg.inv(views[k].lens)[:, 1])) / seen[k].high      # metres per pixel there
            spot = (world[k, near[:, 0]] * (1 - t) + world[k, near[:, 1]] * t + swell - cameras[k]) @ lenses[k].T
            gap = spot[:, :2] / spot[:, 2:] * size - edge
            each = pixel[near[:, 0]]
            across = (gap * out).sum(1) * each
            # Where the outline lies far outside the body there is loose cloth in between, above all in short trousers.
            loose = torch.where(torch.tensor(thigh)[near[:, 0]], 0.015, 0.045)
            real = 1 if early > 0 else 1 / (1 + (torch.relu(-across.detach()) / loose) ** 2) ** 2
            line = real * huber(across, 0.02 + 0.05 * early) * trusted[near[:, 0]] + 0.02 * huber(gap.norm(dim=1) * each, 0.05)
            loss = loss + 1000 * line.mean()
            spot = picture[k] * size - 0.5
            grid = torch.stack([2 * (spot[:, 0] + 0.5) / size[0] - 1, 2 * (spot[:, 1] + 0.5) / size[1] - 1], -1)[None, None]
            over = torch.nn.functional.grid_sample(torch.tensor(seen[k].outside)[None, None], grid, align_corners=False, padding_mode="border")[0, 0, 0]
            loss = loss + 20000 * (huber(torch.relu(over - 0.5) * pixel, 0.02 + 0.05 * early) * trusted).mean()
            if len(dots):
                off = ((world[k, near3] - dots - bias[k] * rays) * normal).sum(1)
                loss = loss + 220 * (huber(off, 0.025 + 0.03 * early) * sure3).mean()
                report[1] += float(off.detach().abs().median()) / count
            for name, (x, y, trust) in seen[k].view.joints.items():
                if (name in JOINTS or name in marks) and trust > 0.3:
                    p = lenses[k] @ ((world[k, marks[name]] if name in marks else skeleton[k, bone[JOINTS[name]]]) - cameras[k])
                    miss = (p[:2] / p[2] * size - torch.tensor([x, y], dtype=torch.float32) * size).norm() * pixel.mean()
                    loss = loss + ((4.0 if name in marks else 0.4) + 12 * early) * trust * huber(miss, 0.05)
            report[0] += float(across.detach().abs().median()) / count
        tall = (points[:, crown, 1] - points[:, heel, 1]) / 100
        loss = loss + 4000 * (tall.mean() - height).pow(2)
        if level is not None:
            loss = loss + 5000 * (ground - level).pow(2)
        loss = loss + 0.22 * form.pow(2).sum() + 1.2 * bones_.pow(2).sum() * 4 + 1.5 * posture.pow(2).sum() + 60 * sway.pow(2).sum() + 0.5 * (limbs - start).pow(2).sum()
        loss = loss + WAVE * ((0.15 + 12 * tone ** 2) * own.pow(2)).sum()
        loss = loss + 1500 * bias.pow(2).sum() + 20 * torch.relu((control - kept).abs()).sum()
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        schedule.step()
        if step % 100 == 0 or step == rounds - 1:
            say(f"langkah {step:3} | garis tepi {report[0] * 1000:5.1f} mm | kedalaman {report[1] * 1000:5.1f} mm")
    with torch.no_grad():
        scale, stand = torch.zeros(CONTROLS), torch.zeros(CONTROLS)
        scale[at_bones] = torch.minimum(torch.maximum(bones_, low[at_bones]), high[at_bones])
        stand[at_posture] = torch.minimum(torch.maximum(posture, low[at_posture]), high[at_posture])
        person = Person(full_form.detach().clone(), scale, stand, own=(waves @ own).numpy().astype(float) / 1000)
    return person, dict(world=world.detach().numpy(), picture=picture.detach().numpy(), faces=faces)


# ---------------------------------------------------------------- a measuring tape

# Name: kind, height in the template (or share of the way along a limb).
RINGS = dict(dada=("trunk", 1.270), pinggang=("trunk", 1.120), perut=("trunk", 1.030), pinggul=("trunk", 0.880),
             paha=("thigh", 0.72), betis=("calf", 0.355), lengan_atas=("upper", 0.50), lengan_bawah=("fore", 0.22), pergelangan=("fore", 0.93))


class Tape:
    """Measures anybody in MHR at the same places, in centimetres."""

    def __init__(self, model):
        self.model = model
        zero = Person(torch.zeros(SHAPES), torch.zeros(CONTROLS), torch.zeros(CONTROLS))
        rest, joints = body.build(model, zero, correct=False)
        self.bone = {n: k for k, n in enumerate(body.bones(model))}
        data = np.load(f"{model.folder}/lod1.npz")
        index, weight = data["skin_indices"], data["skin_weights"]
        share = lambda names: (weight * np.isin(index, [k for n, k in self.bone.items() if any(p in n for p in names)])).sum(1)
        arm, leg = share(["l_uparm", "l_lowarm", "l_wrist"]), share(["l_upleg", "l_lowleg"])
        arms = share(["uparm", "lowarm", "wrist", "thumb", "index", "middle", "ring", "pinky"])
        faces = model.faces.numpy()
        sides = np.unique(np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1), axis=0)
        self.rings = {}
        for name, (kind, where) in RINGS.items():
            if kind in ("upper", "fore"):
                a, b = (joints[self.bone[n]] for n in (("l_uparm", "l_lowarm") if kind == "upper" else ("l_lowarm", "l_wrist")))
                level = (rest - a) @ (b - a) / ((b - a) @ (b - a)) - where
                near = np.linalg.norm(rest - a - np.clip((rest - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)[:, None] * (b - a), axis=1)
                mine = (arm > 0.5) & (near < 0.09)
            else:
                level = rest[:, 1] - where
                mine = dict(trunk=arms < 0.5, thigh=rest[:, 0] > 0, calf=rest[:, 0] > 0)[kind] & (np.abs(rest[:, 0]) < 0.32)
            cut = sides[mine[sides].all(1) & (np.sign(level[sides[:, 0]]) != np.sign(level[sides[:, 1]]))]
            t = level[cut[:, 0]] / (level[cut[:, 0]] - level[cut[:, 1]])
            self.rings[name] = (cut, t[:, None])
        # Where the seam of a shirt lies: the corner of the shoulder.
        def corner(side, sign):
            joint = joints[self.bone[f"{side}_uparm"]]
            near = np.flatnonzero(np.linalg.norm(rest - joint, axis=1) < 0.10)
            return int(near[(rest[near] @ [0.55 * sign, 0.83, 0]).argmax()])
        self.shoulders = corner("l", 1), corner("r", -1)

    def around(self, points: np.ndarray, name: str) -> tuple[float, np.ndarray]:
        cut, t = self.rings[name]
        ring = points[cut[:, 0]] * (1 - t) + points[cut[:, 1]] * t
        flat = ring - ring.mean(0)
        _, _, axes = np.linalg.svd(flat, full_matrices=False)
        flat = flat @ axes[:2].T
        return 100 * ConvexHull(flat).area, ring                # `area` is the length of the edge in two dimensions

    def __call__(self, person: Person) -> dict[str, float]:
        upright = Person(person.form, person.scale, torch.zeros(CONTROLS), own=person.own)
        points, joints = body.build(self.model, upright)
        at = lambda n: joints[self.bone[n]]
        result = {"tinggi": 100 * np.ptp(points[:, 1]), "lebar_bahu": 100 * np.linalg.norm(points[self.shoulders[0]] - points[self.shoulders[1]])}
        rings = {}
        for name in self.rings:
            result[name], rings[name] = self.around(points, name)
        for name in ("dada", "perut", "pinggul"):
            result[f"tebal_{name}"] = 100 * np.ptp(rings[name][:, 2])
        for name in ("dada", "pinggang", "pinggul"):
            result[f"lebar_{name}"] = 100 * np.ptp(rings[name][:, 0])
        result["panjang_lengan"] = 100 * (np.linalg.norm(at("l_uparm") - at("l_lowarm")) + np.linalg.norm(at("l_lowarm") - at("l_wrist")))
        result["panjang_kaki"] = 100 * (np.linalg.norm(at("l_upleg") - at("l_lowleg")) + np.linalg.norm(at("l_lowleg") - at("l_foot")))
        return result


def stoop(model, person: Person) -> dict[str, float]:
    """Posture in degrees: how far the upper back and the neck lean forward."""
    _, joints = body.build(model, person, correct=False)
    _, straight = body.build(model, Person(person.form, person.scale, torch.zeros(CONTROLS)), correct=False)
    bone = {n: k for k, n in enumerate(body.bones(model))}

    def lean(j, a, b):
        d = j[bone[b]] - j[bone[a]]
        return np.degrees(np.arctan2(d[2], d[1]))
    return {name: lean(joints, a, b) - lean(straight, a, b) for name, a, b in (("bungkuk_punggung", "c_spine1", "c_spine3"), ("condong_leher", "c_neck", "c_head"))}


def save(file, person: Person) -> None:
    np.savez_compressed(file, form=person.form, scale=person.scale, stand=person.stand, floor=person.floor,
                        own=np.zeros(0) if person.own is None else person.own)


def table(sizes: dict, tape: dict | None = None) -> str:
    """The sizes next to what a real tape says, if that was typed in."""
    lines = [f"{'':18}{'scan':>8}{'meteran':>10}{'selisih':>10}"]
    for name, value in sizes.items():
        real = (tape or {}).get(name)
        lines.append(f"{name:18}{value:8.1f}" + (f"{real:10.1f}{value - real:+10.1f}" if real else ""))
    return "\n".join(lines)


def show(views: list[View], found: dict, high: int = 700):
    """The body that was found, drawn over every photo. Green is its outline, so a mistake is easy to spot."""
    from PIL import Image
    sheets = []
    for k, view in enumerate(views):
        picture = view.photo if view.photo is not None else np.repeat((view.mask * 90 + 60).astype(np.uint8)[..., None], 3, 2)
        wide = round(picture.shape[1] * high / picture.shape[0])
        picture = cv2.resize(picture, (wide, high), interpolation=cv2.INTER_AREA)
        at = np.round(found["picture"][k] * [wide, high] * 16).astype(np.int32)
        filled = np.zeros((high, wide), np.uint8)
        for triangle in at[found["faces"]]:
            cv2.fillConvexPoly(filled, triangle, 255, shift=4)
        lines, _ = cv2.findContours(filled, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        picture = np.where(filled[..., None] > 0, 0.72 * picture + 0.28 * np.array([190, 255, 90]), picture).astype(np.uint8)
        sheets.append(cv2.drawContours(np.ascontiguousarray(picture), lines, -1, (60, 220, 60), 2))
    return Image.fromarray(np.hstack(sheets))
