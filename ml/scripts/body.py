"""A body that looks real (F2). Used by `ml/notebooks/avatar/21_badan.ipynb`.

The body of the avatar gives the measurements. Its form and the way it moves come from MHR (Meta, Apache 2.0), a model
made from thousands of scans of people: collar bones, shoulders and soft parts lie where they do on a real person, also
when a joint bends. Metres, y up, the user looks towards +z. "l" is the user's own left.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
import scipy.sparse as sp
import torch
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

import head_scan
import neck
import skin as skins

SHAPES, FACES, CONTROLS = 45, 72, 204


@dataclass
class Person:
    """One person in MHR: the form stays, the pose changes."""
    form: torch.Tensor                  # (45,) identity
    scale: torch.Tensor                 # (204,) lengths of the bones, zero for everything that is pose
    stand: torch.Tensor                 # (204,) the pose of the avatar the head was made for
    floor: np.ndarray = field(default_factory=lambda: np.zeros(3))
    own: np.ndarray | None = None       # per point of MHR: metres outwards, what makes this body differ from every body in MHR


def load(folder, correct: bool = True):
    from mhr import MHR
    model = MHR.from_files(folder=folder, device=torch.device("cpu"), lod=1, wants_pose_correctives=correct)
    model.folder = folder
    return model


def save(file, person: Person, pose: torch.Tensor, bust: "Bust") -> None:
    """Enough to build everything again, in any pose: the fine skin is the same for everyone."""
    np.savez_compressed(file, form=person.form, scale=person.scale, stand=person.stand, floor=person.floor, pose=pose,
                        own=np.zeros(0) if person.own is None else person.own,
                        **{f"bust_{name}": value for name, value in vars(bust).items()})


def reopen(file) -> tuple[Person, torch.Tensor, "Bust"]:
    data = np.load(file)
    own = data["own"] if "own" in data.files and len(data["own"]) else None
    person = Person(torch.tensor(data["form"]), torch.tensor(data["scale"]), torch.tensor(data["stand"]), data["floor"], own)
    return person, torch.tensor(data["pose"]), Bust(**{name[5:]: data[name] for name in data.files if name.startswith("bust_")})


def reopen_person(file) -> Person:
    """From `shape.save`, notebook 22."""
    data = np.load(file)
    return Person(torch.tensor(data["form"]), torch.tensor(data["scale"]), torch.tensor(data["stand"]), data["floor"], data["own"] if len(data["own"]) else None)


def names(model) -> list[str]:
    return [str(n) for n in model.character_torch.parameter_transform.parameter_names[:CONTROLS]]


def build(model, person: Person, pose: torch.Tensor | None = None, correct: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Points and joints in metres."""
    with torch.no_grad():
        points, state = model(person.form[None], (person.scale + (person.stand if pose is None else pose))[None], None, apply_correctives=correct)
    points = points[0].numpy() / 100
    if person.own is not None:
        points = points + person.own[:, None] * outwards(points, model.faces.numpy())
    return points + person.floor, state[0, :, :3].numpy() / 100 + person.floor


_links = {}


