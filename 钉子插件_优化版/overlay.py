import ctypes as c
from ctypes import wintypes as w
from time import monotonic
import windows_api as win
from windows_api import u, k
import pin_icon
from pinning import Pins, PinError

TITLE = "钉子 2.0.0"
MUTEX = r"Local\DingziPluginOverlay"
WM_MOVED = 0x8002
WM_TIMER, WM_MOUSEMOVE, WM_MOUSELEAVE = 0x113, 0x200, 0x2A3
WM_LEFT, WM_RIGHT = 0x201, 0x205
IDLE, READY, FOLLOW = 100, 32, 16

class Overlay:
    def __init__(self):
        self.pins = Pins(win)
        self.view = self.last_rect = None
        self.focus_lost = None
        self.color, self.size = "gray", 24
        self.dark = self.hover = False
        self.interval = 0
        self.busy = False
        self.watching = self.move_hook = None
        self.move_pending = False
        self.on_move = win.EVENT_PROC(self.location_changed)
        self.last_error = None
        self.instance = k.GetModuleHandleW(None)
        self.name = "DingziSmartOverlay"
        self.proc = win.PROC(self.dispatch)
        wc = win.WndClass(c.sizeof(win.WndClass), 0, self.proc)
        wc.instance, wc.name, wc.cursor = self.instance, self.name, u.LoadCursorW(0, 32512)
        if not u.RegisterClassExW(c.byref(wc)):
            raise c.WinError(c.get_last_error())
        self.h = u.CreateWindowExW(0x08080080, self.name, TITLE, 0x80000000,
                                   0, 0, 24, 24, None, None, self.instance, None)
        if not self.h:
            raise c.WinError(c.get_last_error())

    def start(self):
        self.refresh()

    def timer(self, delay):
        if self.interval != delay:
            if not u.SetTimer(self.h, 1, delay, None):
                raise c.WinError(c.get_last_error())
            self.interval = delay

    def watch(self, target):
        if self.watching == target:
            return
        if self.move_hook:
            u.UnhookWinEvent(self.move_hook)
            self.move_hook = None
        self.watching = target
        if target:
            self.move_hook = u.SetWinEventHook(win.LOCATION_CHANGED, win.LOCATION_CHANGED,
                                               None, self.on_move, target.pid, target.tid, 0)

    def location_changed(self, hook, event, hwnd, obj, child, thread, tick):
        # Coalesce bursts. Compute the latest position in our own window procedure.
        if (self.watching and hwnd == self.watching.hwnd and obj == child == 0
                and not self.move_pending):
            self.move_pending = bool(u.PostMessageW(self.h, WM_MOVED, 0, 0))

    def close(self):
        self.watch(None)
        u.KillTimer(self.h, 1)
        u.DestroyWindow(self.h)
        u.UnregisterClassW(self.name, self.instance)

    def view_now(self):
        return self.pins.display(win.foreground(self.h))

    def refresh(self):
        self.pins.sync()
        self.last_error = None
        view = self.view_now()
        # Windows can report no foreground briefly during a focus change.
        # Keep the last image only. A click still requires a fresh match.
        if (not view and not self.pins.target and self.view and self.view[2] in ("gray", "external")
                and not u.GetForegroundWindow() and win.visible(self.view[0])):
            now = monotonic()
            if self.focus_lost is None:
                self.focus_lost = now
            if now - self.focus_lost < 0.08:
                view = self.view
        else:
            self.focus_lost = None
        rect = win.position(view[0]) if view and not win.shell_popup() else None
        if not rect:
            self.watch(None)
            self.hover = False
            if u.IsWindowVisible(self.h):
                u.ShowWindow(self.h, 0)
            self.view = self.last_rect = None
            self.timer(IDLE)
            return
        x, y, size = rect
        self.watch(view[0])
        moved = self.last_rect != rect
        new_title = not self.view or self.view[0] != view[0] or self.size != size
        if new_title:
            self.dark = pin_icon.dark_title(x, y, size)
            self.hover = False
        redraw = new_title or self.color != view[2]
        self.size, self.color = size, view[2]
        if redraw:
            pin_icon.paint(self.h, self.color, size, self.dark, self.hover)
        raise_pin = view != self.view or not u.IsWindowVisible(self.h) or win.behind_target(self.h, view[0])
        if moved or raise_pin:
            flags = 0x50 if raise_pin else 0x14  # no activate, keep Z order when dragging
            if not u.SetWindowPos(self.h, -1, x, y, size, size, flags):
                self.timer(READY)
                return
            self.view, self.last_rect = view, rect
        self.timer(FOLLOW if moved or not self.move_hook else READY)

    def menu(self):
        pins = self.pins
        view = self.view
        if not pins.target and view != self.view_now():
            return
        popup = view[0] if view and view[0] != view[1] else None
        menu = u.CreatePopupMenu()
        def item(number, label, flags=0):
            u.AppendMenuW(menu, flags, number, label)
        try:
            if pins.target:
                item(1, "取消置顶" if pins.applied else "取消自动恢复")
            elif view:
                if view[2] == "external":
                    item(0, "应用已置顶", 1)
                else:
                    item(1, "置顶主窗口" if popup else "置顶窗口")
            if popup and not pins.popup:
                item(2, "仅置顶此弹窗")
            if pins.popup:
                item(3, "返回主窗口")
            item(5 if pins.smart else 4, "弹窗时暂停置顶", 8 if pins.smart else 0)
            item(0, None, 0x800)
            item(6, "退出钉子")
            pt = w.POINT()
            u.GetCursorPos(c.byref(pt))
            previous = u.GetForegroundWindow()
            u.SetForegroundWindow(self.h)
            cmd = u.TrackPopupMenu(menu, 0x102, pt.x, pt.y, 0, self.h, None)
            u.PostMessageW(self.h, 0, 0, 0)
            if previous and u.GetForegroundWindow() == self.h:
                u.SetForegroundWindow(previous)
        finally:
            u.DestroyMenu(menu)
        if cmd == 1:
            if pins.target:
                pins.clear()
            elif view:
                pins.pin(view[1])
        elif cmd == 2 and popup and win.visible(popup) and win.belongs(popup, view[1]):
            pins.only_popup(popup)
        elif cmd in (3, 4, 5):
            pins.popup = None
            if cmd != 3:
                pins.smart = cmd == 4
            pins.sync()
        elif cmd == 6:
            self.quit()

    def quit(self):
        prompt = "退出钉子并取消置顶？" if self.pins.target else "退出钉子？"
        if u.MessageBoxW(self.h, prompt, TITLE, 0x24) == 6:
            self.pins.clear()
            u.PostQuitMessage(0)

    def handle(self, msg, data):
        if msg in (WM_TIMER, WM_MOVED):
            self.refresh()
            return
        if msg == 0x10:
            self.quit()
        elif msg == WM_RIGHT:
            self.menu()
        elif msg == WM_LEFT and self.view:
            if self.pins.target:
                self.pins.clear()
            elif self.view == self.view_now() and self.last_rect == win.position(self.view[0]):
                # Never redirect a stale click to a new foreground window.
                self.pins.pin(self.view[1])
        self.refresh()

    def dispatch(self, h, msg, wp, lp):
        if msg in (WM_MOUSEMOVE, WM_MOUSELEAVE):
            hover = msg == WM_MOUSEMOVE
            if self.view and self.hover != hover and (not hover or pin_icon.track_leave(h)):
                self.hover = hover
                pin_icon.paint(h, self.color, self.size, self.dark, hover)
            return 0
        if msg == 0x21:
            return 3
        if msg == WM_MOVED:
            self.move_pending = False
        if msg in (WM_TIMER, WM_MOVED, WM_LEFT, WM_RIGHT, 0x10):
            if not self.busy:
                self.busy = True
                try:
                    self.handle(msg, lp)
                except PinError as err:
                    if msg not in (WM_TIMER, WM_MOVED) or self.last_error != str(err):
                        self.last_error = str(err)
                        u.MessageBoxW(h, str(err), TITLE, 0x30)
                finally:
                    self.busy = False
            return 0
        return u.DefWindowProcW(h, msg, wp, lp)

def main():
    u.SetProcessDpiAwarenessContext(-4)
    mutex = k.CreateMutexW(None, False, MUTEX)
    if not mutex:
        raise c.WinError(c.get_last_error())
    try:
        if c.get_last_error() == 183:
            u.MessageBoxW(None, "钉子已在运行。切换版本前，请先右键图钉，选择“退出钉子”。", TITLE, 0x40)
            return
        app = Overlay()
        try:
            app.start()
            msg = w.MSG()
            while u.GetMessageW(c.byref(msg), None, 0, 0) > 0:
                u.TranslateMessage(c.byref(msg))
                u.DispatchMessageW(c.byref(msg))
        finally:
            try:
                app.pins.clear()
            finally:
                app.close()
    finally:
        k.CloseHandle(mutex)
