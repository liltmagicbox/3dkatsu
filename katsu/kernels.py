"""numba 커널: 배열 전체를 한 번에 처리하는 함수들. pyglet_npaxis(2022-02)에서 가져왔다.

옛 이름 규칙(axis_입력_출력)과 '축 우선' 배치(attrs, N)는 버렸다. 여기서는 [N, 3] / [N, 4]
처럼 개체가 첫 축이다. 커널 안에서 개체 하나의 x,y,z가 붙어 있는 편이 numba 루프에 맞다.
쿼터니언은 (w, x, y, z).
"""
import numba as nb
import numpy as np

JIT = dict(fastmath=True, cache=True)


@nb.njit(parallel=True, **JIT)
def integrate(n, pos, vel, gravity, g, dt):
    for i in nb.prange(n):
        if gravity[i]:
            vel[i, 1] -= g * dt
        pos[i, 0] += vel[i, 0] * dt
        pos[i, 1] += vel[i, 1] * dt
        pos[i, 2] += vel[i, 2] * dt


@nb.njit(parallel=True, **JIT)
def spin(n, quat, angvel, dt):
    """q += 0.5 * (0, w) * q * dt, 그리고 정규화. angvel은 rad/s, 월드 축."""
    for i in nb.prange(n):
        wx, wy, wz = angvel[i, 0], angvel[i, 1], angvel[i, 2]
        if wx == 0 and wy == 0 and wz == 0:
            continue
        qw, qx, qy, qz = quat[i, 0], quat[i, 1], quat[i, 2], quat[i, 3]
        h = 0.5 * dt
        nw = qw + h * (-wx * qx - wy * qy - wz * qz)
        nx = qx + h * (wx * qw + wy * qz - wz * qy)
        ny = qy + h * (wy * qw + wz * qx - wx * qz)
        nz = qz + h * (wz * qw + wx * qy - wy * qx)
        inv = 1.0 / np.sqrt(nw * nw + nx * nx + ny * ny + nz * nz)
        quat[i, 0], quat[i, 1], quat[i, 2], quat[i, 3] = nw * inv, nx * inv, ny * inv, nz * inv


@nb.njit(parallel=True, **JIT)
def model_trs(n, pos, quat, scale, out):
    """out[i] = T @ R(q) @ S, 행 우선 4x4."""
    for i in nb.prange(n):
        w, x, y, z = quat[i, 0], quat[i, 1], quat[i, 2], quat[i, 3]
        s = scale[i]
        m = out[i]
        m[0, 0] = (1 - 2 * (y * y + z * z)) * s
        m[0, 1] = (2 * (x * y - w * z)) * s
        m[0, 2] = (2 * (x * z + w * y)) * s
        m[1, 0] = (2 * (x * y + w * z)) * s
        m[1, 1] = (1 - 2 * (x * x + z * z)) * s
        m[1, 2] = (2 * (y * z - w * x)) * s
        m[2, 0] = (2 * (x * z - w * y)) * s
        m[2, 1] = (2 * (y * z + w * x)) * s
        m[2, 2] = (1 - 2 * (x * x + y * y)) * s
        m[0, 3], m[1, 3], m[2, 3] = pos[i, 0], pos[i, 1], pos[i, 2]
        m[3, 0], m[3, 1], m[3, 2], m[3, 3] = 0.0, 0.0, 0.0, 1.0


@nb.njit(**JIT)
def axis_angle_quat(ax, ay, az, rad):
    s = np.sin(rad / 2)
    return np.array((np.cos(rad / 2), ax * s, ay * s, az * s), np.float32)


def quat_from_euler_deg(rx, ry, rz):
    """T @ Rz @ Ry @ Rx 와 같은 회전. 장면 구성용(파이썬)."""
    cx, sx = np.cos(np.radians(rx) / 2), np.sin(np.radians(rx) / 2)
    cy, sy = np.cos(np.radians(ry) / 2), np.sin(np.radians(ry) / 2)
    cz, sz = np.cos(np.radians(rz) / 2), np.sin(np.radians(rz) / 2)
    return np.array((
        cz * cy * cx + sz * sy * sx,
        cz * cy * sx - sz * sy * cx,
        cz * sy * cx + sz * cy * sx,
        sz * cy * cx - cz * sy * sx,
    ), np.float32)


@nb.njit(parallel=True, **JIT)
def model_trs_gather(m, order, pos, quat, scale, out):
    """out[k] = TRS(order[k]). 그리는 순서(메쉬별 연속)대로 행렬을 바로 써 넣는다."""
    for k in nb.prange(m):
        i = order[k]
        w, x, y, z = quat[i, 0], quat[i, 1], quat[i, 2], quat[i, 3]
        s = scale[i]
        o = out[k]
        o[0, 0] = (1 - 2 * (y * y + z * z)) * s
        o[0, 1] = (2 * (x * y - w * z)) * s
        o[0, 2] = (2 * (x * z + w * y)) * s
        o[0, 3] = pos[i, 0]
        o[1, 0] = (2 * (x * y + w * z)) * s
        o[1, 1] = (1 - 2 * (x * x + z * z)) * s
        o[1, 2] = (2 * (y * z - w * x)) * s
        o[1, 3] = pos[i, 1]
        o[2, 0] = (2 * (x * z - w * y)) * s
        o[2, 1] = (2 * (y * z + w * x)) * s
        o[2, 2] = (1 - 2 * (x * x + y * y)) * s
        o[2, 3] = pos[i, 2]
        o[3, 0], o[3, 1], o[3, 2], o[3, 3] = 0.0, 0.0, 0.0, 1.0


@nb.njit(**JIT)
def group_by_mesh(n, mesh, k, order, counts, starts):
    """계수 정렬(counting sort). np.argsort(kind='stable')와 같은 순서를 O(n)으로.
    메쉬 종류 k는 작고 개체 n은 크다. 비교 정렬을 할 이유가 없다."""
    for j in range(k):
        counts[j] = 0
    for i in range(n):
        counts[mesh[i]] += 1
    acc = 0
    for j in range(k):
        starts[j] = acc
        acc += counts[j]
    cursor = starts.copy()
    for i in range(n):
        m = mesh[i]
        order[cursor[m]] = i
        cursor[m] += 1


def warmup():
    """모든 커널을 작은 배열로 한 번씩 불러 컴파일(또는 캐시 로드)을 시작 시점으로 당긴다.
    안 하면 첫 프레임이 100ms 넘게 멈춘다."""
    f3 = np.zeros((2, 3), np.float32)
    q = np.zeros((2, 4), np.float32)
    q[:, 0] = 1
    s = np.ones(2, np.float32)
    m = np.zeros((2, 4, 4), np.float32)
    integrate(2, f3.copy(), f3.copy(), np.zeros(2, np.bool_), 9.8, 0.01)
    spin(2, q.copy(), f3 + 1, 0.01)
    model_trs(2, f3, q, s, m)
    model_trs_gather(2, np.arange(2, dtype=np.int64), f3, q, s, m)
    group_by_mesh(2, np.zeros(2, np.int32), 1, np.zeros(2, np.int64), np.zeros(1, np.uint32),
                  np.zeros(1, np.uint32))
    gather_rows(2, np.arange(2, dtype=np.int64), q, q.copy())


@nb.njit(parallel=True, **JIT)
def gather_rows(m, order, src, dst):
    """dst[k] = src[order[k]]. 인스턴스 데이터(애니메이션 위상, 색 …)를 그리는 순서로 옮긴다."""
    c = src.shape[1]
    for k in nb.prange(m):
        i = order[k]
        for j in range(c):
            dst[k, j] = src[i, j]