def outwards(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Which way is out, evened over a few centimetres, so that neighbours never cross when they move that way."""
    if len(points) not in _links:
        _links[len(points)] = head_scan._neighbours(faces, len(points))
    way = head_scan._normals(points, faces)
    for _ in range(12):
        way = 0.3 * way + 0.7 * (_links[len(points)] @ way)
    return way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)


def bones(model) -> list[str]:
    return [str(n) for n in model.character_torch.skeleton.joint_names]


def skeleton(model, person: Person, pose: torch.Tensor) -> torch.Tensor:
    """(joints, 8): place in metres, turn as a quaternion (x y z w), size."""
    character = model.character_torch
    full = torch.cat([person.scale + pose, torch.zeros(SHAPES + FACES)])[None]
    state = character.joint_parameters_to_skeleton_state(character.model_parameters_to_joint_parameters(full))[0]
    return torch.cat([state[:, :3] / 100 + torch.tensor(person.floor, dtype=torch.float32), state[:, 3:]], 1)


# ---------------------------------------------------------------- from the avatar to a person

def fit(model, points: np.ndarray, faces: np.ndarray, rounds: int = 420, say=print) -> Person:
    """Finds the person in MHR whose skin lies on this body. Head, hands and feet do not count: they have their own."""
    target = torch.tensor(points * 100, dtype=torch.float32)
    facing = torch.tensor(head_scan._normals(points, faces), dtype=torch.float32)
    label = names(model)
    is_scale = torch.tensor([n.startswith("scale_") for n in label])
    free = torch.ones(CONTROLS, dtype=torch.bool)
    limits = model.character_torch.parameter_limits
    low, high = torch.full((CONTROLS,), -0.3), torch.full((CONTROLS,), 0.3)
    for i, a, b in zip(limits.minmax_parameter_index.tolist(), limits.minmax_min.tolist(), limits.minmax_max.tolist()):
        if i < CONTROLS:
            low[i], high[i] = a, b
    fingers = ("thumb", "index", "middle", "ring", "pinky", "eye", "flexible", "jaw", "head", "neck_t", "neck_l", "ball", "foot")
    for i, n in enumerate(label):
        free[i] = not any(f in n for f in fingers) and (i < 6 or low[i] < high[i])
    low[:3], high[:3], low[3:6], high[3:6] = -200, 200, -0.3, 0.3

    form = torch.zeros(SHAPES, requires_grad=True)
    control = torch.zeros(CONTROLS, requires_grad=True)
    with torch.no_grad():
        rest, _ = model(form[None], control[None], None, apply_correctives=False)
        rest = rest[0]
    # Ends of the body that are easy to find on both: crown, fingertips, heels.
    ends = lambda p: [int(p[:, 1].argmax()), int(p[:, 0].argmax()), int(p[:, 0].argmin()),
                      int((p[:, 2] + 9 * (p[:, 1] > p[:, 1].min() + 6) + 9 * (p[:, 0] < 0)).argmin()), int((p[:, 2] + 9 * (p[:, 1] > p[:, 1].min() + 6) + 9 * (p[:, 0] > 0)).argmin())]
    mine, theirs = ends(rest), ends(target)
    top, bottom = rest[:, 1].max(), rest[:, 1].min()
    share = (rest[:, 1] - bottom) / (top - bottom)
    wrist = rest[:, 0].abs() < 0.80 * rest[:, 0].abs().max()
    counts = torch.where((share < 0.855) & (share > 0.055) & wrist)[0]
    t_share = (target[:, 1] - target[:, 1].min()) / (target[:, 1].max() - target[:, 1].min())
    t_counts = torch.where((t_share < 0.84) & (t_share > 0.06) & (target[:, 0].abs() < 0.76 * target[:, 0].abs().max()))[0]
    tree = cKDTree(target.numpy())
    optimiser = torch.optim.Adam([{"params": [control], "lr": 0.02}, {"params": [form], "lr": 0.03}])
    lengths = torch.where(torch.arange(CONTROLS) < 3, 25.0, 1.0)            # moving the body is counted in centimetres
    for step in range(rounds):
        used = torch.clamp(control * lengths, low, high) * free
        skin, _ = model(form[None], used[None], None, apply_correctives=False)
        skin = skin[0]
        far = (skin[mine] - target[theirs]).pow(2).sum(1).mean()
        loss = far * (0.05 if step < 120 else 0.002)
        if step >= 60:
            if step % 5 == 0:
                now = skin.detach()
                normal = torch.tensor(head_scan._normals(now.numpy(), model.faces.numpy()), dtype=torch.float32)
                gap, near = tree.query(now[counts].numpy(), k=6)
                agree = (facing[near] * normal[counts][:, None]).sum(-1).numpy()
                best = np.argmin(gap + 6 * (1 - agree), axis=1)
                hit = torch.tensor(near[np.arange(len(near)), best])
                sure = torch.tensor((agree[np.arange(len(near)), best] > 0.6), dtype=torch.float32)
                back = torch.tensor(cKDTree(now.numpy()).query(target[t_counts].numpy())[1])
            away = ((skin[counts] - target[hit]) * facing[hit]).sum(1)
            other = ((skin[back] - target[t_counts]) * facing[t_counts]).sum(1)
            loss = loss + (sure * torch.nn.functional.huber_loss(away, torch.zeros_like(away), delta=1.5, reduction="none")).mean()
            loss = loss + 0.5 * torch.nn.functional.huber_loss(other, torch.zeros_like(other), delta=1.5)
        loss = loss + 0.004 * form.pow(2).mean() * 10 + 0.02 * (used * is_scale).pow(2).sum() + 0.01 * used[6:136].pow(2).sum()
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        if step % 60 == 0 or step == rounds - 1:
            say(f"langkah {step:3} | meleset {away.detach().abs().median() * 10 if step >= 60 else far.detach().sqrt() * 10:.1f} mm")
    used = (torch.clamp(control * lengths, low, high) * free).detach()
    return Person(form.detach(), used * is_scale, used * ~is_scale)


# ---------------------------------------------------------------- a relaxed pose

# Nobody stands like a drawing: the weight is on one leg, the hips tilt, the shoulders tilt back a little, no two arms hang
# alike, and fingers curl more towards the little finger.
FINGERS = dict(index=(0.20, 0.38, 0.22), middle=(0.32, 0.46, 0.28), ring=(0.40, 0.50, 0.30), pinky=(0.44, 0.46, 0.30))
ARMS = {                                # directions: outwards, up, forward. `grip`: how much the fingers curl
    "l": dict(upper=(0.190, -0.975, -0.060), lower=(0.045, -0.955, 0.270), across=(-0.45, 0.10, 0.89), grip=1.00),
    "r": dict(upper=(0.172, -0.980, 0.000), lower=(0.025, -0.970, 0.230), across=(-0.30, 0.05, 0.95), grip=0.80),
}
FEET = {"r": dict(at=(-0.088, 0.000), out=9), "l": dict(at=(0.128, 0.050), out=20)}      # sideways, forward; degrees outwards


def relax(model, person: Person, room: float = 0.012, tries: int = 7) -> torch.Tensor:
    """The pose of someone who waits, as controls for `build`. Every body needs its own: the arms hang as far out as belly
    and hips ask for. `room`: metres between arm and body, for the clothes."""
    data = np.load(f"{model.folder}/lod1.npz")
    index, weight, bone = data["skin_indices"], data["skin_weights"], bones(model)
    share = lambda side, parts: (weight * np.isin(index, [k for k, n in enumerate(bone) if (side is None or n.startswith(side)) and any(p in n for p in parts)])).sum(1)
    lower = ("lowarm", "wrist", "thumb", "index", "middle", "ring", "pinky")
    rest = share(None, lower + ("uparm", "clavicle")) < 0.05
    out = {"l": 0.0, "r": 0.0}
    for _ in range(tries):
        pose = _relax(model, person, out)
        points, _ = build(model, person, pose)
        way = outwards(points, model.faces.numpy())
        trunk = np.flatnonzero(rest)
        tree, lacks = cKDTree(points[trunk]), {}
        for side in "lr":
            arm = points[share(side, lower) > 0.6]
            _, near = tree.query(arm, k=4)
            away = np.einsum("nkx,nkx->nk", arm[:, None] - points[trunk][near], way[trunk][near]).mean(1)
            lacks[side] = room - np.percentile(away, 0.5)
        if max(lacks.values()) < 0.003:
            break
        for side in "lr":
            out[side] += np.clip(lacks[side] / 0.45, 0, 0.12)   # half a metre below the shoulder
    return pose


def _relax(model, person: Person, out: dict, rounds: int = 400) -> torch.Tensor:
    label, bone = names(model), bones(model)
    at = {n: k for k, n in enumerate(bone)}
    index = {n: k for k, n in enumerate(label)}
    start = person.stand.clone()
    base = skeleton(model, person, start).detach()
    # Feet flat on the floor, however somebody leans in the photos.
    level = skeleton(model, person, torch.zeros(CONTROLS)).detach()
    level[:, 1] -= float(build(model, person, torch.zeros(CONTROLS))[0][:, 1].min())
    pose = start.clone()
    for side in "lr":
        grip = ARMS[side]["grip"]
        for finger, bend in FINGERS.items():
            for k, b in enumerate(bend, 1):
                pose[index[f"{side}_{finger}{k}_rz"]] = b * grip
        for name, b in (("thumb0_rz", 0.12), ("thumb0_ry", 0.28), ("thumb1_rz", 0.10), ("thumb2_rz", 0.22), ("thumb3_rz", 0.15)):
            pose[index[f"{side}_{name}"]] = b
        for finger, spread in (("index", -0.03), ("ring", 0.04), ("pinky", 0.10)):
            pose[index[f"{side}_{finger}1_ry"]] = -spread
    arm = [f"{s}_{n}" for s in "lr" for n in ("uparm_twist", "uparm_ry", "uparm_rz", "elbow_bend", "lowarm_twist", "wrist_ry", "wrist_rz")]
    rest = [f"{s}_{n}" for s in "lr" for n in ("upleg_twist", "upleg_ry", "upleg_rz", "knee_bend", "lowleg_twist", "foot_bend", "foot_lean0")]
    rest += ["root_tx", "root_ty", "root_tz", "root_ry", "root_rz", "root_rx", "spine_lean0", "spine_lean1", "spine_bend0", "spine_twist0", "neck_lean", "head_lean",
             "l_clavicle_ry", "r_clavicle_ry"]
    use = torch.zeros(CONTROLS, dtype=torch.bool)
    use[[index[n] for n in arm + rest]] = True
    limits = model.character_torch.parameter_limits
    low, high = torch.full((CONTROLS,), -9.0), torch.full((CONTROLS,), 9.0)
    for i, a, b in zip(limits.minmax_parameter_index.tolist(), limits.minmax_min.tolist(), limits.minmax_max.tolist()):
        if i < CONTROLS:
            low[i], high[i] = a, b
    low[index["root_ty"]], high[index["root_ty"]] = -200, 200
    unit = torch.where(torch.arange(CONTROLS) < 3, 10.0, 1.0)
    # The controls of the right side are mirrored, so the left is a fair start for both.
    change = torch.zeros(CONTROLS, requires_grad=True)
    optimiser = torch.optim.Adam([change], lr=0.02)
    toward = lambda a, b: (b - a) / (b - a).norm()
    goal = lambda v, sign: torch.tensor([v[0] * sign, v[1], v[2]]) / np.linalg.norm(v)
    for step in range(rounds):
        now = pose + change * use * unit
        s = skeleton(model, person, now)
        p = lambda n: s[at[n], :3]
        loss = 0.02 * (change * use)[6:].pow(2).sum()
        for side, sign in (("l", 1), ("r", -1)):
            wider = np.array([out[side], 0, 0])
            a = ARMS[side] | dict(upper=ARMS[side]["upper"] + wider, lower=ARMS[side]["lower"] + 0.8 * wider)
            loss = loss + (toward(p(f"{side}_uparm"), p(f"{side}_lowarm")) - goal(a["upper"], sign)).pow(2).sum()
            loss = loss + (toward(p(f"{side}_lowarm"), p(f"{side}_wrist")) - goal(a["lower"], sign)).pow(2).sum()
            loss = loss + 0.5 * (toward(p(f"{side}_pinky1"), p(f"{side}_index1")) - goal(a["across"], sign)).pow(2).sum()
            loss = loss + 0.5 * (toward(p(f"{side}_wrist"), p(f"{side}_middle1")) - goal((-0.04, -0.98, 0.14), sign)).pow(2).sum()
            foot, ball = p(f"{side}_foot"), p(f"{side}_ball")
            where = torch.tensor([FEET[side]["at"][0], level[at[f"{side}_foot"], 1].item(), FEET[side]["at"][1]])
            splay = np.radians(FEET[side]["out"])
            flat = level[at[f"{side}_ball"], :3] - level[at[f"{side}_foot"], :3]
            reach = float(torch.hypot(flat[0], flat[2]))
            way = torch.tensor([sign * np.sin(splay) * reach, float(flat[1]), np.cos(splay) * reach], dtype=torch.float32)
            loss = loss + 60 * (foot - where).pow(2).sum() + 60 * (ball - foot - way).pow(2).sum()
        hips = p("l_upleg") - p("r_upleg")                      # the hip of the leg that carries is higher
        loss = loss + 8 * (hips[1] / hips.norm() + 0.050).pow(2)
        shoulders = p("l_uparm") - p("r_uparm")
        loss = loss + 8 * (shoulders[1] / shoulders.norm() - 0.022).pow(2)
        loss = loss + 20 * (p("root")[0] + 0.030).pow(2) + 20 * (p("c_head")[0] + 0.018).pow(2)
        turned = s[at["c_head"], 3:7] - base[at["c_head"], 3:7]         # the head stays level
        loss = loss + 6 * turned.pow(2).sum() + 10 * (p("c_head")[2] - base[at["c_head"], 2] - 0.022).pow(2)
        loss = loss + 5 * torch.relu(low - now).pow(2).sum() + 5 * torch.relu(now - high).pow(2).sum()
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
    return (pose + change * use * unit).detach()


# ---------------------------------------------------------------- a finer skin

@dataclass
class Skinned:
    """The fine skin of the body. `weave` makes its points from the points of MHR, `bulge` rounds what lies in between."""
    faces: np.ndarray                   # on the points of the texture: a point on a seam of the texture is there twice
    weave: list                         # per step: the triangles before it, and the sides that were cut in two
    same: np.ndarray                    # point of the texture -> point of the surface
    old: np.ndarray                     # point of the texture before refinement -> point of MHR
    places: np.ndarray                  # in the texture, 0...1
    chart: np.ndarray                   # which piece of the texture, per point
    plan: np.ndarray                    # place in the template, the same for everyone (metres)
    toes: np.ndarray | None = None      # how far `add_toes` moved every point
    flat: np.ndarray | None = None      # the template before that


def _halves(faces: np.ndarray, split: np.ndarray, count: int, sides: np.ndarray, which: np.ndarray) -> np.ndarray:
    """Cuts the marked sides in two; every triangle becomes one to four."""
    new = np.full(len(sides), -1)
    new[split] = count + np.arange(split.sum())
    mid = new[which]                                            # (triangles, 3): between corner k and k + 1
    many = (mid >= 0).sum(1)
    result = [faces[many == 0]]
    a, m = faces[many == 3], mid[many == 3]
    for t in ((a[:, 0], m[:, 0], m[:, 2]), (m[:, 0], a[:, 1], m[:, 1]), (m[:, 2], m[:, 1], a[:, 2]), (m[:, 0], m[:, 1], m[:, 2])):
        result.append(np.stack(t, 1))
    for k in range(3):
        one = (many == 1) & (mid[:, k] >= 0)
        a, m = np.roll(faces[one], -k, 1), mid[one, k]
        result += [np.stack([a[:, 0], m, a[:, 2]], 1), np.stack([m, a[:, 1], a[:, 2]], 1)]
        two = (many == 2) & (mid[:, k] < 0)                     # side k stays whole
        a, m = np.roll(faces[two], -k, 1), np.roll(mid[two], -k, 1)
        result += [np.stack([a[:, 0], a[:, 1], m[:, 1]], 1), np.stack([a[:, 0], m[:, 1], m[:, 2]], 1), np.stack([m[:, 2], m[:, 1], a[:, 2]], 1)]
    return np.vstack(result)


def _wanted(p: np.ndarray) -> np.ndarray:
    """The longest side of a triangle, in metres: small where there are knuckles, toes, or the edge of the scan."""
    x = np.abs(p[:, 0])
    toes_ = (x < 0.3) & (p[:, 1] < 0.05) & (p[:, 2] > 0.03)
    neck_ = np.linalg.norm(p - [0, 1.37, -0.02], axis=1) < 0.24
    return np.where((x > 0.47) | toes_, 0.0016, np.where((x > 0.2) | neck_, 0.005, 0.009))


def refine(assets, wanted=_wanted) -> Skinned:
    """The skin of MHR in smaller triangles."""
    data = np.load(f"{assets}/lod1.npz")
    template = data["base_shape"].astype(float) / 100
    trunk = (template[data["faces"]][:, :, 1] < 1.475).all(1)  # the head is scanned, not made here
    faces, places = data["texcoord_faces"][trunk].astype(np.int64), data["texcoords"].astype(float)
    used, faces = np.unique(faces, return_inverse=True)
    faces, places = faces.reshape(-1, 3), places[used]
    old = np.empty(len(places), int)
    old[faces] = data["faces"][trunk]
    _, chart = sp.csgraph.connected_components(sp.coo_matrix((np.ones(len(faces) * 2), (np.r_[faces[:, 0], faces[:, 1]], np.r_[faces[:, 1], faces[:, 2]])), (len(places),) * 2), directed=False)
    plan, weave = template[old], []
    for _ in range(4):
        three = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
        sides, which = np.unique(np.sort(three, axis=1), axis=0, return_inverse=True)
        which = which.reshape(3, -1).T
        long = np.linalg.norm(plan[sides[:, 0]] - plan[sides[:, 1]], axis=1)
        middle = plan[sides].mean(1).round(6)
        split = long > wanted(middle)
        if not split.any():
            break
        count, before = len(plan), faces
        faces = _halves(faces, split, count, sides, which)
        weave.append((before, sides[split]))
        plan = np.vstack([plan, plan[sides[split]].mean(1)])
        places = np.vstack([places, places[sides[split]].mean(1)])
        chart = np.r_[chart, chart[sides[split, 0]]]
    _, same = np.unique(plan.round(6), axis=0, return_inverse=True)
    return Skinned(faces, weave, same.ravel(), old, places, chart, plan)


def fine(skin: Skinned, points: np.ndarray) -> np.ndarray:
    """The points of the fine skin (one per point of the texture) for points of MHR in any pose."""
    p = points[skin.old]
    for faces, sides in skin.weave:
        normal = _even_normals(p, faces, skin.same[:len(p)])
        a, b = sides.T
        d = p[b] - p[a]
        round_ = ((d * normal[a]).sum(1, keepdims=True) * normal[a] - (d * normal[b]).sum(1, keepdims=True) * normal[b]) / 8
        p = np.vstack([p, (p[a] + p[b]) / 2 - round_])          # the middle of a curve that meets both ends squarely
    if skin.toes is not None:
        for sign in (1, -1):                                    # toes turn along with the front of the foot
            front = (skin.flat[:, 0] * sign > 0) & (skin.flat[:, 1] < 0.06) & (skin.flat[:, 2] > 0.03)
            a, b = skin.flat[front], p[front]
            u, size, vt = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
            p[front] = b + skin.toes[front] @ (u @ vt) * (size.sum() / ((a - a.mean(0)) ** 2).sum())
    return p


# The left foot in the template: per toe the middle and its half width, the tip, where the gap to the next one starts, and
# its strip on the toeless foot of MHR (sideways, metres).
TOES = (dict(x=(0.1660, 0.1680), half=0.0122, tip=0.1290, web=0.096, strip=(0.1530, 0.1815), thick=0.0098, nail=1.25),
        dict(x=(0.1895, 0.1884), half=0.0083, tip=0.1285, web=0.099, strip=(0.1815, 0.1998), thick=0.0078, nail=1.05),
        dict(x=(0.2068, 0.2045), half=0.0078, tip=0.1210, web=0.096, strip=(0.1998, 0.2155), thick=0.0074, nail=1.00),
        dict(x=(0.2230, 0.2196), half=0.0076, tip=0.1120, web=0.089, strip=(0.2155, 0.2308), thick=0.0071, nail=0.95),
        dict(x=(0.2395, 0.2345), half=0.0078, tip=0.1005, web=0.078, strip=(0.2308, 0.2545), thick=0.0068, nail=0.90))


def _toe(t: dict, along: np.ndarray) -> tuple[np.ndarray, ...]:
    """Middle, half width, height of the middle and half thickness; `along`: 0 at the gap, 1 where the round tip starts."""
    a = np.clip(along, -0.4, 1.3)
    slim = 1 - 0.15 * _gauss(a - 0.42, 0.30)                     # narrower behind the pad
    thick = t["thick"] * (1.10 - 0.10 * a) * slim
    high = thick + 0.0004 + 0.0052 * _gauss(a - 0.18, 0.42)      # it arches, and the pad rests on the floor
    return t["x"][0] + (t["x"][1] - t["x"][0]) * a, t["half"] * slim, high, thick


def add_toes(skin: Skinned) -> None:
    """The foot of MHR ends like a sock. Here its front becomes five toes: every strip of the sock is wrapped around a toe."""
    step = head_scan._step
    skin.flat, skin.toes = skin.plan.copy(), np.zeros_like(skin.plan)
    for sign in (1, -1):
        foot = np.flatnonzero((skin.plan[:, 0] * sign > 0) & (skin.plan[:, 1] < 0.045) & (skin.plan[:, 2] > 0.035))
        p = skin.plan[foot] * [sign, 1, 1]
        grid = np.arange(0.152, 0.2585, 0.001)
        front = np.array([p[np.abs(p[:, 0] - x) < 0.0010, 2].max(initial=0.035) for x in grid])
        front = gaussian_filter(front, 1.0, mode="nearest")
        ends = np.interp(np.clip(p[:, 0], 0.162, 0.2465), grid, front)       # its sides are too steep to tell
        edges = np.array([t["strip"][0] for t in TOES] + [TOES[-1]["strip"][1]])
        which = np.clip(np.searchsorted(edges, p[:, 0]) - 1, 0, 4)
        web = np.interp(p[:, 0], [np.mean(t["strip"]) for t in TOES], [t["web"] for t in TOES])
        goal, ahead = p.copy(), p[:, 2].copy()
        for k, t in enumerate(TOES):
            mine = which == k
            q = p[mine]
            low, high = t["strip"]
            u = np.clip((q[:, 0] - (low + high) / 2) / ((high - low) / 2), -1, 1)
            cap = 1.05 * t["half"]                              # length of the round tip
            z = q[:, 2] + (t["tip"] - ends[mine]) * step(q[:, 2], ends[mine] - (0.030, 0.030, 0.032, 0.040, 0.045)[k], ends[mine] - 0.004)
            ahead[mine] = z
            e = np.clip((z - (t["tip"] - cap)) / (cap * (0.96, 0.96, 0.94, 0.90, 0.90)[k]), 0, 1)
            middle = 0.0125 + 0.05 * np.clip(0.11 - q[:, 2], 0, 0.05)
            v = np.clip((q[:, 1] - middle) / (0.0105 + 0.05 * np.clip(0.11 - q[:, 2], 0, 0.05)), -1, 1)
            # Between two toes the sock has no sides, so its top and bottom are folded down there.
            inner = ((u < 0) & (k > 0)) | ((u > 0) & (k < 4))
            side = np.abs(u)
            v = np.where(inner, np.sign(v) * np.maximum(np.abs(v), 0.9 * (1 - e)) * (1 - step(side, 0.52, 1.0)), v)
            u = np.where(inner, np.sign(u) * np.minimum(side / 0.72, 1), u)
            fold = inner * step(side, 0.80, 0.98)               # and far back, so that there is air between the toes
            z = z - fold * np.clip(z - t["web"], 0, None) * 0.9
            e = e * (1 - fold)
            # From a box to a ball.
            a, b, c = u, v, e
            x1 = a * np.sqrt(np.maximum(1 - b * b / 2 - c * c / 2 + b * b * c * c / 3, 0))
            y1 = b * np.sqrt(np.maximum(1 - a * a / 2 - c * c / 2 + a * a * c * c / 3, 0))
            z1 = c * np.sqrt(np.maximum(1 - a * a / 2 - b * b / 2 + a * a * b * b / 3, 0))
            long = np.sqrt(x1 ** 2 + y1 ** 2 + z1 ** 2)
            x1, y1, z1 = (w / np.maximum(long, 0.3) for w in (x1, y1, z1))
            x0, wide, y0, thick = _toe(t, (z - t["web"]) / (t["tip"] - cap - t["web"]))
            goal[mine] = np.column_stack([x0 + wide * x1, y0 + thick * y1, np.where(e > 0, t["tip"] - cap + cap * z1, z)])
        share = step(ahead, web - 0.016, web + 0.006)[:, None]
        skin.toes[foot] = (goal - p) * share * [sign, 1, 1]
    # Smooth where strips meet, in pairs of steps so that nothing gets thinner.
    count = skin.same.max() + 1
    first = np.unique(skin.same, return_index=True)[1]
    links = head_scan._neighbours(skin.same[skin.faces], count)
    done, zone = (skin.flat + skin.toes)[first], (np.linalg.norm(skin.toes, axis=1) > 1e-5)[first][:, None]
    for _ in range(12):
        done = done + 0.50 * zone * (links @ done - done)
        done = done - 0.52 * zone * (links @ done - done)
    skin.toes = done[skin.same] - skin.flat
    skin.plan = skin.flat + skin.toes


def toes() -> list["Finger"]:
    """For the nails and the folds."""
    result = []
    for side, sign in (("l", 1), ("r", -1)):
        for k, t in enumerate(TOES):
            cap = 1.05 * t["half"]
            spots = []
            for a in (0.0, 0.45, 0.95):
                x, _, y, _ = _toe(t, np.array(a))
                spots.append([x * sign, y, t["web"] + a * (t["tip"] - cap - t["web"])])
            x, _, y, _ = _toe(t, np.array(1.0))
            tip = np.array([x * sign, y, t["tip"]])
            back = np.array([0, 0.96, 0.28 if k else 0.18])
            result.append(Finger(side, f"toe{k + 1}", np.array(spots + [tip]), tip, back / np.linalg.norm(back), t["half"] * (0.86 if k else 0.95), t["nail"], 0.0026 if k else 0.0034))
    return result


def _even_normals(points, faces, same) -> np.ndarray:
    corner = points[faces]
    out = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    total = np.zeros((same.max() + 1, 3))
    for k in range(3):
        np.add.at(total, same[faces[:, k]], out)
    total /= np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-12)
    return total[same]


# ---------------------------------------------------------------- the texture

# Pieces of the texture: left, bottom (pixels) and metres per pixel. Hands and arms get the most, they are seen the most.
ROOMS = {"l_hand": (8, 8, 0.00015), "r_hand": (2056, 8, 0.00015), "l_arm": (8, 1420, 0.00023), "r_arm": (2056, 1420, 0.00023),
         "trunk": (8, 2660, 0.00050), "l_leg": (2056, 2660, 0.00050), "r_leg": (2950, 2660, 0.00050),
         "l_top": (8, 4430, 0.00018), "l_sole": (1650, 4430, 0.00018), "r_top": (8, 5220, 0.00018), "r_sole": (1650, 5220, 0.00018)}
SPAN = dict(hand=(2040, 1405), arm=(2040, 1230), trunk=(2040, 1760), leg=(880, 1630), top=(1630, 780), sole=(1630, 780))
FACTOR = {"hand": (0.63, 0.67), "arm": (2.19, 2.31), "trunk": (2.0, 1.8), "leg": (1.69, 1.86), "top": (2.15, 2.25), "sole": (2.25, 2.42)}   # metres per unit of the first layout


def lay_out(skin: Skinned) -> np.ndarray:
    """Moves the pieces of the texture to their rooms. Returns the piece of every point."""
    piece = np.empty(len(skin.plan), dtype="<U8")
    places = np.zeros_like(skin.places)
    for number in range(skin.chart.max() + 1):
        mine = skin.chart == number
        p = skin.plan[mine]
        low, high = p.min(0), p.max(0)
        side = "l" if p[:, 0].mean() > 0 else "r"
        if low[1] > 0.6 and np.abs(p[:, 0]).max() < 0.4 and np.ptp(p[:, 0]) > 0.4:
            name = "trunk"
        elif np.abs(p[:, 0]).min() > 0.45:
            name = f"{side}_hand"
        elif low[1] > 0.9:
            name = f"{side}_arm"
        elif high[1] > 0.5:
            name = f"{side}_leg"
        else:
            name = f"{side}_top" if high[1] > 0.06 else f"{side}_sole"
        left, bottom, unit = ROOMS[name]
        kind = name.split("_")[-1]
        at = skin.places[mine] * FACTOR[kind]
        if name == "trunk":                                     # the head has a texture of its own
            at = at - at.min(0)
        else:
            at = at - at.min(0)
        places[mine] = (at / unit + [left, bottom]) / [skins.WIDE, skins.HIGH]
        piece[mine] = name
    skin.places = places
    return piece


# How more melanin and more blood change a colour, in logarithms of red, green and blue.
MELANIN, BLOOD = np.array([-0.10, -0.20, -0.31], np.float32), np.array([-0.02, -0.17, -0.11], np.float32)


@dataclass
class Finger:
    side: str
    name: str
    joint: np.ndarray                   # knuckle, middle joint, last joint, end of the bone
    tip: np.ndarray                     # the outermost skin
    back: np.ndarray                    # towards the back of the hand
    wide: float                         # half the width of the last part
    nail: float = 1.75                  # length of the nail, in half widths
    bare: float = 0.0010                # how much skin there is before it


def fingers(model, person_free_points: np.ndarray, weights: tuple[np.ndarray, np.ndarray]) -> list[Finger]:
    """The fingers in the template. Which side is the back is found by bending them a little."""
    zero = Person(torch.zeros(SHAPES), torch.zeros(CONTROLS), torch.zeros(CONTROLS))
    label, bone = names(model), bones(model)
    rest = skeleton(model, zero, torch.zeros(CONTROLS)).numpy()
    index, weight = weights
    result = []
    for side in "lr":
        for name in ("thumb", "index", "middle", "ring", "pinky"):
            at = [bone.index(f"{side}_{name}{k}") for k in (1, 2, 3)] + [bone.index(f"{side}_{name}_null")]
            bent = torch.zeros(CONTROLS)
            bent[label.index(f"{side}_{name}3_rz")] = 0.2
            towards = skeleton(model, zero, bent).numpy()[at[3], :3] - rest[at[3], :3]
            joint = rest[at, :3]
            axis = (joint[3] - joint[2]) / np.linalg.norm(joint[3] - joint[2])
            back = -(towards - axis * (towards @ axis))
            back /= np.linalg.norm(back)
            mine = (weight * (index == at[2])).sum(1) > 0.6
            p = person_free_points[mine] - joint[2]
            along = p @ axis
            tip = joint[2] + axis * np.percentile(along, 99.5)
            across = np.cross(axis, back)
            wide = np.percentile(np.abs(p @ across)[along > 0.3 * along.max()], 92)
            result.append(Finger(side, name, joint, tip, back, float(wide), 1.6 if name == "thumb" else 1.75))
    return result


def _gauss(x, size):
    return np.exp(-(x / size) ** 2)


class Noise:
    """Smooth random spots in space, so they run on over every seam of the texture."""

    def __init__(self, seed: int):
        rng = np.random.default_rng(seed)
        self.blocks = [gaussian_filter(rng.normal(size=(48,) * 3), 1.0, mode="wrap") for _ in range(6)]
        self.blocks = [b / b.std() for b in self.blocks]

    def __call__(self, points: np.ndarray, size: float, number: int) -> np.ndarray:
        at = (points / (size / 2.2)).T % 48
        return map_coordinates(self.blocks[number], at, order=1, mode="grid-wrap").astype(np.float32)


def _net(seed: int, cells: int = 90, size: int = 1024) -> np.ndarray:
    """The fine lines of skin: a net of small fields, 1 on a line, 0 inside a field. Repeats without a seam."""
    rng = np.random.default_rng(seed)
    grid = (np.stack(np.meshgrid(np.arange(cells), np.arange(cells)), -1).reshape(-1, 2) + rng.uniform(0.1, 0.9, (cells * cells, 2))) / cells
    around = np.vstack([grid + [a, b] for a in (-1, 0, 1) for b in (-1, 0, 1)])
    y, x = np.mgrid[0:size, 0:size] / size
    far, _ = cKDTree(around).query(np.column_stack([x.ravel(), y.ravel()]), k=2, workers=-1)
    gap = (far[:, 1] - far[:, 0]).reshape(size, size) * cells
    return np.exp(-(gap / 0.16) ** 2).astype(np.float32)


def veins(skin: Skinned, hands: list[Finger], model, seed: int = 4) -> np.ndarray:
    """Points along the veins on the backs of the hands and the forearms, in the template."""
    plan, normals = skin.plan, _even_normals(skin.plan, skin.faces, skin.same)
    rng = np.random.default_rng(seed)
    zero = Person(torch.zeros(SHAPES), torch.zeros(CONTROLS), torch.zeros(CONTROLS))
    rest, bone = skeleton(model, zero, torch.zeros(CONTROLS)).numpy()[:, :3], bones(model)
    result = []
    for side in "lr":
        finger = {f.name: f for f in hands if f.side == side}
        back = np.mean([finger[n].back for n in ("index", "middle", "ring")], axis=0)
        wrist, elbow = rest[bone.index(f"{side}_wrist")], rest[bone.index(f"{side}_lowarm")]
        across = finger["pinky"].joint[0] - finger["index"].joint[0]
        between = lambda a, b, t=0.5: finger[a].joint[0] * (1 - t) + finger[b].joint[0] * t
        spot = lambda t, s: wrist + (elbow - wrist) * t + across * s
        middle = lambda t, s: between("middle", "ring") * (1 - t) + wrist * t + across * s
        paths = [[between("index", "middle"), middle(0.35, -0.22), middle(0.75, -0.30), spot(0.0, -0.34), spot(0.25, -0.42), spot(0.55, -0.36), spot(0.95, -0.25)],
                 [between("middle", "ring"), middle(0.30, -0.05), middle(0.55, 0.02), middle(0.80, 0.16), spot(0.05, 0.22), spot(0.30, 0.38), spot(0.62, 0.34)],
                 [between("ring", "pinky"), middle(0.38, 0.26), middle(0.55, 0.05)],
                 [middle(0.35, -0.22), middle(0.48, -0.08), middle(0.55, 0.03)],
                 [spot(0.25, -0.42), spot(0.38, -0.10), spot(0.52, 0.12), spot(0.62, 0.34)]]
        skin_here = (plan[:, 0] * (1 if side == "l" else -1) > 0.25) & (normals @ back > 0.25)
        tree, there = cKDTree(plan[skin_here]), plan[skin_here]
        for path in paths:
            path = np.array(path)
            t = np.linspace(0, len(path) - 1, 60 * len(path))
            line = np.column_stack([np.interp(t, np.arange(len(path)), path[:, k]) for k in range(3)])
            line = gaussian_filter(line, (18, 0), mode="nearest") + gaussian_filter(rng.normal(0, 1, line.shape), (22, 0)) * 0.014
            line = there[tree.query(line + back * 0.02)[1]]
            result.append(gaussian_filter(line, (5, 0), mode="nearest"))
    return np.vstack(result)


def paint(skin: Skinned, points: np.ndarray, hands: list[Finger], vein: np.ndarray, tone: np.ndarray, grain: np.ndarray, seed: int = 7) -> skins.Skin:
    """The texture of the body. `tone`: the even colour of this person's own neck. `grain`: skin like on the own cheeks,
    from `own_grain`. `hands`: fingers and toes. What changes over the body is melanin and blood, like in real skin."""
    normals = _even_normals(skin.plan, skin.faces, skin.same)
    values, there = skins._fill(skin.places, skin.faces, np.hstack([skin.plan, normals]))
    here = np.flatnonzero(there)
    values = values.reshape(-1, 6)[here]
    colour = np.zeros((skins.HIGH, skins.WIDE, 3), np.float32)
    relief, shine = np.zeros((skins.HIGH, skins.WIDE), np.float32), np.full((skins.HIGH, skins.WIDE), 0.52, np.float32)
    tools = dict(noise=Noise(seed), vein=cKDTree(vein), net=_net(seed), grain=grain, hands=hands, tone=np.log(np.maximum(tone, 0.002)))
    for k in range(0, len(here), 800_000):                      # in pieces, to spare the memory
        some = here[k:k + 800_000]
        logs, height, rough, unit = _pixels(values[k:k + 800_000], some, **tools)
        colour.reshape(-1, 3)[some] = np.exp(logs)
        relief.reshape(-1)[some] = height / unit * skins.FINE   # in pixels, whatever their size
        shine.reshape(-1)[some] = np.clip(rough, 0.2, 0.9)
    del values
    return skins.Skin(points, skin.faces, skin.places, skins._bleed(colour, there), skins._bleed(shine, there), skins._bleed(relief, there), np.arange(len(points)), tone)


def own_grain(head_skin, head) -> np.ndarray:
    """The fine pattern of the own cheeks as a tile, to run on over the body. `head`: the scanned head in head space."""
    import ears
    return ears._grain(head_skin, head, np.random.default_rng(1))


def nails_and_joints(model, assets) -> list[Finger]:
    """All fingers and toes."""
    data = np.load(f"{assets}/lod1.npz")
    return fingers(model, data["base_shape"].astype(float) / 100, (data["skin_indices"], data["skin_weights"])) + toes()


def _pixels(values, here, noise, vein, net, grain, hands, tone):
    """The colour (logarithms), relief (metres) and roughness of some pixels, and how large they are."""
    p, n = values[:, :3].astype(float), values[:, 3:].astype(float)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    row, column = here // skins.WIDE, here % skins.WIDE
    unit = np.full(len(here), 0.0005, np.float32)               # metres per pixel
    kind = np.zeros(len(here), np.int8)                         # 0 trunk, 1 arm, 2 hand, 3 leg, 4 foot
    up = skins.HIGH - 1 - row
    for name, (left, bottom, size) in ROOMS.items():
        k = name.split("_")[-1]
        width, height = SPAN[k]
        mine = (column >= left - 6) & (column < left + width) & (up >= bottom - 6) & (up < bottom + height)
        unit[mine], kind[mine] = size, dict(trunk=0, arm=1, hand=2, leg=3, top=4, sole=4)[k]
    step = head_scan._step
    melanin, blood = np.zeros(len(here), np.float32), np.zeros(len(here), np.float32)
    height, rough, extra = np.zeros(len(here), np.float32), np.full(len(here), 0.52, np.float32), np.zeros((len(here), 3), np.float32)

    # Everywhere: spots of all sizes, never one flat colour.
    for number, (size, m, b) in enumerate(((0.0035, 0.06, 0.08), (0.009, 0.07, 0.11), (0.025, 0.08, 0.10), (0.07, 0.09, 0.09))):
        spots = noise(p, size, number)
        melanin += m * spots
        blood += b * noise(p + 0.37, size, (number + 2) % 6)

    # Sun and rubbing.
    x = np.abs(p[:, 0])
    melanin -= 0.30 * (kind == 0) + 0.10 * (kind == 3)
    arm = (kind == 1) | (kind == 2)
    if arm.any():
        q = p[arm]
        outer = n[arm] @ np.array([0, 0.55, -0.60]) * (1 - step(np.abs(q[:, 0]), 0.44, 0.52))      # the back of the arm sees the sun
        low = step(np.abs(q[:, 0]), 0.30, 0.42)                 # below the sleeve
        melanin[arm] += 0.28 * low + 0.22 * outer * (0.4 + low) - 0.12 * (1 - low)
        elbow = _gauss(np.linalg.norm(q - _elbow(q), axis=1), 0.030) * step(outer, 0.05, 0.6)
        melanin[arm] += 0.55 * elbow
        blood[arm] += 0.45 * elbow
        height[arm] += 0.00010 * elbow * noise(q * [1.0, 2.5, 2.5], 0.0022, 5)
        rough[arm] += 0.10 * elbow
    leg = kind == 3
    if leg.any():
        q = p[leg]
        knee = _gauss(q[:, 1] - 0.485, 0.040) * step(n[leg, 2], 0.2, 0.8)
        melanin[leg] += 0.38 * knee + 0.12 * step(-q[:, 1], -0.46, -0.30)
        blood[leg] += 0.25 * knee

    # Feet: the sole is pale and pink, and so are the toes a little.
    nail_any = np.zeros(len(here), np.float32)
    for side, sign in (("l", 1), ("r", -1)):
        some = np.flatnonzero((kind == 4) & (p[:, 0] * sign > 0))
        if not len(some):
            continue
        q, m = p[some], n[some]
        own = [f for f in hands if f.side == side and f.name.startswith("toe")]
        near, which = _to_finger(q, own)
        facing = np.einsum("nk,nk->n", m, np.array([f.back for f in own])[which])
        sole = step(-m[:, 1], 0.05, 0.65)
        heel = _gauss(np.linalg.norm(q - [sign * 0.190, 0.012, -0.108], axis=1), 0.035)
        melanin[some] += 0.22 * (1 - sole) - 1.35 * sole
        blood[some] += 0.12 * (1 - sole) + 0.55 * sole + 0.25 * near * (1 - sole) + 0.35 * heel
        rough[some] += 0.06 * sole
        for k, f in enumerate(own):
            mine = np.flatnonzero((which == k) & (near > 0.02))
            if len(mine):
                _finger(f, q[mine], m[mine], facing[mine], some[mine], melanin, blood, height, rough, extra, nail_any, noise)

    # Hands.
    for side, sign in (("l", 1), ("r", -1)):
        some = np.flatnonzero(arm & (p[:, 0] * sign > 0.42))
        q, m = p[some], n[some]
        own = [f for f in hands if f.side == side and not f.name.startswith("toe")]
        back = np.mean([f.back for f in own if f.name in ("index", "middle", "ring")], axis=0)
        back /= np.linalg.norm(back)
        near, which = _to_finger(q, own)
        facing = np.einsum("nk,nk->n", m, np.array([f.back for f in own])[which]) * near + (m @ back) * (1 - near)
        palm = step(-facing, 0.05, 0.55)
        inside = step(np.abs(q[:, 0]), 0.455, 0.535)
        melanin[some] += inside * (0.10 * (1 - palm) - 1.45 * palm)
        blood[some] += inside * (0.10 + 0.55 * palm)
        rough[some] += inside * 0.05 * palm
        for k, f in enumerate(own):
            mine = np.flatnonzero((which == k) & (near > 0.02))
            if len(mine):
                _finger(f, q[mine], m[mine], facing[mine], some[mine], melanin, blood, height, rough, extra, nail_any, noise)
    far, _ = vein.query(p, distance_upper_bound=0.008, workers=-1)
    line = np.where(np.isfinite(far), _gauss(np.minimum(far, 1), 0.0019), 0).astype(np.float32) * (0.55 + 0.45 * np.clip(noise(p, 0.03, 4) + 0.5, 0, 1.4))
    height += 0.00042 * line
    extra += line[:, None] * np.array([-0.085, -0.015, 0.005], np.float32)

    # The finest: the net of lines, and the grain of the own cheeks.
    tile = 0.105                                                # metres that the net covers before it repeats
    flat = np.where(kind == 1, 1.45, 1.0)                       # around an arm the fields are wider than long
    a, b = column * unit / tile, up * unit / tile
    lines = map_coordinates(net, [(b * 1024 / flat) % 1024, (a * 1024 * np.where(kind == 1, 1.25, 1.0)) % 1024], order=1, mode="grid-wrap")
    lines = lines * (1 - nail_any)
    clear = np.clip(0.00026 / unit, 0, 1)                       # where a pixel is larger than a field there is nothing to draw
    height -= 0.000045 * lines * clear * (1 + 0.5 * ((kind == 2) | (kind == 4)))
    extra -= 0.030 * (lines * clear)[:, None]
    scale = unit / skins.FINE
    fine = grain[(row * scale).astype(int) % 1024, (column * scale).astype(int) % 1024]
    logs = tone + melanin[:, None] * MELANIN + blood[:, None] * BLOOD + extra + 0.85 * fine * (1 - 0.8 * nail_any)[:, None]
    return logs, height, rough, unit


def _elbow(points):
    return np.column_stack([np.sign(points[:, 0]) * 0.355, np.full(len(points), 1.205), np.full(len(points), -0.045)])


def _to_finger(points, own):
    """Which finger a point belongs to, and how surely (0 in the palm, 1 on a finger)."""
    away = []
    for f in own:
        best = np.full(len(points), np.inf)
        ends = np.vstack([f.joint[:3], f.tip])
        for a, b in zip(ends[:-1], ends[1:]):
            t = np.clip((points - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
            best = np.minimum(best, np.linalg.norm(points - a - t[:, None] * (b - a), axis=1))
        away.append(best)
    away = np.array(away)
    which = away.argmin(0)
    axis = np.array([(f.joint[1] - f.joint[0]) / np.linalg.norm(f.joint[1] - f.joint[0]) for f in own])
    start = np.array([f.joint[0] for f in own])
    along = ((points - start[which]) * axis[which]).sum(1)
    return head_scan._step(along, 0.004, 0.018), which


def _finger(f: Finger, q, m, facing, at, melanin, blood, height, rough, extra, nail_any, noise) -> None:
    """Knuckles, creases, fingertip and nail of one finger."""
    step = head_scan._step
    top = step(facing, 0.0, 0.5)
    wave = 0.0006 * noise(q, 0.006, 3)
    for k, (red, brown, dents) in ((1, (0.55, 0.62, (-0.0042, -0.0026, -0.0011, 0.0004, 0.0020, 0.0036))), (2, (0.40, 0.30, (-0.0018, -0.0004, 0.0012)))):
        if f.name == "thumb" and k == 1:
            red, brown = 0.3, 0.3
        if f.name.startswith("toe"):
            red, brown, dents = 0.6 * red, 0.35 * brown, dents[1::2]
        if f.name == "toe5":
            dents = ()
        axis = f.joint[k + 1] - f.joint[k - 1]
        axis /= np.linalg.norm(axis)
        along = (q - f.joint[k]) @ axis + wave
        spot = _gauss(along, 0.0065) * top
        melanin[at] += brown * spot
        blood[at] += red * spot
        for d in dents:                                         # on the back many fine folds
            fold = _gauss(along - d, 0.00033) * top * (0.6 + 0.4 * noise(q, 0.004, 1).clip(-1, 1))
            height[at] -= 0.00013 * fold
            extra[at] -= 0.075 * fold[:, None]
        under = step(-facing, 0.0, 0.4)
        for d in ((-0.0006, 0.0012) if k == 1 else (0.0,)):     # inside one or two deep ones
            fold = _gauss(along - d, 0.00042) * under
            height[at] -= 0.00028 * fold
            extra[at] -= (0.13 * fold)[:, None] * np.array([0.6, 1.1, 1.0], np.float32)
        height[at] += 0.00012 * _gauss(along, 0.007) * top * noise(q, 0.0016, 5)
    axis = (f.tip - f.joint[2]) / np.linalg.norm(f.tip - f.joint[2])
    across = np.cross(axis, f.back)
    s, w = (q - f.tip) @ axis, (q - f.joint[2]) @ across
    blood[at] += 0.55 * step(s, -0.014, -0.001) * (1 - 0.3 * top)

    # The nail: a rounded plate, a little shorter than the finger, with a fold of skin around it.
    half, length = 0.78 * f.wide, f.nail * f.wide
    a = np.abs(w) / half
    v = -s - f.bare - 0.0021 * np.clip(a, 0, 1.2) ** 3.0       # from its rounded free edge back to the root
    root = length * (1 - 0.30 * np.clip(a, 0, 1.2) ** 2.4)      # the root is an arch
    edge = np.maximum((np.abs(w) - half), v - root)             # metres outside the plate; negative within
    edge = np.maximum(edge, -v)
    dorsal = step(facing, 0.05, 0.30)
    plate = (1 - step(edge, -0.00018, 0.00012)) * dorsal
    sides = np.maximum(np.abs(w) - half, v - root)              # not at the free edge
    covered = dorsal * (v > -0.0004)
    height[at] += 0.00022 * plate + covered * (0.00026 * _gauss(sides - 0.0011, 0.0009) - 0.00020 * _gauss(sides, 0.00030))
    ridge = noise(np.column_stack([w * 3.2, 0.12 * v, 0 * v]), 0.0016, 2)
    height[at] += 0.000010 * ridge * plate
    white = 0.6 * plate * (1 - step(v, 0.0003, 0.0011))
    moon = plate * step(v - root + 0.0032 * (f.name in ("thumb", "index", "middle")), -0.0006, 0.0006) * (f.name in ("thumb", "index", "middle"))
    pale = np.array([0.20, 0.17, 0.22], np.float32)
    keep = 1 - plate
    melanin[at] = melanin[at] * keep - 0.9 * plate
    blood[at] = blood[at] * keep + 0.85 * plate
    extra[at] = extra[at] * keep[:, None] + plate[:, None] * pale + white[:, None] * np.array([0.20, 0.34, 0.34], np.float32) + 0.5 * moon[:, None] * np.array([0.10, 0.16, 0.16], np.float32)
    dark = covered * _gauss(sides - 0.0002, 0.00035)
    extra[at] -= (0.06 if f.name.startswith("toe") else 0.16) * dark[:, None]
    rough[at] = rough[at] * keep + (0.40 if f.name.startswith("toe") else 0.26) * plate
    nail_any[at] = np.maximum(nail_any[at], plate)


# ---------------------------------------------------------------- hair on arms and legs

def down(skin: Skinned, much: float = 1.0, seed: int = 11, dots: int = 24) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fine hair on forearms and lower legs, in the template. `much`: 1 is usual for a man, 0 none. Returns the hairs, the
    triangle each grows on, and the thickness. Without it an arm looks like plastic, though one hardly sees the hairs."""
    rng = np.random.default_rng(seed)
    normals = _even_normals(skin.plan, skin.faces, skin.same)
    p, f = skin.plan, skin.faces
    middle, out = p[f].mean(1), normals[f].mean(1)
    size = 0.5 * np.linalg.norm(np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]), axis=1)
    x, step = np.abs(middle[:, 0]), head_scan._step
    back = out @ np.array([0.0, 0.62, -0.55])
    arm = step(x, 0.30, 0.40) * (1 - step(x, 0.495, 0.525)) * (0.12 + 0.88 * step(back, -0.15, 0.55))
    high = middle[:, 1]
    leg = (high < 0.80) * (x < 0.3) * step(high, 0.10, 0.17) * ((1 - step(high, 0.40, 0.47)) + 0.30 * step(high, 0.52, 0.60) * (1 - step(high, 0.66, 0.78)))
    dense = much * (62_000 * arm + 52_000 * leg)                # hairs per square metre
    many = rng.poisson(dense * size)
    which = np.repeat(np.arange(len(f)), many)
    share = rng.dirichlet([1, 1, 1], len(which))
    root = np.einsum("nk,nkx->nx", share, p[f[which]])
    up = np.einsum("nk,nkx->nx", share, normals[f[which]])
    up /= np.linalg.norm(up, axis=1, keepdims=True)
    on_arm = np.abs(root[:, 0]) > 0.28
    sign = np.sign(root[:, 0])
    # On the arm they lie towards the little finger, on the shin downwards and outwards.
    way = np.where(on_arm[:, None], np.column_stack([0.30 * sign, np.full(len(root), -0.45), np.full(len(root), -0.75)]),
                   np.column_stack([0.35 * sign, np.full(len(root), -1.0), np.full(len(root), -0.25)]))
    noise = Noise(seed)
    way = way + 0.40 * np.column_stack([noise(root, 0.03, k) for k in range(3)]) + rng.normal(0, 0.16, root.shape)
    way -= (way * up).sum(1, keepdims=True) * up
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
    side = np.cross(up, way)
    long = rng.gamma(9, 1 / 9, len(root)) * np.where(on_arm, 0.0088, 0.0098)
    lift, curl = rng.normal(0.42, 0.10, len(root)), rng.normal(0, 0.55, len(root))
    t = np.linspace(0, 1, dots)
    turn, rise = curl[:, None] * t, lift[:, None] * (1 - 0.85 * t)
    go = np.cos(rise)[..., None] * (np.cos(turn)[..., None] * way[:, None] + np.sin(turn)[..., None] * side[:, None]) + np.sin(rise)[..., None] * up[:, None]
    hair = root[:, None] - 0.0002 * up[:, None] + np.cumsum(go, axis=1) * (long / dots)[:, None, None]
    return hair, which, rng.normal(0.000017, 0.000003, len(root)).clip(0.00001, 0.00003)


