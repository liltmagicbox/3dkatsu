"""SMD(Source, version 1) 읽기와 뼈대 계산. GL은 모른다.

mesh/smdloader.py(1130줄)에서 파서만 옮겼다. 옮기다 찾은 것:
옛 코드는 `boneID, weight = args[0+i], args[1+i]` 로 가중치를 읽었는데, args[0]은
링크 개수다. 그래서 첫 뼈 번호 자리에 링크 수가, 가중치 자리에 뼈 번호가 들어가고 있었다.
1링크 정점이면 우연히 '뼈 1번, 가중치 = 뼈 번호'가 되어 그럴듯하게 보였다.

회전 규약: 오일러 XYZ 라디안, 로컬 행렬 = T @ Rz @ Ry @ Rx.
"""
import numpy as np

MAX_LINKS = 4


class Skeleton:
    def __init__(self, names, parents):
        self.names = list(names)
        self.parents = np.asarray(parents, np.int32)

    def __len__(self):
        return len(self.names)


def _read_sections(path):
    with open(path, encoding="utf-8") as f:
        lines = [ln.strip() for ln in f]
    sections, i = {}, 0
    while i < len(lines):
        head = lines[i]
        if head in ("nodes", "skeleton", "triangles"):
            j = i + 1
            while lines[j] != "end":
                j += 1
            sections[head] = lines[i + 1:j]
            i = j
        i += 1
    return sections


def _parse_nodes(lines):
    names, parents = [], []
    for ln in lines:
        a, rest = ln.split(" ", 1)
        name = rest[rest.index('"') + 1:rest.rindex('"')]
        parent = int(rest[rest.rindex('"') + 1:])
        names.append(name)
        parents.append(parent)
    return Skeleton(names, parents)


def _parse_skeleton(lines, nbones):
    """반환: frames[F, B, 6] (px py pz rx ry rz). 빠진 뼈는 이전 프레임 값 유지."""
    frames, cur = [], None
    for ln in lines:
        if ln.startswith("time"):
            cur = frames[-1].copy() if frames else np.zeros((nbones, 6), np.float32)
            frames.append(cur)
            continue
        v = ln.split()
        cur[int(v[0])] = [float(x) for x in v[1:7]]
    return np.stack(frames).astype(np.float32)


def _parse_triangles(lines):
    verts, bones, weights, materials = [], [], [], []
    i = 0
    while i < len(lines):
        mat = lines[i]
        for k in range(1, 4):
            v = lines[i + k].split()
            parent = int(v[0])
            p, n, uv = v[1:4], v[4:7], v[7:9]
            verts.append([float(x) for x in p + uv + n])
            b, w = [parent] + [0] * (MAX_LINKS - 1), [1.0] + [0.0] * (MAX_LINKS - 1)
            if len(v) > 9:
                links = int(v[9])
                pairs = v[10:10 + 2 * links]
                bl = [int(x) for x in pairs[0::2]][:MAX_LINKS]
                wl = [float(x) for x in pairs[1::2]][:MAX_LINKS]
                s = sum(wl) or 1.0
                b = bl + [0] * (MAX_LINKS - len(bl))
                w = [x / s for x in wl] + [0.0] * (MAX_LINKS - len(wl))
            bones.append(b)
            weights.append(w)
        materials.append(mat)
        i += 4
    return (np.array(verts, np.float32), np.array(bones, np.int32),
            np.array(weights, np.float32), materials)


def load(path):
    """반환 dict: skeleton, frames[F,B,6], 그리고 triangles가 있으면
    vertices[N,8](pos uv normal), bones[N,4], weights[N,4], indices[N], materials[N/3]"""
    sec = _read_sections(path)
    skel = _parse_nodes(sec["nodes"])
    out = {"skeleton": skel, "frames": _parse_skeleton(sec.get("skeleton", []), len(skel))}
    if "triangles" in sec:
        v, b, w, mats = _parse_triangles(sec["triangles"])
        out.update(vertices=v, bones=b, weights=w, indices=np.arange(len(v), dtype=np.uint32), materials=mats)
    return out


# ---------------------------------------------------------------- 포즈 계산 (numpy, 배열 단위)

def euler_to_mats(pr):
    """pr[..., 6] -> 로컬 행렬[..., 4, 4] = T @ Rz @ Ry @ Rx"""
    pr = np.asarray(pr, np.float32)
    rx, ry, rz = pr[..., 3], pr[..., 4], pr[..., 5]
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    m = np.zeros(pr.shape[:-1] + (4, 4), np.float32)
    m[..., 0, 0] = cz * cy
    m[..., 0, 1] = cz * sy * sx - sz * cx
    m[..., 0, 2] = cz * sy * cx + sz * sx
    m[..., 1, 0] = sz * cy
    m[..., 1, 1] = sz * sy * sx + cz * cx
    m[..., 1, 2] = sz * sy * cx - cz * sx
    m[..., 2, 0] = -sy
    m[..., 2, 1] = cy * sx
    m[..., 2, 2] = cy * cx
    m[..., 0, 3], m[..., 1, 3], m[..., 2, 3] = pr[..., 0], pr[..., 1], pr[..., 2]
    m[..., 3, 3] = 1.0
    return m


def world_mats(skel, local):
    """local[..., B, 4, 4] -> world. 부모 번호가 항상 자식보다 작다고 가정(SMD 관례)."""
    world = np.empty_like(local)
    for b, p in enumerate(skel.parents):
        world[..., b, :, :] = local[..., b, :, :] if p < 0 else world[..., p, :, :] @ local[..., b, :, :]
    return world


def skin_mats(skel, bind_frame, anim_frames):
    """반환: [F, B, 4, 4] = anim_world @ inverse(bind_world). 애니메이션 전체를 한 번에."""
    bind_w = world_mats(skel, euler_to_mats(bind_frame))
    inv_bind = np.linalg.inv(bind_w)
    anim_w = world_mats(skel, euler_to_mats(anim_frames))
    return (anim_w @ inv_bind).astype(np.float32)


def skin_cpu(vertices, bones, weights, skin):
    """CPU 스키닝. skin[B,4,4]. 반환: vertices 복사본(pos, normal 변환)."""
    out = vertices.copy()
    p = np.concatenate([vertices[:, 0:3], np.ones((len(vertices), 1), np.float32)], 1)
    n = vertices[:, 5:8]
    acc_p = np.zeros((len(vertices), 3), np.float32)
    acc_n = np.zeros((len(vertices), 3), np.float32)
    for k in range(bones.shape[1]):
        w = weights[:, k:k + 1]
        if not w.any():
            continue
        m = skin[bones[:, k]]                       # [N,4,4]
        acc_p += w * np.einsum("nij,nj->ni", m[:, :3, :], p)
        acc_n += w * np.einsum("nij,nj->ni", m[:, :3, :3], n)
    out[:, 0:3] = acc_p
    out[:, 5:8] = acc_n / np.maximum(np.linalg.norm(acc_n, axis=1, keepdims=True), 1e-6)
    return out
