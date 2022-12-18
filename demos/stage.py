"""v0.4: 무대 데모. 아이돌 1,000명 + 파티클 100만 개 + 스포트 6개가 박자(128 BPM)에 맞춰 움직인다.

박자 시계(Beat) 하나가 모든 것을 지휘한다: 조명 색은 마디마다 바뀌고, 박마다 분수가 터지고,
카메라는 4마디마다 컷을 넘긴다. 파이썬이 하는 일은 이 '지휘'뿐이다.

    python demos/stage.py [--n 1000] [--particles 1000000]
    xvfb-run -a python demos/stage.py --hidden --frames 240 --shot-every 4 --shot docs/shots/v0.4_stage.png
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

# 카메라 컷: (눈 위치, 바라볼 곳). 4마디마다 다음 컷, 컷 안에서는 천천히 밀고 들어간다.
CUTS = [
    ((0.0, 3.4, 24.0), (0.0, 4.0, -4.0)),     # 정면 와이드
    ((-14.0, 1.6, 15.0), (2.0, 2.2, 6.0)),    # 왼쪽 낮은 앵글, 앞줄
    ((12.0, 9.0, 18.0), (-2.0, 0.0, 0.0)),    # 오른쪽 위에서 대열 전체
    ((0.0, 1.2, 15.5), (0.0, 2.8, 8.0)),      # 센터 앞줄 클로즈업
]


class Beat:
    """박자 시계. 음악 파일 없이 BPM만으로. (재생 장치에 붙일 때는 오디오 시간을 t로 넣는다)"""

    def __init__(self, bpm=128.0, per_bar=4):
        self.bpm, self.per_bar = bpm, per_bar

    def at(self, t):
        b = t * self.bpm / 60.0
        beat = int(b)
        frac = b - beat
        return {"beat": beat, "bar": beat // self.per_bar, "phase": frac,
                "pulse": (1.0 - frac) ** 3}          # 박 직후 1 → 0으로 빠르게 감쇠


def hue_rgb(h):
    h = np.asarray(h, np.float32)[..., None]
    return np.clip(np.abs(np.mod(h + np.array([0, 2, 1], np.float32) / 3, 1) * 6 - 3) - 1, 0, 1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=1000)
    p.add_argument("--particles", type=int, default=1_000_000)
    p.add_argument("--cut-bars", type=int, default=4, help="몇 마디마다 카메라 컷")
    a, _ = p.parse_known_args()
    app = App("katsu v0.4 stage", capture_mouse=False)
    beat = Beat(128.0)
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

    def animate_lights(t, b):
        k = 6
        x = np.linspace(-15, 15, k)
        pos = np.stack([x, np.full(k, 15.0), np.full(k, 6.0)], 1)
        sweep = np.sin(t * 0.7 + np.arange(k) * 0.9)
        if b["bar"] % 2:                       # 홀수 마디: 가운데로 모았다가
            target = np.stack([sweep * 2.0, np.zeros(k), 9.0 + np.cos(t + np.arange(k))], 1)
        else:                                  # 짝수 마디: 부채꼴로 펼친다
            target = np.stack([x * 0.6 + sweep * 5.0, np.zeros(k), 7.0 + 4.0 * np.cos(t * 0.5 + np.arange(k))], 1)
        col = hue_rgb(HUES[(np.arange(k) + b["bar"]) % len(HUES)]) * (1.2 + 1.2 * b["pulse"]) + 0.2
        spots.set(pos, target, col)

    def update(dt):
        clock["t"] += dt
        t = clock["t"]
        b = beat.at(t)
        clock["b"] = b
        with app.prof("idols clock"):
            crowd.time = t
        with app.prof("lights (python)"):
            animate_lights(t, b)
        with app.prof("particles compute"):
            ps.update(dt, t, b["pulse"])

    def render():
        w, h = app.size
        t = clock["t"]
        b = clock.get("b") or beat.at(t)
        cb = a.cut_bars
        cut = (b["bar"] // cb) % len(CUTS)
        in_cut = ((b["bar"] % cb) + b["phase"]) / cb            # 컷 안의 진행 0..1
        eye, look = (np.array(v, np.float32) for v in CUTS[cut])
        cam.pos[:] = eye + (look - eye) * 0.12 * in_cut         # 천천히 밀고 들어간다
        cam.front = normalize(look - cam.pos)
        P = mperspective(cam.fov, w / h, cam.near, cam.far)
        V = mlookat(cam.pos, cam.pos + cam.front, cam.up)
        gl.glClearColor(0.015, 0.01, 0.035, 1)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        with app.prof("floor"):
            floor.draw(P, V, spots, ambient=0.6, pulse=b["pulse"])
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
        ov.text(28, 26, "katsu v0.4  idols %d  particles %d  spots %d" % (world.bodies.n, ps.count, len(spots.pos)),
                (1, 0.8, 0.9, 1))
        ov.text(28, 48, "128 BPM  bar %d beat %d   engine CPU %.2f ms" % (b["bar"] + 1, b["beat"] % 4 + 1, cpu))
        ov.flush(w, h)

    t0 = time.perf_counter()
    app.run(update, render)
    print("[v0.4] idols=%d particles=%d frames=%d wall fps(llvmpipe)=%.1f"
          % (a.n, ps.count, app.frame, app.frame / (time.perf_counter() - t0)))


if __name__ == "__main__":
    main()