def ride(skin: Skinned, hair: np.ndarray, which: np.ndarray, points: np.ndarray) -> np.ndarray:
    """The hairs on the skin in another pose or on another body: each keeps its place on its own triangle."""
    def frame(p):
        a, b, c = (p[skin.faces[which, k]] for k in range(3))
        x = b - a
        z = np.cross(x, c - a)
        y = np.cross(z, x)
        unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)
        return (a + b + c) / 3, np.stack([unit(x), unit(y), unit(z)], 1)
    start, before = frame(skin.plan)
    end, after = frame(points)
    # The root moves with the triangle, also when that is stretched.
    local = np.einsum("nij,ndj->ndi", before, hair - start[:, None])
    return end[:, None] + np.einsum("nij,ndi->ndj", after, local)


# ---------------------------------------------------------------- everything that sits on the body

class Mover:
    """Takes points along from the pose of the avatar to another pose, with the bones of MHR."""

    def __init__(self, model, person: Person, pose: torch.Tensor, assets):
        data = np.load(f"{assets}/lod1.npz")
        self.index, self.weight = data["skin_indices"], data["skin_weights"].astype(float)
        self.stand, _ = build(model, person)
        self.head = bones(model).index("c_head")
        one, two = skeleton(model, person, person.stand).numpy().astype(float), skeleton(model, person, pose).numpy().astype(float)
        a, b = Rotation.from_quat(one[:, 3:7]).as_matrix(), Rotation.from_quat(two[:, 3:7]).as_matrix()
        self.turn = np.einsum("jab,jcb->jac", b, a) * (two[:, 7] / one[:, 7])[:, None, None]
        self.shift = two[:, :3] - np.einsum("jab,jb->ja", self.turn, one[:, :3])
        self.tree = cKDTree(self.stand)

    def weights(self, points: np.ndarray, solid: np.ndarray | None = None) -> np.ndarray:
        """(points, joints). `solid`: 1 where a point goes with the head as one, such as the skull."""
        far, near = self.tree.query(points, k=6)
        share = 1 / np.maximum(far, 1e-4) ** 2
        share /= share.sum(1, keepdims=True)
        full = np.zeros((len(points), len(self.turn)))
        for k in range(near.shape[1]):
            for m in range(self.index.shape[1]):
                np.add.at(full, (np.arange(len(points)), self.index[near[:, k], m]), share[:, k] * self.weight[near[:, k], m])
        full /= full.sum(1, keepdims=True)
        if solid is not None:
            full *= (1 - solid)[:, None]
            full[:, self.head] += solid
        return full

    def move(self, points: np.ndarray, weights: np.ndarray) -> np.ndarray:
        return np.einsum("nj,njx->nx", weights, np.einsum("jab,nb->nja", self.turn, points) + self.shift)

    def with_head(self, points: np.ndarray) -> np.ndarray:
        """For eyes, lashes and hair."""
        return (points.reshape(-1, 3) @ self.turn[self.head].T + self.shift[self.head]).reshape(points.shape)


