"""world = 데이터. 행동(갱신 규칙)은 systems.py에 있다.

v0.0에서는 미사일 데모와 동작을 똑같이 맞추는 것이 목적이라 아직 객체(Entity) 리스트다.
클래스 계층(Actor > Car/Camera/Projectile)은 없앴다. 차이는 데이터(kind, 플래그)로만 표현한다.
"""
import numpy as np

from .mathx import vec3


class Entity:
    __slots__ = ("name", "kind", "pos", "vel", "front", "up", "gravity", "scale",
                 "rotx", "rollspeed", "mesh", "textures", "target", "track", "yaw", "pitch")

    def __init__(self, kind, name=None, pos=(0, 0, 0), mesh=None, textures=()):
        self.kind = kind
        self.name = name
        self.pos = vec3(*pos)
        self.vel = vec3()
        self.front = vec3(1, 0, 0)
        self.up = vec3(0, 1, 0)
        self.gravity = False
        self.scale = 1.0
        self.rotx = 0.0
        self.rollspeed = 0.0
        self.mesh = mesh
        self.textures = tuple(textures)
        self.target = None
        self.track = False
        self.yaw = 0.0
        self.pitch = 0.0


class World:
    GRAVITY = 9.8

    def __init__(self):
        self.up = vec3(0, 1, 0)
        self.front = vec3(1, 0, 0)
        self.entities = []
        self.camera = None
        self._count = {}

    def spawn(self, e):
        if e.name is None:
            n = self._count.get(e.kind, 0)
            e.name = "%s_%d" % (e.kind, n)
        self._count[e.kind] = self._count.get(e.kind, 0) + 1
        self.entities.append(e)
        return e

    def get(self, name):
        for e in self.entities:
            if e.name == name:
                return e
        return None

    def of_kind(self, kind):
        return [e for e in self.entities if e.kind == kind]

    def cull(self, max_dist=500.0):
        """미사일 데모는 영원히 떨어지는 객체를 지우지 않았다. 멀리 간 것은 지운다."""
        keep = []
        for e in self.entities:
            if e.kind == "camera" or np.abs(e.pos).max() < max_dist:
                keep.append(e)
        self.entities = keep
