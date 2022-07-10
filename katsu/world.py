"""world = 데이터. v0.1부터 개체는 Pool의 행이다.

카메라처럼 하나뿐인 것은 배열로 만들지 않는다. 배열은 '많은 것'을 위한 도구다.
"""
import numpy as np

from .mathx import front_from_yaw_pitch, vec3
from .pool import Pool

F32 = np.float32


def body_pool(capacity=1024, **extra):
    """extra: 데모마다 붙이는 필드. 예) anim=(np.float32, (4,), 0.0)"""
    return Pool(
        capacity,
        **extra,
        pos=(F32, (3,), 0.0),
        vel=(F32, (3,), 0.0),
        quat=(F32, (4,), (1.0, 0.0, 0.0, 0.0)),
        angvel=(F32, (3,), 0.0),
        scale=(F32, (), 1.0),
        gravity=(np.bool_, (), False),
        mesh=(np.int32, (), 0),
        age=(F32, (), 0.0),
        keep=(np.bool_, (), False),   # 이름 붙은 개체: 지우지 않는다
    )


class Camera:
    def __init__(self, pos=(0, 0, 0), yaw=0.0, pitch=0.0):
        self.pos = vec3(*pos)
        self.vel = vec3()
        self.yaw = yaw
        self.pitch = pitch
        self.up = vec3(0, 1, 0)
        self.front = front_from_yaw_pitch(yaw, pitch)
        self.track = None      # 추적할 body 번호
        self.fov = 50.0
        self.near = 0.1
        self.far = 200.0


class World:
    GRAVITY = 9.8

    def __init__(self, capacity=1024, **extra_fields):
        self.bodies = body_pool(capacity, **extra_fields)
        self.camera = Camera()
        self.names = {}

    def spawn(self, count=1, name=None, **values):
        if name is not None:
            values["keep"] = True
        s = self.bodies.spawn(count, **values)
        if name is not None:
            self.names[name] = s.start
        return s
