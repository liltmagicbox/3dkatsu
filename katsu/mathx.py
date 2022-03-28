"""행렬과 벡터. 순수 함수만 둔다 (GL도, world도 import하지 않는다).

camera_moves/22_55_dropmissile/np_modelmat.py 에서 실제로 쓰던 것만 옮겼다.
규약은 그대로: 행 우선(row-major) 4x4, 열벡터, M @ v. GL에 올릴 때 transpose=True.
npVector(속성 접근마다 __getattribute__를 타는 ndarray 서브클래스)는 버리고
그냥 float32 배열을 쓴다.
"""
import numpy as np

F32 = np.float32


def vec3(x=0.0, y=0.0, z=0.0):
    return np.array((x, y, z), dtype=F32)


def normalize(v):
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def eye4():
    return np.eye(4, dtype=F32)


def mtrans(x, y, z):
    m = eye4()
    m[0, 3], m[1, 3], m[2, 3] = x, y, z
    return m


def mscale(sx, sy=None, sz=None):
    if sy is None:
        sy = sz = sx
    m = eye4()
    m[0, 0], m[1, 1], m[2, 2] = sx, sy, sz
    return m


def mrotx(deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    m = eye4()
    m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    return m


def mroty(deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    m = eye4()
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    return m


def mrotz(deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    m = eye4()
    m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c
    return m


def mlookat(eye, target, up):
    f = normalize(np.asarray(eye, F32) - np.asarray(target, F32))   # 카메라 뒤쪽 (+z)
    r = normalize(np.cross(up, f))
    u = np.cross(f, r)
    m = eye4()
    m[0, :3], m[1, :3], m[2, :3] = r, u, f
    t = mtrans(-eye[0], -eye[1], -eye[2])
    return m @ t


def mperspective(fov_deg, aspect, near, far):
    f = 1.0 / np.tan(np.radians(fov_deg) / 2)
    m = np.zeros((4, 4), dtype=F32)
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = (2 * far * near) / (near - far)
    m[3, 2] = -1.0
    return m


def mortho(left, right, bottom, top, near, far):
    m = eye4()
    m[0, 0] = 2 / (right - left)
    m[1, 1] = 2 / (top - bottom)
    m[2, 2] = -2 / (far - near)
    m[0, 3] = -(right + left) / (right - left)
    m[1, 3] = -(top + bottom) / (top - bottom)
    m[2, 3] = -(far + near) / (far - near)
    return m


def front_from_yaw_pitch(yaw_deg, pitch_deg):
    y, p = np.radians(yaw_deg), np.radians(pitch_deg)
    return normalize(np.array((np.cos(y) * np.cos(p), np.sin(p), np.sin(y) * np.cos(p)), dtype=F32))
