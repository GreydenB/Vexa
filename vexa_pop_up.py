"""Floating always-on-top pop-up button for Vexa."""

from __future__ import annotations

import os
from typing import Callable

from PySide6.QtCore import QPoint, QObject, QRectF, QSize, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QWidget


_ICON_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "tray_icon.ico",
)


class VexaPopupWindow(QWidget):
    """Small draggable Windows-icon-sized button for Vexa actions."""

    BUTTON_SIZE = 40
    ICON_SIZE = 24
    TAB_WIDTH = 16
    TAB_HEIGHT = 40
    SCREEN_MARGIN = 18

    def __init__(self, on_command: Callable[[str], None]) -> None:
        super().__init__()
        self._on_command = on_command
        self._press_global_pos: QPoint | None = None
        self._drag_offset = QPoint()
        self._dragging = False
        self._hovered = False
        self._collapsed = False
        self._dock_side = "right"
        self._dock_edge_x = 0
        self._dock_min_y = 0
        self._dock_max_y = 0
        self._pre_dock_x: int | None = None

        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(self.BUTTON_SIZE, self.BUTTON_SIZE)
        self.setCursor(Qt.PointingHandCursor)

        self._icon_pixmap = self._load_icon_pixmap()
        self._move_to_default_position()

    @property
    def is_collapsed(self) -> bool:
        return self._collapsed

    def _load_icon_pixmap(self) -> QPixmap:
        if os.path.isfile(_ICON_PATH):
            icon = QIcon(_ICON_PATH)
            pixmap = icon.pixmap(QSize(self.ICON_SIZE, self.ICON_SIZE))
            if not pixmap.isNull():
                return pixmap
        return QPixmap()

    def _current_screen_area(self):
        app = QApplication.instance()
        if app is None:
            return None
        screen = app.screenAt(self.frameGeometry().center()) or app.primaryScreen()
        if screen is None:
            return None
        return screen.availableGeometry()

    def _move_to_default_position(self) -> None:
        area = self._current_screen_area()
        if area is None:
            return

        x = area.right() - self.width() - self.SCREEN_MARGIN
        y = area.bottom() - self.height() - self.SCREEN_MARGIN
        self.move(x, y)

    def collapse_to_side(self) -> None:
        """Condense the button into a small arrow tab docked on the nearest screen edge."""
        if self._collapsed:
            return

        area = self._current_screen_area()
        if area is None:
            return

        center_x = self.frameGeometry().center().x()
        dist_left = abs(center_x - area.left())
        dist_right = abs(area.right() - center_x)

        self._pre_dock_x = self.x()
        self._dock_side = "left" if dist_left < dist_right else "right"
        self._dock_edge_x = (
            area.left()
            if self._dock_side == "left"
            else area.right() - self.TAB_WIDTH + 1
        )
        self._dock_min_y = area.top()
        self._dock_max_y = max(area.top(), area.bottom() - self.TAB_HEIGHT + 1)

        clamped_y = max(self._dock_min_y, min(self.y(), self._dock_max_y))
        self._collapsed = True
        self._hovered = False
        self.setFixedSize(self.TAB_WIDTH, self.TAB_HEIGHT)
        self.move(self._dock_edge_x, clamped_y)
        self.update()

    def expand_from_side(self) -> None:
        """Restore the full icon button from the docked arrow tab."""
        if not self._collapsed:
            return

        area = self._current_screen_area()
        self._collapsed = False
        self._hovered = False
        self.setFixedSize(self.BUTTON_SIZE, self.BUTTON_SIZE)

        if area is not None:
            if self._pre_dock_x is not None:
                target_x = max(
                    area.left(),
                    min(self._pre_dock_x, area.right() - self.BUTTON_SIZE + 1),
                )
            elif self._dock_side == "left":
                target_x = area.left() + self.SCREEN_MARGIN
            else:
                target_x = area.right() - self.BUTTON_SIZE - self.SCREEN_MARGIN

            max_y = max(area.top(), area.bottom() - self.BUTTON_SIZE + 1)
            target_y = max(area.top(), min(self.y(), max_y))
            self.move(target_x, target_y)

        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.LeftButton:
            global_pos = event.globalPosition().toPoint()
            self._press_global_pos = global_pos
            self._drag_offset = global_pos - self.frameGeometry().topLeft()
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if (event.buttons() & Qt.LeftButton) and self._press_global_pos is not None:
            global_pos = event.globalPosition().toPoint()
            if (
                not self._dragging
                and (global_pos - self._press_global_pos).manhattanLength()
                >= QApplication.startDragDistance()
            ):
                self._dragging = True

            if self._dragging:
                target = global_pos - self._drag_offset
                if self._collapsed:
                    clamped_y = max(self._dock_min_y, min(target.y(), self._dock_max_y))
                    self.move(self._dock_edge_x, clamped_y)
                else:
                    self.move(target)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.LeftButton:
            was_dragging = self._dragging
            self._press_global_pos = None
            self._dragging = False
            if not was_dragging:
                if self._collapsed:
                    self.expand_from_side()
                else:
                    self._on_command("wake")
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt naming
        menu = QMenu(self)
        start_listening_action = menu.addAction("Start listening")
        start_convo_action = menu.addAction("Start conversation")
        screenshot_action = menu.addAction("Take screenshot")
        stop_listening_action = menu.addAction("Stop listening")
        menu.addSeparator()
        toggle_dock_action = menu.addAction(
            "Pop out" if self._collapsed else "Dock to side"
        )
        close_action = menu.addAction("Close window")
        power_down_action = menu.addAction("Power down")

        chosen = menu.exec(event.globalPos())
        if chosen is None:
            return
        if chosen is start_listening_action:
            self._on_command("start_listening")
        elif chosen is start_convo_action:
            self._on_command("start_conversation")
        elif chosen is stop_listening_action:
            self._on_command("stop_listening")
        elif chosen is toggle_dock_action:
            if self._collapsed:
                self.expand_from_side()
            else:
                self.collapse_to_side()
        elif chosen is power_down_action:
            self._on_command("power_down")
        elif chosen is close_action:
            self.hide()
        elif chosen is screenshot_action:
            # Let the menu finish closing before capturing the screen.
            QTimer.singleShot(80, lambda: self._on_command("screenshot"))

    def _paint_collapsed_tab(self, painter: QPainter) -> None:
        bg_color = QColor(42, 46, 56, 235) if self._hovered else QColor(28, 31, 38, 220)
        border_color = QColor(95, 225, 155, 210) if self._hovered else QColor(255, 255, 255, 70)

        w = float(self.width())
        h = float(self.height())
        r = 8.0

        tab_path = QPainterPath()
        if self._dock_side == "right":
            rect = QRectF(1.0, 1.0, w - 1.0, h - 2.0)
            tab_path.moveTo(rect.right(), rect.top())
            tab_path.lineTo(rect.left() + r, rect.top())
            tab_path.quadTo(rect.left(), rect.top(), rect.left(), rect.top() + r)
            tab_path.lineTo(rect.left(), rect.bottom() - r)
            tab_path.quadTo(rect.left(), rect.bottom(), rect.left() + r, rect.bottom())
            tab_path.lineTo(rect.right(), rect.bottom())
            tab_path.closeSubpath()
        else:
            rect = QRectF(0.0, 1.0, w - 1.0, h - 2.0)
            tab_path.moveTo(rect.left(), rect.top())
            tab_path.lineTo(rect.right() - r, rect.top())
            tab_path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + r)
            tab_path.lineTo(rect.right(), rect.bottom() - r)
            tab_path.quadTo(rect.right(), rect.bottom(), rect.right() - r, rect.bottom())
            tab_path.lineTo(rect.left(), rect.bottom())
            tab_path.closeSubpath()

        painter.setBrush(bg_color)
        painter.setPen(QPen(border_color, 1.25))
        painter.drawPath(tab_path)

        # Draw an inward-pointing chevron arrow.
        cx = w * 0.5
        cy = h * 0.5
        arrow_pen = QPen(QColor(235, 240, 245), 1.8)
        arrow_pen.setCapStyle(Qt.RoundCap)
        arrow_pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(arrow_pen)

        dx = 3.0
        dy = 4.5
        arrow_path = QPainterPath()
        if self._dock_side == "right":
            arrow_path.moveTo(cx + dx * 0.5, cy - dy)
            arrow_path.lineTo(cx - dx * 0.8, cy)
            arrow_path.lineTo(cx + dx * 0.5, cy + dy)
        else:
            arrow_path.moveTo(cx - dx * 0.5, cy - dy)
            arrow_path.lineTo(cx + dx * 0.8, cy)
            arrow_path.lineTo(cx - dx * 0.5, cy + dy)
        painter.drawPath(arrow_path)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        if self._collapsed:
            self._paint_collapsed_tab(painter)
            painter.end()
            return

        rect = self.rect().adjusted(2, 2, -2, -2)
        bg_color = QColor(42, 46, 56, 235) if self._hovered else QColor(28, 31, 38, 220)
        border_color = QColor(95, 225, 155, 200) if self._hovered else QColor(255, 255, 255, 55)

        painter.setBrush(bg_color)
        painter.setPen(QPen(border_color, 1.5))
        painter.drawRoundedRect(rect, 11, 11)

        if not self._icon_pixmap.isNull():
            icon_x = (self.width() - self._icon_pixmap.width()) // 2
            icon_y = (self.height() - self._icon_pixmap.height()) // 2
            painter.drawPixmap(icon_x, icon_y, self._icon_pixmap)
        else:
            painter.setPen(QColor(235, 240, 245))
            painter.drawText(self.rect(), Qt.AlignCenter, "V")

        painter.end()


