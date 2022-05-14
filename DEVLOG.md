# DEVLOG

하루 세 줄: 한 것 / 막힌 것 / 다음 한 걸음. 읽은 것이 있으면 한 줄 더.

> ※ 수치 표기: 이 DEVLOG의 ms·fps 수치는 2026-12 재현 환경(4 vCPU 컨테이너, Mesa llvmpipe = CPU 렌더러)에서
> 같은 커밋의 코드를 다시 돌려 얻은 값으로 적었다. 2022년 당시 기계의 값이 아니다.

---

## 2022-03-27 (일)
- **한 것:** GLFW 창을 띄웠다. vsync는 doublebuffer True + swap interval 1 + swapbuffers. 저장소에서 exe/zip/dll/pyc를 추적에서 뺐다(558MB). 목표를 README에 한 줄로 적었다.
- **막힌 것:** pyglet의 `Batch`/`vertex_list`는 객체마다 리스트를 하나씩 들고 있다. 미사일 데모의 `world.batch.draw()`는 결국 못 썼다("system too complex, no freedom"). 나중에 큰 버퍼 하나로 한 번에 그리려면 이 레이어 아래로 내려가야 한다. 구체적으로 막힌 호출: 지속 매핑 버퍼(`glBufferStorage`)와 `glMultiDrawElementsIndirect`를 pyglet.graphics 위에서는 쓸 방법이 없다.
- **다음 한 걸음:** v0.0. 미사일 데모를 쪼개서 GLFW로 옮긴다. 새 기능은 넣지 않는다.
- **읽은 것:** *The Pragmatic Programmer* — tracer bullet. 처음부터 끝까지 관통하는 얇은 줄 하나를 먼저 쏜다. 창 → 입력 → 갱신 → 그리기가 한 번 관통하면, 그다음부터는 살을 붙이는 일이다.

## 2022-03-28 (월)
- **한 것:** np_modelmat에서 실제로 쓰는 함수만 katsu/mathx.py로. 옮기기 전에 옛 모듈과 값이 같은지 테스트부터 썼다.
- **막힌 것:** 없음. 옛 mlookat이 eye-target 순서로 front를 만드는 이유를 몰랐는데("donno why but this way") 카메라 뒤쪽이 +z라서다. 주석으로 남김.
- **다음 한 걸음:** GL 호출 모으기(gfx.py).
- **읽은 것:** 『레거시 코드 활용 전략』(페더스) 앞부분. 특성 테스트: 옳은지가 아니라 지금 무엇을 하는지를 잠근다.

## 2022-03-30 (수)
- **한 것:** app.py(루프), input.py. 창 코드는 100줄에서 멈췄다. 아이콘, 멀티 윈도우, YAML 설정은 안 만든다.
- **막힌 것:** 고정 dt인데 헤드리스로 돌리면 실제 시간이 의미 없다. 헤드리스에서는 프레임당 정확히 한 번 갱신하기로.
- **다음 한 걸음:** 미사일 데모를 systems 함수로 옮기기.
- **읽은 것:** 『Game Programming Patterns』 Game Loop. "Fixed update time step, variable rendering"을 그대로 썼다.

## 2022-03-31 (목)
- **한 것:** 미사일 데모 이식 끝. 99줄. 클릭하면 펭귄이 날아가고 G를 누르면 워호크가 떨어진다.
- **막힌 것:** Q/E가 옛날부터 아무것도 안 돌리고 있었다(roll을 바꾸고 rotx로 그림). 쪼개 보니까 보였다.
- **다음 한 걸음:** v0.0 정리하고 태그.

