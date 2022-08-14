"""v0.2: SMD 캐릭터 1,000명, 각자 다른 애니메이션 프레임. GPU 스키닝.

애니메이션 전체(48프레임 × 뼈 13개)를 시작할 때 행렬로 구워 SSBO 하나에 올린다(정적).
개체마다 (위상, 속도, 색상) vec4 하나만 링 버퍼로 넘기면, 셰이더가 자기 프레임 두 개를 골라
섞고 스키닝한다. CPU는 정점을 만지지 않는다.

    python demos/crowd.py [--n 1000]
    xvfb-run -a python demos/crowd.py --hidden --frames 90 --profile --shot docs/shots/v0.2_crowd.png
"""
import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402
from OpenGL import GL as gl  # noqa: E402

from katsu import smd  # noqa: E402
from katsu.app import App  # noqa: E402
from katsu.gfx import Mesh, Program, Texture  # noqa: E402
from katsu.kernels import quat_from_euler_deg  # noqa: E402
from katsu.mathx import eye4, normalize  # noqa: E402
from katsu.overlay import Overlay  # noqa: E402
from katsu.profiler import run_systems  # noqa: E402
from katsu.render import GeometryAtlas, MDIRenderer  # noqa: E402
from katsu.world import World  # noqa: E402

ASSETS = os.path.join(ROOT, "assets", "mannequin")

SKIN_VS = """#version 450 core
#extension GL_ARB_shader_draw_parameters : require
layout (location = 0) in vec3 pos;
layout (location = 1) in vec2 uv;
layout (location = 2) in vec3 nrm;
layout (location = 3) in ivec4 bidx;
layout (location = 4) in vec4 bw;
layout (std430, binding = 0, row_major) readonly buffer Instances { mat4 model[]; };
layout (std430, binding = 2) readonly buffer Anim { vec4 anim[]; };          // 위상(초), 속도, 색상, -
layout (std430, binding = 3, row_major) readonly buffer Bones { mat4 bone[]; }; // [프레임 * 뼈]
uniform mat4 View, Projection;
uniform float time, fps;
uniform int nframes, nbones;
out vec2 v_uv; out vec3 v_n; out vec3 v_wp; flat out float v_hue;
void main() {
    int id = gl_BaseInstanceARB + gl_InstanceID;
    vec4 a = anim[id];
    float f = (time * a.y + a.x) * fps;
    float fl = floor(f);
    int f0 = int(mod(fl, float(nframes)));
    int f1 = (f0 + 1) % nframes;
    float t = f - fl;
    mat4 S = mat4(0.0);
    for (int k = 0; k < 4; k++) {
        float w = bw[k];
        if (w > 0.0) S += w * (bone[f0 * nbones + bidx[k]] * (1.0 - t) + bone[f1 * nbones + bidx[k]] * t);
    }
    mat4 M = model[id] * S;
    vec4 wp = M * vec4(pos, 1);
    gl_Position = Projection * View * wp;
    v_uv = uv; v_n = mat3(M) * nrm; v_wp = wp.xyz; v_hue = a.z;
}"""

SKIN_FS = """#version 450 core
in vec2 v_uv; in vec3 v_n; in vec3 v_wp; flat in float v_hue;
uniform sampler2D tex0;
uniform vec3 eye;
out vec4 color;
vec3 hue(float h) { return clamp(abs(fract(h + vec3(0, 2, 1) / 3.0) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }
void main() {
    vec3 base = texture(tex0, v_uv).rgb;
    int sw = int(floor(v_uv.x * 4.0)) + 4 * int(floor((1.0 - v_uv.y) * 2.0));   // 팔레트 칸 번호
    if (sw == 3) base = mix(vec3(1.0), hue(v_hue), 0.85);          // 치마
    if (sw == 1) base = mix(vec3(1.0), hue(v_hue + 0.08), 0.55);   // 머리
    if (sw == 5) base = hue(v_hue + 0.5);                          // 리본
    vec3 n = normalize(v_n);
    vec3 L = normalize(vec3(0.2, 1.0, 0.7));
    float d = max(dot(n, L), 0.0);
    float rim = pow(1.0 - max(dot(n, normalize(eye - v_wp)), 0.0), 3.0);
    color = vec4(base * (0.32 + 0.8 * d) + rim * vec3(1.0, 0.5, 0.8) * 0.35, 1);
}"""

FLOOR_VS = """#version 450 core
layout (location = 0) in vec3 pos;
uniform mat4 View, Projection;
out vec3 v_wp;
void main() { v_wp = pos; gl_Position = Projection * View * vec4(pos, 1); }"""
FLOOR_FS = """#version 450 core
in vec3 v_wp;
out vec4 color;
void main() {
    vec2 g = abs(fract(v_wp.xz * 0.5) - 0.5);
    float line = 1.0 - smoothstep(0.0, 0.03, min(g.x, g.y));
    float edge = smoothstep(0.3, 0.0, abs(v_wp.z - 14.0));            // 무대 앞 가장자리 조명
    vec3 c = vec3(0.07, 0.05, 0.11) + line * vec3(0.55, 0.15, 0.4) * 0.6 + edge * vec3(1.0, 0.4, 0.75);
    color = vec4(c, 1);
}"""


def floor_mesh():
    v = np.array([(-30, 0, -20, 0, 0, 0, 1, 0), (30, 0, -20, 0, 0, 0, 1, 0),
                  (30, 0, 14, 0, 0, 0, 1, 0), (-30, 0, 14, 0, 0, 0, 1, 0)], np.float32)
    return Mesh(v, np.array([0, 2, 1, 0, 3, 2], np.uint32))


