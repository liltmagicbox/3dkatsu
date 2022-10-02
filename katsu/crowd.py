"""아이돌 군중과 무대 바닥. demos/crowd.py에 있던 것을 무대 데모와 함께 쓰려고 옮겼다
(5월 20일 규칙: "데모가 두 개 더 생기면 그때 나눈다." 두 번째 데모가 생겼다).

    crowd = Crowd(capacity)
    crowd.spawn(world, n, rng)          # 대형, 위상(파도), 색
    crowd.draw(world, cam, aspect, t, lights)
    floor = StageFloor(); floor.draw(P, V, lights)
"""
import os

import numpy as np
from OpenGL import GL as gl

from . import smd
from .gfx import Mesh, Program, Texture
from .kernels import quat_from_euler_deg
from .lights import SPOT_GLSL
from .render import GeometryAtlas, MDIRenderer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets", "mannequin")

SKIN_VS = """#version 450 core
#extension GL_ARB_shader_draw_parameters : require
layout (location = 0) in vec3 pos;
layout (location = 1) in vec2 uv;
layout (location = 2) in vec3 nrm;
layout (location = 3) in ivec4 bidx;
layout (location = 4) in vec4 bw;
layout (std430, binding = 0, row_major) readonly buffer Instances { mat4 model[]; };
layout (std430, binding = 2) readonly buffer Anim { vec4 anim[]; };          // 위상(초), 속도, 색상, 에너지
layout (std430, binding = 3, row_major) readonly buffer Bones { mat4 bone[]; }; // [프레임 * 뼈]
uniform mat4 View, Projection;
uniform float time, fps;
uniform int nframes, nbones;
out vec2 v_uv; out vec3 v_n; out vec3 v_wp; flat out float v_hue;
void main() {
    int id = gl_BaseInstanceARB + gl_InstanceID;
    vec4 a = anim[id];
    float f = (time * a.y + a.x) * fps;
    float fl = floor(f);
    int f0 = int(mod(fl, float(nframes)));
    int f1 = (f0 + 1) % nframes;
    float t = f - fl;
    mat4 S = mat4(0.0);
    for (int k = 0; k < 4; k++) {
        float w = bw[k];
        if (w > 0.0) S += w * (bone[f0 * nbones + bidx[k]] * (1.0 - t) + bone[f1 * nbones + bidx[k]] * t);
    }
    mat4 M = model[id] * S;
    vec4 wp = M * vec4(pos, 1);
    gl_Position = Projection * View * wp;
    v_uv = uv; v_n = mat3(M) * nrm; v_wp = wp.xyz; v_hue = a.z;
}"""

SKIN_FS = """#version 450 core
in vec2 v_uv; in vec3 v_n; in vec3 v_wp; flat in float v_hue;
uniform sampler2D tex0;
uniform vec3 eye;
uniform float ambient;
out vec4 color;
""" + SPOT_GLSL + """
vec3 hue(float h) { return clamp(abs(fract(h + vec3(0, 2, 1) / 3.0) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }
void main() {
    vec3 base = texture(tex0, v_uv).rgb;
    int sw = int(floor(v_uv.x * 4.0)) + 4 * int(floor((1.0 - v_uv.y) * 2.0));   // 팔레트 칸 번호
    if (sw == 3) base = mix(vec3(1.0), hue(v_hue), 0.85);          // 치마
    if (sw == 1) base = mix(vec3(1.0), hue(v_hue + 0.08), 0.55);   // 머리
    if (sw == 5) base = hue(v_hue + 0.5);                          // 리본
    vec3 n = normalize(v_n);
    vec3 L = normalize(vec3(0.2, 1.0, 0.7));
    float d = max(dot(n, L), 0.0);
    float rim = pow(1.0 - max(dot(n, normalize(eye - v_wp)), 0.0), 3.0);
    vec3 lit = base * (ambient * (0.32 + 0.8 * d) + spots(v_wp, n)) + rim * vec3(1.0, 0.5, 0.8) * 0.35;
    color = vec4(lit, 1);
}"""

FLOOR_VS = """#version 450 core
layout (location = 0) in vec3 pos;
uniform mat4 View, Projection;
out vec3 v_wp;
void main() { v_wp = pos; gl_Position = Projection * View * vec4(pos, 1); }"""
FLOOR_FS = """#version 450 core
in vec3 v_wp;
uniform float ambient, front_z, pulse;
out vec4 color;
""" + SPOT_GLSL + """
void main() {
    vec2 g = abs(fract(v_wp.xz * 0.5) - 0.5);
    float line = 1.0 - smoothstep(0.0, 0.03, min(g.x, g.y));
    float edge = smoothstep(0.3, 0.0, abs(v_wp.z - front_z));            // 무대 앞 가장자리
    vec3 c = vec3(0.07, 0.05, 0.11) * ambient
           + line * vec3(0.55, 0.15, 0.4) * (0.6 + 0.4 * pulse)
           + edge * vec3(1.0, 0.4, 0.75) * (1.0 + pulse)
           + spots(v_wp, vec3(0, 1, 0)) * vec3(0.35);
    color = vec4(c, 1);
}"""


