"""Small, alpha-blended title bar button using Windows' own icon font."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
from functools import lru_cache
import os
import struct
from windows_api import api, u, g, H, I, U, P, S

FONT = ("Segoe Fluent Icons" if os.path.isfile(os.path.join(os.environ["WINDIR"], "Fonts", "SegoeIcons.ttf"))
        else "Segoe MDL2 Assets")
GLYPHS = {"gray": "\ue840", "blue": "\ue842\ue840", "orange": "\ue769", "external": "\ue842\ue840"}
LIGHT = {"gray": 0x303030, "blue": 0x0067C0, "orange": 0xB54C00, "external": 0x7340A1}
DARK = {"gray": 0xF2F2F2, "blue": 0x60CDFF, "orange": 0xFFB368, "external": 0xDBADFF}

class Track(c.Structure):
    _fields_ = [("size", U), ("flags", U), ("hwnd", H), ("time", U)]

api(u, "TrackMouseEvent", I, P)
api(u, "UpdateLayeredWindow", I, H, H, P, P, H, P, U, P, U)
api(u, "GetDC", H, H)
api(u, "ReleaseDC", I, H, H)
api(g, "GetPixel", U, H, I, I)
api(g, "CreateCompatibleDC", H, H)
api(g, "DeleteDC", I, H)
api(g, "CreateDIBSection", H, H, P, U, P, H, U)
api(g, "CreateFontW", H, I, I, I, I, I, U, U, U, U, U, U, U, U, S)
api(g, "SetTextColor", U, H, U)
api(g, "SetBkMode", I, H, I)
api(g, "TextOutW", I, H, I, I, S, I)
api(g, "GdiFlush", I)

def track_leave(hwnd):
    data = Track(c.sizeof(Track), 2, hwnd, 0)
    return u.TrackMouseEvent(c.byref(data))

def dark_title(x, y, size):
    # Only sample the gap next to the button on a new title bar, never during a drag.
    dc = u.GetDC(None)
    try:
        color = g.GetPixel(dc, x + size + 1, y + size // 2)
    finally:
        u.ReleaseDC(None, dc)
    return 299 * (color & 255) + 587 * (color >> 8 & 255) + 114 * (color >> 16 & 255) < 140000

def glyph(dc, pixels, state, size, side):
    offset = (size - side) // 2
    font = g.CreateFontW(-side, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0, FONT)
    old = g.SelectObject(dc, font)
    try:
        g.SetTextColor(dc, 0xFFFFFF)
        g.SetBkMode(dc, 1)
        for symbol in GLYPHS[state]:
            g.TextOutW(dc, offset, offset, symbol, 1)
        g.GdiFlush()
        return bytes(pixels)[::4]
    finally:
        g.SelectObject(dc, old)
        g.DeleteObject(font)

@lru_cache(maxsize=32)
def button(mask, size, color, dark, hover):
    # A nonzero alpha keeps the entire square clickable, including the hollow pin.
    out = bytearray()
    r, green, b = color >> 16, color >> 8 & 255, color & 255
    radius = size / 6
    for i, ink in enumerate(mask):
        base = 1
        if hover:
            x, y = i % size, i // size
            dx = max(0, radius - min(x, size - 1 - x) - 0.5)
            dy = max(0, radius - min(y, size - 1 - y) - 0.5)
            if dx * dx + dy * dy <= radius * radius:
                base = 23 if dark else 16
        bg = (base * (255 - ink) + 127) // 255
        tint = bg if dark else 0
        out.extend(((b * ink + 127) // 255 + tint, (green * ink + 127) // 255 + tint,
                    (r * ink + 127) // 255 + tint, ink + bg))
    return bytes(out)

@contextmanager
def surface(size):
    header = struct.pack("<IiiHH6I", 40, size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
    dc, address = g.CreateCompatibleDC(None), P()
    bitmap = g.CreateDIBSection(dc, header, 0, c.byref(address), None, 0)
    if not bitmap:
        g.DeleteDC(dc)
        raise c.WinError(c.get_last_error())
    old = g.SelectObject(dc, bitmap)
    try:
        pixels = (U * (size * size)).from_address(address.value)
        c.memset(address, 0, c.sizeof(pixels))
        yield dc, bitmap, pixels
    finally:
        g.SelectObject(dc, old)
        g.DeleteObject(bitmap)
        g.DeleteDC(dc)

def paint(hwnd, state, size, dark, hover):
    with surface(size) as (dc, _, pixels):
        mask = glyph(dc, pixels, state, size, round(size * 14 / 24))
        data = button(mask, size, (DARK if dark else LIGHT)[state], dark, hover)
        c.memmove(pixels, data, len(data))
        blend = (c.c_ubyte * 4)(0, 0, 255, 1)
        if not u.UpdateLayeredWindow(hwnd, None, None, c.byref(w.SIZE(size, size)), dc,
                                     c.byref(w.POINT()), 0, blend, 2):
            raise c.WinError(c.get_last_error())
