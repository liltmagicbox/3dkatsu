"""프레임 안에서 무엇이 몇 ms인지. '다시 짜고 싶다'는 느낌이 들면 먼저 이 표를 본다.

    prof = Profiler()
    with prof("physics"):
        ...
    run_systems(prof, [("camera", f1), ("physics", f2)], world, dt)
    print(prof.table())
"""
import time
from collections import defaultdict
from contextlib import contextmanager


class Profiler:
    def __init__(self, keep=120):
        self.keep = keep
        self.samples = defaultdict(list)
        self.order = []

    @contextmanager
    def __call__(self, name):
        t = time.perf_counter()
        try:
            yield
        finally:
            self.add(name, (time.perf_counter() - t) * 1000)

    def add(self, name, ms):
        if name not in self.samples:
            self.order.append(name)
        s = self.samples[name]
        s.append(ms)
        if len(s) > self.keep:
            del s[0]

    def median(self, name):
        s = sorted(self.samples.get(name) or [0.0])
        return s[len(s) // 2]

    def rows(self):
        return [(n, self.median(n), max(self.samples[n])) for n in self.order]

    def table(self, title="프레임 프로파일 (최근 %d프레임)"):
        lines = [title % self.keep, "%-24s %9s %9s" % ("구간", "중앙 ms", "최대 ms")]
        for name, med, mx in self.rows():
            lines.append("%-24s %9.2f %9.2f" % (name, med, mx))
        return "\n".join(lines)


def run_systems(prof, systems, *args):
    """systems: [(이름, 함수)] 를 순서대로 부르며 각각 잰다. 엔진의 뼈대는 이 목록이다."""
    for name, fn in systems:
        with prof(name):
            fn(*args)
