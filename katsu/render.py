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


# ---------------------------------------------------------------- v0.1 단계 3: MDI
class GeometryAtlas:
    """여러 메쉬를 VBO/EBO 하나에 이어 붙인다. 메쉬마다 (firstIndex, count, baseVertex)."""

    def __init__(self, parts):
        """parts: [(vertices[N,8], indices[M])] → 같은 순서의 mesh id 0..k-1"""
        verts, idx, self.ranges = [], [], []
        vbase = ibase = 0
        for v, i in parts:
            verts.append(np.asarray(v, F32))
            idx.append(np.asarray(i, np.uint32))
            self.ranges.append((ibase, len(i), vbase))
            vbase += len(v)
            ibase += len(i)
        from .gfx import Mesh
        self.mesh = Mesh(np.concatenate(verts), np.concatenate(idx))
        self.ranges = np.array(self.ranges, np.uint32)   # [k, 3]


class TextureArray:
    """텍스처를 GL_TEXTURE_2D_ARRAY 한 장에 층으로 쌓는다. 바인드 1번이면 모든 메쉬가 자기 층을 읽는다.
    (bindless texture는 재현 환경(llvmpipe)에도, 당시 인텔 노트북에도 없어서 쓰지 않는다.)"""

    def __init__(self, images, size=256):
        from PIL import Image
        self.id = gl.glGenTextures(1)
        gl.glBindTexture(gl.GL_TEXTURE_2D_ARRAY, self.id)
        gl.glTexStorage3D(gl.GL_TEXTURE_2D_ARRAY, 1 + int(np.log2(size)), gl.GL_RGBA8, size, size, len(images))
        for layer, img in enumerate(images):
            if isinstance(img, str):
                img = Image.open(img)
            img = img.convert("RGBA").resize((size, size), Image.BILINEAR).transpose(Image.FLIP_TOP_BOTTOM)
            gl.glTexSubImage3D(gl.GL_TEXTURE_2D_ARRAY, 0, 0, 0, layer, size, size, 1,
                               gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, img.tobytes())
        gl.glGenerateMipmap(gl.GL_TEXTURE_2D_ARRAY)
        gl.glTexParameteri(gl.GL_TEXTURE_2D_ARRAY, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D_ARRAY, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)

    def bind(self, unit=0):
        gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
        gl.glBindTexture(gl.GL_TEXTURE_2D_ARRAY, self.id)


MDI_VS = """#version 450 core
#extension GL_ARB_shader_draw_parameters : require
layout (location = 0) in vec3 pos;
layout (location = 1) in vec2 uv;
layout (location = 2) in vec3 nrm;
layout (std430, binding = 0, row_major) readonly buffer Instances { mat4 model[]; };
layout (std430, binding = 1) readonly buffer Draws { ivec4 info[]; };   // 층0, 층1, -, -
uniform mat4 View, Projection;
out vec2 v_uv; out vec3 v_n;
flat out ivec2 v_layer;
void main() {
    mat4 Model = model[gl_BaseInstanceARB + gl_InstanceID];
    gl_Position = Projection * View * Model * vec4(pos, 1);
    v_uv = uv;
    v_n = mat3(Model) * nrm;
    v_layer = info[gl_DrawIDARB].xy;
}"""

MDI_FS = """#version 450 core
in vec2 v_uv; in vec3 v_n;
flat in ivec2 v_layer;
uniform sampler2DArray texs;
out vec4 color;
void main() {
    color = mix(texture(texs, vec3(v_uv, v_layer.x)), texture(texs, vec3(v_uv, v_layer.y)), 0.4);
}"""

CMD = np.dtype([("count", np.uint32), ("instances", np.uint32), ("first", np.uint32),
                ("base_vertex", np.int32), ("base_instance", np.uint32)])   # 20바이트


class MDIRenderer:
    """v0.1 단계 3: 메쉬 종류와 상관없이 glMultiDrawElementsIndirect 1번.

    한 프레임의 링 구간 = [행렬 N×64B][draw 정보 K×16B][명령 K×20B]. 전부 numpy/numba가 직접 쓴다.
    """

    def __init__(self, prog, atlas, textures, layers, clear=(0.0, 0.24, 0.5, 1.0), capacity=1024):
        """layers: mesh id -> (층0, 층1)"""
        from .gpu import PersistentRing
        self.prog = prog
        self.atlas = atlas
        self.textures = textures
        self.layers = np.zeros((len(atlas.ranges), 4), np.int32)
        for mid, (l0, l1) in layers.items():
            self.layers[mid, :2] = (l0, l1)
        self.clear = clear
        self.k = len(atlas.ranges)
        self.ring = PersistentRing(self._bytes(capacity))
        self.draws = 0
        self.wait_ms = 0.0

    def _bytes(self, n):
        return n * 64 + 256 + self.k * 16 + 256 + self.k * 20

    def prepare(self, world, prof=None):
        """CPU 쪽 일: 정렬, 행렬, 명령. 링 구간에 직접 쓴다."""
        prof = prof or _NoProf()
        b = world.bodies
        ring = self.ring
        ring.ensure(self._bytes(b.n))
        with prof("  fence 대기"):
            ring.begin()
        self.wait_ms = ring.wait_ms
        with prof("  메쉬별 정렬"):
            order = np.argsort(b.mesh, kind="stable").astype(np.int64)
            counts = np.bincount(b.mesh, minlength=self.k)[:self.k].astype(np.uint32)
            starts = np.concatenate([[0], np.cumsum(counts)[:-1]]).astype(np.uint32)
        n = len(order)
        models = ring.view(np.float32, (n, 4, 4))
        with prof("  모델 행렬(numba)"):
            K.model_trs_gather(n, order, b.raw("pos"), b.raw("quat"), b.raw("scale"), models)

        self.off_info = _align(n * 64, 256)
        self.off_cmd = _align(self.off_info + self.k * 16, 256)
        info = ring.view(np.int32, (self.k, 4), self.off_info)
        info[:] = self.layers
        cmd = ring.view(CMD, (self.k,), self.off_cmd)
        cmd["count"] = self.atlas.ranges[:, 1]
        cmd["instances"] = counts
        cmd["first"] = self.atlas.ranges[:, 0]
        cmd["base_vertex"] = self.atlas.ranges[:, 2]
        cmd["base_instance"] = starts
        self.n = n

    def draw(self, cam, aspect):
        ring = self.ring
        gl.glClearColor(*self.clear)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        prog = self.prog
        prog.use()
        prog.mat4("Projection", mperspective(cam.fov, aspect, cam.near, cam.far))
        prog.mat4("View", mlookat(cam.pos, cam.pos + cam.front, cam.up))
        self.textures.bind(0)
        ring.bind_ssbo(0, self.n * 64)
        ring.bind_ssbo(1, self.k * 16, self.off_info)
        gl.glBindBuffer(gl.GL_DRAW_INDIRECT_BUFFER, ring.buf)
        gl.glBindVertexArray(self.atlas.mesh.vao)
        gl.glMultiDrawElementsIndirect(gl.GL_TRIANGLES, gl.GL_UNSIGNED_INT,
                                       ctypes.c_void_p(ring.offset + self.off_cmd), self.k, 0)
        self.draws = 1
        ring.end()

    def render(self, world, aspect):
        self.prepare(world)
        self.draw(world.camera, aspect)


def _align(n, a):
    return (n + a - 1) // a * a


class _NoProf:
    def __call__(self, name):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False
