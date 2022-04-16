"""systems = world를 받아 갱신하는 함수들. 프레임 루프는 이 목록을 순서대로 부른다.

v0.1: 개체 단위 파이썬 루프가 없다. 무거운 일은 kernels(numba)가 배열 전체에 한 번.
파이썬에 남은 것은 카메라 하나, 차 하나처럼 '하나뿐인 것'을 다루는 일뿐이다.
"""
import numpy as np

from . import kernels as K
from .mathx import F32, front_from_yaw_pitch, mlookat, mperspective, normalize

SPEED = 10.0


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
        rng = np.random.default_rng()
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


class Renderer:
    """v0.1 이전: 개체마다 uniform 1번 + draw 1번. 다음 단계에서 바뀔 곳."""

    def __init__(self, prog, meshes):
        self.prog = prog
        self.meshes = meshes          # mesh id -> (Mesh, (tex0, tex1))
        self.models = np.zeros((1024, 4, 4), F32)
        self.draws = 0

    def view_proj(self, cam, aspect):
        P = mperspective(cam.fov, aspect, cam.near, cam.far)
        V = mlookat(cam.pos, cam.pos + cam.front, cam.up)
        return P, V

    def render(self, world, aspect):
        from OpenGL import GL as gl
        b = world.bodies
        if len(self.models) < b.n:
            self.models = np.zeros((b.cap, 4, 4), F32)
        K.model_trs(b.n, b.raw("pos"), b.raw("quat"), b.raw("scale"), self.models)
        gl.glClearColor(0.0, 0.24, 0.5, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        P, V = self.view_proj(world.camera, aspect)
        prog = self.prog
        prog.use()
        prog.mat4("Projection", P)
        prog.mat4("View", V)
        prog.int("tex0", 0)
        prog.int("tex1", 1)
        self.draws = 0
        mesh_ids = b.mesh
        for mid, (mesh, texs) in self.meshes.items():
            idx = np.flatnonzero(mesh_ids == mid)
            if not len(idx):
                continue
            for unit, t in enumerate(texs):
                t.bind(unit)
            for i in idx:
                prog.mat4("Model", self.models[i])
                mesh.draw()
            self.draws += len(idx)
