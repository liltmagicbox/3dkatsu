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
from katsu.gfx import Program  # noqa: E402
from katsu.render import MDI_FS, MDI_VS, GeometryAtlas, MDIRenderer, TextureArray  # noqa: E402
from katsu.world import Camera, World  # noqa: E402

RES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "camera_moves", "22_55_dropmissile", "resources")

KEYMAP = {   # 키를 아는 곳은 여기 한 곳
    "cam_forward": ["W"], "cam_back": ["S"], "cam_left": ["A"], "cam_right": ["D"], "cam_track": ["T"],
    "car_forward": ["UP"], "car_back": ["DOWN"], "car_left": ["LEFT"], "car_right": ["RIGHT"],
    "car_up": ["R"], "car_down": ["F"], "car_roll_left": ["Q"], "car_roll_right": ["E"],
    "fire": ["MOUSE_LEFT", "SPACE"], "drop": ["G"], "rain": ["H"],
}


def main():
    app = App("katsu missile")
    app.input.bind(KEYMAP)
    world = World()

    from katsu.assets import load_obj
    names = ["obj4ue4/obj_ue4_zupyfo_x1.obj", "plane/plane.obj", "peng/peng.obj", "warhawk/s-13_warhawk.obj"]
    objs = [load_obj(os.path.join(RES, n)) for n in names]
    CAR, CAR2, PLANE, SHELL, BOMB = range(5)
    parts = [objs[0][:2], objs[0][:2], objs[1][:2], objs[2][:2], objs[3][:2]]   # CAR2는 같은 형상
    images = [o[2] for o in objs] + [os.path.join(RES, "..", "onpa.png")]       # 층 0..3, onpa=4
    renderer = MDIRenderer(Program(MDI_VS, MDI_FS), GeometryAtlas(parts), TextureArray(images),
                           {CAR: (0, 4), CAR2: (0, 0), PLANE: (1, 1), SHELL: (2, 2), BOMB: (3, 3)})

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
