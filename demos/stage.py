"""v0.3: 무대 조명 + 파티클 100만 개 + 아이돌 1,000명. 한 화면에.

    python demos/stage.py [--n 1000] [--particles 1000000]
    xvfb-run -a python demos/stage.py --hidden --frames 120 --profile --glstats --shot docs/shots/v0.3_stage.png
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
from OpenGL import GL as gl  # noqa: E402

from katsu.app import App  # noqa: E402
from katsu.crowd import Crowd, StageFloor  # noqa: E402
from katsu.lights import Spotlights  # noqa: E402
from katsu.mathx import mlookat, mperspective, normalize  # noqa: E402
from katsu.overlay import Overlay  # noqa: E402
from katsu.particles import Particles  # noqa: E402
from katsu.world import World  # noqa: E402

HUES = np.array([0.92, 0.58, 0.13, 0.78, 0.45, 0.0], np.float32)


def hue_rgb(h):
    h = np.asarray(h, np.float32)[..., None]
    return np.clip(np.abs(np.mod(h + np.array([0, 2, 1], np.float32) / 3, 1) * 6 - 3) - 1, 0, 1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=1000)
    p.add_argument("--particles", type=int, default=1_000_000)
    a, _ = p.parse_known_args()
    app = App("katsu v0.3 stage", capture_mouse=False)
    rng = np.random.default_rng(1023)

    world = World(capacity=a.n, anim=(np.float32, (4,), 0.0))
    crowd = Crowd(a.n)
    crowd.spawn(world, a.n, rng)
    crowd.ambient = 0.55                       # 객석 조명을 낮추고 스포트로 비춘다
    floor = StageFloor()
    spots = Spotlights(cone_deg=10.0)
    crowd.lights = spots
    ps = Particles(a.particles)
    ps.emitters = [(-20.0 + i * 8.0, 0.0, -19.0, h) for i, h in enumerate(HUES)]   # 대열 뒤 배경
    ov = Overlay()
    cam = world.camera
    cam.far, cam.fov = 150.0, 50.0
    clock = {"t": 0.0}

    def animate_lights(t):
        k = 6
        x = np.linspace(-15, 15, k)
        pos = np.stack([x, np.full(k, 15.0), np.full(k, 6.0)], 1)
        sweep = np.sin(t * 0.7 + np.arange(k) * 0.9)
        target = np.stack([x * 0.6 + sweep * 5.0, np.zeros(k), 7.0 + 4.0 * np.cos(t * 0.5 + np.arange(k))], 1)
        col = hue_rgb(HUES[(np.arange(k) + int(t * 0.5)) % len(HUES)]) * 1.6 + 0.25
        spots.set(pos, target, col)

    def update(dt):
        clock["t"] += dt
        t = clock["t"]
        with app.prof("idols clock"):
            crowd.time = t
        with app.prof("lights (python)"):
            animate_lights(t)
        with app.prof("particles compute"):
            ps.update(dt, t, 0.0)

    def render():
        w, h = app.size
        t = clock["t"]
        ang = 0.35 * np.sin(t * 0.12)
        cam.pos[:] = (16 * np.sin(ang), 3.4, 9 + 15 * np.cos(ang))
        cam.front = normalize(np.array((0, 4.0, -4), np.float32) - cam.pos)
        P = mperspective(cam.fov, w / h, cam.near, cam.far)
        V = mlookat(cam.pos, cam.pos + cam.front, cam.up)
        gl.glClearColor(0.015, 0.01, 0.035, 1)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        with app.prof("floor"):
            floor.draw(P, V, spots, ambient=0.6)
        with app.prof("idols (prepare+draw)"):
            crowd.draw(world, cam, w / h, app.prof)
        with app.prof("beams"):
            spots.draw_beams(P, V, cam.pos, strength=0.22)
        with app.prof("particles draw"):
            ps.draw(P, V)
        pr = app.prof
        cpu = sum(pr.median(n) for n in ("idols clock", "lights (python)", "  메쉬별 정렬", "  모델 행렬(numba)",
                                         "  인스턴스 데이터"))
        ov.rect(16, 16, 520, 70, (0.08, 0.05, 0.12, 0.78))
        ov.text(28, 26, "katsu v0.3  idols %d  particles %d  spots %d" % (world.bodies.n, ps.count, len(spots.pos)),
                (1, 0.8, 0.9, 1))
        ov.text(28, 48, "engine CPU %.2f ms (GPU work excluded)" % cpu)
        ov.flush(w, h)

    t0 = time.perf_counter()
    app.run(update, render)
    print("[v0.3] idols=%d particles=%d frames=%d wall fps(llvmpipe)=%.1f"
          % (a.n, ps.count, app.frame, app.frame / (time.perf_counter() - t0)))


if __name__ == "__main__":
    main()