def formation(n, rng):
    """가로 40줄 기준의 대형. 앞줄이 관객(+z) 쪽."""
    cols = 40 if n >= 40 else n
    rows = int(np.ceil(n / cols))
    i = np.arange(n)
    c, r = i % cols, i // cols
    x = (c - (cols - 1) / 2) * 0.95 + rng.normal(0, 0.05, n)
    z = 12.0 - r * 1.15 + rng.normal(0, 0.05, n)
    pos = np.stack([x, np.zeros(n), z], 1).astype(np.float32)
    return pos, c, r, rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=1000)
    a, _ = p.parse_known_args()
    app = App("katsu v0.2 crowd", capture_mouse=False)
    rng = np.random.default_rng(814)

    ref = smd.load(os.path.join(ASSETS, "mannequin.smd"))
    dance = smd.load(os.path.join(ASSETS, "dance.smd"))
    skins = smd.skin_mats(ref["skeleton"], ref["frames"][0], dance["frames"])     # [F, B, 4, 4]
    nframes, nbones = skins.shape[:2]
    bones_buf = gl.glGenBuffers(1)
    gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, bones_buf)
    flat = np.ascontiguousarray(skins.reshape(-1, 4, 4))
    gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, flat.nbytes, flat, gl.GL_STATIC_DRAW)
    tex = Texture(os.path.join(ASSETS, "idol.png"), nearest=True)

    world = World(capacity=a.n, anim=(np.float32, (4,), 0.0))
    pos, col, row, rows = formation(a.n, rng)
    phase = (col * 0.045 + row * 0.02).astype(np.float32)                       # 파도타기
    speed = rng.uniform(0.97, 1.03, a.n).astype(np.float32)
    palette = np.array([0.92, 0.58, 0.13, 0.78, 0.45, 0.0], np.float32)        # 분홍 하늘 노랑 보라 민트 빨강
    hue = palette[(row // 2) % len(palette)] + rng.normal(0, 0.015, a.n).astype(np.float32)
    anim = np.stack([phase, speed, hue, np.zeros(a.n, np.float32)], 1)
    yaw = rng.normal(0, 6, a.n)
    quat = np.stack([quat_from_euler_deg(0, y, 0) for y in yaw]).astype(np.float32)
    world.spawn(a.n, pos=pos, quat=quat, anim=anim)

    clock = {"t": 0.0}
    cam = world.camera
    cam.far = 120.0
    cam.fov = 45.0

    def before_draw(prog):
        prog.float("time", clock["t"])
        prog.float("fps", 24.0)
        gl.glUniform1i(prog.loc("nframes"), nframes)
        gl.glUniform1i(prog.loc("nbones"), nbones)
        prog.vec3("eye", cam.pos)
        tex.bind(0)
        prog.int("tex0", 0)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, 3, bones_buf)

    renderer = MDIRenderer(Program(SKIN_VS, SKIN_FS),
                           GeometryAtlas([(ref["vertices"], ref["indices"], ref["bones"], ref["weights"])],
                                         skinned=True),
                           None, {}, clear=None, capacity=a.n, extras=[("anim", 2)], before_draw=before_draw)
    floor = floor_mesh()
    floor_prog = Program(FLOOR_VS, FLOOR_FS)
    ov = Overlay()

    def tick(dt):
        clock["t"] += dt

    SYSTEMS = [("clock", tick)]

    def update(dt):
        run_systems(app.prof, SYSTEMS, dt)

    def render():
        w, h = app.size
        ang = 0.25 * np.sin(clock["t"] * 0.15)
        cam.pos[:] = (14 * np.sin(ang) + 4, 4.2, 13 + 11 * np.cos(ang))
        cam.front = normalize(np.array((-1.5, 1.2, 2), np.float32) - cam.pos)
        gl.glClearColor(0.03, 0.02, 0.06, 1)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        with app.prof("floor"):
            floor_prog.use()
            P, V = view_proj(w / h)
            floor_prog.mat4("Projection", P)
            floor_prog.mat4("View", V)
            floor_prog.mat4("Model", eye4())
            floor.draw()
        with app.prof("prepare"):
            renderer.prepare(world, app.prof)
        with app.prof("draw (GL 호출)"):
            renderer.draw(cam, w / h)
        with app.prof("overlay"):
            pr = app.prof
            ov.rect(16, 16, 430, 70, (0.08, 0.05, 0.12, 0.78))
            ov.text(28, 26, "katsu v0.2  idols %d  bones %d x frames %d" % (world.bodies.n, nbones, nframes),
                    (1, 0.8, 0.9, 1))
            ov.text(28, 48, "engine CPU %.2f ms   draw calls 1   GPU skinning"
                    % (pr.median("clock") + pr.median("prepare")))
            ov.flush(w, h)

    def view_proj(aspect):
        from katsu.mathx import mlookat, mperspective
        return (mperspective(cam.fov, aspect, cam.near, cam.far), mlookat(cam.pos, cam.pos + cam.front, cam.up))

    t0 = time.perf_counter()
    app.run(update, render)
    print("[v0.2] idols=%d frames=%d wall fps(llvmpipe)=%.1f" % (a.n, app.frame, app.frame / (time.perf_counter() - t0)))


if __name__ == "__main__":
    main()
