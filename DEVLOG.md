# DEVLOG

하루 세 줄: 한 것 / 막힌 것 / 다음 한 걸음. 읽은 것이 있으면 한 줄 더.

---

## 2022-03-27 (일)
- **한 것:** GLFW 창을 띄웠다. vsync는 doublebuffer True + swap interval 1 + swapbuffers. 저장소에서 exe/zip/dll/pyc를 추적에서 뺐다(558MB). 목표를 README에 한 줄로 적었다.
- **막힌 것:** pyglet의 `Batch`/`vertex_list`는 객체마다 리스트를 하나씩 들고 있다. 미사일 데모의 `world.batch.draw()`는 결국 못 썼다("system too complex, no freedom"). 나중에 큰 버퍼 하나로 한 번에 그리려면 이 레이어 아래로 내려가야 한다. 구체적으로 막힌 호출: 지속 매핑 버퍼(`glBufferStorage`)와 `glMultiDrawElementsIndirect`를 pyglet.graphics 위에서는 쓸 방법이 없다.
- **다음 한 걸음:** v0.0. 미사일 데모를 쪼개서 GLFW로 옮긴다. 새 기능은 넣지 않는다.
- **읽은 것:** *The Pragmatic Programmer* — tracer bullet. 처음부터 끝까지 관통하는 얇은 줄 하나를 먼저 쏜다. 창 → 입력 → 갱신 → 그리기가 한 번 관통하면, 그다음부터는 살을 붙이는 일이다.
