"""GL을 부르는 코드는 이 파일(과 나중의 gpu.py)에만 둔다.

미사일 데모는 매 프레임, 객체마다 glGetUniformLocation을 불렀다. 위치는 한 번만 찾는다.
"""
import ctypes

import numpy as np
from OpenGL import GL as gl
from PIL import Image


class ShaderError(RuntimeError):
    pass


def _compile(src, kind):
    sh = gl.glCreateShader(kind)
    gl.glShaderSource(sh, src)
    gl.glCompileShader(sh)
    if not gl.glGetShaderiv(sh, gl.GL_COMPILE_STATUS):
        raise ShaderError(gl.glGetShaderInfoLog(sh).decode(errors="replace"))
    return sh


class Program:
    def __init__(self, vs=None, fs=None, cs=None):
        self.id = gl.glCreateProgram()
        stages = []
        if vs:
            stages.append(_compile(vs, gl.GL_VERTEX_SHADER))
        if fs:
            stages.append(_compile(fs, gl.GL_FRAGMENT_SHADER))
        if cs:
            stages.append(_compile(cs, gl.GL_COMPUTE_SHADER))
        for sh in stages:
            gl.glAttachShader(self.id, sh)
        gl.glLinkProgram(self.id)
        if not gl.glGetProgramiv(self.id, gl.GL_LINK_STATUS):
            raise ShaderError(gl.glGetProgramInfoLog(self.id).decode(errors="replace"))
        for sh in stages:
            gl.glDeleteShader(sh)
        self._loc = {}

    def use(self):
        gl.glUseProgram(self.id)

    def loc(self, name):
        if name not in self._loc:
            self._loc[name] = gl.glGetUniformLocation(self.id, name)
        return self._loc[name]

    def mat4(self, name, m):
        gl.glUniformMatrix4fv(self.loc(name), 1, gl.GL_TRUE, m)

    def int(self, name, v):
        gl.glUniform1i(self.loc(name), v)

    def float(self, name, v):
        gl.glUniform1f(self.loc(name), v)

    def vec3(self, name, v):
        gl.glUniform3f(self.loc(name), *v)


class Mesh:
    """pos(3) uv(2) normal(3) 인터리브 VBO + uint32 인덱스."""

    STRIDE = 8 * 4

    def __init__(self, vertices, indices, dynamic=False):
        vertices = np.ascontiguousarray(vertices, np.float32)
        indices = np.ascontiguousarray(indices, np.uint32)
        self.count = indices.size
        self.vao = gl.glGenVertexArrays(1)
        gl.glBindVertexArray(self.vao)
        self.vbo = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vbo)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, vertices.nbytes, vertices,
                        gl.GL_DYNAMIC_DRAW if dynamic else gl.GL_STATIC_DRAW)
        self.ebo = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        gl.glBufferData(gl.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, indices, gl.GL_STATIC_DRAW)
        for loc, size, off in ((0, 3, 0), (1, 2, 12), (2, 3, 20)):
            gl.glEnableVertexAttribArray(loc)
            gl.glVertexAttribPointer(loc, size, gl.GL_FLOAT, gl.GL_FALSE, self.STRIDE, ctypes.c_void_p(off))
        gl.glBindVertexArray(0)

    def update(self, vertices):
        """CPU 스키닝처럼 매 프레임 정점이 바뀔 때. 크기는 같아야 한다."""
        vertices = np.ascontiguousarray(vertices, np.float32)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vbo)
        gl.glBufferSubData(gl.GL_ARRAY_BUFFER, 0, vertices.nbytes, vertices)

    def draw(self):
        gl.glBindVertexArray(self.vao)
        gl.glDrawElements(gl.GL_TRIANGLES, self.count, gl.GL_UNSIGNED_INT, None)


SKINNED = np.dtype([("pos", np.float32, 3), ("uv", np.float32, 2), ("nrm", np.float32, 3),
                    ("bones", np.int32, 4), ("weights", np.float32, 4)])   # 64바이트


class SkinnedMesh:
    """뼈 번호(location 3, 정수)와 가중치(location 4)가 붙은 메쉬. 스키닝은 셰이더가 한다."""

    def __init__(self, vertices, bones, weights, indices):
        data = np.zeros(len(vertices), SKINNED)
        data["pos"], data["uv"], data["nrm"] = vertices[:, 0:3], vertices[:, 3:5], vertices[:, 5:8]
        data["bones"], data["weights"] = bones, weights
        indices = np.ascontiguousarray(indices, np.uint32)
        self.count = indices.size
        self.vao = gl.glGenVertexArrays(1)
        gl.glBindVertexArray(self.vao)
        self.vbo = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vbo)
        gl.glBufferData(gl.GL_ARRAY_BUFFER, data.nbytes, data, gl.GL_STATIC_DRAW)
        self.ebo = gl.glGenBuffers(1)
        gl.glBindBuffer(gl.GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        gl.glBufferData(gl.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, indices, gl.GL_STATIC_DRAW)
        st = SKINNED.itemsize
        for loc, size, name in ((0, 3, "pos"), (1, 2, "uv"), (2, 3, "nrm"), (4, 4, "weights")):
            gl.glEnableVertexAttribArray(loc)
            gl.glVertexAttribPointer(loc, size, gl.GL_FLOAT, gl.GL_FALSE, st,
                                     ctypes.c_void_p(SKINNED.fields[name][1]))
        gl.glEnableVertexAttribArray(3)
        gl.glVertexAttribIPointer(3, 4, gl.GL_INT, st, ctypes.c_void_p(SKINNED.fields["bones"][1]))
        gl.glBindVertexArray(0)


class Texture:
    def __init__(self, image, nearest=False):
        if isinstance(image, str):
            image = Image.open(image)
        # OBJ의 UV는 왼쪽 아래가 원점. PIL은 왼쪽 위. pyglet이 몰래 해 주던 뒤집기를 직접 한다.
        img = image.convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM)
        self.size = img.size
        self.id = gl.glGenTextures(1)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.id)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, img.width, img.height, 0,
                        gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, img.tobytes())
        gl.glGenerateMipmap(gl.GL_TEXTURE_2D)
        if nearest:  # 팔레트 텍스처: 칸 경계가 번지지 않게
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_NEAREST)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_NEAREST)
        else:
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)

    def bind(self, unit):
        gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.id)


def screenshot(path, width, height):
    gl.glPixelStorei(gl.GL_PACK_ALIGNMENT, 1)
    data = gl.glReadPixels(0, 0, width, height, gl.GL_RGB, gl.GL_UNSIGNED_BYTE)
    img = Image.frombytes("RGB", (width, height), data).transpose(Image.FLIP_TOP_BOTTOM)
    img.save(path)
    return img
