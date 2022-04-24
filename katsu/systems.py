"""systems = world를 받아 갱신하는 함수들. 프레임 루프는 이 목록을 순서대로 부른다.

v0.1: 개체 단위 파이썬 루프가 없다. 무거운 일은 kernels(numba)가 배열 전체에 한 번.
파이썬에 남은 것은 카메라 하나, 차 하나처럼 '하나뿐인 것'을 다루는 일뿐이다.
"""
import numpy as np

from . import kernels as K
from .mathx import F32, front_from_yaw_pitch, normalize

SPEED = 10.0
RNG = np.random.default_rng(327)   # 재현 가능한 스크린샷을 위해 고정


def control_camera(world, inp, dt):
    cam = world.camera
    fwd = ("W" in inp.down) - ("S" in inp.down)
    side = ("D" in inp.down) - ("A" in inp.down)
    right = normalize(np.cross(cam.front, cam.up))
    cam.pos += (cam.front * fwd + right * side).astype(F32) * SPEED * dt
    if inp.mouse_dx or inp.mouse_dy:
        cam.yaw += inp.mouse_dx * 0.1
        cam.pitch = float(np.clip(cam.pitch - inp.mouse_dy * 0.1, -89.0, 89.0))
        cam.track = None
    if "T" in inp.pressed:
        cam.track = None if cam.track is not None else world.names.get("car")
    if cam.track is not None:
        cam.front = normalize(world.bodies.pos[cam.track] - cam.pos)
    else:
        cam.front = front_from_yaw_pitch(cam.yaw, cam.pitch)


def control_car(world, inp, dt):
    i = world.names.get("car")
    if i is None:
        return
    b = world.bodies
    fwd = ("UP" in inp.down) - ("DOWN" in inp.down)
    side = ("RIGHT" in inp.down) - ("LEFT" in inp.down)
    lift = ("R" in inp.down) - ("F" in inp.down)
    b.vel[i] = np.array((fwd, lift, side), F32) * SPEED
    b.angvel[i] = (np.radians(250.0) * (("E" in inp.down) - ("Q" in inp.down)), 0.0, 0.0)


def weapons(world, inp, dt, shell_mesh, bomb_mesh):
    cam = world.camera
    if "MOUSE_LEFT" in inp.pressed:
        world.spawn(1, pos=cam.pos, vel=cam.front * 50.0, mesh=shell_mesh)
    if "H" in inp.down:   # 비: 스텝마다 200발. 배열이 버티는지 보려고 넣은 키
        n = 200
        rng = RNG
        d = cam.front + rng.normal(0, 0.15, (n, 3)).astype(F32)
        world.spawn(n, pos=cam.pos, vel=d * 40.0, mesh=shell_mesh, gravity=True,
                    angvel=rng.normal(0, 4, (n, 3)).astype(F32))
    if "G" in inp.pressed and "plane" in world.names:
        p = world.names["plane"]
        b = world.bodies
        world.spawn(1, pos=b.pos[p], vel=b.vel[p], mesh=bomb_mesh, gravity=True)


def physics(world, dt):
    b = world.bodies
    K.integrate(b.n, b.raw("pos"), b.raw("vel"), b.raw("gravity"), world.GRAVITY, dt)
    K.spin(b.n, b.raw("quat"), b.raw("angvel"), dt)
    b.age += dt


def cull(world, max_dist=300.0, max_age=12.0):
    b = world.bodies
    dead = ~b.keep & ((np.abs(b.pos).max(axis=1) > max_dist) | (b.age > max_age))
    return b.kill(dead)
