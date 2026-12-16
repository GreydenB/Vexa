"""A Qt-thread confirmation for visual clicks whose target is not readable."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal, Slot
from PySide6.QtWidgets import QApplication, QMessageBox


class _ApprovalBridge(QObject):
    requested = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.requested.connect(self._ask, Qt.QueuedConnection)

    @Slot(str, object)
    def _ask(self, description, pending):
        answer = QMessageBox.question(
            None, "Vexa wants to click",
            f"Allow Vexa to {description}?\n\nOnly approve if the target is what you expect.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        pending["approved"] = answer == QMessageBox.Yes
        pending["event"].set()


_bridge = None


def initialize_approval():
    """Call once on the QApplication thread before the assistant worker starts."""
    global _bridge
    if QApplication.instance() is None:
        raise RuntimeError("Create QApplication before initializing approvals.")
    if _bridge is None:
        _bridge = _ApprovalBridge()


def confirm_visual_click(x, y):
    if _bridge is None:
        return False
    pending = {"approved": False, "event": threading.Event()}
    _bridge.requested.emit(f"click screen position ({x}, {y})", pending)
    return pending["event"].wait(timeout=60) and pending["approved"]
