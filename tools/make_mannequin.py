"""테스트용 마네킹 SMD 생성기.

원본 SMD(게임 자산)는 저작권이 있어 커밋하지 않는다(assets/private/). 엔진 개발과 재현에는
이 마네킹을 쓴다: 상자로 만든 사람 하나 + 춤 동작 하나. 둘 다 Source SMD 형식(version 1).

    python tools/make_mannequin.py    # -> assets/mannequin/{mannequin.smd, dance.smd, idol.png}

회전 규약(엔진과 같음): 오일러 XYZ 라디안, 로컬 행렬 = T @ Rz @ Ry @ Rx.
"""
import math
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "mannequin")

# name, parent, local offset(바인드 포즈, 부모 기준)
BONES = [
    ("root", -1, (0.0, 0.0, 0.0)),
    ("pelvis", 0, (0.0, 0.95, 0.0)),
    ("spine", 1, (0.0, 0.12, 0.0)),
    ("chest", 2, (0.0, 0.22, 0.0)),
    ("head", 3, (0.0, 0.26, 0.0)),
    ("l_arm", 3, (0.19, 0.18, 0.0)),
    ("l_fore", 5, (0.0, -0.27, 0.0)),
    ("r_arm", 3, (-0.19, 0.18, 0.0)),
    ("r_fore", 7, (0.0, -0.27, 0.0)),
    ("l_thigh", 1, (0.09, -0.05, 0.0)),
    ("l_shin", 9, (0.0, -0.43, 0.0)),
    ("r_thigh", 1, (-0.09, -0.05, 0.0)),
    ("r_shin", 11, (0.0, -0.43, 0.0)),
]
IDX = {b[0]: i for i, b in enumerate(BONES)}

