"""무대 조명: 움직이는 스포트라이트(최대 8개)와 눈에 보이는 빛기둥.

조명은 uniform 배열 하나로 모든 셰이더가 공유한다. 셰이더 문자열에 SPOT_GLSL을 끼워 넣고
`spots(월드 좌표, 법선)`을 부르면 그 점에 떨어지는 스포트 빛이 나온다.
빛기둥은 원뿔 메쉬를 더하기 혼합으로 그린다(진짜 볼류메트릭이 아니라 그럴듯한 가짜).
"""
import ctypes

import numpy as np
from OpenGL import GL as gl

from .gfx import Program

MAX = 8

SPOT_GLSL = """
uniform int nspots;
uniform vec3 spot_pos[8];
uniform vec3 spot_dir[8];
uniform vec3 spot_col[8];
uniform float spot_cos;
vec3 spots(vec3 wp, vec3 n) {
    vec3 acc = vec3(0.0);
    for (int i = 0; i < nspots; i++) {
        vec3 L = spot_pos[i] - wp;
        float dist = length(L);
        L /= dist;
        float c = dot(-L, spot_dir[i]);
        float cone = smoothstep(spot_cos, mix(spot_cos, 1.0, 0.35), c);
        acc += spot_col[i] * cone * max(dot(n, L), 0.0) * (60.0 / (dist * dist + 20.0));
    }
    return acc;
}
"""

BEAM_VS = """#version 450 core
layout (location = 0) in vec3 pos;     // 원뿔: 꼭짓점 원점, +z 방향, 길이 1, 끝 반지름 1
uniform mat4 View, Projection;
uniform mat4 beam[8];
uniform vec3 spot_col[8];
uniform vec3 eye;
out float v_t; out vec3 v_col; out vec3 v_wp; out vec3 v_axis; flat out vec3 v_apex;
void main() {
    mat4 M = beam[gl_InstanceID];
    vec4 wp = M * vec4(pos, 1);
    gl_Position = Projection * View * wp;
    v_t = pos.z;
    v_col = spot_col[gl_InstanceID];
    v_wp = wp.xyz;
    v_apex = M[3].xyz;
    v_axis = normalize(mat3(M) * vec3(0, 0, 1));
}"""
BEAM_FS = """#version 450 core
in float v_t; in vec3 v_col; in vec3 v_wp; in vec3 v_axis; flat in vec3 v_apex;
uniform vec3 eye;
uniform float strength;
out vec4 color;
void main() {
    vec3 V = normalize(eye - v_wp);
    vec3 radial = normalize((v_wp - v_apex) - dot(v_wp - v_apex, v_axis) * v_axis);
    float edge = pow(abs(dot(V, radial)), 1.5);   // 가운데(빛을 길게 통과하는 쪽)가 밝고 테두리가 흐리다
    float fade = (1.0 - v_t) * (1.0 - v_t);
    color = vec4(v_col * edge * fade * strength, 1.0);
}"""


def cone_mesh(segments=32):
    v, idx = [(0.0, 0.0, 0.0)], []
    for i in range(segments):
        a = 2 * np.pi * i / segments
        v.append((np.cos(a), np.sin(a), 1.0))
    for i in range(segments):
        idx += (0, 1 + i, 1 + (i + 1) % segments)
    return np.array(v, np.float32), np.array(idx, np.uint32)


def look_basis(d):
    d = d / np.linalg.norm(d)
    up = np.array((0, 1, 0), np.float32) if abs(d[1]) < 0.99 else np.array((1, 0, 0), np.float32)
    x = np.cross(up, d)
    x /= np.linalg.norm(x)
    y = np.cross(d, x)
    return x, y, d


class Spotlights:
    def __init__(self, cone_deg=11.0):
        self.cone = np.radians(cone_deg)
        self.pos = np.zeros((0, 3), np.float32)
        self.dir = np.zeros((0, 3), np.float32)
        self.col = np.zeros((0, 3), np.float32)
        v, i = cone_mesh()
        self.count = len(i)
        self.vao = gl.glGenVertexArrays(1)
        gl.glBindVertexArray(self.vao)
        vbo, ebo = gl.glGenBuffers(1), gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, vbo)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, v.nbytes, v, gl.GL_STATIC_DRAW)
        gl.glBindBuffer(gl.GL_ELEMENT_ARRAY_BUFFER, ebo)
        gl.glBufferData(gl.GL_ELEMENT_ARRAY_BUFFER, i.nbytes, i, gl.GL_STATIC_DRAW)
        gl.glEnableVertexAttribArray(0)
        gl.glVertexAttribPointer(0, 3, gl.GL_FLOAT, gl.GL_FALSE, 12, ctypes.c_void_p(0))
        gl.glBindVertexArray(0)
        self.prog = Program(BEAM_VS, BEAM_FS)

    def set(self, pos, targets, colors):
        self.pos = np.asarray(pos, np.float32)[:MAX]
        d = np.asarray(targets, np.float32)[:MAX] - self.pos
        self.dir = (d / np.linalg.norm(d, axis=1, keepdims=True)).astype(np.float32)
        self.dist = np.linalg.norm(d, axis=1)
        self.col = np.asarray(colors, np.float32)[:MAX]

    def apply(self, prog):
        """SPOT_GLSL을 넣은 셰이더에 현재 조명을 넘긴다."""
        n = len(self.pos)
        gl.glUniform1i(prog.loc("nspots"), n)
        if n:
            gl.glUniform3fv(prog.loc("spot_pos"), n, np.ascontiguousarray(self.pos))
            gl.glUniform3fv(prog.loc("spot_dir"), n, np.ascontiguousarray(self.dir))
            gl.glUniform3fv(prog.loc("spot_col"), n, np.ascontiguousarray(self.col))
        gl.glUniform1f(prog.loc("spot_cos"), float(np.cos(self.cone)))

    def draw_beams(self, P, V, eye, strength=0.35):
        n = len(self.pos)
        if not n:
            return
        mats = np.zeros((n, 4, 4), np.float32)
        r = np.tan(self.cone)
        for k in range(n):
            x, y, d = look_basis(self.dir[k])
            L = self.dist[k] * 1.05
            mats[k, :3, 0], mats[k, :3, 1], mats[k, :3, 2] = x * L * r, y * L * r, d * L
            mats[k, :3, 3] = self.pos[k]
            mats[k, 3, 3] = 1
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glDisable(gl.GL_CULL_FACE)
        p = self.prog
        p.use()
        p.mat4("Projection", P)
        p.mat4("View", V)
        gl.glUniformMatrix4fv(p.loc("beam"), n, gl.GL_TRUE, mats)
        gl.glUniform3fv(p.loc("spot_col"), n, np.ascontiguousarray(self.col))
        p.vec3("eye", eye)
        p.float("strength", strength)
        gl.glBindVertexArray(self.vao)
        gl.glDrawElementsInstanced(gl.GL_TRIANGLES, self.count, gl.GL_UNSIGNED_INT, None, n)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)