def _onto(points: np.ndarray, surface: np.ndarray, faces: np.ndarray, near: int = 14) -> tuple[np.ndarray, np.ndarray]:
    """The closest triangle of a surface to every point, and the shares of its three corners."""
    _, some = cKDTree(surface[faces].mean(1)).query(points, k=near)
    best, which, share = np.full(len(points), np.inf), np.zeros(len(points), int), np.zeros((len(points), 3))
    for k in range(near):
        a, b, c = (surface[faces[some[:, k], m]] for m in range(3))
        ab, ac, ap = b - a, c - a, points - a
        d00, d01, d11, d20, d21 = (np.einsum("nx,nx->n", *t) for t in ((ab, ab), (ab, ac), (ac, ac), (ap, ab), (ap, ac)))
        size = np.maximum(d00 * d11 - d01 ** 2, 1e-20)
        v, w = (d11 * d20 - d01 * d21) / size, (d00 * d21 - d01 * d20) / size
        t = np.clip(np.column_stack([1 - v - w, v, w]), 0, None)            # close enough to the edge for small triangles
        t /= t.sum(1, keepdims=True)
        far = np.linalg.norm(points - (t[:, :1] * a + t[:, 1:2] * b + t[:, 2:] * c), axis=1)
        better = far < best
        best[better], which[better], share[better] = far[better], some[better, k], t[better]
    return which, share