# 팔레트 텍스처의 칸(4x2). u,v는 칸 중앙.
PALETTE = {
    "skin": (255, 224, 205), "hair": (255, 120, 180), "top": (250, 250, 255), "skirt": (255, 70, 150),
    "boots": (255, 255, 255), "ribbon": (90, 200, 255), "dark": (60, 40, 70), "gold": (255, 210, 80),
}
SWATCH = {name: ((i % 4 + 0.5) / 4, 1 - (i // 4 + 0.5) / 2) for i, name in enumerate(PALETTE)}

# 부위: bone, color, center(바인드 포즈 모델 좌표 기준 아닌 '뼈 기준' 오프셋), half size
PARTS = [
    ("pelvis", "skirt", (0, 0.02, 0), (0.15, 0.1, 0.1)),
    ("pelvis", "skirt", (0, -0.1, 0), (0.19, 0.04, 0.13)),
    ("spine", "top", (0, 0.1, 0), (0.12, 0.1, 0.08)),
    ("chest", "top", (0, 0.1, 0), (0.16, 0.11, 0.1)),
    ("chest", "ribbon", (0, 0.12, 0.105), (0.05, 0.035, 0.01)),
    ("head", "skin", (0, 0.12, 0), (0.1, 0.12, 0.1)),
    ("head", "hair", (0, 0.2, -0.015), (0.115, 0.06, 0.115)),
    ("head", "hair", (0, 0.06, -0.09), (0.115, 0.14, 0.03)),
    ("head", "hair", (0.15, 0.13, -0.05), (0.04, 0.16, 0.04)),
    ("head", "hair", (-0.15, 0.13, -0.05), (0.04, 0.16, 0.04)),
    ("head", "dark", (0.04, 0.12, 0.101), (0.015, 0.02, 0.005)),
    ("head", "dark", (-0.04, 0.12, 0.101), (0.015, 0.02, 0.005)),
    ("l_arm", "top", (0, -0.13, 0), (0.045, 0.14, 0.045)),
    ("l_fore", "skin", (0, -0.13, 0), (0.035, 0.13, 0.035)),
    ("r_arm", "top", (0, -0.13, 0), (0.045, 0.14, 0.045)),
    ("r_fore", "skin", (0, -0.13, 0), (0.035, 0.13, 0.035)),
    ("l_thigh", "skin", (0, -0.21, 0), (0.06, 0.21, 0.06)),
    ("l_shin", "boots", (0, -0.22, 0.01), (0.055, 0.22, 0.07)),
    ("r_thigh", "skin", (0, -0.21, 0), (0.06, 0.21, 0.06)),
    ("r_shin", "boots", (0, -0.22, 0.01), (0.055, 0.22, 0.07)),
]


def bind_world_positions():
    out = []
    for name, parent, off in BONES:
        base = out[parent] if parent >= 0 else (0.0, 0.0, 0.0)
        out.append(tuple(b + o for b, o in zip(base, off)))
    return out


def box_triangles(center, half, bone, color):
    cx, cy, cz = center
    hx, hy, hz = half
    u, v = SWATCH[color]
    faces = [  # normal, 4 corners (CCW from outside)
        ((1, 0, 0), [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]),
        ((-1, 0, 0), [(-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)]),
        ((0, 1, 0), [(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)]),
        ((0, -1, 0), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),
        ((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
        ((0, 0, -1), [(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)]),
    ]
    tris = []
    for n, quad in faces:
        p = [(cx + sx * hx, cy + sy * hy, cz + sz * hz) for sx, sy, sz in quad]
        for a, b, c in ((0, 1, 2), (0, 2, 3)):
            tris.append([(bone, p[i], n, (u, v)) for i in (a, b, c)])
    return tris


def fmt(x):
    return "%.6f" % x


def write_nodes(f):
    f.write("version 1\nnodes\n")
    for i, (name, parent, _) in enumerate(BONES):
        f.write('%d "%s" %d\n' % (i, name, parent))
    f.write("end\n")


def write_frame(f, t, rots, root_pos=(0, 0, 0), pelvis_dy=0.0):
    f.write("time %d\n" % t)
    for i, (name, parent, off) in enumerate(BONES):
        pos = list(off)
        if name == "root":
            pos = list(root_pos)
        if name == "pelvis":
            pos[1] += pelvis_dy
        rx, ry, rz = rots.get(name, (0.0, 0.0, 0.0))
        f.write("%d %s %s %s %s %s %s\n" % (i, *map(fmt, pos), fmt(rx), fmt(ry), fmt(rz)))


def write_reference():
    world = bind_world_positions()
    with open(os.path.join(OUT, "mannequin.smd"), "w", encoding="utf-8") as f:
        write_nodes(f)
        f.write("skeleton\n")
        write_frame(f, 0, {})
        f.write("end\ntriangles\n")
        for bone_name, color, center, half in PARTS:
            b = IDX[bone_name]
            c = tuple(w + o for w, o in zip(world[b], center))
            for tri in box_triangles(c, half, b, color):
                f.write("idol.png\n")
                for bone, p, n, uv in tri:
                    f.write("%d %s %s %s %s %s %s %s %s 1 %d 1.000000\n"
                            % (bone, *map(fmt, p), *map(fmt, n), *map(fmt, uv), bone))
        f.write("end\n")


def dance_pose(t):
    """t: 0..1 한 바퀴(2박자). 팔 흔들기 + 무릎 반동 + 골반 흔들기."""
    s = math.sin(2 * math.pi * t)
    c = math.cos(2 * math.pi * t)
    b = abs(math.sin(2 * math.pi * t))  # 박자마다 한 번
    rots = {
        "pelvis": (0.0, 0.25 * s, 0.08 * s),
        "spine": (0.05 * b, 0.0, -0.06 * s),
        "chest": (0.0, -0.2 * s, 0.0),
        "head": (0.1 * b - 0.05, 0.15 * s, 0.1 * c),
        "l_arm": (-0.4 + 0.6 * c, 0.0, 2.3 + 0.5 * s),
        "l_fore": (0.0, 0.0, 0.6 + 0.5 * b),
        "r_arm": (-0.4 - 0.6 * c, 0.0, -0.4 + 0.3 * s),
        "r_fore": (-1.0 - 0.4 * b, 0.0, 0.0),
        "l_thigh": (-0.35 * b, 0.0, 0.05),
        "l_shin": (0.6 * b, 0.0, 0.0),
        "r_thigh": (-0.35 * (1 - b) - 0.05, 0.0, -0.05),
        "r_shin": (0.6 * (1 - b), 0.0, 0.0),
    }
    return rots, -0.06 * b


def write_dance(frames=48):
    with open(os.path.join(OUT, "dance.smd"), "w", encoding="utf-8") as f:
        write_nodes(f)
        f.write("skeleton\n")
        for t in range(frames):
            rots, dy = dance_pose(t / frames)
            write_frame(f, t, rots, pelvis_dy=dy)
        f.write("end\n")


def write_palette():
    img = Image.new("RGB", (64, 32))
    d = ImageDraw.Draw(img)
    for i, rgb in enumerate(PALETTE.values()):
        x, y = (i % 4) * 16, (i // 4) * 16
        d.rectangle((x, y, x + 15, y + 15), fill=rgb)
    img.save(os.path.join(OUT, "idol.png"))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    write_reference()
    write_dance()
    write_palette()
    print("written:", OUT)
