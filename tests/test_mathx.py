"""특성 테스트(characterization test).

새 mathx가 옛 np_modelmat과 같은 값을 내는지 확인한다. 옛 코드가 '맞는지'는 묻지 않는다.
지금 화면이 그렇게 나오고 있으니, 그 동작을 잠가 두는 것이 목적이다.
    python -m pytest tests  또는  python tests/test_mathx.py
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD = os.path.join(ROOT, "camera_moves", "22_55_dropmissile")
sys.path.insert(0, ROOT)
sys.path.insert(0, OLD)

import np_modelmat as old  # noqa: E402
from katsu import mathx as new  # noqa: E402

RNG = np.random.default_rng(327)


def close(a, b):
    return np.allclose(np.asarray(a, np.float32), np.asarray(b, np.float32), atol=1e-5)


def test_basic_matrices():
    for _ in range(50):
        x, y, z = RNG.uniform(-100, 100, 3)
        d = RNG.uniform(-360, 360)
        assert close(new.mtrans(x, y, z), old.mtrans(x, y, z))
        assert close(new.mscale(x, y, z), old.mscale(x, y, z))
        assert close(new.mscale(x), old.mscale(x))
        assert close(new.mrotx(d), old.mrotx(d))
        assert close(new.mroty(d), old.mroty(d))
        assert close(new.mrotz(d), old.mrotz(d))


def test_projection():
    for fov in (30, 50, 90):
        assert close(new.mperspective(fov, 800 / 600, 0.1, 100), old.mperspective(fov, 800 / 600, 0.1, 100))
    assert close(new.mortho(-5, 5, -5, 5, 0.1, 100), old.mortho(-5, 5, -5, 5, 0.1, 100))


def test_lookat():
    up = np.array((0, 1, 0), np.float32)
    for _ in range(50):
        eye = RNG.uniform(-50, 50, 3).astype(np.float32)
        target = eye + RNG.uniform(-1, 1, 3).astype(np.float32)
        assert close(new.mlookat(eye, target, up), old.mlookat(eye, target, up))


if __name__ == "__main__":
    test_basic_matrices()
    test_projection()
    test_lookat()
    print("mathx == np_modelmat: ok")
