import base64
import ctypes
from ctypes import wintypes
import os
import subprocess
import sys

import mss
import mss.tools
from vexa_pop_up import show_popup

if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _get_cursor_pos = _user32.GetCursorPos
    _get_cursor_pos.argtypes = (ctypes.POINTER(wintypes.POINT),)
    _get_cursor_pos.restype = wintypes.BOOL
else:
    _get_cursor_pos = None


def _get_cursor_position() -> tuple[int, int] | None:
    """Return the cursor (x, y) coordinates on Windows, or None if unavailable."""
    if _get_cursor_pos is None:
        return None

    point = wintypes.POINT()
    if not _get_cursor_pos(ctypes.byref(point)):
        return None

    return point.x, point.y


def _get_cursor_monitor(sct) -> dict:
    """Return the mss monitor rect containing the mouse cursor, falling back to primary."""
    default_monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
    cursor = _get_cursor_position()
    if cursor is None:
        return default_monitor

    x, y = cursor
    for monitor in sct.monitors[1:]:
        left = monitor["left"]
        top = monitor["top"]
        if left <= x < left + monitor["width"] and top <= y < top + monitor["height"]:
            return monitor

    return default_monitor


def open_application(app_name: str):
    apps = {
        "spotify": r"C:\Users\greyb\AppData\Roaming\Spotify\Spotify.exe",
        "discord": r"C:\Users\greyb\AppData\Local\Discord\Update.exe",
        "minecraft launcher": r"C:\XboxGames\Minecraft Launcher\Content\Minecraft Launcher - Shortcut.lnk"
    }

    app_name = app_name.lower()

    if app_name not in apps:
        return f"I don't know how to open {app_name} yet."

    os.startfile(apps[app_name])
    

    return f"Opened {app_name}."


def take_screenshot(question: str = ""):
    try:
        with mss.mss() as sct:
            monitor = _get_cursor_monitor(sct)
            screenshot = sct.grab(monitor)
            png_bytes = mss.tools.to_png(screenshot.rgb, screenshot.size)
    except Exception as error:
        return f"I couldn't capture a screenshot right now: {error}"

    encoded = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def open_popup():
    show_popup()
    return "Pop-up button is back on screen."
