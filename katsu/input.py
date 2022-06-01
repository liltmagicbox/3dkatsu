"""입력 상태. 콜백은 상태만 기록하고, 해석은 systems가 update 안에서 한다.

미사일 데모에서는 키 처리가 Car.on_key_press, Camera.on_key_press, Controller,
전역 @window.event 네 곳에 흩어져 있었다. 이제 키를 읽는 곳은 systems 하나다.

2022-05-14: systems는 키 이름을 모른다. '의도(action)' 이름만 안다.
    inp.bind({"fire": ["MOUSE_LEFT", "SPACE"], "forward": ["W"], ...})   # 데모의 키맵 한 곳
    inp.held("forward"), inp.hit("fire"), inp.axis("back", "forward")
"""
import glfw

KEY_NAMES = {getattr(glfw, n): n[4:] for n in dir(glfw) if n.startswith("KEY_")}


class Input:
    def __init__(self):
        self.down = set()       # 지금 눌려 있는 키 이름 ('W', 'SPACE', 'MOUSE_LEFT' ...)
        self.pressed = set()    # 이번 갱신 스텝에 새로 눌린 키
        self.mouse_dx = 0.0
        self.mouse_dy = 0.0
        self.mouse_x = 0.0      # 창 안의 커서 위치(픽셀). GUI용
        self.mouse_y = 0.0
        self.frame_pressed = set()   # 지난 render 이후 새로 눌린 키(GUI는 render에서 돈다)
        self._last = None
        self.bindings = {}      # action -> [키 이름]

    # --- 의도(action)
    def bind(self, table):
        for action, keys in table.items():
            self.bindings[action] = list(keys)

    def held(self, action):
        return any(k in self.down for k in self.bindings.get(action, ()))

    def hit(self, action):
        return any(k in self.pressed for k in self.bindings.get(action, ()))

    def axis(self, negative, positive):
        return float(self.held(positive)) - float(self.held(negative))

    # --- 콜백: 기록만 한다
    def attach(self, win, capture_mouse=True):
        glfw.set_key_callback(win, self._on_key)
        glfw.set_mouse_button_callback(win, self._on_button)
        glfw.set_cursor_pos_callback(win, self._on_cursor)
        if capture_mouse:
            glfw.set_input_mode(win, glfw.CURSOR, glfw.CURSOR_DISABLED)

    @staticmethod
    def key_name(key):
        return KEY_NAMES.get(key, str(key))

    def _on_key(self, win, key, scancode, action, mods):
        name = self.key_name(key)
        if action == glfw.PRESS:
            self.press(name)
        elif action == glfw.RELEASE:
            self.release(name)
        if name == "ESCAPE":
            glfw.set_window_should_close(win, True)

    def _on_button(self, win, button, action, mods):
        name = {0: "MOUSE_LEFT", 1: "MOUSE_RIGHT", 2: "MOUSE_MIDDLE"}.get(button, "MOUSE_%d" % button)
        (self.press if action == glfw.PRESS else self.release)(name)

    def _on_cursor(self, win, x, y):
        self.mouse_x, self.mouse_y = x, y
        if self._last is not None:
            self.mouse_dx += x - self._last[0]
            self.mouse_dy += y - self._last[1]
        self._last = (x, y)

    # --- 대본(autoplay)과 테스트도 같은 입구를 쓴다
    def press(self, name):
        if name not in self.down:
            self.pressed.add(name)
            self.frame_pressed.add(name)
        self.down.add(name)

    def release(self, name):
        self.down.discard(name)

    def set_mouse(self, x, y):
        self.mouse_x, self.mouse_y = x, y

    def move_mouse(self, dx, dy):
        self.mouse_dx += dx
        self.mouse_dy += dy

    def end_step(self):
        self.pressed.clear()
        self.mouse_dx = self.mouse_dy = 0.0

    def end_frame(self):
        self.frame_pressed.clear()
