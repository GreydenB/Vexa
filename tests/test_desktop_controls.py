"""Verifies stale-control and irreversible-action checks without Windows UIA."""

import unittest
from types import SimpleNamespace

from desktop_controls import DesktopControls


class FakeControl:
    def __init__(self, name, control_type="Button"):
        self.element_info = SimpleNamespace(
            name=name, control_type=control_type, automation_id="stable-id"
        )
        self.invoked = False
        self.edited = None

    def is_visible(self):
        return True

    def is_enabled(self):
        return True

    def invoke(self):
        self.invoked = True

    def set_edit_text(self, value):
        self.edited = value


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


if __name__ == "__main__":
    unittest.main()
