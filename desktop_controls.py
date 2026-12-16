"""On-demand Windows desktop observations and actions for Vexa.

Nothing in this module watches the screen or calls a model while Vexa is idle.
Element references are short lived: after the window changes, the agent must
observe again rather than click an old coordinate or a stale accessibility ID.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import re
import sys
import time
import uuid


MAX_CONTROLS = 100
MAX_READ_CHARS = 6000
SCREEN_TTL_SECONDS = 15
BLOCKED_CONTROL_NAMES = (
    "delete", "remove", "erase", "discard", "clear all", "purchase",
    "buy now", "place order", "pay now", "send", "submit", "publish",
    "post", "transfer", "unsubscribe",
)

if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetForegroundWindow.argtypes = ()
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    _user32.GetWindowTextW.restype = ctypes.c_int
    _user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    _user32.GetWindowRect.restype = wintypes.BOOL
else:
    _user32 = None


def _literal_keys(text: str) -> str:
    """Escape pywinauto key syntax so user text cannot trigger shortcuts."""
    reserved = {"{": "{{}", "}": "{}}", "+": "{+}", "^": "{^}",
                "%": "{%}", "~": "{~}", "\n": "{ENTER}", "\t": "{TAB}"}
    return "".join(reserved.get(char, char) for char in text.replace("\r\n", "\n"))


class DesktopControls:
    def __init__(self):
        self._controls = {}
        self._window_handle = None
        self._screen = None

    @staticmethod
    def _foreground_window():
        if sys.platform != "win32":
            raise RuntimeError("Desktop control requires Windows.")
        handle = _user32.GetForegroundWindow()
        if not handle:
            raise RuntimeError("No foreground window is available.")
        title = ctypes.create_unicode_buffer(512)
        _user32.GetWindowTextW(handle, title, len(title))
        return handle, title.value

    def observe_window(self) -> str:
        """Read the active window's accessibility tree only when asked."""
        from pywinauto import Desktop

        handle, title = self._foreground_window()
        root = Desktop(backend="uia").window(handle=handle)
        generation = uuid.uuid4().hex[:8]
        self._controls = {}
        self._window_handle = handle
        lines = [f"Active window: {title or '(untitled)'}"]

        # Breadth-first traversal avoids spending the whole budget on one panel.
        pending = [root]
        visited = 0
        while pending and len(self._controls) < MAX_CONTROLS and visited < 300:
            control = pending.pop(0)
            visited += 1
            try:
                info = control.element_info
                name = (info.name or "").strip()[:100]
                control_type = str(info.control_type or "")
                automation_id = str(info.automation_id or "")[:80]
                if control.is_visible() and (name or control_type in {"Edit", "Document"}):
                    reference = f"{generation}:{len(self._controls) + 1}"
                    self._controls[reference] = (
                        control, (name, control_type, automation_id)
                    )
                    lines.append(f"{reference} | {control_type} | {name or '(unnamed)'}")
                pending.extend(control.children())
            except Exception:
                continue  # A window may close or change while it is being read.

        if not self._controls:
            lines.append("No readable controls. Try inspect_screen instead.")
        elif pending:
            lines.append("More controls exist; this is a bounded snapshot.")
        lines.append("For actual document or field contents, call read_text with its control ID.")
        return "\n".join(lines)

    def _resolve(self, control_id: str):
        handle, _ = self._foreground_window()
        if handle != self._window_handle or control_id not in self._controls:
            raise RuntimeError("The window or control list changed. Observe the window again.")
        control, signature = self._controls[control_id]
        info = control.element_info
        current = (
            (info.name or "").strip()[:100],
            str(info.control_type or ""),
            str(info.automation_id or "")[:80],
        )
        if current != signature or not control.is_visible():
            raise RuntimeError("That control changed. Observe the window again.")
        if not control.is_enabled():
            raise RuntimeError("That control is disabled.")
        return control, signature

    def click_control(self, control_id: str) -> str:
        control, (name, kind, _) = self._resolve(control_id)
        if any(word in name.lower() for word in BLOCKED_CONTROL_NAMES):
            return f"Manual action required: please click '{name}' yourself if you want to proceed."
        if kind == "Document":
            self._focus_document(control)
            self._controls = {}
            return f"Focused document '{name}'. Observe again before typing."
        if kind not in {
            "Button", "Hyperlink", "MenuItem", "CheckBox", "RadioButton",
            "ListItem", "TabItem", "ComboBox", "TreeItem",
        }:
            return "Choose an actionable control. Use type_text for an Edit or Document field."
        try:
            control.invoke()  # Accessibility action; no mouse movement needed.
        except (AttributeError, RuntimeError, OSError):
            control.click_input()
        self._controls = {}  # The click may have changed the whole interface.
        return f"Activated {kind} '{name}'. Observe again to verify the result."

    def type_text(self, control_id: str, text: str) -> str:
        control, (name, kind, _) = self._resolve(control_id)
        if kind not in {"Edit", "Document"}:
            return "Choose an Edit or Document control before entering text."
        if len(text) > 2000:
            return "Text is too long for one desktop action."
        if kind == "Edit":
            control.set_edit_text(text)
            result = f"Replaced text in '{name or 'edit field'}'. It was not submitted."
        else:
            self._focus_document(control)
            current_handle, _ = self._foreground_window()
            if current_handle != self._window_handle:
                raise RuntimeError("The foreground window changed while focusing the document.")
            control.type_keys(_literal_keys(text), with_spaces=True, vk_packet=True)
            result = f"Typed into document '{name or 'editor'}' at its cursor. Observe to verify."
        self._controls = {}
        return result

    def read_text(self, control_id: str) -> str:
        """Read actual text via UI Automation, without moving focus or clipboard."""
        control, (name, kind, _) = self._resolve(control_id)
        if kind not in {"Document", "Edit"}:
            return "Choose a Document or Edit control to read its contents."
        try:
            text = control.iface_text.DocumentRange.GetText(MAX_READ_CHARS + 1)
        except Exception:
            if kind != "Edit":
                return ("This document does not expose its text to Windows "
                        "accessibility. Try inspect_screen to read visible text.")
            try:
                text = control.get_value()
            except Exception:
                return ("This field does not expose its text to Windows "
                        "accessibility. Try inspect_screen to read visible text.")
        if text is None:
            return "This control returned no text. Try inspect_screen."
        truncated = len(text) > MAX_READ_CHARS
        text = text[:MAX_READ_CHARS]
        return (f"Text in {kind} '{name or 'unnamed'}'" +
                (" (first 6000 characters)" if truncated else "") +
                f":\n{text}")

    def italicize_text(self, control_id: str, target_text: str) -> str:
        """Format a uniquely identified range in a known rich/Markdown editor.

        An empty target selects the entire document. Unrecognized plain-text
        windows are left untouched: they cannot display rich italics.
        """
        control, (name, kind, _) = self._resolve(control_id)
        if kind != "Document":
            return "Choose the document control containing the poem."
        _, title = self._foreground_window()
        source = f"{title} {name}".lower()
        markdown = bool(re.search(r"\.md\b|\.markdown\b", source))
        rich = ("microsoft word" in source or " - word" in source or
                "google docs" in source)
        if not (markdown or rich):
            return ("This is a plain-text editor, so it cannot display true "
                    "italics. Save/open the poem as Markdown (.md) or use Word "
                    "or Google Docs; I made no changes.")
        try:
            document = control.iface_text.DocumentRange
            content = document.GetText(MAX_READ_CHARS + 1)
        except Exception:
            return ("This app does not expose selectable document text through "
                    "Windows accessibility. I made no formatting changes.")
        if not content or len(content) > MAX_READ_CHARS:
            return "The document is empty or too long to format safely in one step."
        if target_text:
            if content.count(target_text) != 1:
                return "I need the exact phrase to appear once in the document. No changes made."
            selected = document.FindText(target_text, False, False)
            if selected is None:
                return "I could not select that phrase. No changes made."
            original = target_text
        else:
            selected = document
            original = content

        self._focus_document(control)
        if self._foreground_window()[0] != self._window_handle:
            raise RuntimeError("The active window changed before formatting.")
        selected.Select()
        from pywinauto.keyboard import send_keys
        if markdown:
            if target_text:
                formatted = f"*{original}*"
            else:
                # A single emphasis span cannot cross separate paragraphs.
                formatted = "".join(
                    f"*{line}*" + ending if line.strip() else line + ending
                    for line, ending in (self._split_line(part) for part in content.splitlines(keepends=True))
                )
            send_keys(_literal_keys(formatted), with_spaces=True, vk_packet=True)
            result = "Inserted Markdown italics markers. Check the Markdown preview to verify."
        else:
            send_keys("^i")
            result = "Applied the app's italic shortcut to the selected text. Check the result."
        self._controls = {}
        return result

    @staticmethod
    def _split_line(part):
        line = part.rstrip("\r\n")
        return line, part[len(line):]

    @staticmethod
    def _focus_document(control):
        # Monaco and other rich editors commonly expose a Document, not an Edit.
        # Focus through UIA first to preserve the caret; click its center only if
        # the accessibility provider does not actually focus the document.
        try:
            control.set_focus()
            if control.has_keyboard_focus():
                return
        except (RuntimeError, OSError, AttributeError):
            pass
        control.click_input()

    def inspect_screen(self) -> tuple[str, str]:
        """Return the image and its real desktop coordinates as separate values."""
        import base64
        import mss
        import mss.tools

        handle, _ = self._foreground_window()
        with mss.mss() as session:
            virtual = session.monitors[0]
            rectangle = wintypes.RECT()
            if not _user32.GetWindowRect(handle, ctypes.byref(rectangle)):
                raise RuntimeError("Could not locate the active window.")
            # Crop to the visible active window. Sending two entire monitors
            # for a single button would be slower and more expensive.
            left = max(rectangle.left, virtual["left"])
            top = max(rectangle.top, virtual["top"])
            right = min(rectangle.right, virtual["left"] + virtual["width"])
            bottom = min(rectangle.bottom, virtual["top"] + virtual["height"])
            if right <= left or bottom <= top:
                raise RuntimeError("The active window is outside the visible display.")
            monitor = {"left": left, "top": top, "width": right-left, "height": bottom-top}
            shot = session.grab(monitor)
            image = mss.tools.to_png(shot.rgb, shot.size)
        bounds = (monitor["left"], monitor["top"], monitor["width"], monitor["height"])
        self._screen = (bounds, handle, time.monotonic())
        description = (
            f"Screenshot of active window, {bounds[2]} by {bounds[3]} pixels. "
            "For click_point use positions in THIS image: its top-left is (0, 0). "
            "Vexa adds the desktop offset automatically."
        )
        return description, "data:image/png;base64," + base64.b64encode(image).decode("ascii")

    def click_point(self, x: int, y: int) -> str:
        """Click image-relative pixels from the latest cropped screenshot."""
        if self._screen is None:
            return "Inspect the screen first to obtain current coordinates."
        (left, top, width, height), handle, captured_at = self._screen
        current_handle, _ = self._foreground_window()
        self._screen = None  # Require fresh visual evidence before every click.
        if current_handle != handle or time.monotonic() - captured_at > SCREEN_TTL_SECONDS:
            return "The screen observation is stale. Inspect the screen again."
        if not (0 <= x < width and 0 <= y < height):
            return "Coordinates are outside the captured image. Inspect the screen again."
        desktop_x, desktop_y = left + x, top + y
        from approval_ui import confirm_visual_click
        if not confirm_visual_click(desktop_x, desktop_y):
            return "The user did not approve the visual click. Stop this task."
        from pywinauto import mouse
        mouse.click(coords=(desktop_x, desktop_y))
        return f"Clicked image position ({x}, {y}). Observe the window or screen to verify."
