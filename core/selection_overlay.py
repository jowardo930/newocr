"""Transparent drag-to-select overlay covering every monitor."""

from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

log = logging.getLogger(__name__)

_DIM = QColor(8, 14, 20, 150)
_BORDER = QColor(255, 255, 255, 235)
_ACCENT = QColor(45, 212, 191, 255)


class _OverlayWindow(QWidget):
    def __init__(self, controller: "SelectionOverlay", geometry: QRect):
        super().__init__()
        self._controller = controller
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setGeometry(geometry)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._controller.paint_overlay(self, painter)


class SelectionOverlay(QObject):
    """Manages overlay windows, drag state and global input events."""

    region_selected = Signal(QRect)
    invalid_selection = Signal()
    cancelled = Signal()

    def __init__(self, app: QApplication, parent: QObject | None = None):
        super().__init__(parent)
        self._app = app
        self._windows: list[_OverlayWindow] = []
        self._active = False
        self._dragging = False
        self._origin: QPoint | None = None
        self._current: QPoint | None = None
        self._last_hint: QPoint | None = None

    @property
    def is_active(self) -> bool:
        return self._active

    def start(self) -> bool:
        """Show the overlay.  Returns False if it was already visible."""
        if self._active:
            log.debug("Selection overlay already active")
            return False

        self._active = True
        self._dragging = False
        self._origin = None
        self._current = None
        self._last_hint = None

        for screen in QGuiApplication.screens():
            window = _OverlayWindow(self, screen.geometry())
            self._windows.append(window)
            window.show()
            window.raise_()

        if self._windows:
            self._windows[0].activateWindow()
            self._windows[0].setFocus()

        QGuiApplication.setOverrideCursor(Qt.CursorShape.CrossCursor)
        self._app.installEventFilter(self)
        log.info("Selection overlay shown across %d monitor(s)", len(self._windows))
        return True

    def stop(self) -> None:
        if not self._active:
            return
        self._active = False
        self._dragging = False
        self._app.removeEventFilter(self)
        QGuiApplication.restoreOverrideCursor()
        for window in self._windows:
            window.hide()
            window.deleteLater()
        self._windows.clear()
        self._origin = None
        self._current = None

    def cancel(self) -> None:
        if not self._active:
            return
        self.stop()
        self.cancelled.emit()

    def _selection(self) -> QRect:
        if self._origin is None:
            return QRect()
        end = self._current or self._origin
        return QRect(self._origin, end).normalized()

    def _refresh(self) -> None:
        for window in self._windows:
            window.update()

    def paint_overlay(self, window: QWidget, painter: QPainter) -> None:
        window_geometry = window.geometry()
        selection_global = self._selection()
        local = QRect()
        if not selection_global.isEmpty():
            local = selection_global.intersected(window_geometry).translated(
                -window_geometry.left(), -window_geometry.top()
            )

        if local.isEmpty():
            painter.fillRect(window.rect(), _DIM)
            self._paint_hint(painter, window.rect())
            return

        width, height = window.width(), window.height()
        left, top, right, bottom = local.left(), local.top(), local.right(), local.bottom()
        painter.fillRect(QRect(0, 0, width, max(0, top)), _DIM)
        painter.fillRect(QRect(0, bottom + 1, width, max(0, height - bottom - 1)), _DIM)
        painter.fillRect(QRect(0, top, max(0, left), max(0, bottom - top + 1)), _DIM)
        painter.fillRect(
            QRect(right + 1, top, max(0, width - right - 1), max(0, bottom - top + 1)), _DIM
        )

        painter.setPen(QPen(_BORDER, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(local.adjusted(0, 0, -1, -1))

        corner = 14
        painter.setPen(QPen(_ACCENT, 3))
        for x, dx in ((local.left(), 1), (local.right() - 1, -1)):
            for y, dy in ((local.top(), 1), (local.bottom() - 1, -1)):
                painter.drawLine(x, y, x + corner * dx, y)
                painter.drawLine(x, y, x, y + corner * dy)

        selection = selection_global
        label = f"{selection.width()} × {selection.height()} px"
        metrics = QFontMetrics(painter.font())
        label_width = metrics.horizontalAdvance(label) + 20
        label_height = metrics.height() + 12
        x = min(max(6, local.right() - label_width + 1), width - label_width - 6)
        y = local.bottom() + 8
        if y + label_height > height:
            y = local.top() - label_height - 8
        y = max(6, y)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 18, 25, 235))
        painter.drawRoundedRect(QRect(x, y, label_width, label_height), 6, 6)
        painter.setPen(_BORDER)
        painter.drawText(QRect(x, y, label_width, label_height), Qt.AlignmentFlag.AlignCenter, label)

    def _paint_hint(self, painter: QPainter, rect: QRect) -> None:
        text = "Drag to select text  ·  Esc to cancel"
        metrics = QFontMetrics(painter.font())
        width = metrics.horizontalAdvance(text) + 28
        height = metrics.height() + 16
        x = (rect.width() - width) // 2
        y = max(18, rect.top() + 28)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 18, 25, 215))
        painter.drawRoundedRect(QRect(x, y, width, height), 8, 8)
        painter.setPen(_BORDER)
        painter.drawText(QRect(x, y, width, height), Qt.AlignmentFlag.AlignCenter, text)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if not self._active:
            return False

        event_type = event.type()
        if event_type == QEvent.Type.MouseButtonPress:
            mouse = self._as_mouse(event)
            if mouse is not None and mouse.button() == Qt.MouseButton.LeftButton:
                self._origin = self._global_position(mouse)
                self._current = self._origin
                self._dragging = True
                self._refresh()
                return True
            return False

        if event_type == QEvent.Type.MouseMove:
            mouse = self._as_mouse(event)
            if mouse is None:
                return False
            point = self._global_position(mouse)
            self._last_hint = point
            if self._dragging:
                self._current = point
                self._refresh()
            return True

        if event_type == QEvent.Type.MouseButtonRelease:
            mouse = self._as_mouse(event)
            if mouse is None or mouse.button() != Qt.MouseButton.LeftButton:
                return False
            if not self._dragging:
                return True
            self._current = self._global_position(mouse)
            self._dragging = False
            self._finish()
            return True

        if event_type == QEvent.Type.KeyPress:
            key_event = event
            if key_event.key() == Qt.Key.Key_Escape:
                self.cancel()
            return True

        return False

    @staticmethod
    def _as_mouse(event: QEvent) -> QMouseEvent | None:
        return event if isinstance(event, QMouseEvent) else None

    @staticmethod
    def _global_position(event: QMouseEvent) -> QPoint:
        try:
            return event.globalPosition().toPoint()
        except AttributeError:  # pragma: no cover - Qt5 compatibility
            return event.globalPos()

    def _finish(self) -> None:
        selection = self._selection()
        was_dragging = self._origin is not None
        self.stop()
        if not was_dragging:
            return
        if selection.width() < 4 or selection.height() < 4:
            self.invalid_selection.emit()
            return
        self.region_selected.emit(selection)
