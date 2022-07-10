"""그리기. world를 읽기만 하고 바꾸지 않는다. GL은 gfx/gpu와 이 파일에만.

지나온 단계(git 기록에 있다): 개체마다 draw → 인스턴싱(orphaning) → 지속 매핑 SSBO → MDI.
지금 남은 것은 마지막 단계 하나다.
"""
import ctypes

import numpy as np
from OpenGL import GL as gl

from . import kernels as K
from .mathx import F32, mlookat, mperspective


class GeometryAtlas:
    """여러 메쉬를 VBO/EBO 하나에 이어 붙인다. 메쉬마다 (firstIndex, count, baseVertex)."""

    def __init__(self, parts, skinned=False):
        """parts: [(vertices[N,8], indices[M])] 또는 skinned면 [(vertices, indices, bones, weights)]
        → 같은 순서의 mesh id 0..k-1"""
        verts, idx, bones, weights, self.ranges = [], [], [], [], []
        vbase = ibase = 0
        for part in parts:
            v, i = part[0], part[1]
            verts.append(np.asarray(v, F32))
            idx.append(np.asarray(i, np.uint32))
            if skinned:
                bones.append(np.asarray(part[2], np.int32))
                weights.append(np.asarray(part[3], F32))
            self.ranges.append((ibase, len(i), vbase))
            vbase += len(v)
            ibase += len(i)
        from .gfx import Mesh, SkinnedMesh
        if skinned:
            self.mesh = SkinnedMesh(np.concatenate(verts), np.concatenate(bones), np.concatenate(weights),
                                    np.concatenate(idx))
        else:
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

    def __init__(self, prog, atlas, textures, layers, clear=(0.0, 0.24, 0.5, 1.0), capacity=1024,
                 extras=(), before_draw=None):
        """layers: mesh id -> (층0, 층1)
        extras: [(풀 필드 이름, SSBO binding)] — 개체별 추가 데이터를 그리는 순서로 옮겨 SSBO로.
        before_draw(prog): 정적 버퍼 바인드, uniform 설정 등 데모별 훅.
        clear=None이면 화면을 지우지 않는다(다른 패스 위에 그릴 때)."""
        from .gpu import PersistentRing
        self.extras = list(extras)
        self.before_draw = before_draw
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
        self.order = np.zeros(capacity, np.int64)
        self.counts = np.zeros(self.k, np.uint32)
        self.starts = np.zeros(self.k, np.uint32)
        K.warmup()

    def _bytes(self, n):
        return n * 64 + 256 + self.k * 16 + 256 + self.k * 20 + len(self.extras) * (n * 16 + 256)

    def prepare(self, world, prof=None):
        """CPU 쪽 일: 정렬, 행렬, 명령. 링 구간에 직접 쓴다."""
        prof = prof or _NoProf()
        b = world.bodies
        ring = self.ring
        ring.ensure(self._bytes(b.n))
        with prof("  fence 대기"):
            ring.begin()
        self.wait_ms = ring.wait_ms
        n = b.n
        if len(self.order) < n:
            self.order = np.zeros(b.cap, np.int64)
        order = self.order
        counts = self.counts
        starts = self.starts
        with prof("  메쉬별 정렬"):
            K.group_by_mesh(n, b.raw("mesh"), self.k, order, counts, starts)
        models = ring.view(np.float32, (n, 4, 4))
        with prof("  모델 행렬(numba)"):
            K.model_trs_gather(n, order, b.raw("pos"), b.raw("quat"), b.raw("scale"), models)

        off = _align(n * 64, 256)
        self.extra_views = []
        for name, binding in self.extras:
            src = b.raw(name)
            src2 = src.reshape(len(src), -1)
            dst = ring.view(src.dtype, (n, src2.shape[1]), off)
            with prof("  인스턴스 데이터"):
                K.gather_rows(n, order, src2, dst)
            self.extra_views.append((binding, off, dst.nbytes))
            off = _align(off + dst.nbytes, 256)
        self.off_info = off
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
        if self.clear is not None:
            gl.glClearColor(*self.clear)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        prog = self.prog
        prog.use()
        prog.mat4("Projection", mperspective(cam.fov, aspect, cam.near, cam.far))
        prog.mat4("View", mlookat(cam.pos, cam.pos + cam.front, cam.up))
        if self.textures is not None:
            self.textures.bind(0)
        ring.bind_ssbo(0, self.n * 64)
        ring.bind_ssbo(1, self.k * 16, self.off_info)
        for binding, off, nbytes in self.extra_views:
            ring.bind_ssbo(binding, nbytes, off)
        if self.before_draw is not None:
            self.before_draw(prog)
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