@dataclass
class Bust:
    """Head, neck and the top of the chest from the scan, laid on the body."""
    points: np.ndarray                  # in the pose of the avatar, its edge exactly on the skin of the body
    posed: np.ndarray
    weights: np.ndarray
    edge: np.ndarray                    # metres to the edge
    keep: np.ndarray                    # triangles of the body that stay in sight


def wear_head(skin: Skinned, mover: Mover, head: np.ndarray, faces: np.ndarray, stand: np.ndarray, posed: np.ndarray) -> Bust:
    """`head`: the scanned part in the pose of the avatar; `stand`, `posed`: the fine skin of the body in both poses. Towards
    its edge the scan sinks onto the body, and there both have the same points and the same slope: no seam to see."""
    step = head_scan._step
    rim = neck._rim(faces)
    rim = rim[head[rim, 1] < head[:, 1].min() + 0.20]
    edge = cKDTree(head[rim]).query(head)[0]
    low = np.flatnonzero(edge < 0.16)
    which, share = _onto(head[low], stand, skin.faces)
    normal = _even_normals(stand, skin.faces, skin.same)
    base = np.einsum("nk,nkx->nx", share, stand[skin.faces[which]])
    out = np.einsum("nk,nkx->nx", share, normal[skin.faces[which]])
    sink = 1 - step(edge[low], 0.012, 0.100)
    links = head_scan._neighbours(faces, len(head))
    points = head.copy()
    gap = np.zeros(len(head))
    gap[low] = ((head[low] - base) * out).sum(1)
    points[low] = head[low] + (base + 0.00015 * out - head[low]) * sink[:, None]
    tide = (step(edge, 0.004, 0.02) * (1 - step(edge, 0.09, 0.13)))[:, None]
    for _ in range(150):
        points = points + 0.55 * tide * (links @ points - points)
        points = points - 0.56 * tide * (links @ points - points)

    solid = step(points[:, 1], 1.405, 1.445)
    weights = mover.weights(points, solid)
    for _ in range(12):                                         # neighbours move alike
        weights = weights * solid[:, None] + (1 - solid)[:, None] * (links @ weights)
    weights /= weights.sum(1, keepdims=True)
    moved = mover.move(points, weights)
    turned = _even_normals(posed, skin.faces, skin.same)
    goal = np.einsum("nk,nkx->nx", share, posed[skin.faces[which]]) + 0.00015 * np.einsum("nk,nkx->nx", share, turned[skin.faces[which]])
    off = np.zeros_like(moved)
    off[low] = (goal - moved[low]) * sink[:, None]
    moved = moved + off

    # What lies under the scan is not drawn.
    far, near = cKDTree(points).query(stand)
    under = ((far < 0.006) & (edge[near] > 0.010)) | ((stand[:, 1] > points[rim, 1].max() + 0.02) & (np.abs(stand[:, 0]) < 0.09))
    keep = ~under[skin.faces].any(1)
    f = skin.same[skin.faces]
    count = skin.same.max() + 1
    _, piece = sp.csgraph.connected_components(sp.coo_matrix((np.ones(keep.sum() * 2), (np.r_[f[keep, 0], f[keep, 1]], np.r_[f[keep, 1], f[keep, 2]])), (count, count)), directed=False)
    keep &= piece[f[:, 0]] == np.bincount(piece[f[keep, 0]]).argmax()
    return Bust(points, moved, weights, edge, keep)


