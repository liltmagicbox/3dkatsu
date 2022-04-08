"""SMD 캐릭터 애니메이션 1동작. 2022-03-09에 정한 목표.

뼈 계산은 애니메이션 전체(48프레임)를 시작할 때 한 번에 배열로 계산해 두고,
매 프레임은 CPU 스키닝(numpy einsum) + glBufferSubData 한 번.
재현: xvfb-run -a python demos/smd_dance.py --hidden --frames 40 --shot docs/shots/smd_dance.png
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402
from OpenGL import GL as gl  # noqa: E402

from katsu import smd  # noqa: E402
from katsu.app import App  # noqa: E402
from katsu.gfx import Mesh, Program, Texture  # noqa: E402
from katsu.mathx import mlookat, mperspective, eye4  # noqa: E402

ASSETS = os.path.join(ROOT, "assets", "mannequin")

VS = """#version 330 core
layout (location = 0) in vec3 pos;
layout (location = 1) in vec2 uv;
layout (location = 2) in vec3 nrm;
uniform mat4 Model, View, Projection;
out vec2 v_uv; out vec3 v_n;
void main() {
    gl_Position = Projection * View * Model * vec4(pos, 1);
    v_uv = uv; v_n = mat3(Model) * nrm;
}"""
FS = """#version 330 core
in vec2 v_uv; in vec3 v_n;
uniform sampler2D tex0;
uniform vec3 tint;
out vec4 color;
void main() {
    vec3 L = normalize(vec3(0.4, 0.9, 0.6));
    float d = max(dot(normalize(v_n), L), 0.0);
    vec3 base = texture(tex0, v_uv).rgb * tint;
    color = vec4(base * (0.35 + 0.75 * d), 1);
}"""


def floor_mesh(size=4.0, tiles=8):
    verts, idx = [], []
    step = 2 * size / tiles
    for i in range(tiles):
        for j in range(tiles):
            x0, z0 = -size + i * step, -size + j * step
            u = 0.125 if (i + j) % 2 else 0.375  # 팔레트의 흰색/진분홍 칸 대신 dark/gold 줄무늬
            v = 0.25
            base = len(verts)
            for dx, dz in ((0, 0), (step, 0), (step, step), (0, step)):
                verts.append((x0 + dx, 0, z0 + dz, u, v, 0, 1, 0))
            idx += (base, base + 2, base + 1, base, base + 3, base + 2)
    return np.array(verts, np.float32), np.array(idx, np.uint32)


def main():
    app = App("katsu SMD 1동작")
    ref = smd.load(os.path.join(ASSETS, "mannequin.smd"))
    dance = smd.load(os.path.join(ASSETS, "dance.smd"))
    skel = ref["skeleton"]
    skins = smd.skin_mats(skel, ref["frames"][0], dance["frames"])   # [48, B, 4, 4] 한 번에
    body = Mesh(ref["vertices"], ref["indices"], dynamic=True)
    floor = Mesh(*floor_mesh())
    tex = Texture(os.path.join(ASSETS, "idol.png"), nearest=True)
    prog = Program(VS, FS)
    state = {"t": 0.0}
    fps = 24.0

    def update(dt):
        state["t"] += dt

    def render():
        f = state["t"] * fps
        i0 = int(f) % len(skins)
        i1 = (i0 + 1) % len(skins)
        a = f - int(f)
        skin = skins[i0] * (1 - a) + skins[i1] * a
        body.update(smd.skin_cpu(ref["vertices"], ref["bones"], ref["weights"], skin))

        w, h = app.size
        gl.glClearColor(0.10, 0.07, 0.16, 1)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        prog.use()
        ang = 0.35 + 0.15 * np.sin(state["t"] * 0.5)
        eye = (2.6 * np.sin(ang), 1.5, 2.6 * np.cos(ang))
        prog.mat4("Projection", mperspective(40, w / h, 0.1, 50))
        prog.mat4("View", mlookat(np.array(eye, np.float32), np.array((0, 0.95, 0), np.float32),
                                  np.array((0, 1, 0), np.float32)))
        prog.int("tex0", 0)
        tex.bind(0)
        prog.mat4("Model", eye4())
        prog.vec3("tint", (1, 1, 1))
        body.draw()
        prog.vec3("tint", (0.6, 0.6, 0.7))
        floor.draw()

    app.run(update, render)


if __name__ == "__main__":
    main()
