"""v0.3 1/2: compute shader 파티클 100만 개. 무대 앞 발사구 6곳에서 솟는다.

    python demos/particles.py [--n 1000000]
    xvfb-run -a python demos/particles.py --hidden --frames 90 --profile --glstats --shot docs/shots/v0.3_particles.png
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
from OpenGL import GL as gl  # noqa: E402

from katsu.app import App  # noqa: E402
from katsu.mathx import mlookat, mperspective  # noqa: E402
from katsu.overlay import Overlay  # noqa: E402
from katsu.particles import Particles  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=1_000_000)
    a, _ = p.parse_known_args()
    app = App("katsu v0.3 particles", capture_mouse=False)
    ps = Particles(a.n)
    hues = (0.92, 0.58, 0.13, 0.78, 0.45, 0.0)
    ps.emitters = [(-12.5 + i * 5.0, 0.0, 12.0, h) for i, h in enumerate(hues)]
    ov = Overlay()
    clock = {"t": 0.0}

    def update(dt):
        clock["t"] += dt
        with app.prof("compute (GPU에 1번)"):
            beat = max(0.0, np.cos(clock["t"] * np.pi * 2 * 128 / 60)) ** 8   # 128 BPM
            ps.update(dt, clock["t"], beat)

    def render():
        w, h = app.size
        gl.glClearColor(0.02, 0.01, 0.05, 1)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        eye = np.array((0, 7, 34), np.float32)
        P = mperspective(50, w / h, 0.1, 200)
        V = mlookat(eye, np.array((0, 9, 0), np.float32), np.array((0, 1, 0), np.float32))
        with app.prof("draw points"):
            ps.draw(P, V)
        ov.rect(16, 16, 470, 48, (0.08, 0.05, 0.12, 0.78))
        ov.text(28, 26, "katsu v0.3  particles %d  compute 1 + draw 1" % ps.count, (1, 0.8, 0.9, 1))
        ov.flush(w, h)

    t0 = time.perf_counter()
    app.run(update, render)
    print("[v0.3] particles=%d frames=%d wall fps(llvmpipe)=%.1f" % (ps.count, app.frame,
                                                                     app.frame / (time.perf_counter() - t0)))


if __name__ == "__main__":
    main()
