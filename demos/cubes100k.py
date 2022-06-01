"""v0.1 완료 기준: 큐브 10만 개가 각자 회전, draw call 1회.

    python demos/cubes100k.py [--n 100000]
    xvfb-run -a python demos/cubes100k.py --hidden --frames 120 --glstats --shot docs/shots/v0.1_cubes100k.png

보고 항목(마일스톤 측정 기준 4개): 프레임당 GL 호출 수, GL CPU ms(draw 제외), fence 대기 ms, 숨은 복사(ERROR_ON_COPY).
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

import katsu  # noqa: E402,F401  (PyOpenGL 설정을 먼저)
from katsu import kernels as K  # noqa: E402
from katsu.app import App  # noqa: E402
from katsu.gfx import Program  # noqa: E402
from katsu.mathx import normalize  # noqa: E402
from katsu.profiler import run_systems  # noqa: E402
from katsu.overlay import Overlay  # noqa: E402
from katsu.render import GeometryAtlas, MDIRenderer  # noqa: E402
from katsu.ui import UI  # noqa: E402
from katsu.world import World  # noqa: E402

VS = """#version 450 core
#extension GL_ARB_shader_draw_parameters : require
layout (location = 0) in vec3 pos;
layout (location = 2) in vec3 nrm;
layout (std430, binding = 0, row_major) readonly buffer Instances { mat4 model[]; };
uniform mat4 View, Projection;
out vec3 v_n; out vec3 v_col;
vec3 hue(float h) { return clamp(abs(fract(h + vec3(0, 2, 1) / 3.0) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }
void main() {
    int id = gl_BaseInstanceARB + gl_InstanceID;
    mat4 M = model[id];
    vec4 wp = M * vec4(pos, 1);
    gl_Position = Projection * View * wp;
    v_n = mat3(M) * nrm;
    float r = length(wp.xz);
    v_col = mix(hue(0.83 + r * 0.004), vec3(1.0, 0.85, 0.95), 0.25);
}"""
FS = """#version 450 core
in vec3 v_n; in vec3 v_col;
out vec4 color;
void main() {
    float d = max(dot(normalize(v_n), normalize(vec3(0.3, 1.0, 0.5))), 0.0);
    color = vec4(v_col * (0.3 + 0.8 * d), 1);
}"""


def cube():
    v, i = [], []
    for n in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        n = np.array(n, np.float32)
        a = np.roll(n, 1)
        b = np.cross(n, a)
        base = len(v)
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = (n + a * su + b * sv) * 0.5
            v.append((*p, 0, 0, *n))
        i += (base, base + 1, base + 2, base, base + 2, base + 3)
    return np.array(v, np.float32), np.array(i, np.uint32)


def galaxy(n, rng):
    """나선 팔 4개짜리 원반."""
    arm = rng.integers(0, 4, n)
    r = rng.gamma(2.0, 22.0, n) + 6
    theta = arm * (np.pi / 2) + r * 0.045 + rng.normal(0, 0.28, n)
    y = rng.normal(0, 1.0 + 60.0 / (r + 10), n)
    return np.stack([r * np.cos(theta), y, r * np.sin(theta)], 1).astype(np.float32)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=100_000)
    a, _ = p.parse_known_args()
    app = App("katsu v0.1 cubes", capture_mouse=False)
    rng = np.random.default_rng(505)
    world = World(capacity=a.n)
    axes = rng.normal(0, 1, (a.n, 3)).astype(np.float32)
    axes /= np.linalg.norm(axes, axis=1, keepdims=True)
    world.spawn(a.n, pos=galaxy(a.n, rng), scale=rng.uniform(0.5, 1.4, a.n).astype(np.float32),
                angvel=axes * rng.uniform(0.5, 3.0, (a.n, 1)).astype(np.float32))
    renderer = MDIRenderer(Program(VS, FS), GeometryAtlas([cube()]), None, {}, clear=(0.04, 0.03, 0.08, 1),
                           capacity=a.n)
    renderer.textures = type("NoTex", (), {"bind": lambda self, unit=0: None})()
    cam = world.camera
    cam.far = 600.0
    t_prep, t_wait = [], []
    ov = Overlay()
    ui = UI(ov, app.input)
    knobs = {"spin": 1.0, "orbit": 1.0, "paused": False}

    def spin(dt):
        if knobs["paused"]:
            return
        b = world.bodies
        K.spin(b.n, b.raw("quat"), b.raw("angvel"), dt * knobs["spin"])

    SYSTEMS = [("spin", spin)]

    def update(dt):
        run_systems(app.prof, SYSTEMS, dt)

    def render():
        w, h = app.size
        knobs.setdefault("ang", 0.6)
        if not knobs["paused"]:
            knobs["ang"] += 0.05 / 60 * knobs["orbit"]
        ang = knobs["ang"]
        cam.pos[:] = (190 * np.cos(ang), 95, 190 * np.sin(ang))
        cam.front = normalize(-cam.pos + np.array((0, -10, 0), np.float32))
        t = time.perf_counter()
        with app.prof("prepare"):
            renderer.prepare(world, app.prof)
        t_prep.append((time.perf_counter() - t) * 1000)
        t_wait.append(renderer.wait_ms)
        with app.prof("draw (GL 호출)"):
            renderer.draw(cam, w / h)
        with app.prof("overlay + ui"):
            draw_ui(w, h)

    def draw_ui(w, h):
        p = app.prof
        eng = p.median("spin") + p.median("prepare")
        ui.panel(16, 16, 380, 168)
        ov.text(28, 26, "katsu v0.1  cubes %d  draw 1" % world.bodies.n, (1, 0.8, 0.9, 1))
        ov.text(28, 48, "update %.2f ms   prepare %.2f ms" % (p.median("spin"), p.median("prepare")))
        ov.text(28, 68, "engine CPU %.2f ms / 16.7 budget" % eng)
        knobs["spin"] = ui.slider("spin", 28, 96, 200, knobs["spin"], 0.0, 4.0, "spin x%.2f")
        knobs["orbit"] = ui.slider("orbit", 28, 126, 200, knobs["orbit"], 0.0, 8.0, "orbit x%.1f")
        if ui.button("pause", 28, 156 - 2, 120, 22, "RESUME" if knobs["paused"] else "PAUSE"):
            knobs["paused"] = not knobs["paused"]
        ov.flush(w, h)

    def autoplay(frame, inp):
        if frame == 20:
            inp.set_mouse(28 + 50, 106)
            inp.press("MOUSE_LEFT")
        if 20 < frame < 40:
            inp.set_mouse(28 + 50 + (frame - 20) * 4, 106)
        if frame == 40:
            inp.release("MOUSE_LEFT")
        if frame >= 41:
            inp.set_mouse(80, 160)   # PAUSE 버튼 위에 올려 둔다(hover 색)

    t0 = time.perf_counter()
    app.run(update, render, autoplay)
    wall = time.perf_counter() - t0
    if app.frame:
        med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
        print("[v0.1] cubes=%d frames=%d  prepare(정렬+numba 행렬+명령) ms=%.2f  fence 대기 ms=%.2f  "
              "실제 fps(llvmpipe)=%.1f" % (a.n, app.frame, med(t_prep[10:] or t_prep), med(t_wait[10:] or t_wait),
                                         app.frame / wall))


if __name__ == "__main__":
    main()