def _sample(texture: np.ndarray, places: np.ndarray) -> np.ndarray:
    """`places` in 0...1 with the origin at the bottom left, like in the app."""
    at = [(1 - places[:, 1]) * skins.HIGH - 0.5, places[:, 0] * skins.WIDE - 0.5]
    return np.column_stack([map_coordinates(texture[..., k], at, order=1, mode="nearest") for k in range(3)])


def match_colour(body_skin, skin: Skinned, stand: np.ndarray, head_skin, bust: Bust, reach: float = 0.16) -> None:
    """Around the edge of the scan the body takes over the colour of the scan and lets it fade."""
    calm = lambda t: np.log(np.maximum(cv2.GaussianBlur(t, (0, 0), 40), 1e-4))
    points, edge = bust.points[head_skin.source], bust.edge[head_skin.source]
    band = edge < 0.022
    there = _sample(calm(head_skin.colour), head_skin.places[band])
    far, near = cKDTree(points[band]).query(stand, k=60)
    some = far[:, 0] < reach
    share = 1 / np.maximum(far[some], 0.004) ** 2
    share /= share.sum(1, keepdims=True)
    here = _sample(calm(body_skin.colour), skin.places)
    # The difference at the edge, not at the point itself, so that the body keeps its own spots.
    body_far, body_near = cKDTree(stand).query(points[band])
    difference = there - here[body_near]
    shift = np.zeros_like(stand)
    shift[some] = np.einsum("nk,nkx->nx", share, difference[near[some]]) * (1 - head_scan._step(far[some, 0], 0.0, reach))[:, None]
    field, there = skins._fill(skin.places, skin.faces, shift)
    body_skin.colour *= np.exp(skins._bleed(field.reshape(skins.HIGH, skins.WIDE, 3).astype(np.float32), there))


