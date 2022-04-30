"""AZDO 부품: 지속 매핑 링 버퍼. GL을 부르는 두 번째(이자 마지막) 파일.

    ring = PersistentRing(bytes_per_frame)
    ring.begin()                          # 이 구간을 GPU가 다 읽었는지 fence로 확인
    m = ring.view(np.float32, (n, 4, 4))  # 매핑된 메모리 그 자체(numpy 뷰, 복사 없음)
    kernels.model_trs_gather(..., m)      # numba가 GPU 메모리에 직접 쓴다
    ring.bind_ssbo(0, m.nbytes)
    ... draw ...
    ring.end()                            # fence를 꽂고 다음 구간으로

3구간(triple buffering): CPU가 N번째 구간에 쓰는 동안 GPU는 N-1, N-2를 읽는다.
"""
import ctypes
import time

import numpy as np
from OpenGL import GL as gl

FLAGS = gl.GL_MAP_WRITE_BIT | gl.GL_MAP_PERSISTENT_BIT | gl.GL_MAP_COHERENT_BIT


def _align(n, a):
    return (n + a - 1) // a * a


class PersistentRing:
    def __init__(self, bytes_per_frame, frames=3, target=gl.GL_SHADER_STORAGE_BUFFER):
        self.target = target
        self.frames = frames
        self.align = max(int(gl.glGetIntegerv(gl.GL_SHADER_STORAGE_BUFFER_OFFSET_ALIGNMENT)), 256)
        self.wait_ms = 0.0       # 마지막 begin()에서 fence를 기다린 시간
        self._alloc(bytes_per_frame)

    def _alloc(self, bytes_per_frame):
        self.section = _align(max(bytes_per_frame, 1), self.align)
        size = self.section * self.frames
        self.buf = gl.glGenBuffers(1)
        gl.glBindBuffer(self.target, self.buf)
        gl.glBufferStorage(self.target, size, None, FLAGS)
        ptr = gl.glMapBufferRange(self.target, 0, size, FLAGS)
        addr = ctypes.cast(ptr, ctypes.c_void_p).value
        self.mem = np.ctypeslib.as_array((ctypes.c_ubyte * size).from_address(addr))
        self.fences = [None] * self.frames
        self.i = 0

    def ensure(self, bytes_per_frame):
        """모자라면 키운다. 모든 fence를 기다린 뒤 새로 만든다(드물게 일어나는 일)."""
        if bytes_per_frame <= self.section:
            return
        for f in self.fences:
            if f is not None:
                gl.glClientWaitSync(f, gl.GL_SYNC_FLUSH_COMMANDS_BIT, 10 ** 10)
                gl.glDeleteSync(f)
        gl.glBindBuffer(self.target, self.buf)
        gl.glUnmapBuffer(self.target)
        gl.glDeleteBuffers(1, np.array([self.buf], np.uint32))   # 리스트는 ERROR_ON_COPY에 걸린다
        self._alloc(int(bytes_per_frame * 1.5))

    @property
    def offset(self):
        return self.i * self.section

    def begin(self):
        f = self.fences[self.i]
        t = time.perf_counter()
        if f is not None:
            while gl.glClientWaitSync(f, gl.GL_SYNC_FLUSH_COMMANDS_BIT, 1_000_000) == gl.GL_TIMEOUT_EXPIRED:
                pass
            gl.glDeleteSync(f)
            self.fences[self.i] = None
        self.wait_ms = (time.perf_counter() - t) * 1000

    def view(self, dtype, shape, byte_offset=0):
        dtype = np.dtype(dtype)
        n = int(np.prod(shape)) * dtype.itemsize
        start = self.offset + byte_offset
        return self.mem[start:start + n].view(dtype).reshape(shape)

    def bind_ssbo(self, binding, nbytes, byte_offset=0):
        gl.glBindBufferRange(gl.GL_SHADER_STORAGE_BUFFER, binding, self.buf,
                             self.offset + byte_offset, max(int(nbytes), 16))

    def end(self):
        self.fences[self.i] = gl.glFenceSync(gl.GL_SYNC_GPU_COMMANDS_COMPLETE, 0)
        self.i = (self.i + 1) % self.frames
