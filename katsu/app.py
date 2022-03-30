"""창과 메인 루프. 엔진의 뼈대는 이 루프 하나다.

    poll_events -> (고정 dt로) update 0..n번 -> render -> swap

『Game Programming Patterns』 Game Loop 장: 갱신은 고정 dt, 그리기는 가능한 만큼.
--frames/--shot/--hidden 은 사람이 없어도 같은 장면을 다시 찍기 위한 옵션.
헤드리스에서는 실제 시간 대신 프레임당 정확히 한 번 갱신한다(결정적 재현).
"""
import argparse
import os
import time

import glfw
from OpenGL import GL as gl

from . import gfx
from .input import Input


def parse_args(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--frames", type=int, default=0, help="N프레임 뒤 종료")
    p.add_argument("--shot", default="", help="마지막 프레임을 PNG로 저장")
    p.add_argument("--shot-every", type=int, default=0, help="N프레임마다 out/에 저장")
    p.add_argument("--hidden", action="store_true", help="창을 띄우지 않음(Xvfb 등)")
    p.add_argument("--auto", action="store_true", help="데모의 자동 입력 대본 사용")
    p.add_argument("--size", default="960x540")
    args, _ = p.parse_known_args(argv)
    return args


class App:
    DT = 1.0 / 60.0

    def __init__(self, title="katsu", argv=None, gl_version=(4, 5)):
        self.args = parse_args(argv)
        w, h = map(int, self.args.size.split("x"))
        if not glfw.init():
            raise RuntimeError("glfw init failed")
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, gl_version[0])
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, gl_version[1])
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, True)
        glfw.window_hint(glfw.DOUBLEBUFFER, True)
        glfw.window_hint(glfw.SAMPLES, 4)
        if self.args.hidden:
            glfw.window_hint(glfw.VISIBLE, False)
        self.win = glfw.create_window(w, h, title, None, None)
        if not self.win:
            glfw.terminate()
            raise RuntimeError("window creation failed")
        glfw.make_context_current(self.win)
        glfw.swap_interval(0 if self.args.hidden else 1)
        self.input = Input()
        self.input.attach(self.win, capture_mouse=not self.args.hidden)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glEnable(gl.GL_MULTISAMPLE)
        self.frame = 0
        self.time = 0.0

    @property
    def size(self):
        return glfw.get_framebuffer_size(self.win)

    def run(self, update, render, autoplay=None):
        deterministic = self.args.hidden or self.args.frames > 0
        acc, prev = 0.0, time.perf_counter()
        while not glfw.window_should_close(self.win):
            glfw.poll_events()
            if self.args.auto and autoplay:
                autoplay(self.frame, self.input)
            if deterministic:
                steps = 1
            else:
                now = time.perf_counter()
                acc = min(acc + now - prev, 0.25)
                prev = now
                steps = int(acc / self.DT)
                acc -= steps * self.DT
            for _ in range(steps):
                update(self.DT)
                self.time += self.DT
                self.input.end_step()
            w, h = self.size
            gl.glViewport(0, 0, w, h)
            render()
            self.frame += 1
            if self.args.shot_every and self.frame % self.args.shot_every == 0:
                os.makedirs("out", exist_ok=True)
                gfx.screenshot(os.path.join("out", "f%05d.png" % self.frame), w, h)
            last = self.args.frames and self.frame >= self.args.frames
            if last and self.args.shot:
                d = os.path.dirname(self.args.shot)
                if d:
                    os.makedirs(d, exist_ok=True)
                gfx.screenshot(self.args.shot, w, h)
            glfw.swap_buffers(self.win)
            if last:
                break
        glfw.terminate()
