"""GL 호출 세기. 프레임당 몇 번 부르는지, 그 안에서 CPU 시간을 얼마나 쓰는지.

    from katsu import glstats
    glstats.enable()          # OpenGL.GL 모듈의 gl* 함수를 감싼다(모든 모듈에 적용)
    ... 프레임 ...
    calls, ms, top = glstats.take()

감싸는 비용이 있으므로 측정할 때만 켠다. ms에는 PyOpenGL 자체 처리(인자 변환, 에러 검사)가 포함된다.
"""
import time
from collections import Counter

from OpenGL import GL as _gl

_on = False
_calls = Counter()
_time = [0.0]
_draw = [0.0]   # glDraw*/glMultiDraw* 안에서 쓴 시간. CPU 렌더러(llvmpipe)는 여기서 정점을 직접 처리한다


def _wrap(name, fn):
    perf = time.perf_counter
    is_draw = name.startswith(("glDraw", "glMultiDraw", "glDispatch"))

    def wrapper(*a, **k):
        t = perf()
        try:
            return fn(*a, **k)
        finally:
            dt = perf() - t
            _time[0] += dt
            if is_draw:
                _draw[0] += dt
            _calls[name] += 1
    wrapper.__name__ = name
    wrapper.__wrapped__ = fn
    return wrapper


def enable():
    global _on
    if _on:
        return
    for name in dir(_gl):
        if name.startswith("gl") and callable(getattr(_gl, name)):
            setattr(_gl, name, _wrap(name, getattr(_gl, name)))
    _on = True


def take():
    """(호출 수, draw 제외 GL ms, draw 안의 ms, 가장 많이 부른 함수 5개) 그리고 초기화.

    'draw 제외 GL ms'가 호출 오버헤드(PyOpenGL + 드라이버 상태 변경)에 가깝다.
    'draw 안의 ms'는 실제 GPU에서는 대부분 비동기라 거의 0이고, llvmpipe에서는 정점 처리 시간이다.
    """
    n = sum(_calls.values())
    draw_ms = _draw[0] * 1000
    other_ms = _time[0] * 1000 - draw_ms
    top = _calls.most_common(5)
    _calls.clear()
    _time[0] = _draw[0] = 0.0
    return n, other_ms, draw_ms, top
