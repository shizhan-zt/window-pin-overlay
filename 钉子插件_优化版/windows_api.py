import ctypes as c
from ctypes import wintypes as w
from pinning import Window

u = c.WinDLL("user32", use_last_error=True)
k = c.WinDLL("kernel32", use_last_error=True)
g = c.WinDLL("gdi32", use_last_error=True)
dwm = c.WinDLL("dwmapi")
H, I, U, S, P = w.HWND, c.c_int, w.UINT, w.LPCWSTR, c.c_void_p
LRESULT = c.c_ssize_t
PROC = c.WINFUNCTYPE(LRESULT, H, U, w.WPARAM, w.LPARAM)
EVENT_PROC = c.WINFUNCTYPE(None, H, U, H, I, I, U, U)
LOCATION_CHANGED = 0x800B

def api(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes = args
    fn.restype = result
    return fn

class WndClass(c.Structure):
    _fields_ = [("size", U), ("style", U), ("proc", PROC), ("extra", I), ("winextra", I),
                ("instance", H), ("icon", H), ("cursor", H), ("brush", H),
                ("menu", S), ("name", S), ("small", H)]

class Monitor(c.Structure):
    _fields_ = [("size", U), ("bounds", w.RECT), ("work", w.RECT), ("flags", U)]

api(k, "GetModuleHandleW", H, S)
api(k, "CreateMutexW", H, P, I, S)
api(k, "CloseHandle", I, H)
api(u, "GetForegroundWindow", H)
api(u, "SetWinEventHook", H, U, U, H, EVENT_PROC, U, U, U)
api(u, "UnhookWinEvent", I, H)
api(u, "GetWindow", H, H, U)
api(u, "GetWindowThreadProcessId", U, H, P)
api(u, "GetWindowLongW", w.LONG, H, I)
api(u, "GetClassNameW", I, H, w.LPWSTR, I)
api(u, "GetWindowRect", I, H, P)
api(u, "FindWindowW", H, S, S)
api(u, "MonitorFromWindow", H, H, U)
api(u, "GetMonitorInfoW", I, H, P)
api(u, "GetDpiForWindow", U, H)
monitor_dpi = api(c.WinDLL("shcore"), "GetDpiForMonitor", w.LONG, H, I, P, P)
api(u, "GetSystemMetricsForDpi", I, I, U)
api(u, "SetProcessDpiAwarenessContext", I, H)
api(dwm, "DwmGetWindowAttribute", w.LONG, H, U, P, U)
for func in ("IsWindowVisible", "IsIconic", "IsZoomed", "IsWindowEnabled", "IsHungAppWindow",
             "DestroyWindow", "DestroyMenu", "SetForegroundWindow", "UpdateWindow"):
    api(u, func, I, H)
api(u, "SetWindowPos", I, H, H, I, I, I, I, U)
api(u, "ShowWindow", I, H, I)
api(u, "DefWindowProcW", LRESULT, H, U, w.WPARAM, w.LPARAM)
api(u, "RegisterClassExW", w.ATOM, P)
api(u, "UnregisterClassW", I, S, H)
api(u, "LoadCursorW", H, H, P)
api(u, "CreateWindowExW", H, U, S, S, U, I, I, I, I, H, H, H, P)
api(u, "SetTimer", c.c_size_t, H, c.c_size_t, U, P)
api(u, "KillTimer", I, H, c.c_size_t)
api(u, "GetMessageW", I, P, H, U, U)
api(u, "TranslateMessage", I, P)
api(u, "DispatchMessageW", LRESULT, P)
api(u, "PostQuitMessage", None, I)
api(u, "PostMessageW", I, H, U, w.WPARAM, w.LPARAM)
api(u, "MessageBoxW", I, H, S, S, U)
api(u, "CreatePopupMenu", H)
api(u, "AppendMenuW", I, H, U, c.c_size_t, S)
api(u, "TrackPopupMenu", U, H, U, I, I, I, H, P)
api(u, "GetCursorPos", I, P)
api(g, "SelectObject", H, H, H)
api(g, "DeleteObject", I, H)

SKIP = {"#32768", "#32769", "Progman", "WorkerW", "SysListView32",
        "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
        "TopLevelWindowForOverflowXamlIsland", "tooltips_class32", "TaskListThumbnailWnd",
        "MultitaskingViewFrame", "XamlExplorerHostIslandWindow", "Windows.UI.Core.CoreWindow"}
GW_OWNER = 4
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 8
SWP_NOSIZE_NOMOVE_NOACTIVATE = 0x13

def identify(hwnd):
    if hwnd:
        pid = w.DWORD()
        tid = u.GetWindowThreadProcessId(hwnd, c.byref(pid))
        name = c.create_unicode_buffer(256)
        if tid and u.GetClassNameW(hwnd, name, len(name)):
            return Window(hwnd, pid.value, tid, name.value)
    return None

def valid(win):
    return bool(win and identify(win.hwnd) == win)

def attribute(hwnd, key, value):
    return dwm.DwmGetWindowAttribute(hwnd, key, c.byref(value), c.sizeof(value)) == 0

def shown(win):
    return bool(win and u.IsWindowVisible(win.hwnd))

def visible(win):
    if not valid(win) or not shown(win) or u.IsIconic(win.hwnd):
        return False
    cloaked = w.DWORD()
    return not (attribute(win.hwnd, 14, cloaked) and cloaked.value)

def enabled(win):
    return bool(u.IsWindowEnabled(win.hwnd))

def topmost(win):
    return bool(u.GetWindowLongW(win.hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)

def behind_target(overlay, target):
    # Both windows can be topmost. Activating the target can reverse their order.
    if not topmost(target):
        return False
    seen = set()
    above = u.GetWindow(overlay, 3)  # GW_HWNDPREV
    while above and above not in seen:
        if above == target.hwnd:
            return True
        seen.add(above)
        above = u.GetWindow(above, 3)
    return False

def change(win, on):
    if not valid(win) or u.IsHungAppWindow(win.hwnd):
        return False
    ok = u.SetWindowPos(win.hwnd, -1 if on else -2, 0, 0, 0, 0, SWP_NOSIZE_NOMOVE_NOACTIVATE)
    return bool(ok and topmost(win) == on)

def owners(win):
    seen = {win.hwnd}
    while True:
        owner = identify(u.GetWindow(win.hwnd, GW_OWNER))
        if not owner or owner.hwnd in seen or owner.pid != win.pid or owner.kind in SKIP:
            return
        seen.add(owner.hwnd)
        yield owner
        win = owner

def root(win):
    result = win
    for parent in owners(win):
        if visible(parent):
            result = parent
    return result

def belongs(win, parent):
    return win.pid == parent.pid and parent in owners(win)

def foreground(overlay):
    hwnd = u.GetForegroundWindow()
    if hwnd == overlay:
        return None
    win = identify(hwnd)
    if not win or win.kind in SKIP or not visible(win):
        return None
    if u.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0x08000000:
        return None
    return win

def shell_popup():
    return any(u.IsWindowVisible(u.FindWindowW(kind, None)) for kind in
               ("NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland"))

def position(win):
    h = win.hwnd
    bounds, frame, buttons = w.RECT(), w.RECT(), w.RECT()
    if not u.GetWindowRect(h, c.byref(bounds)):
        return None
    if not attribute(h, 9, frame) or frame.right <= frame.left:
        frame = bounds
    monitor = Monitor(c.sizeof(Monitor))
    display = u.MonitorFromWindow(h, 2)
    if not u.GetMonitorInfoW(display, c.byref(monitor)):
        return None
    screen = monitor.bounds
    dx, dy = U(), U()
    dpi = dx.value if monitor_dpi(display, 0, c.byref(dx), c.byref(dy)) == 0 else 0
    dpi = dpi or u.GetDpiForWindow(h) or 96
    size, gap = round(dpi * 24 / 96), round(dpi * 6 / 96)
    # A legacy app can report button coordinates in logical pixels while the
    # window bounds are physical. Reject a rectangle far from the right edge.
    if (attribute(h, 5, buttons) and 0 <= buttons.left < buttons.right <= bounds.right - bounds.left
            and bounds.right - bounds.left - buttons.right <= size
            and 0 <= buttons.top < buttons.bottom <= bounds.bottom - bounds.top):
        x = bounds.left + buttons.left - gap - size
        y = bounds.top + max(buttons.top, (buttons.top + buttons.bottom - size) // 2)
    else:
        style = u.GetWindowLongW(h, -16)
        if (not style & 0x00C00000 and not u.IsZoomed(h)
                and frame.left <= screen.left and frame.top <= screen.top
                and frame.right >= screen.right and frame.bottom >= screen.bottom):
            return None
        # Custom title bars may report an empty DWM button rectangle. SM_CXSIZE
        # alone is narrower than modern minimize/maximize/close buttons.
        count = 3 if style & 0x30000 or not style & 0x00C00000 else 1
        width = max(u.GetSystemMetricsForDpi(30, dpi), round(49 * dpi / 96))
        height = max(u.GetSystemMetricsForDpi(31, dpi), round(30 * dpi / 96))
        x = frame.right - count * width - gap - size
        y = frame.top + max(0, (height - size) // 2)
    x = min(x, screen.right - size - gap)
    y = max(screen.top, y)
    if x < max(frame.left + gap, screen.left) or y + size > min(frame.bottom, screen.bottom):
        return None
    return x, y, size
