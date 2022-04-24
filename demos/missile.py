"""camera_moves/22_55_dropmissile 의 918줄 단일 파일을 katsu 위로 옮긴 것. (v0.0 → 배열 world)

조작: WASD 카메라, 마우스 시점, 클릭 발사(펭귄), G 비행기에서 투하, T 차 추적,
      방향키/R/F 차 이동, Q/E 차 회전, H 누르고 있으면 펭귄 비(스텝마다 200발).
재현: xvfb-run -a python demos/missile.py --hidden --auto --frames 150 --shot docs/shots/v0.0_missile.png
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from katsu import systems as S  # noqa: E402
from katsu.app import App  # noqa: E402
from katsu.assets import Library  # noqa: E402
from katsu.gfx import Program  # noqa: E402
from katsu.render import INSTANCED_VS, InstancedRenderer  # noqa: E402
from katsu.world import Camera, World  # noqa: E402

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
    app = App("katsu missile")
    lib = Library(RES)
    world = World()

    car_mesh, car_tex = lib.mesh("obj4ue4/obj_ue4_zupyfo_x1.obj")
    plane_mesh, plane_tex = lib.mesh("plane/plane.obj")
    shell_mesh, shell_tex = lib.mesh("peng/peng.obj")
    bomb_mesh, bomb_tex = lib.mesh("warhawk/s-13_warhawk.obj")
    onpa = lib.texture("../onpa.png")
    CAR, CAR2, PLANE, SHELL, BOMB = range(5)
    renderer = InstancedRenderer(Program(INSTANCED_VS, FS), {
        CAR: (car_mesh, (car_tex, onpa)),
        CAR2: (car_mesh, (car_tex, car_tex)),
        PLANE: (plane_mesh, (plane_tex, plane_tex)),
        SHELL: (shell_mesh, (shell_tex, shell_tex)),
        BOMB: (bomb_mesh, (bomb_tex, bomb_tex)),
    })

    world.spawn(name="car", mesh=CAR)
    world.spawn(name="car2", pos=(0, 0, -2), mesh=CAR2, gravity=True)
    world.spawn(name="plane", pos=(50, 0, 0), vel=(-15, 0, 0), mesh=PLANE)
    world.camera = Camera(pos=(-2, 0, -20), yaw=60.0)

    def update(dt):
        inp = app.input
        S.control_camera(world, inp, dt)
        S.control_car(world, inp, dt)
        S.weapons(world, inp, dt, SHELL, BOMB)
        S.physics(world, dt)
        S.cull(world)

    def render():
        w, h = app.size
        renderer.render(world, w / h)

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
        if app.args.frames > 200 and 150 <= frame < 200:   # 긴 대본: 비 내리기
            inp.press("H")
        if frame == 200:
            inp.release("H")

    app.run(update, render, autoplay)
    print("bodies:", len(world.bodies), "draws/frame:", renderer.draws)


if __name__ == "__main__":
    main()
