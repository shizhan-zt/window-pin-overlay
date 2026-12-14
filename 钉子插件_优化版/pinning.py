"""One explicit pin. A temporary popup pin can borrow it until the popup closes."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    tid: int
    kind: str

class PinError(Exception):
    pass

class Pins:
    def __init__(self, windows):
        self.win = windows
        self.smart = True
        self.target = None
        self.popup = None
        self.applied = None

    def _apply(self, new):
        if self.applied == new:
            return
        old = self.applied
        if old and self.win.valid(old) and self.win.topmost(old):
            if not self.win.change(old, False):
                raise PinError("无法解除置顶。请检查目标程序是否以管理员身份运行。")
        self.applied = None
        if new:
            if not self.win.valid(new):
                raise PinError("窗口已关闭，请重新选择。")
            if self.win.topmost(new):
                raise PinError("窗口已经由其他程序置顶，钉子不会接管。")
            if not self.win.change(new, True):
                raise PinError("置顶失败。请检查窗口是否响应，以及两个程序的权限是否一致。")
            self.applied = new

    def clear(self):
        self._apply(None)
        self.target = self.popup = None

    def pin(self, window):
        if self.target or not self.win.visible(window):
            return
        if self.win.topmost(window):
            raise PinError("窗口已由其他程序置顶，请先在原程序中取消置顶。")
        self.target = window
        self.sync()

    def only_popup(self, window):
        if not self.target:
            self.pin(window)
        elif self.win.visible(window) and self.win.belongs(window, self.target):
            self.popup = window
            self.sync()

    def sync(self):
        if not self.target:
            return
        if not self.win.valid(self.target):
            self.clear()
            return
        if self.applied and self.win.valid(self.applied) and not self.win.topmost(self.applied):
            # Respect a manual unpin by a different utility.
            if self.applied == self.target:
                self.clear()
                return
            self.applied = self.popup = None
        if self.popup and (not self.win.visible(self.popup) or
                           not self.win.belongs(self.popup, self.target)):
            self.popup = None
        desired = self.popup or self.target
        if not self.win.shown(desired) or (self.smart and not self.win.enabled(desired)):
            desired = None
        try:
            self._apply(desired)
        except PinError:
            if not self.applied:
                self.target = self.popup = None
            else:
                self.popup = None
            raise

    def display(self, active):
        if self.target:
            focus = self.popup or self.target
            if not self.win.visible(focus):
                return None
            anchor = active if active and self.win.belongs(active, focus) else focus
            if not self.applied and active != anchor:
                return None
            return anchor, self.target, "blue" if self.applied else "orange"
        if active:
            root = self.win.root(active)
            return active, root, "external" if self.win.topmost(root) else "gray"
        return None