## 2022-04-02 (토) — v0.0
- **한 것:** 918줄 1파일 → 모듈 7개 723줄(엔진 624 + 데모 99). 동작은 같다. 스크린샷 docs/shots/v0.0_missile.png.
- **돌아보기:** 구조를 '설계'하지 않았다. 있는 코드에 줄을 그었을 뿐이다. 그어 보니 경계는 세 개였다: GL을 부르는 곳, 키를 읽는 곳, 위치를 바꾸는 곳.
- **다시 짜고 싶은 것(적어만 둠):** world가 아직 객체 리스트다. 발사체가 1,000개가 되면 느릴 것 같다. → 느낌이 아니라 숫자로 확인하고 나서.
- **다음 한 걸음:** 3월 9일에 정한 목표, SMD 캐릭터 애니메이션 1동작.

## 2022-04-08 (금)
- **한 것:** 마네킹이 춤춘다. 3월 9일에 정한 "SMD 1동작" 끝. 원본 SMD도 로컬에서 돌려 봤다. 커밋은 마네킹으로.
- **막힌 것:** 옛 smdloader의 가중치 파싱이 한 칸씩 밀려 있었다. 1링크 정점만 있어서 지금까지 몰랐다.
- **다음 한 걸음:** 4월 2일에 적어 둔 "객체 리스트는 느릴 것 같다"를 숫자로 확인.

## 2022-04-12 (화)
- **한 것:** bench/bench_actor_vs_soa.py. 중력 + 위치 적분 + 모델 행렬, 한 프레임 분량. 세 방식의 결과가 같은지 먼저 확인하고 잰다.

  | N | 객체 리스트 | numpy SoA | numba SoA |
  |---|---|---|---|
  | 1,000 | 9.62 ms | 0.04 ms | 0.01 ms |
  | 10,000 | 102.53 ms | 0.26 ms | 0.03 ms |
  | 100,000 | 1059.69 ms | 4.26 ms | 0.38 ms |

- **막힌 것:** 없음. 느낌이 맞았다. 1,000개에서 이미 60fps 예산(16.7ms)의 반을 쓴다.
- **다음 한 걸음:** world를 배열로. 2월에 만든 pyglet_npaxis의 numba 코드를 가져온다.
- **읽은 것:** 리처드 파비안 『Data-Oriented Design』 첫 장. "데이터가 어떻게 쓰이는지에 맞춰 배치한다." 객체가 무엇인지가 아니라, 매 프레임 무슨 일이 일어나는지에서 시작하라는 것.

## 2022-04-16 (토)
- **한 것:** world를 배열로. `katsu/pool.py`(필드별 배열 그릇), `katsu/kernels.py`(pyglet_npaxis에서 가져온 numba 커널: 적분, 쿼터니언 회전, TRS 행렬). Entity 클래스는 지웠다. 개체 = 행 번호. 카메라는 하나라서 배열이 아니다.
- **막힌 것:** `pool.age += dt`가 파이썬에서 `pool.age = pool.age.__iadd__(dt)`로 바뀌면서 그 순간의 뷰가 인스턴스 속성으로 굳어 버렸다. 다음 프레임에 모양이 (4,) vs (3,)로 어긋나서 알았다. `__setattr__`에서 필드 이름이면 배열에 쓰도록 막았다.
- **측정:** H키(펭귄 비, 스텝마다 200발)로 1만 마리까지. 갱신은 1ms도 안 걸린다. 그런데 그리기가 프레임당 draw 10,011회. 230프레임 대본이 96초 걸렸다. 병목이 파이썬 갱신에서 GL 호출로 옮겨 갔다.
- **다음 한 걸음:** GL 호출을 센다. 몇 번 부르는지, 거기에 몇 ms를 쓰는지 숫자부터.

