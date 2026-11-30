# 3dkatsu

> **이 브랜치는 가상의 세계선이다.** 2022-03-27에서 갈라져, 같은 사람이 다른 습관으로 걸었다면 어디까지 갔을지를 실제로 동작하는 코드로 다시 걸어 본 기록. 커밋 날짜는 가상이고, 회고는 [`CHRONICLE.md`](CHRONICLE.md).

아이카츠 무대를 파이썬으로 그리는 3D 엔진. 기존 엔진은 쓰지 않는다. 직접 만드는 게 재미있으니까.

## 목표 (한 줄)
**파이썬 고성능 엔진.** 파이썬은 지휘만 하고, 계산은 numpy/numba 배열이, 그리기는 GPU가 한다.

## 지금 하는 것
- **v0.4 완료 (2022-12-18):** 무대 데모. 128 BPM 박자 시계가 조명·분수·카메라 컷을 지휘한다. 엔진 CPU 약 0.5ms.
- v0.3 완료 (2022-10-23): 무대 조명(스포트 6 + 빛기둥) + compute 파티클 100만 개 + 아이돌 1,000명.
- v0.2 완료 (2022-08-14): 마네킹 1,000명, 각자 다른 프레임, GPU 스키닝, draw 1회, 엔진 CPU 약 0.3ms.
- v0.1 완료 (2022-05-05): 큐브 10만 개가 각자 회전. GL 호출 14회/프레임, draw 1회, 엔진 CPU 약 2.1ms.
- v0.0 완료 (2022-04-02): 미사일 데모 918줄 → `katsu/` 모듈 + `demos/missile.py`.
- SMD 1동작 (2022-04-08): `demos/smd_dance.py`
- **다음 한 걸음:** 공개, 그리고 원본 모델을 로컬에서 이 무대에 세우기.

![v0.4](docs/shots/v0.4_stage.gif)

![cuts](docs/shots/v0.4_cuts.png)

| | |
|---|---|
| ![v0.3](docs/shots/v0.3_stage.png) | ![v0.1](docs/shots/v0.1_cubes100k.png) |

| | |
|---|---|
| ![v0.2](docs/shots/v0.2_crowd.png) | ![particles](docs/shots/v0.3_particles.png) |

| | |
|---|---|
| ![v0.1](docs/shots/v0.1_cubes100k.png) | ![v0.1.1](docs/shots/v0.1.1_ui.png) |

| | |
|---|---|
| ![v0.0](docs/shots/v0.0_missile.png) | ![SMD](docs/shots/smd_dance.png) |

## 실행
```
pip install glfw PyOpenGL numpy numba pillow
python demos/missile.py            # 창
xvfb-run -a python demos/missile.py --hidden --auto --frames 150 --shot out/a.png   # 헤드리스
python demos/cubes100k.py --glstats   # v0.1 측정
python demos/crowd.py --profile       # v0.2
python demos/stage.py --profile       # v0.4 무대 (--cut-bars 1 이면 마디마다 컷)
```

## 마일스톤 (완료 기준은 숫자로)
| 버전 | 완료 기준 |
|---|---|
| v0.0 ✅ | 미사일 데모가 모듈 구조로 같은 동작 |
| v0.1 ✅ | 큐브 10만 개가 각자 회전, draw call 1회, 60fps (엔진 CPU < 16.7ms) |
| v0.2 ✅ | SMD 캐릭터 1,000명, 각자 다른 애니메이션 프레임, 60fps (엔진 CPU < 16.7ms) |
| v0.3 ✅ | 무대 조명 + 파티클 100만 개 |
| v0.4 ✅ | 아이돌 1,000명이 춤추는 무대 데모 |

## 규칙
1. 진전 = 남이 볼 수 있는 것이 하나 늘었다.
2. 다시 짜고 싶으면 `DEVLOG.md`에 이유를 적고, 기능 하나를 끝낸 다음 다시 판단한다.
3. 파일 복사로 버전을 만들지 않는다. `git tag`를 쓴다.
4. 실험은 기한(보통 2일)을 정하고 한다.
5. 최적화는 목표 숫자를 넘으면 멈춘다.

## 폴더
- `katsu/` 엔진 본체 (동작하는 코드만)
- `demos/` 엔진을 쓰는 예제
- 그 밖의 폴더(`pyglets/`, `camera_moves/`, `pyglet_npaxis/` …)는 지금까지의 실험 기록. 여기서 쓸 것을 골라 `katsu/`로 옮긴다.
