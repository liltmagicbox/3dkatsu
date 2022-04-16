"""객체 리스트 vs 배열(SoA) vs numba. 한 프레임 분량의 일: 중력, 위치 적분, 모델 행렬.

느낌("1,000개면 느릴 것 같다")을 숫자로 바꾸기 위한 측정.
    python bench/bench_actor_vs_soa.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numba as nb  # noqa: E402
import numpy as np  # noqa: E402

from katsu.mathx import mrotx, mscale, mtrans, vec3  # noqa: E402

DT = 1 / 60


def bench(fn, repeat=5):
    fn()  # 워밍업(numba 컴파일 포함)
    best = 1e9
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t)
    return best * 1000


# ---------------------------------------------------------------- 1. v0.0 방식: 객체 리스트
# (v0.0의 katsu.world.Entity / systems.physics / model_matrix 를 그대로 옮겨 둔 것.
#  엔진이 배열로 바뀐 뒤에도 이 비교는 다시 돌릴 수 있어야 한다.)
class Entity:
    __slots__ = ("pos", "vel", "gravity", "rotx", "rollspeed", "scale")

    def __init__(self, pos, vel):
        self.pos, self.vel = vec3(*pos), vec3(*vel)
        self.gravity, self.rotx, self.rollspeed, self.scale = True, 0.0, 30.0, 1.0


UP = vec3(0, 1, 0)


def make_objects(n):
    s = make_soa(n)  # 같은 초기값
    return [Entity(s["pos"][i], s["vel"][i]) for i in range(n)]


def frame_objects(entities):
    g = UP * 9.8
    for e in entities:
        if e.gravity:
            e.vel = e.vel - g * DT
        e.pos = e.pos + e.vel * DT
        e.rotx += e.rollspeed * DT
    return [mtrans(*e.pos) @ mrotx(e.rotx) @ mscale(e.scale) for e in entities]


# ---------------------------------------------------------------- 2. 배열(SoA) + numpy
def make_soa(n):
    rng = np.random.default_rng(0)
    return {
        "pos": rng.uniform(-50, 50, (n, 3)).astype(np.float32),
        "vel": rng.uniform(-5, 5, (n, 3)).astype(np.float32),
        "rotx": np.zeros(n, np.float32),
        "rollspeed": np.full(n, 30.0, np.float32),
        "scale": np.ones(n, np.float32),
        "gravity": np.ones(n, np.bool_),
        "model": np.zeros((n, 4, 4), np.float32),
    }


def frame_numpy(s):
    s["vel"][s["gravity"], 1] -= 9.8 * DT
    s["pos"] += s["vel"] * DT
    s["rotx"] += s["rollspeed"] * DT
    r = np.radians(s["rotx"])
    c, si, k = np.cos(r), np.sin(r), s["scale"]
    m = s["model"]
    m[:] = 0
    m[:, 0, 0] = k
    m[:, 1, 1] = c * k
    m[:, 1, 2] = -si * k
    m[:, 2, 1] = si * k
    m[:, 2, 2] = c * k
    m[:, :3, 3] = s["pos"]
    m[:, 3, 3] = 1
    return m


# ---------------------------------------------------------------- 3. 배열 + numba
@nb.njit(parallel=True, fastmath=True, cache=True)
def _frame_numba(pos, vel, rotx, rollspeed, scale, gravity, model, dt):
    for i in nb.prange(pos.shape[0]):
        if gravity[i]:
            vel[i, 1] -= 9.8 * dt
        for a in range(3):
            pos[i, a] += vel[i, a] * dt
        rotx[i] += rollspeed[i] * dt
        r = rotx[i] * np.float32(np.pi / 180)
        c, s, k = np.cos(r), np.sin(r), scale[i]
        m = model[i]
        m[0, 0], m[0, 1], m[0, 2], m[0, 3] = k, 0, 0, pos[i, 0]
        m[1, 0], m[1, 1], m[1, 2], m[1, 3] = 0, c * k, -s * k, pos[i, 1]
        m[2, 0], m[2, 1], m[2, 2], m[2, 3] = 0, s * k, c * k, pos[i, 2]
        m[3, 0], m[3, 1], m[3, 2], m[3, 3] = 0, 0, 0, 1


def frame_numba(s):
    _frame_numba(s["pos"], s["vel"], s["rotx"], s["rollspeed"], s["scale"], s["gravity"], s["model"], DT)
    return s["model"]


def check_same():
    w, s = make_objects(64), make_soa(64)
    a = np.array(frame_objects(w))
    b = frame_numpy(s).copy()
    s2 = make_soa(64)
    c = frame_numba(s2)
    assert np.allclose(a, b, atol=1e-4) and np.allclose(b, c, atol=1e-4), "세 방식의 결과가 다르다"


if __name__ == "__main__":
    check_same()
    print("결과 동일 확인. 한 프레임(중력+적분+모델행렬) 최선값, ms. 60fps 예산 16.7ms")
    print("%8s %12s %12s %12s" % ("N", "객체", "numpy SoA", "numba SoA"))
    for n in (1_000, 10_000, 100_000):
        w = make_objects(n)
        t_obj = bench(lambda: frame_objects(w), repeat=3 if n >= 100_000 else 5)
        s = make_soa(n)
        t_np = bench(lambda: frame_numpy(s))
        s2 = make_soa(n)
        t_nb = bench(lambda: frame_numba(s2))
        print("%8d %12.2f %12.2f %12.2f" % (n, t_obj, t_np, t_nb))
