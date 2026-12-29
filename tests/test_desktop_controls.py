"""Verifies stale-control and irreversible-action checks without Windows UIA."""

import unittest
from unittest.mock import patch
from types import SimpleNamespace
import sys
import time

from desktop_controls import DesktopControls, _literal_keys


class FakeControl:
    def __init__(self, name, control_type="Button"):
        self.element_info = SimpleNamespace(
            name=name, control_type=control_type, automation_id="stable-id"
        )
        self.invoked = False
        self.edited = None
        self.focused = False
        self.clicked = False
        self.typed = None

    def is_visible(self):
        return True

    def is_enabled(self):
        return True

    def invoke(self):
        self.invoked = True

    def set_edit_text(self, value):
        self.edited = value

    def set_focus(self):
        self.focused = True

    def has_keyboard_focus(self):
        return self.focused

    def click_input(self):
        self.clicked = True

    def type_keys(self, value, **kwargs):
        self.typed = (value, kwargs)


class DesktopControlsTest(unittest.TestCase):
    def setup_control(self, control):
        desktop = DesktopControls()
        desktop._window_handle = 12
        desktop._foreground_window = lambda: (12, "test")
        desktop._controls = {"fresh:1": (control, (
            control.element_info.name, control.element_info.control_type,
            control.element_info.automation_id
        ))}
        return desktop

    def test_send_button_requires_manual_action(self):
        button = FakeControl("Send message")
        desktop = self.setup_control(button)
        self.assertIn("Manual action required", desktop.click_control("fresh:1"))
        self.assertFalse(button.invoked)

    def test_changed_window_refuses_stale_control(self):
        button = FakeControl("Next")
        desktop = self.setup_control(button)
        desktop._foreground_window = lambda: (13, "another window")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            desktop.click_control("fresh:1")
        self.assertFalse(button.invoked)

    def test_edit_does_not_submit(self):
        field = FakeControl("Name", "Edit")
        desktop = self.setup_control(field)
        self.assertIn("not submitted", desktop.type_text("fresh:1", "Greyden"))
        self.assertEqual(field.edited, "Greyden")
        self.assertEqual(desktop._controls, {})

    def test_document_focus_and_literal_typing(self):
        editor = FakeControl("Editor", "Document")
        desktop = self.setup_control(editor)
        answer = desktop.type_text("fresh:1", "A + B ^ {x} % ~\n")
        self.assertIn("Typed into document", answer)
        self.assertTrue(editor.focused)
        self.assertFalse(editor.clicked)  # Kept the original caret when focus worked.
        self.assertEqual(editor.typed[0], "A {+} B {^} {{}x{}} {%} {~}{ENTER}")
        self.assertEqual(_literal_keys("{}^+%~"), "{{}{}}{^}{+}{%}{~}")

    def test_document_click_fallback_if_focus_not_exposed(self):
        editor = FakeControl("Editor", "Document")
        editor.has_keyboard_focus = lambda: False
        desktop = self.setup_control(editor)
        desktop.type_text("fresh:1", "hello")
        self.assertTrue(editor.clicked)

    def test_read_document_uses_text_pattern_without_changing_focus(self):
        editor = FakeControl("Poem", "Document")
        editor.iface_text = SimpleNamespace(DocumentRange=SimpleNamespace(
            GetText=lambda limit: "First line\nSecond line"))
        desktop = self.setup_control(editor)
        result = desktop.read_text("fresh:1")
        self.assertIn("First line\nSecond line", result)
        self.assertFalse(editor.focused)
        self.assertFalse(editor.clicked)

    def test_read_document_explains_visual_fallback_when_text_unavailable(self):
        editor = FakeControl("Poem", "Document")
        desktop = self.setup_control(editor)
        self.assertIn("inspect_screen", desktop.read_text("fresh:1"))

    def test_plain_text_editor_explains_italics_without_touching_poem(self):
        editor = FakeControl("Untitled-1", "Document")
        desktop = self.setup_control(editor)
        result = desktop.italicize_text("fresh:1", "")
        self.assertIn("plain-text", result)
        self.assertFalse(editor.focused)

    def test_markdown_italics_wraps_whole_poem_and_preserves_lines(self):
        calls = []
        content = "  First line\n\nSecond line\n"
        document = SimpleNamespace(
            GetText=lambda limit: content,
            Select=lambda: calls.append("select"),
        )
        editor = FakeControl("poem.md", "Document")
        editor.iface_text = SimpleNamespace(DocumentRange=document)
        desktop = self.setup_control(editor)
        desktop._foreground_window = lambda: (12, "poem.md - Antigravity")
        keyboard = SimpleNamespace(send_keys=lambda value, **kwargs: calls.append(value))
        with patch.dict(sys.modules, {"pywinauto": SimpleNamespace(keyboard=keyboard),
                                      "pywinauto.keyboard": keyboard}):
            result = desktop.italicize_text("fresh:1", "")
        self.assertIn("Markdown", result)
        self.assertEqual(calls, ["select", "*  First line*{ENTER}{ENTER}*Second line*{ENTER}"])

    def test_word_italics_selects_exact_phrase_before_shortcut(self):
        calls = []
        selected = SimpleNamespace(Select=lambda: calls.append("select phrase"))
        document = SimpleNamespace(
            GetText=lambda limit: "A small poem with one bright star.",
            FindText=lambda text, backward, ignore_case: selected,
        )
        editor = FakeControl("Document1", "Document")
        editor.iface_text = SimpleNamespace(DocumentRange=document)
        desktop = self.setup_control(editor)
        desktop._foreground_window = lambda: (12, "Document1 - Word")
        keyboard = SimpleNamespace(send_keys=lambda value, **kwargs: calls.append(value))
        with patch.dict(sys.modules, {"pywinauto": SimpleNamespace(keyboard=keyboard),
                                      "pywinauto.keyboard": keyboard}):
            result = desktop.italicize_text("fresh:1", "bright star")
        self.assertIn("italic", result)
        self.assertEqual(calls, ["select phrase", "^i"])

    def test_ambiguous_target_is_not_formatted(self):
        editor = FakeControl("poem.md", "Document")
        editor.iface_text = SimpleNamespace(DocumentRange=SimpleNamespace(
            GetText=lambda limit: "rose rose"))
        desktop = self.setup_control(editor)
        self.assertIn("No changes made", desktop.italicize_text("fresh:1", "rose"))

    def test_visual_click_converts_image_coordinates_to_desktop(self):
        clicks = []
        approval = SimpleNamespace(confirm_visual_click=lambda x, y: clicks.append(("approve", x, y)) or True)
        mouse = SimpleNamespace(click=lambda coords: clicks.append(("click", *coords)))
        desktop = DesktopControls()
        desktop._foreground_window = lambda: (12, "Editor")
        desktop._screen = ((-200, 50, 300, 200), 12, time.monotonic())
        with patch.dict(sys.modules, {"approval_ui": approval, "pywinauto": SimpleNamespace(mouse=mouse)}):
            self.assertIn("Clicked image position", desktop.click_point(25, 40))
        self.assertEqual(clicks, [("approve", -175, 90), ("click", -175, 90)])

    def test_visual_click_rejects_coordinates_outside_image(self):
        desktop = DesktopControls()
        desktop._foreground_window = lambda: (12, "Editor")
        desktop._screen = ((500, 200, 300, 200), 12, time.monotonic())
        self.assertIn("outside the captured image", desktop.click_point(505, 205))


if __name__ == "__main__":
    unittest.main()
