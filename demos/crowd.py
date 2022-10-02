"""v0.2: SMD 캐릭터 1,000명, 각자 다른 애니메이션 프레임. GPU 스키닝.

애니메이션 전체(48프레임 × 뼈 13개)를 시작할 때 행렬로 구워 SSBO 하나에 올린다(정적).
개체마다 (위상, 속도, 색상) vec4 하나만 링 버퍼로 넘기면, 셰이더가 자기 프레임 두 개를 골라
섞고 스키닝한다. CPU는 정점을 만지지 않는다. (구현은 katsu/crowd.py로 옮겼다.)

    python demos/crowd.py [--n 1000]
    xvfb-run -a python demos/crowd.py --hidden --frames 60 --profile --shot docs/shots/v0.2_crowd.png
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
from katsu.mathx import mlookat, mperspective, normalize  # noqa: E402
from katsu.overlay import Overlay  # noqa: E402
from katsu.world import World  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=1000)
    a, _ = p.parse_known_args()
    app = App("katsu v0.2 crowd", capture_mouse=False)
    rng = np.random.default_rng(814)
    world = World(capacity=a.n, anim=(np.float32, (4,), 0.0))
    crowd = Crowd(a.n)
    crowd.spawn(world, a.n, rng)
    floor = StageFloor()
    ov = Overlay()
    cam = world.camera
    cam.far, cam.fov = 120.0, 45.0

    def update(dt):
        with app.prof("clock"):
            crowd.time += dt

    def render():
        w, h = app.size
        ang = 0.25 * np.sin(crowd.time * 0.15)
        cam.pos[:] = (14 * np.sin(ang) + 4, 4.2, 13 + 11 * np.cos(ang))
        cam.front = normalize(np.array((-1.5, 1.2, 2), np.float32) - cam.pos)
        P = mperspective(cam.fov, w / h, cam.near, cam.far)
        V = mlookat(cam.pos, cam.pos + cam.front, cam.up)
        gl.glClearColor(0.03, 0.02, 0.06, 1)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        with app.prof("floor"):
            floor.draw(P, V)
        with app.prof("prepare + draw"):
            crowd.draw(world, cam, w / h, app.prof)
        pr = app.prof
        ov.rect(16, 16, 430, 70, (0.08, 0.05, 0.12, 0.78))
        ov.text(28, 26, "katsu v0.2  idols %d  bones %d x frames %d" % (world.bodies.n, crowd.nbones, crowd.nframes),
                (1, 0.8, 0.9, 1))
        ov.text(28, 48, "engine CPU %.2f ms   draw calls 1   GPU skinning"
                % (pr.median("clock") + pr.median("  모델 행렬(numba)") + pr.median("  메쉬별 정렬")
                   + pr.median("  인스턴스 데이터")))
        ov.flush(w, h)

    t0 = time.perf_counter()
    app.run(update, render)
    print("[v0.2] idols=%d frames=%d wall fps(llvmpipe)=%.1f" % (a.n, app.frame, app.frame / (time.perf_counter() - t0)))


if __name__ == "__main__":
    main()
