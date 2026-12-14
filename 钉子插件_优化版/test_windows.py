"""Real Win32 tests on a private, non-interactive desktop. Never select a user's window."""
import os
import time
import unittest
import ctypes as c
from unittest.mock import patch
import overlay
import pin_icon
import windows_api as win
from windows_api import api, u, H, S, P, I, U
from pinning import PinError

def private_desktop():
    api(u, "CreateDesktopW", H, S, S, P, U, U, P)
    api(u, "SetThreadDesktop", I, H)
    api(u, "EnableWindow", I, H, I)
    desktop = u.CreateDesktopW("DingziTest" + str(os.getpid()), None, None, 0, 0x01FF, None)
    if not desktop or not u.SetThreadDesktop(desktop):
        raise win.c.WinError(win.c.get_last_error())
    u.SetProcessDpiAwarenessContext(-4)
    # Keep a normal window in the Z order when a test minimizes its only window.
    background = u.CreateWindowExW(0, "STATIC", "Background", 0x00CF0000,
                                   0, 0, 720, 480, None, None, None, None)
    u.ShowWindow(background, 5)

class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private_desktop()

    def window(self, parent=None):
        h = u.CreateWindowExW(0, "STATIC", "Test", 0x80C80000 if parent else 0x00CF0000,
                              60, 60, 480, 340, parent.hwnd if parent else None, 0, 0, None)
        self.assertTrue(h)
        self.addCleanup(u.DestroyWindow, h)
        u.ShowWindow(h, 4)
        return win.identify(h)

    def setUp(self):
        self.main = self.window()
        self.app = overlay.Overlay()
        self.addCleanup(self.app.close)
        self.pins = self.app.pins
        self.addCleanup(self.pins.clear)
        self.real_foreground = win.foreground
        self.fg = patch.object(win, "foreground", return_value=self.main).start()
        self.addCleanup(patch.stopall)

    def warning(self, parent=None):
        owner = parent or self.main
        u.EnableWindow(owner.hwnd, False)
        popup = self.window(owner)
        self.fg.return_value = popup
        return popup

    def dismiss(self, popup, parent=None):
        parent = parent or self.main
        u.EnableWindow(parent.hwnd, True)
        u.DestroyWindow(popup.hwnd)
        self.fg.return_value = parent
        self.pins.sync()

    def click(self):
        self.app.handle(overlay.WM_LEFT, 0)

    def menu(self, cmd):
        with patch.object(u, "TrackPopupMenu", return_value=cmd):
            self.app.menu()
        self.app.refresh()

    def test_intelligent(self):
        self.app.refresh()
        self.click()
        self.assertTrue(win.topmost(self.main))
        popup = self.warning()
        self.assertTrue(win.topmost(popup))
        self.app.refresh()
        self.assertFalse(win.topmost(self.main))
        self.assertFalse(win.topmost(popup))
        self.assertEqual(self.app.view, (popup, self.main, "orange"))
        self.dismiss(popup)
        self.assertTrue(win.topmost(self.main))
        self.click()
        self.assertFalse(win.topmost(self.main))
        self.assertEqual(self.app.color, "gray")

    def test_native_dialog(self):
        self.pins.pin(self.main)
        self.app.timer(40)
        observed = []
        @c.WINFUNCTYPE(None, H, U, c.c_size_t, U)
        def sample(hwnd, msg, timer, tick):
            dialog = win.identify(u.FindWindowW("#32770", "Dingzi Modal Test"))
            if dialog and dialog.pid == os.getpid():
                observed.append((win.root(dialog), win.enabled(self.main),
                                 win.topmost(self.main), win.topmost(dialog), self.app.color))
                u.PostMessageW(dialog.hwnd, 0x10, 0, 0)
        timer = u.SetTimer(None, 0, 300, sample)
        self.assertTrue(timer)
        try:
            u.MessageBoxW(self.main.hwnd, "Test", "Dingzi Modal Test", 0x30)
        finally:
            u.KillTimer(None, timer)
        self.assertEqual(observed, [(self.main, False, False, False, "orange")])
        self.app.refresh()
        self.assertTrue(win.topmost(self.main))

    def test_before_click_and_nested(self):
        self.app.refresh()
        warning = self.warning()
        self.click()
        self.assertIsNone(self.pins.target)
        self.click()
        self.assertEqual(self.pins.target, self.main)
        self.assertIsNone(self.pins.applied)
        nested = self.warning(warning)
        self.app.refresh()
        self.assertEqual(self.app.view[0], nested)
        self.dismiss(nested, warning)
        self.assertIsNone(self.pins.applied)
        self.dismiss(warning)
        self.assertTrue(win.topmost(self.main))

    def test_switch_policy(self):
        self.pins.pin(self.main)
        popup = self.warning()
        self.app.refresh()
        self.menu(5)
        self.assertTrue(win.topmost(self.main) and win.topmost(popup))
        self.menu(4)
        self.assertFalse(win.topmost(self.main) or win.topmost(popup))
        self.click()
        self.dismiss(popup)
        self.assertFalse(win.topmost(self.main))

    def test_pause_in_background(self):
        self.pins.pin(self.main)
        popup = self.warning()
        self.fg.return_value = self.window()
        self.app.refresh()
        self.assertFalse(u.IsWindowVisible(self.app.h))
        self.fg.return_value = popup
        self.app.refresh()
        self.assertTrue(u.IsWindowVisible(self.app.h))
        self.assertEqual(self.app.color, "orange")

    def test_popup_borrows_pin(self):
        self.pins.pin(self.main)
        popup = self.warning()
        self.app.refresh()
        self.menu(2)
        self.assertTrue(win.topmost(popup))
        self.assertFalse(win.topmost(self.main))
        self.dismiss(popup)
        self.assertTrue(win.topmost(self.main))

    def test_popup_only(self):
        popup = self.warning()
        self.app.refresh()
        self.menu(2)
        self.assertTrue(win.topmost(popup))
        self.assertFalse(win.topmost(self.main))
        self.dismiss(popup)
        self.assertIsNone(self.pins.target)
        self.assertFalse(win.topmost(self.main))

    def test_modeless_and_independent(self):
        self.pins.pin(self.main)
        panel = self.window(self.main)
        self.fg.return_value = panel
        self.app.refresh()
        self.assertTrue(win.topmost(self.main))
        other = self.window()
        self.fg.return_value = other
        self.app.refresh()
        self.assertEqual(self.app.view[0], self.main)
        self.assertFalse(win.topmost(other))
        u.DestroyWindow(self.main.hwnd)
        self.app.refresh()
        self.assertIsNone(self.pins.target)
        self.assertEqual(self.app.view[0], other)

    def test_preserve_external(self):
        win.change(self.main, True)
        self.app.refresh()
        self.assertEqual(self.app.color, "external")
        with self.assertRaises(PinError):
            self.click()
        self.pins.clear()
        self.assertTrue(win.topmost(self.main))

    def test_external_unpin(self):
        self.pins.pin(self.main)
        win.change(self.main, False)
        self.pins.sync()
        self.assertIsNone(self.pins.target)

    def test_minimize_and_restore(self):
        self.pins.pin(self.main)
        u.ShowWindow(self.main.hwnd, 6)
        self.app.refresh()
        self.assertFalse(u.IsWindowVisible(self.app.h))
        u.ShowWindow(self.main.hwnd, 9)
        self.app.refresh()
        self.assertTrue(u.IsWindowVisible(self.app.h))
        self.assertTrue(win.topmost(self.main))

    def test_pinned_window_raised_in_place(self):
        self.app.refresh()
        self.click()
        pos = self.app.last_rect
        for _ in range(3):
            self.assertTrue(u.SetWindowPos(self.main.hwnd, -1, 0, 0, 0, 0, 0x13))
            self.assertEqual(u.GetWindow(self.main.hwnd, 2), self.app.h)
            self.app.refresh()
            self.assertEqual(u.GetWindow(self.app.h, 2), self.main.hwnd)
            self.assertEqual(self.app.last_rect, pos)
        self.click()
        self.assertFalse(win.topmost(self.main))

    def test_start_and_switch(self):
        other = self.window()
        u.SetWindowPos(other.hwnd, 0, 240, 160, 640, 420, 0x14)
        api(u, "SetActiveWindow", H, H)
        api(u, "GetActiveWindow", H)
        self.fg.side_effect = self.real_foreground
        # A non-interactive desktop has no global foreground. Use its active window.
        with patch.object(u, "GetForegroundWindow", u.GetActiveWindow):
            u.SetActiveWindow(self.main.hwnd)
            self.app.start()
            self.assertTrue(u.IsWindowVisible(self.app.h))
            self.assertEqual(self.app.view[0], self.main)
            for target in (other, self.main):
                u.SetActiveWindow(target.hwnd)
                self.app.refresh()
                self.assertEqual(self.app.view[0], target)
                self.assertEqual(self.app.last_rect, win.position(target))

    def test_legacy_app_uses_screen_scale(self):
        set_context = api(u, "SetThreadDpiAwarenessContext", H, H)
        previous = set_context(-1)
        try:
            legacy = self.window()
        finally:
            set_context(previous)
        x, y, size = win.position(legacy)
        self.assertEqual(size, win.position(self.main)[2])
        bounds = win.w.RECT()
        self.assertTrue(u.GetWindowRect(legacy.hwnd, c.byref(bounds)))
        self.assertLess(bounds.right - x, 9 * size)
        self.assertGreater(bounds.right - x, 6 * size)

    def test_custom_title_maximized(self):
        h = u.CreateWindowExW(0, "STATIC", "Custom", 0x800f0000,
                              40, 50, 660, 380, None, None, None, None)
        self.addCleanup(u.DestroyWindow, h)
        u.ShowWindow(h, 3)
        self.fg.return_value = win.identify(h)
        self.app.refresh()
        self.assertTrue(u.IsWindowVisible(self.app.h))
        x, y, size = self.app.last_rect
        frame = win.w.RECT()
        self.assertTrue(win.attribute(h, 9, frame))
        self.assertLessEqual(x + size, frame.right - round(3 * 46 * u.GetDpiForWindow(h) / 96))
        self.assertGreaterEqual(y, frame.top)

    def test_transient_foreground_loss(self):
        self.app.refresh()
        self.fg.return_value = None
        with patch.object(u, "GetForegroundWindow", return_value=None):
            self.app.refresh()
            self.assertTrue(u.IsWindowVisible(self.app.h))
            self.click()
            self.assertIsNone(self.pins.target)
            u.ShowWindow(self.main.hwnd, 6)
            self.app.refresh()
            self.assertFalse(u.IsWindowVisible(self.app.h))

    def test_foreground_loss_expires(self):
        self.app.refresh()
        self.fg.return_value = None
        with patch.object(u, "GetForegroundWindow", return_value=None), \
                patch.object(overlay, "monotonic", side_effect=[0.0, 0.1]):
            self.app.refresh()
            self.app.refresh()
        self.assertFalse(u.IsWindowVisible(self.app.h))

    def test_idle_and_move(self):
        self.pins.pin(self.main)
        self.app.refresh()
        with patch.object(u, "SetWindowPos", wraps=u.SetWindowPos) as calls:
            for _ in range(100):
                self.app.refresh()
            self.assertEqual(calls.call_count, 0)
        self.assertLessEqual(self.app.interval, 32)
        pos = self.app.last_rect
        u.SetWindowPos(self.main.hwnd, 0, 110, 100, 480, 340, 0x14)
        self.app.refresh()
        self.assertNotEqual(pos, self.app.last_rect)
        self.assertEqual(self.app.interval, overlay.FOLLOW)
        u.UpdateWindow(self.app.h)

    def test_drag_without_timer_or_repainting(self):
        self.app.refresh()
        self.assertTrue(self.app.move_hook)
        u.KillTimer(self.app.h, 1)
        api(u, "PeekMessageW", I, P, H, U, U, U)
        msg = win.w.MSG()
        with patch.object(pin_icon, "paint", wraps=pin_icon.paint) as paint:
            for x in (150, 210, 360):
                u.SetWindowPos(self.main.hwnd, 0, x, 110, 480, 340, 0x14)
                expected = win.position(self.main)
                deadline = time.monotonic() + 0.3
                while self.app.last_rect != expected and time.monotonic() < deadline:
                    if u.PeekMessageW(c.byref(msg), self.app.h, overlay.WM_MOVED, overlay.WM_MOVED, 1):
                        u.DispatchMessageW(c.byref(msg))
                    else:
                        time.sleep(0.001)
                self.assertEqual(self.app.last_rect, expected)
            paint.assert_not_called()
        self.fg.return_value = self.window()
        self.app.refresh()
        self.assertEqual(self.app.watching, self.fg.return_value)

    def test_layered_icon(self):
        for size in (24, 36, 48):
            with pin_icon.surface(size) as (dc, _, pixels):
                mask = pin_icon.glyph(dc, pixels, "gray", size, round(size * 14 / 24))
                self.assertGreater(max(mask), 180)
                self.assertGreater(len(set(mask)), 3)
                idle = pin_icon.button(mask, size, pin_icon.LIGHT["gray"], False, False)
                hover = pin_icon.button(mask, size, pin_icon.LIGHT["gray"], False, True)
                self.assertEqual(min(idle[3::4]), 1)
                self.assertEqual(idle[3], 1)
                self.assertGreater(sum(hover[3::4]), sum(idle[3::4]))

    def test_title_bar_only(self):
        self.app.start()
        self.assertTrue(u.GetWindowLongW(self.app.h, -20) & 0x80)
        self.assertFalse(hasattr(self.app, "tray"))
        with patch.object(self.app, "menu") as menu:
            self.app.dispatch(self.app.h, 0x8001, 0, overlay.WM_RIGHT)
            menu.assert_not_called()
            self.app.dispatch(self.app.h, overlay.WM_RIGHT, 0, 0)
            menu.assert_called_once_with()

    def test_compact_menu(self):
        self.app.refresh()
        with patch.object(u, "AppendMenuW", wraps=u.AppendMenuW) as items:
            self.menu(5)
            labels = [args[3] for args, _ in items.call_args_list if args[3]]
        self.assertEqual(labels, ["置顶窗口", "弹窗时暂停置顶", "退出钉子"])
        self.assertFalse(self.pins.smart)
        self.menu(4)
        self.assertTrue(self.pins.smart)

if __name__ == "__main__":
    unittest.main(verbosity=2)