def dress(mover: Mover, points: np.ndarray, faces: np.ndarray, skin: Skinned, stand: np.ndarray, posed: np.ndarray, room: float = 0.008) -> np.ndarray:
    """A garment of the avatar in the new pose. It goes along with the bones and stays outside the skin; real folds come
    from the cloth model in notebook 22."""
    _, same = np.unique(points.round(5), axis=0, return_inverse=True)
    same = same.ravel()
    links = head_scan._neighbours(same[faces], same.max() + 1)
    one = np.empty((same.max() + 1, 3))
    one[same] = points
    weights = mover.weights(one)
    for _ in range(15):
        weights = 0.5 * weights + 0.5 * (links @ weights)
    weights /= weights.sum(1, keepdims=True)

    def outside(p, surface):
        normal = _even_normals(surface, skin.faces, skin.same)
        far, near = cKDTree(surface).query(p, k=4)
        away = np.einsum("nkx,nkx->nk", p[:, None] - surface[near], normal[near]).mean(1)
        lack = np.where(far[:, 0] < 0.05, np.clip(room - away, 0, 0.03), 0)
        return lack[:, None] * normal[near].mean(1)

    moved = mover.move(one + outside(one, stand), weights)
    for _ in range(12):
        moved = moved + 0.35 * (links @ moved - moved)
        moved = moved + outside(moved, posed)
    return moved[same]


