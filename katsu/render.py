"""그리기. world를 읽기만 하고 바꾸지 않는다. GL은 gfx/gpu와 이 파일에만.

v0.1 단계 1: 인스턴싱. 메쉬 종류마다 draw 1번.
  - 모델 행렬은 메쉬 순서로 모아 인스턴스 VBO 하나에 올린다(매 프레임 glBufferData = orphaning).
  - 셰이더는 행 4개를 인스턴스 속성(divisor 1)으로 받아 mat4를 만든다.
"""
import ctypes

import numpy as np
from OpenGL import GL as gl

from . import kernels as K
from .mathx import F32, mlookat, mperspective

INSTANCED_VS = """#version 330 core
layout (location = 0) in vec3 pos;
layout (location = 1) in vec2 uv;
layout (location = 2) in vec3 nrm;
layout (location = 4) in vec4 r0;
layout (location = 5) in vec4 r1;
layout (location = 6) in vec4 r2;
layout (location = 7) in vec4 r3;
uniform mat4 View, Projection;
out vec2 uvcord;
void main() {
    mat4 Model = transpose(mat4(r0, r1, r2, r3));   // 행 우선으로 올렸으니 뒤집는다
    gl_Position = Projection * View * Model * vec4(pos, 1);
    uvcord = uv;
}"""


def attach_instance_rows(mesh, buf):
    """메쉬의 VAO에 인스턴스 행렬 속성(location 4~7)을 붙인다."""
    gl.glBindVertexArray(mesh.vao)
    gl.glBindBuffer(gl.GL_ARRAY_BUFFER, buf)
    for r in range(4):
        loc = 4 + r
        gl.glEnableVertexAttribArray(loc)
        gl.glVertexAttribPointer(loc, 4, gl.GL_FLOAT, gl.GL_FALSE, 64, ctypes.c_void_p(16 * r))
        gl.glVertexAttribDivisor(loc, 1)
    gl.glBindVertexArray(0)


class InstancedRenderer:
    def __init__(self, prog, meshes, clear=(0.0, 0.24, 0.5, 1.0)):
        self.prog = prog
        self.meshes = meshes                # mesh id -> (Mesh, (tex0, tex1))
        self.clear = clear
        self.models = np.zeros((1024, 4, 4), F32)
        self.buf = gl.glGenBuffers(1)
        for mesh, _ in meshes.values():
            attach_instance_rows(mesh, self.buf)
        self.draws = 0

    def render(self, world, aspect):
        b = world.bodies
        if len(self.models) < b.cap:
            self.models = np.zeros((b.cap, 4, 4), F32)
        # 메쉬 번호로 정렬한 순서대로 행렬을 만든다 → 메쉬마다 연속 구간
        order = np.argsort(b.mesh, kind="stable").astype(np.int64)
        K.model_trs_gather(len(order), order, b.raw("pos"), b.raw("quat"), b.raw("scale"), self.models)
        ids, starts, counts = np.unique(b.mesh[order], return_index=True, return_counts=True)

        gl.glClearColor(*self.clear)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        cam = world.camera
        prog = self.prog
        prog.use()
        prog.mat4("Projection", mperspective(cam.fov, aspect, cam.near, cam.far))
        prog.mat4("View", mlookat(cam.pos, cam.pos + cam.front, cam.up))
        prog.int("tex0", 0)
        prog.int("tex1", 1)

        data = self.models[:len(order)]
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.buf)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, data.nbytes, data, gl.GL_STREAM_DRAW)   # orphaning
        self.draws = 0
        for mid, start, count in zip(ids, starts, counts):
            if mid not in self.meshes:
                continue
            mesh, texs = self.meshes[mid]
            for unit, t in enumerate(texs):
                t.bind(unit)
            # 인스턴스 속성의 시작 위치를 이 메쉬 구간으로 옮긴다
            gl.glBindVertexArray(mesh.vao)
            gl.glDrawElementsInstancedBaseInstance(gl.GL_TRIANGLES, mesh.count, gl.GL_UNSIGNED_INT,
                                                   None, int(count), int(start))
            self.draws += 1


SSBO_VS = """#version 450 core
#extension GL_ARB_shader_draw_parameters : require
layout (location = 0) in vec3 pos;
layout (location = 1) in vec2 uv;
layout (location = 2) in vec3 nrm;
layout (std430, binding = 0, row_major) readonly buffer Instances { mat4 model[]; };
uniform mat4 View, Projection;
out vec2 uvcord;
void main() {
    mat4 Model = model[gl_BaseInstanceARB + gl_InstanceID];
    gl_Position = Projection * View * Model * vec4(pos, 1);
    uvcord = uv;
}"""


class PersistentRenderer(InstancedRenderer):
    """v0.1 단계 2: 행렬을 지속 매핑 버퍼(SSBO)에 numba가 직접 쓴다. glBufferData가 없다."""

    def __init__(self, prog, meshes, clear=(0.0, 0.24, 0.5, 1.0), capacity=1024):
        from .gpu import PersistentRing
        self.prog = prog
        self.meshes = meshes
        self.clear = clear
        self.ring = PersistentRing(capacity * 64)
        self.draws = 0

    def render(self, world, aspect):
        b = world.bodies
        ring = self.ring
        ring.ensure(b.n * 64)
        ring.begin()
        order = np.argsort(b.mesh, kind="stable").astype(np.int64)
        models = ring.view(np.float32, (len(order), 4, 4))
        K.model_trs_gather(len(order), order, b.raw("pos"), b.raw("quat"), b.raw("scale"), models)
        ids, starts, counts = np.unique(b.mesh[order], return_index=True, return_counts=True)

        gl.glClearColor(*self.clear)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        cam = world.camera
        prog = self.prog
        prog.use()
        prog.mat4("Projection", mperspective(cam.fov, aspect, cam.near, cam.far))
        prog.mat4("View", mlookat(cam.pos, cam.pos + cam.front, cam.up))
        prog.int("tex0", 0)
        prog.int("tex1", 1)
        ring.bind_ssbo(0, models.nbytes)
        self.draws = 0
        for mid, start, count in zip(ids, starts, counts):
            if mid not in self.meshes:
                continue
            mesh, texs = self.meshes[mid]
            for unit, t in enumerate(texs):
                t.bind(unit)
            gl.glBindVertexArray(mesh.vao)
            gl.glDrawElementsInstancedBaseInstance(gl.GL_TRIANGLES, mesh.count, gl.GL_UNSIGNED_INT,
                                                   None, int(count), int(start))
            self.draws += 1
        ring.end()
