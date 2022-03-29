"""자산 읽기. OBJ 파서와 캐시.

옛 fastestobjread.py는 꼭짓점 조합을 리스트에서 `in`과 `.index()`로 찾았다(O(n^2)).
dict 하나로 바꾸면 O(n). 그리고 미사일 데모의 fire()는 발사할 때마다 OBJ를 다시 읽었다
("was it realtime loading??? hopefully cache.."). 캐시는 여기서 한다.
"""
import os

import numpy as np


def load_obj(path):
    """반환: (vertices[N,8] float32 = pos3 uv2 normal3, indices[M] uint32, 텍스처 경로 또는 None)"""
    pos, uv, nrm = [], [], []
    verts, index_of, indices = [], {}, []
    mtllib = None
    base = os.path.dirname(path)
    with open(path, encoding="utf-8") as f:
        for line in f:
            v = line.split()
            if not v or v[0].startswith("#"):
                continue
            tag = v[0]
            if tag == "v":
                pos.append(tuple(map(float, v[1:4])))
            elif tag == "vt":
                uv.append(tuple(map(float, v[1:3])))
            elif tag == "vn":
                nrm.append(tuple(map(float, v[1:4])))
            elif tag == "mtllib":
                mtllib = os.path.join(base, v[1])
            elif tag == "f":
                face = []
                for corner in v[1:]:
                    key = corner
                    if key not in index_of:
                        parts = corner.split("/")
                        p = pos[int(parts[0]) - 1]
                        t = uv[int(parts[1]) - 1] if len(parts) > 1 and parts[1] else (0.0, 0.0)
                        n = nrm[int(parts[2]) - 1] if len(parts) > 2 and parts[2] else (0.0, 1.0, 0.0)
                        index_of[key] = len(verts)
                        verts.append(p + t + n)
                    face.append(index_of[key])
                for i in range(1, len(face) - 1):  # 사각형 이상은 부채꼴로 쪼갠다
                    indices += (face[0], face[i], face[i + 1])
    texture = None
    if mtllib and os.path.exists(mtllib):
        with open(mtllib, encoding="utf-8") as f:
            for line in f:
                v = line.split()
                if v and v[0] == "map_Kd":
                    texture = os.path.join(os.path.dirname(mtllib), v[1])
    return np.array(verts, np.float32), np.array(indices, np.uint32), texture


class Library:
    """같은 파일은 한 번만 읽고 한 번만 GPU에 올린다."""

    def __init__(self, root=""):
        self.root = root
        self.meshes = {}
        self.textures = {}

    def texture(self, name):
        from .gfx import Texture
        path = os.path.join(self.root, name)
        if path not in self.textures:
            self.textures[path] = Texture(path)
        return self.textures[path]

    def mesh(self, name):
        """반환: (Mesh, Texture)"""
        from .gfx import Mesh, Texture
        path = os.path.join(self.root, name)
        if path not in self.meshes:
            verts, idx, tex = load_obj(path)
            texture = self.textures.get(tex) or (Texture(tex) if tex else None)
            if tex:
                self.textures[tex] = texture
            self.meshes[path] = (Mesh(verts, idx), texture)
        return self.meshes[path]