## 2022-04-20 (수)
- **한 것:** `katsu/glstats.py`. OpenGL.GL 모듈의 gl* 함수를 전부 감싸서 프레임당 호출 수와 그 안에서 쓴 CPU 시간을 잰다. `--glstats`로 켠다.
- **측정 (펭귄 1만 마리, 마지막 10프레임 중앙값):** GL 호출 30,061회/프레임, GL 안에서 650ms. 갱신(update)은 1.6ms. 호출 순위: glUniformMatrix4fv 10,013, glBindVertexArray 10,011, glDrawElements 10,011.
- **막힌 것:** 없음. 범인이 이름으로 나왔다. 객체마다 세 번씩 부른다.
- **다음 한 걸음:** 인스턴싱. 메쉬 종류마다 draw 1번. 모델 행렬은 버퍼 하나로.
- **읽은 것:** GDC 2014 "Approaching Zero Driver Overhead in OpenGL"(Everitt, McDonald, Foley, Sellers) 슬라이드. 결론은 "호출을 빠르게 하지 말고, 호출을 없애라". 파이썬에서는 이 말이 두 배로 맞다. 호출 한 번의 비용에 PyOpenGL의 인자 변환까지 붙으니까.

## 2022-04-24 (일)
- **한 것:** `katsu/render.py` InstancedRenderer. 행렬은 numba가 메쉬 순서로 정렬해서 한 배열에 바로 써 넣고(`model_trs_gather`), 버퍼 하나에 올린 뒤 메쉬마다 `glDrawElementsInstancedBaseInstance` 1번. 렌더러를 systems.py에서 빼서 render.py로 옮겼다. systems는 world만 바꾸고, render는 world를 읽기만 한다.
- **측정 (펭귄 1만 마리):**

  | | GL 호출/프레임 | GL ms (draw 제외) | draw 안 ms* |
  |---|---|---|---|
  | 개체마다 draw | 30,061 | 89.5 | 578.9 |
  | 인스턴싱 | 40 | 0.47 | 485.6 |

  \* llvmpipe(CPU 렌더러)가 정점을 직접 처리하는 시간. 실제 GPU에서는 대부분 비동기다. 그래서 glstats에서 draw 안의 시간을 따로 떼어 보기로 했다.
- **막힌 것:** 행 우선 행렬을 vec4 네 개로 올리면 GLSL에서는 전치가 된다. `transpose(mat4(r0..r3))`.
- **다음 한 걸음:** 매 프레임 glBufferData(orphaning)도 없앤다. 지속 매핑 버퍼에 numba가 직접 쓰게.

## 2022-04-30 (토)
- **한 것:** `katsu/gpu.py` PersistentRing. `glBufferStorage` + `GL_MAP_PERSISTENT_BIT | GL_MAP_COHERENT_BIT`로 한 번 매핑해 두고, 그 주소를 `np.ctypeslib.as_array`로 감싼다. numba가 이 배열에 행렬을 직접 쓴다. 3구간을 돌려 쓰고, 구간마다 fence를 꽂는다. 셰이더는 SSBO(`row_major`)에서 `gl_BaseInstanceARB + gl_InstanceID`로 자기 행렬을 꺼낸다.
- **PyOpenGL 설정:** `katsu/__init__.py`에서 OpenGL.GL보다 먼저 `ERROR_CHECKING=False`, `ERROR_ON_COPY=True`. 켠 첫날 바로 하나 잡혔다: `glDeleteBuffers(1, [buf])`, 파이썬 리스트를 넘기면 몰래 복사한다. numpy 배열로 바꿨다.
- **측정 (펭귄 1만 마리):** GL 호출 42회, GL ms(draw 제외) 0.36. glBufferData가 사라졌다.
- **다음 한 걸음:** 메쉬 종류가 늘어도 draw 1번. `glMultiDrawElementsIndirect`.
- **읽은 것:** AZDO 슬라이드 다시. 지속 매핑 + fence + 3중 버퍼가 한 세트. 하나라도 빠지면 GPU가 읽는 중에 덮어쓰거나, CPU가 멈춰 기다린다.

