"""화면 위 글자와 사각형. GUI도 GL로 그린다(tkinter를 따로 띄우지 않는다).

글자 하나 = 인스턴스 하나. 한 프레임의 글자/사각형을 전부 모아 버퍼 1번 올리고 draw 1번.
    ov = Overlay()
    ov.rect(10, 10, 200, 60, (0, 0, 0, 0.6))
    ov.text(16, 16, "fps 60", (1, 1, 1, 1))
    ov.flush(width, height)      # 매 프레임 끝에
"""
import os

import numpy as np
from OpenGL import GL as gl
from PIL import Image, ImageDraw, ImageFont

from .gfx import Program

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"]

VS = """#version 450 core
layout (location = 0) in vec4 rect;    // x y w h (픽셀)
layout (location = 1) in vec4 uvr;     // u0 v0 u1 v1
layout (location = 2) in vec4 col;
uniform vec2 screen;
out vec2 v_uv; out vec4 v_col;
void main() {
    vec2 c = vec2(gl_VertexID & 1, (gl_VertexID >> 1) & 1);   // 0..3 → 사각형 꼭짓점
    vec2 p = rect.xy + c * rect.zw;
    gl_Position = vec4(p.x / screen.x * 2.0 - 1.0, 1.0 - p.y / screen.y * 2.0, 0, 1);
    v_uv = mix(uvr.xy, uvr.zw, c);
    v_col = col;
}"""
FS = """#version 450 core
in vec2 v_uv; in vec4 v_col;
uniform sampler2D atlas;
out vec4 color;
void main() { color = vec4(v_col.rgb, v_col.a * texture(atlas, v_uv).r); }"""

INST = np.dtype([("rect", np.float32, 4), ("uv", np.float32, 4), ("col", np.float32, 4)])


class Overlay:
    def __init__(self, size=16):
        path = next((f for f in FONTS if os.path.exists(f)), None)
        font = ImageFont.truetype(path, size) if path else ImageFont.load_default()
        chars = [chr(c) for c in range(32, 127)]
        cw = max(int(font.getlength(c)) for c in chars)
        asc, desc = font.getmetrics()
        ch = asc + desc
        cols = 16
        rows = (len(chars) + cols - 1) // cols + 1           # 마지막 줄 = 흰 칸(사각형용)
        W, H = cols * (cw + 2), rows * (ch + 2)
        img = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(img)
        self.glyph = {}
        for k, c in enumerate(chars):
            x, y = (k % cols) * (cw + 2) + 1, (k // cols) * (ch + 2) + 1
            d.text((x, y), c, font=font, fill=255)
            self.glyph[c] = (x / W, y / H, (x + cw) / W, (y + ch) / H)
        wy = (rows - 1) * (ch + 2) + 1
        d.rectangle((1, wy, 6, wy + 5), fill=255)
        self.white = (3 / W, (wy + 2) / H, 4 / W, (wy + 3) / H)
        self.cw, self.ch = cw, ch

        self.tex = gl.glGenTextures(1)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.tex)
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_R8, W, H, 0, gl.GL_RED, gl.GL_UNSIGNED_BYTE, img.tobytes())
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST)

        self.prog = Program(VS, FS)
        self.vao = gl.glGenVertexArrays(1)
        self.vbo = gl.glGenBuffers(1)
        gl.glBindVertexArray(self.vao)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vbo)
        import ctypes
        for loc, off in ((0, 0), (1, 16), (2, 32)):
            gl.glEnableVertexAttribArray(loc)
            gl.glVertexAttribPointer(loc, 4, gl.GL_FLOAT, gl.GL_FALSE, INST.itemsize, ctypes.c_void_p(off))
            gl.glVertexAttribDivisor(loc, 1)
        gl.glBindVertexArray(0)
        self.buf = np.zeros(4096, INST)
        self.n = 0

    def _push(self, rect, uv, col):
        if self.n >= len(self.buf):
            self.buf = np.concatenate([self.buf, np.zeros(len(self.buf), INST)])
        r = self.buf[self.n]
        r["rect"], r["uv"], r["col"] = rect, uv, col
        self.n += 1

    def rect(self, x, y, w, h, col):
        self._push((x, y, w, h), self.white, col)

    def text(self, x, y, s, col=(1, 1, 1, 1), scale=1.0):
        cw, ch = self.cw * scale, self.ch * scale
        x0 = x
        for c in s:
            if c == "\n":
                x, y = x0, y + ch
                continue
            g = self.glyph.get(c)
            if g is not None and c != " ":
                self._push((x, y, cw, ch), g, col)
            x += cw
        return x

    def text_width(self, s, scale=1.0):
        return len(s) * self.cw * scale

    def flush(self, width, height):
        if not self.n:
            return
        data = self.buf[:self.n]
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        self.prog.use()
        gl.glUniform2f(self.prog.loc("screen"), float(width), float(height))
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.tex)
        self.prog.int("atlas", 0)
        gl.glBindVertexArray(self.vao)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vbo)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, data.nbytes, data, gl.GL_STREAM_DRAW)
        gl.glDrawArraysInstanced(gl.GL_TRIANGLE_STRIP, 0, 4, self.n)
        gl.glDisable(gl.GL_BLEND)
        gl.glEnable(gl.GL_DEPTH_TEST)
        self.n = 0
