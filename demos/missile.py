"""v0.0: camera_moves/22_55_dropmissile 의 918줄 단일 파일을 katsu 위로 옮긴 것.

조작: WASD 카메라, 마우스 시점, 클릭 발사(펭귄), G 비행기에서 투하, T 차 추적,
      방향키/R/F 차 이동, Q/E 차 회전.
재현: xvfb-run -a python demos/missile.py --hidden --auto --frames 150 --shot docs/shots/v0.0_missile.png
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from katsu import systems as S  # noqa: E402
from katsu.app import App  # noqa: E402
from katsu.assets import Library  # noqa: E402
from katsu.gfx import Program  # noqa: E402
from katsu.world import Entity, World  # noqa: E402

RES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "camera_moves", "22_55_dropmissile", "resources")

VS = """#version 330 core
layout (location = 0) in vec3 pos;
layout (location = 1) in vec2 uv;
out vec2 uvcord;
uniform mat4 Model, View, Projection;
void main() { gl_Position = Projection * View * Model * vec4(pos, 1); uvcord = uv; }
"""
FS = """#version 330 core
in vec2 uvcord;
out vec4 outcolor;
uniform sampler2D tex0, tex1;
void main() { outcolor = mix(texture(tex0, uvcord), texture(tex1, uvcord), 0.4); }
"""


def main():
    app = App("katsu v0.0 missile")
    lib = Library(RES)
    prog = Program(VS, FS)
    world = World()

    car_mesh, car_tex = lib.mesh("obj4ue4/obj_ue4_zupyfo_x1.obj")
    onpa = lib.texture("../onpa.png")
    world.spawn(Entity("car", "car", mesh=car_mesh, textures=(car_tex, onpa)))
    car2 = world.spawn(Entity("car", "car2", pos=(0, 0, -2), mesh=car_mesh, textures=(car_tex, car_tex)))
    car2.gravity = True

    plane_mesh, plane_tex = lib.mesh("plane/plane.obj")
    plane = world.spawn(Entity("plane", "plane", pos=(50, 0, 0), mesh=plane_mesh, textures=(plane_tex, plane_tex)))
    plane.vel[:] = (-15, 0, 0)

    cam = world.spawn(Entity("camera", "cam", pos=(-2, 0, -20)))
    cam.yaw = 60.0
    world.camera = cam

    shell_mesh, shell_tex = lib.mesh("peng/peng.obj")
    bomb_mesh, bomb_tex = lib.mesh("warhawk/s-13_warhawk.obj")

    def spawn_shell():
        return world.spawn(Entity("shell", mesh=shell_mesh, textures=(shell_tex, shell_tex)))

    def spawn_bomb():
        return world.spawn(Entity("bomb", mesh=bomb_mesh, textures=(bomb_tex, bomb_tex)))

    def update(dt):
        inp = app.input
        S.control_camera(world, inp, dt)
        S.control_car(world, inp, dt)
        S.weapons(world, inp, dt, spawn_shell, spawn_bomb)
        S.physics(world, dt)
        S.track(world, dt)
        world.cull()

    def render():
        w, h = app.size
        S.render(world, prog, w / h)

    def autoplay(frame, inp):
        """사람 없이 같은 장면을 찍기 위한 대본."""
        if frame == 1:
            inp.move_mouse(-120, 25)       # 차와 비행기가 함께 보이게 고개를 돌린다
        if frame in (40, 60, 80, 100, 120, 135):
            inp.press("MOUSE_LEFT")
        if frame in (41, 61, 81, 101, 121, 136):
            inp.release("MOUSE_LEFT")
        if frame in (70, 110):
            inp.press("G")
        if frame in (71, 111):
            inp.release("G")
        if 20 <= frame < 60:
            inp.press("E")
        if frame == 60:
            inp.release("E")

    app.run(update, render, autoplay)


if __name__ == "__main__":
    main()
