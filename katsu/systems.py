"""systems = world를 받아 갱신하는 함수들. 프레임 루프는 이 목록을 순서대로 부른다.

    SYSTEMS = [control_camera, control_car, weapons, physics, track]

구조란 결국 '함수 목록과 그 순서'다. 미사일 데모의 Actor.update / Car.update /
Camera.update / Controller.update 가 하던 일을 이 함수들이 나눠 맡는다.
"""
import numpy as np

from .mathx import F32, front_from_yaw_pitch, mlookat, mperspective, mrotx, mscale, mtrans, normalize

SPEED = 10.0  # 옛 speed_factor. "once it was 100000, float uncertainty occured.ha."


def control_camera(world, inp, dt):
    cam = world.camera
    fwd = ("W" in inp.down) - ("S" in inp.down)
    side = ("D" in inp.down) - ("A" in inp.down)
    right = normalize(np.cross(cam.front, cam.up))
    cam.vel = (cam.front * fwd + right * side).astype(F32) * SPEED
    if inp.mouse_dx or inp.mouse_dy:
        cam.yaw += inp.mouse_dx * 0.1
        cam.pitch = float(np.clip(cam.pitch - inp.mouse_dy * 0.1, -89.0, 89.0))  # glfw는 y가 아래로 증가
        cam.track = False
    if not cam.track:
        cam.front = front_from_yaw_pitch(cam.yaw, cam.pitch)
    if "T" in inp.pressed:
        cam.track = not cam.track
        cam.target = world.get("car")


def control_car(world, inp, dt):
    car = world.get("car")
    if car is None:
        return
    fwd = ("UP" in inp.down) - ("DOWN" in inp.down)
    side = ("RIGHT" in inp.down) - ("LEFT" in inp.down)
    lift = ("R" in inp.down) - ("F" in inp.down)
    right = normalize(np.cross(car.front, car.up))
    car.vel = (car.front * fwd + right * side + car.up * lift).astype(F32) * SPEED
    car.rollspeed = (("E" in inp.down) - ("Q" in inp.down)) * SPEED * 5 * 5


def weapons(world, inp, dt, spawn_shell, spawn_bomb):
    """옛 fire()/drop(). 자산은 이미 캐시된 것을 받는다(발사마다 OBJ를 읽지 않는다)."""
    if "MOUSE_LEFT" in inp.pressed:
        cam = world.camera
        e = spawn_shell()
        e.pos = cam.pos.copy()
        e.front = cam.front.copy()
        e.vel = cam.front * 50.0
    if "G" in inp.pressed:
        plane = world.get("plane")
        if plane is not None:
            e = spawn_bomb()
            e.pos = plane.pos.copy()
            e.vel = plane.vel.copy()
            e.gravity = True


def physics(world, dt):
    g = world.up * world.GRAVITY
    for e in world.entities:
        if e.gravity:
            e.vel = e.vel - g * dt
        e.pos = e.pos + e.vel * dt
        e.rotx += e.rollspeed * dt


def track(world, dt):
    cam = world.camera
    if cam.track and cam.target is not None:
        cam.front = normalize(cam.target.pos - cam.pos)


def model_matrix(e):
    return mtrans(*e.pos) @ mrotx(e.rotx) @ mscale(e.scale)


def render(world, prog, aspect):
    """v0.0: 객체마다 uniform 하나, 텍스처 바인드, draw 한 번. 옛 on_draw와 같은 방식."""
    from OpenGL import GL as gl
    gl.glClearColor(0.0, 0.24, 0.5, 1.0)
    gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
    cam = world.camera
    prog.use()
    prog.mat4("Projection", mperspective(50, aspect, 0.1, 100))
    prog.mat4("View", mlookat(cam.pos, cam.pos + cam.front, cam.up))
    prog.int("tex0", 0)
    prog.int("tex1", 1)
    for e in world.entities:
        if e.mesh is None:
            continue
        prog.mat4("Model", model_matrix(e))
        for unit, tex in enumerate(e.textures[:2]):
            tex.bind(unit)
        e.mesh.draw()