# ---------------------------------------------------------------- the scanned head on the user's own body

def mirror_part(part):
    """ARKit's front camera delivers a mirror image, so the scanned head has left and right the wrong way round."""
    other = lambda n: n.replace("left", "?").replace("right", "left").replace("?", "right")
    flip = np.array([-1.0, 1.0, 1.0])
    return type(part)(part.points * flip, part.faces[:, ::-1].copy(), part.colours, {other(n): m * flip for n, m in part.moves.items()}, part.shine, part.source)


def mirror_skin(skin: skins.Skin) -> skins.Skin:
    places = skin.places.copy()
    places[:, 0] = 1 - places[:, 0]
    turned = lambda sheet: sheet[:, ::-1].copy()
    return skins.Skin(skin.points * [-1, 1, 1], skin.faces[:, ::-1].copy(), places, turned(skin.colour), turned(skin.rough), turned(skin.height), skin.source, skin.tone)


def seat(model, old: Person, new: Person, scale: float):
    """Moves things on the head from the avatar (`old`, notebook 21) to the user's own body. `scale`: how much larger the
    head really is than on the avatar. The bottom of the neck stays where it is on both."""
    bone = bones(model)
    one, two = (skeleton(model, p, p.stand).numpy().astype(float) for p in (old, new))
    at, head = bone.index("c_neck"), bone.index("c_head")
    a, b = Rotation.from_quat(one[head, 3:7]).as_matrix(), Rotation.from_quat(two[head, 3:7]).as_matrix()
    turn = b @ a.T
    return lambda p: ((p.reshape(-1, 3) - one[at, :3]) @ turn.T * scale + two[at, :3]).reshape(p.shape)


def refit(points: np.ndarray, faces: np.ndarray, old: np.ndarray, new: np.ndarray, skin_faces: np.ndarray) -> np.ndarray:
    """A garment made for one body, on another: every point keeps its distance to the skin. `old` and `new`: the points of
    MHR for both bodies."""
    _, same = np.unique(points.round(5), axis=0, return_inverse=True)
    same = same.ravel()
    one = np.empty((same.max() + 1, 3))
    one[same] = points
    links = head_scan._neighbours(same[faces], len(one))
    which, share = _onto(one, old, skin_faces)
    on = lambda values: np.einsum("nk,nkx->nx", share, values[skin_faces[which]])
    away = ((one - on(old)) * on(outwards(old, skin_faces))).sum(1, keepdims=True)
    for _ in range(10):
        away = 0.5 * away + 0.5 * (links @ away)
    moved = on(new) + np.maximum(away, 0.002) * on(outwards(new, skin_faces))
    for _ in range(25):
        moved = moved + 0.5 * (links @ moved - moved)
        moved = moved - 0.51 * (links @ moved - moved)
    return moved[same]


@dataclass
class Head:
    """Eyes, lashes and all hair on the user's own body, ready for `studio.portrait`."""
    parts: list
    hair: np.ndarray
    thick: np.ndarray


def head_scale(data: dict, avatar) -> float:
    """How much larger the head really is than on the avatar: there it was made smaller. Plus 2 %, because the sensor reads
    a little short, also nearby."""
    import eyes
    to_head, _ = eyes.head_space(data, avatar)
    return 1.02 * float(np.linalg.norm(np.diff(to_head(np.array([[0, 1.5, 0], [0, 1.6, 0]])), axis=0))) / 0.1


def whole_head(model, folder_face, folder_avatar, folder_body, person: Person, pose: torch.Tensor, assets, down_much: float = 1.0) -> Head:
    """Everything of the head but its skin, in the pose of the avatar (as put together in notebook 23)."""
    import json

    import body_join
    weights = {"maskulin": 0.8, "berisi": 0.15}
    data = json.loads((folder_face / "muka.json").read_text())
    old, _, bust = reopen(folder_face / "badan.npz")
    put = seat(model, old, person, head_scale(data, folder_avatar / "avatar.usdz"))
    mover = Mover(model, person, pose, assets)
    parts = {n: mirror_part(p) for n, p in body_join.load_parts(folder_face / "avatar_telinga.npz").items()}
    kinds = {"bola_left": "eye", "bola_right": "eye", "bulu_left": "lash", "bulu_right": "lash"}
    result = [(mover.with_head(put(parts[n].shaped(weights))), parts[n].faces, parts[n].colours, kind) for n, kind in kinds.items()]
    hair, brows = np.load(folder_face / "rambut_rapi.npz")["helai"].astype(float), np.load(folder_face / "alis_kumis.npz")
    strands = np.concatenate([hair, brows["helai"].astype(float)])
    strands = body_join.carry(body_join.read_usdz(folder_avatar / "avatar.usdz")[0], strands.reshape(-1, 3), weights).reshape(strands.shape)
    strands = mover.with_head(put(strands * [-1, 1, 1]))
    return Head(result, strands, np.r_[np.full(len(hair), 0.00005), brows["tebal"]])
