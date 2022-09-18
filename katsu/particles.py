"""compute shader 파티클. 파티클 데이터는 GPU에만 있다. CPU는 매 프레임 uniform 몇 개와
glDispatchCompute 1번, glDrawArrays 1번을 부른다.

    ps = Particles(1_000_000)
    ps.emitters = [...]          # 무대 발사구: (x, y, z, 색상)
    ps.update(dt, t)             # compute
    ps.draw(P, V)                # 점(additive)

파티클 하나 = vec4 pos_life + vec4 vel_hue (32바이트). 죽으면 발사구에서 다시 태어난다(해시 난수).
"""
import numpy as np
from OpenGL import GL as gl

from .gfx import Program

CS = """#version 450 core
layout (local_size_x = 256) in;
struct P { vec4 pos_life; vec4 vel_hue; };
layout (std430, binding = 5) buffer Parts { P p[]; };
uniform float dt, time, beat;
uniform int count, nemit;
uniform vec4 emit[8];          // xyz, hue
uint hash(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return x; }
float rnd(inout uint s) { s = hash(s); return float(s) / 4294967295.0; }
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= uint(count)) return;
    P q = p[i];
    q.pos_life.w -= dt;
    if (q.pos_life.w <= 0.0) {
        uint s = i * 9781u + uint(time * 977.0);
        int e = int(rnd(s) * float(nemit)) % max(nemit, 1);
        vec4 em = emit[e];
        float a = rnd(s) * 6.2831853, r = 0.15 * sqrt(rnd(s));
        q.pos_life = vec4(em.xyz + vec3(cos(a) * r, 0.0, sin(a) * r), 2.0 + 2.5 * rnd(s));
        float spread = 0.35 + 0.25 * beat;
        vec3 dir = normalize(vec3((rnd(s) - 0.5) * spread, 1.0, (rnd(s) - 0.5) * spread));
        q.vel_hue = vec4(dir * (7.0 + 5.0 * rnd(s) + 4.0 * beat), em.w + (rnd(s) - 0.5) * 0.08);
    } else {
        vec3 v = q.vel_hue.xyz;
        v.y -= 4.0 * dt;                              // 중력(가볍게)
        v *= (1.0 - 0.35 * dt);                       // 공기 저항
        v.xz += vec2(-q.pos_life.z, q.pos_life.x) * 0.05 * dt;   // 살짝 소용돌이
        q.vel_hue.xyz = v;
        q.pos_life.xyz += v * dt;
    }
    p[i] = q;
}"""

VS = """#version 450 core
struct P { vec4 pos_life; vec4 vel_hue; };
layout (std430, binding = 5) readonly buffer Parts { P p[]; };
uniform mat4 View, Projection;
uniform float size;
out vec4 v_col;
vec3 hue(float h) { return clamp(abs(fract(h + vec3(0, 2, 1) / 3.0) * 6.0 - 3.0) - 1.0, 0.0, 1.0); }
void main() {
    P q = p[gl_VertexID];
    vec4 vp = View * vec4(q.pos_life.xyz, 1);
    gl_Position = Projection * vp;
    float life = clamp(q.pos_life.w / 2.0, 0.0, 1.0);
    gl_PointSize = max(size * life / max(-vp.z, 0.5), 1.0);
    v_col = vec4(mix(vec3(1.0), hue(q.vel_hue.w), 0.75), life);
}"""
FS = """#version 450 core
in vec4 v_col;
uniform float intensity;
out vec4 color;
void main() {
    vec2 d = gl_PointCoord * 2.0 - 1.0;
    float a = max(1.0 - dot(d, d), 0.0);
    color = vec4(v_col.rgb * a * v_col.a * intensity, 1.0);
}"""


class Particles:
    def __init__(self, count, size=90.0, intensity=None):
        self.count = int(count)
        self.size = size
        # 더하기 혼합이라 개수가 많으면 하얗게 탄다. 개수에 맞춰 한 알의 밝기를 낮춘다.
        self.intensity = intensity if intensity is not None else min(1.0, 40_000 / max(self.count, 1)) ** 0.5
        self.emitters = [(0.0, 0.0, 0.0, 0.9)]
        data = np.zeros((self.count, 8), np.float32)
        data[:, 3] = np.random.default_rng(0).uniform(0, 4, self.count)   # 처음 수명을 흩어 둔다
        self.buf = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_SHADER_STORAGE_BUFFER, self.buf)
        gl.glBufferData(gl.GL_SHADER_STORAGE_BUFFER, data.nbytes, data, gl.GL_DYNAMIC_COPY)
        self.cs = Program(cs=CS)
        self.prog = Program(VS, FS)
        self.vao = gl.glGenVertexArrays(1)     # 정점 속성 없음. gl_VertexID로 SSBO를 읽는다

    def update(self, dt, t, beat=0.0):
        em = np.zeros((8, 4), np.float32)
        n = min(len(self.emitters), 8)
        em[:n] = np.array(self.emitters[:n], np.float32)
        self.cs.use()
        gl.glUniform1f(self.cs.loc("dt"), dt)
        gl.glUniform1f(self.cs.loc("time"), t)
        gl.glUniform1f(self.cs.loc("beat"), beat)
        gl.glUniform1i(self.cs.loc("count"), self.count)
        gl.glUniform1i(self.cs.loc("nemit"), n)
        gl.glUniform4fv(self.cs.loc("emit"), 8, em)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, 5, self.buf)
        gl.glDispatchCompute((self.count + 255) // 256, 1, 1)
        gl.glMemoryBarrier(gl.GL_SHADER_STORAGE_BARRIER_BIT)

    def draw(self, P, V):
        gl.glEnable(gl.GL_PROGRAM_POINT_SIZE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_ONE, gl.GL_ONE)          # 더하기 혼합: 빛은 겹치면 밝아진다
        gl.glDepthMask(gl.GL_FALSE)
        self.prog.use()
        self.prog.mat4("Projection", P)
        self.prog.mat4("View", V)
        self.prog.float("size", self.size)
        self.prog.float("intensity", self.intensity)
        gl.glBindBufferBase(gl.GL_SHADER_STORAGE_BUFFER, 5, self.buf)
        gl.glBindVertexArray(self.vao)
        gl.glDrawArrays(gl.GL_POINTS, 0, self.count)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)
