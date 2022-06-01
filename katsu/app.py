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
from .profiler import Profiler


def parse_args(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--frames", type=int, default=0, help="N프레임 뒤 종료")
    p.add_argument("--shot", default="", help="마지막 프레임을 PNG로 저장")
    p.add_argument("--shot-every", type=int, default=0, help="N프레임마다 out/에 저장")
    p.add_argument("--hidden", action="store_true", help="창을 띄우지 않음(Xvfb 등)")
    p.add_argument("--auto", action="store_true", help="데모의 자동 입력 대본 사용")
    p.add_argument("--size", default="960x540")
    p.add_argument("--glstats", action="store_true", help="프레임당 GL 호출 수/시간 측정")
    p.add_argument("--profile", action="store_true", help="끝날 때 구간별 ms 표 출력")
    args, _ = p.parse_known_args(argv)
    return args


class App:
    DT = 1.0 / 60.0

    def __init__(self, title="katsu", argv=None, gl_version=(4, 5), capture_mouse=True):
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
        self.input.attach(self.win, capture_mouse=capture_mouse and not self.args.hidden)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glEnable(gl.GL_MULTISAMPLE)
        self.frame = 0
        self.time = 0.0
        self.stats = []          # (gl 호출 수, gl ms, render ms, update ms) 프레임별
        self.prof = Profiler()
        if self.args.glstats:
            from . import glstats
            glstats.enable()
            glstats.take()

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
            t0 = time.perf_counter()
            for _ in range(steps):
                update(self.DT)
                self.time += self.DT
                self.input.end_step()
            t1 = time.perf_counter()
            w, h = self.size
            gl.glViewport(0, 0, w, h)
            render()
            self.input.end_frame()
            t2 = time.perf_counter()
            if steps:
                self.prof.add("update (합계)", (t1 - t0) * 1000)
            self.prof.add("render (합계)", (t2 - t1) * 1000)
            if self.args.glstats:
                from . import glstats
                calls, ms, draw_ms, top = glstats.take()
                self.stats.append((calls, ms, (t2 - t1) * 1000, (t1 - t0) * 1000, top, draw_ms))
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
            if self.args.glstats:
                from . import glstats
                glstats.take()   # swap/screenshot은 프레임 측정에서 뺀다
            if last:
                break
        glfw.terminate()
        if self.args.glstats and self.stats:
            self.report()
        if self.args.profile:
            print(self.prof.table())

    def report(self, last=10):
        """마지막 N프레임의 중앙값(장면이 가장 무거운 구간)."""
        rows = self.stats[-last:]
        med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
        calls = med([r[0] for r in rows])
        gl_ms = med([r[1] for r in rows])
        rend = med([r[2] for r in rows])
        upd = med([r[3] for r in rows])
        draw = med([r[5] for r in rows])
        self.summary = dict(calls=calls, gl_ms=gl_ms, draw_ms=draw, render_ms=rend, update_ms=upd)
        print("[glstats] frames=%d  GL calls/frame=%d  GL ms(draw 제외)=%.2f  draw 안 ms=%.2f  "
              "render CPU ms=%.2f  update ms=%.2f" % (len(rows), calls, gl_ms, draw, rend, upd))
        print("[glstats] top:", ", ".join("%s×%d" % t for t in rows[-1][4]))
