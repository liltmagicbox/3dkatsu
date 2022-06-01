"""즉시 모드(immediate mode) GUI. 위젯 객체가 없다. 매 프레임 함수를 부르면 그리고, 눌렸는지 돌려준다.

    if ui.button("reset", x, y, w, h, "RESET"): ...
    speed = ui.slider("speed", x, y, w, speed, 0.0, 3.0, "spin x%.2f")

상태는 '지금 잡고 있는 위젯 id(active)' 하나뿐이다. 그려지는 위치가 바뀌어도 갱신할 것이 없다.
(tkinter로 할 때 가장 괴로웠던 것: 위치가 바뀌면 위젯마다 update를 불러 줘야 했다.)
"""

PANEL = (0.08, 0.05, 0.12, 0.78)
IDLE = (0.95, 0.45, 0.70, 1.0)
HOT = (1.0, 0.62, 0.82, 1.0)
TRACK = (1.0, 1.0, 1.0, 0.18)
TEXT = (1.0, 1.0, 1.0, 1.0)


class UI:
    def __init__(self, overlay, inp):
        self.ov = overlay
        self.inp = inp
        self.active = None

    def _hover(self, x, y, w, h):
        mx, my = self.inp.mouse_x, self.inp.mouse_y
        return x <= mx < x + w and y <= my < y + h

    def panel(self, x, y, w, h):
        self.ov.rect(x, y, w, h, PANEL)

    def label(self, x, y, s, col=TEXT):
        self.ov.text(x, y, s, col)

    def button(self, wid, x, y, w, h, label):
        hot = self._hover(x, y, w, h)
        clicked = False
        if hot and "MOUSE_LEFT" in self.inp.frame_pressed:
            self.active = wid
        if self.active == wid and "MOUSE_LEFT" not in self.inp.down:
            clicked = hot
            self.active = None
        self.ov.rect(x, y, w, h, HOT if hot else IDLE)
        tw = self.ov.text_width(label)
        self.ov.text(x + (w - tw) / 2, y + (h - self.ov.ch) / 2, label, (0.1, 0.05, 0.1, 1))
        return clicked

    def slider(self, wid, x, y, w, value, lo, hi, fmt="%.2f"):
        h = self.ov.ch + 8
        hot = self._hover(x, y, w, h)
        if hot and "MOUSE_LEFT" in self.inp.frame_pressed:
            self.active = wid
        if self.active == wid:
            if "MOUSE_LEFT" in self.inp.down:
                t = min(max((self.inp.mouse_x - x) / w, 0.0), 1.0)
                value = lo + t * (hi - lo)
            else:
                self.active = None
        t = (value - lo) / (hi - lo)
        self.ov.rect(x, y + h / 2 - 3, w, 6, TRACK)
        self.ov.rect(x, y + h / 2 - 3, w * t, 6, IDLE)
        self.ov.rect(x + w * t - 6, y, 12, h, HOT if (hot or self.active == wid) else IDLE)
        self.ov.text(x + w + 12, y + 4, fmt % value)
        return value
