"""Pool: 같은 종류의 개체 N개를 필드별 배열로 들고 있는 그릇(Structure of Arrays).

    bodies = Pool(1024, pos=(np.float32, (3,), 0), vel=(np.float32, (3,), 0), ...)
    s = bodies.spawn(100, pos=..., vel=...)   # 새 개체들의 slice
    bodies.pos                               # 살아 있는 것만 [:n] 뷰
    bodies.kill(mask)                         # 죽은 것을 빼고 앞으로 당긴다(순서 유지)

개체 하나는 '객체'가 아니라 '행 번호'다. 순서를 유지하며 당기므로, 맨 앞에 만든 개체는
그보다 앞의 것이 죽지 않는 한 번호가 바뀌지 않는다. (ID 테이블은 필요해지면 만든다.)
"""
import numpy as np


class Pool:
    def __init__(self, capacity=1024, **fields):
        self.n = 0
        self.cap = capacity
        self._spec = {}
        self._data = {}
        for name, (dtype, shape, default) in fields.items():
            self._spec[name] = (np.dtype(dtype), tuple(shape), default)
            self._data[name] = np.empty((capacity,) + tuple(shape), dtype)

    def __len__(self):
        return self.n

    def __getattr__(self, name):
        data = self.__dict__.get("_data")
        if data is not None and name in data:
            return data[name][:self.n]
        raise AttributeError(name)

    def __setattr__(self, name, value):
        # `pool.age += dt` 는 파이썬이 `pool.age = pool.age.__iadd__(dt)` 로 바꾼다.
        # 이걸 막지 않으면 그 순간의 뷰가 인스턴스 속성으로 굳어 버린다(한 번 당했다).
        data = self.__dict__.get("_data")
        if data is not None and name in data:
            data[name][:self.n] = value
        else:
            object.__setattr__(self, name, value)

    def raw(self, name):
        """용량 전체 배열(numba 커널에 n과 함께 넘길 때)."""
        return self._data[name]

    def _grow(self, need):
        cap = self.cap
        while cap < need:
            cap *= 2
        for name, arr in self._data.items():
            new = np.empty((cap,) + arr.shape[1:], arr.dtype)
            new[:self.n] = arr[:self.n]
            self._data[name] = new
        self.cap = cap

    def spawn(self, count=1, **values):
        if self.n + count > self.cap:
            self._grow(self.n + count)
        s = slice(self.n, self.n + count)
        for name, (dtype, shape, default) in self._spec.items():
            self._data[name][s] = values[name] if name in values else default
        self.n += count
        return s

    def kill(self, mask):
        mask = np.asarray(mask, bool)
        if not mask.any():
            return 0
        keep = ~mask
        k = int(keep.sum())
        for name, arr in self._data.items():
            arr[:k] = arr[:self.n][keep]
        dead = self.n - k
        self.n = k
        return dead