## 2022-05-03 (화)
- **한 것:** MDI. 메쉬 다섯 종류를 VBO/EBO 하나에 이어 붙이고(GeometryAtlas), 텍스처는 2D 배열 텍스처 한 장에 층으로 쌓았다(TextureArray). 링 버퍼 한 구간에 [행렬][draw 정보][명령]을 numpy/numba가 직접 쓰고 `glMultiDrawElementsIndirect` 1번. 셰이더는 `gl_DrawIDARB`로 자기 층을 찾는다.
- **막힌 것:** bindless texture를 쓰려다 노트북(인텔)에 없어서 이틀 기한을 채우고 접었다. 텍스처 배열이면 바인드 1번으로 충분하다. 대신 모든 텍스처가 256×256으로 줄어든다. 지금은 괜찮다.
- **측정 (펭귄 1만 마리):** GL 호출 16회/프레임, draw 1회, GL ms(draw 제외) 0.30. render CPU에서 draw 안을 빼면 약 1ms(정렬 + numba 행렬 + 명령 작성 포함).
- **다음 한 걸음:** v0.1 완료 기준 그대로: 큐브 10만 개가 각자 회전.

## 2022-05-05 (목, 어린이날) — v0.1
- **한 것:** `demos/cubes100k.py`. 나선 은하 모양으로 뿌린 큐브 10만 개가 각자 다른 축으로 돈다. MDI 1회.
- **v0.1 측정 기준 4개 (마지막 10프레임 중앙값):**

  | 지표 | 목표 | 결과 |
  |---|---|---|
  | 프레임당 GL 호출 | < 100 | **14** |
  | GL CPU ms (draw 제외) | < 1 ms | **0.25 ms** |
  | fence 대기 | ≈ 0 | **0.03 ms** |
  | 숨은 복사 | 0회 | **ERROR_ON_COPY 통과** |

  엔진 쪽 CPU 합계: 회전 갱신 0.48 + 준비(정렬·행렬·명령) 1.39 + GL 0.25 ≈ **2.1 ms**. 60fps 예산 16.7ms의 13%.
- **막힌 것:** 재현 환경(llvmpipe)의 실제 fps는 6.3. CPU가 120만 개 삼각형을 직접 래스터화하는 시간이다. 엔진이 아니라 '가짜 GPU'의 한계라 v0.1 판정에서는 뺐다.
- **다음 한 걸음:** v0.2(캐릭터 1,000명) 전에, 프레임 안에서 무엇이 몇 ms인지 시스템별로 보이게.

## 2022-05-10 (화)
- **한 것:** `katsu/profiler.py`. `with prof("이름"):` 하나로 구간을 잰다. `run_systems(prof, SYSTEMS, ...)`는 시스템 목록을 순서대로 부르면서 각각 잰다. App에 `--profile`.
- **측정 (큐브 10만, 중앙값):** spin 0.46 / 메쉬별 정렬 0.77 / 모델 행렬(numba) 0.41 / fence 대기 0.03. 정렬이 행렬 계산보다 비싸다. 메쉬가 한 종류뿐인데도 10만 개를 정렬하고 있다.
- **또 하나:** spin의 **최대**가 114ms. 첫 프레임에 numba가 컴파일한다(cache=True여도 첫 실행은 디스크에서 읽는다). 게임이 시작하자마자 한 번 끊긴다.
- **다음 한 걸음:** 두 개 다 적어 두고, 먼저 입력부터 정리한다(키 이름이 systems 곳곳에 박혀 있다).

## 2022-05-14 (토)
- **한 것:** 입력을 '의도'로. systems는 이제 키 이름을 모른다. `inp.axis("cam_back", "cam_forward")`, `inp.hit("fire")`처럼 의도 이름만 쓴다. 키맵은 데모 맨 위 `KEYMAP` 한 곳. 발사에 SPACE도 붙였다(한 줄).
- **확인:** 바꾸기 전과 후의 150프레임 스크린샷이 픽셀 단위로 같다. 대본(autoplay)이 있으니 리팩터링이 동작을 바꿨는지 사진으로 확인할 수 있다.
- **다음 한 걸음:** 5월 10일에 적어 둔 두 개(정렬 0.77ms, 첫 프레임 114ms).