class PopupController(QObject):
    """Marshal pop-up visibility requests onto the Qt GUI thread."""

    show_requested = Signal()
    hide_requested = Signal()

    def __init__(self, on_command: Callable[[str], None]) -> None:
        super().__init__()
        self._window = VexaPopupWindow(on_command)
        self.show_requested.connect(self.show, Qt.QueuedConnection)
        self.hide_requested.connect(self.hide, Qt.QueuedConnection)

    @Slot()
    def show(self) -> None:
        if self._window.is_collapsed:
            self._window.expand_from_side()
        self._window.show()
        self._window.raise_()

    @Slot()
    def hide(self) -> None:
        self._window.hide()


_popup_controller: PopupController | None = None


def initialize_popup(on_command: Callable[[str], None], show_initially: bool = True) -> None:
    """Initialize the floating pop-up button on the QApplication main thread."""
    global _popup_controller

    if QApplication.instance() is None:
        raise RuntimeError("Create QApplication before initializing pop-up.")
    if _popup_controller is None:
        _popup_controller = PopupController(on_command)
    if show_initially:
        _popup_controller.show()


def show_popup() -> None:
    """Show the floating pop-up button from any thread."""
    if _popup_controller is None:
        raise RuntimeError("Call initialize_popup() before using pop-up.")
    _popup_controller.show_requested.emit()


def hide_popup() -> None:
    """Hide the floating pop-up button from any thread."""
    if _popup_controller is None:
        raise RuntimeError("Call initialize_popup() before using pop-up.")
    _popup_controller.hide_requested.emit()