class StageFloor:
    def __init__(self, half_w=30.0, back=-20.0, front=14.0):
        self.front = front
        v = np.array([(-half_w, 0, back, 0, 0, 0, 1, 0), (half_w, 0, back, 0, 0, 0, 1, 0),
                      (half_w, 0, front, 0, 0, 0, 1, 0), (-half_w, 0, front, 0, 0, 0, 1, 0)], np.float32)
        self.mesh = Mesh(v, np.array([0, 2, 1, 0, 3, 2], np.uint32))
        self.prog = Program(FLOOR_VS, FLOOR_FS)

    def draw(self, P, V, lights=None, ambient=1.0, pulse=0.0):
        p = self.prog
        p.use()
        p.mat4("Projection", P)
        p.mat4("View", V)
        p.float("ambient", ambient)
        p.float("front_z", self.front)
        p.float("pulse", pulse)
        if lights is not None:
            lights.apply(p)
        else:
            gl.glUniform1i(p.loc("nspots"), 0)
        self.mesh.draw()


def formation(n, rng, cols=40, front_z=12.0):
    cols = min(cols, n)
    i = np.arange(n)
    c, r = i % cols, i // cols
    x = (c - (cols - 1) / 2) * 0.95 + rng.normal(0, 0.05, n)
    z = front_z - r * 1.15 + rng.normal(0, 0.05, n)
    return np.stack([x, np.zeros(n), z], 1).astype(np.float32), c, r


class Crowd:
    PALETTE = np.array([0.92, 0.58, 0.13, 0.78, 0.45, 0.0], np.float32)   # 분홍 하늘 노랑 보라 민트 빨강

    def __init__(self, capacity):
        ref = smd.load(os.path.join(ASSETS, "mannequin.smd"))
        dance = smd.load(os.path.join(ASSETS, "dance.smd"))
        skins = smd.skin_mats(ref["skeleton"], ref["frames"][0], dance["frames"])   # [F, B, 4, 4]
        self.nframes, self.nbones = skins.shape[:2]
        self.bones_buf = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.bones_buf)
        flat = np.ascontiguousarray(skins.reshape(-1, 4, 4))
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, flat.nbytes, flat, gl.GL_STATIC_DRAW)
        self.tex = Texture(os.path.join(ASSETS, "idol.png"), nearest=True)
        self.time = 0.0
        self.fps = 24.0
        self.ambient = 1.0
        self.lights = None
        self.eye = np.zeros(3, np.float32)
        atlas = GeometryAtlas([(ref["vertices"], ref["indices"], ref["bones"], ref["weights"])], skinned=True)
        self.renderer = MDIRenderer(Program(SKIN_VS, SKIN_FS), atlas, None, {}, clear=None,
                                    capacity=capacity, extras=[("anim", 2)], before_draw=self._before)

    def _before(self, prog):
        prog.float("time", self.time)
        prog.float("fps", self.fps)
        prog.float("ambient", self.ambient)
        gl.glUniform1i(prog.loc("nframes"), self.nframes)
        gl.glUniform1i(prog.loc("nbones"), self.nbones)
        prog.vec3("eye", self.eye)
        self.tex.bind(0)
        prog.int("tex0", 0)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, 3, self.bones_buf)
        if self.lights is not None:
            self.lights.apply(prog)
        else:
            gl.glUniform1i(prog.loc("nspots"), 0)

    def spawn(self, world, n, rng, cols=40, front_z=12.0):
        pos, col, row = formation(n, rng, cols, front_z)
        phase = (col * 0.045 + row * 0.02).astype(np.float32)                   # 파도타기
        speed = rng.uniform(0.97, 1.03, n).astype(np.float32)
        hue = self.PALETTE[(row // 2) % len(self.PALETTE)] + rng.normal(0, 0.015, n).astype(np.float32)
        anim = np.stack([phase, speed, hue, np.zeros(n, np.float32)], 1)
        yaw = rng.normal(0, 6, n)
        quat = np.stack([quat_from_euler_deg(0, y, 0) for y in yaw]).astype(np.float32)
        return world.spawn(n, pos=pos, quat=quat, anim=anim)

    def draw(self, world, cam, aspect, prof=None):
        self.eye = cam.pos
        self.renderer.prepare(world, prof)
        self.renderer.draw(cam, aspect)
