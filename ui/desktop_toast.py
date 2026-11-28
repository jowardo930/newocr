"""Small always-on-top desktop toast for successful/failed operations.

This is deliberately independent of the OCR pipeline.  The widget is hidden
until a message arrives, never takes focus, and is hidden again before a screen
capture so it can never appear in a selection.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel

from .widgets import StatusIndicator


class DesktopToast(QFrame):
    """A tiny transient notification pinned to the bottom-right of a screen."""

    def __init__(self) -> None:
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        super().__init__(None, flags)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setVisible(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)
        self._dot = StatusIndicator("ready")
        self._label = QLabel()
        self._label.setWordWrap(True)
        self._label.setMaximumWidth(320)
        layout.addWidget(self._dot)
        layout.addWidget(self._label, 1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(
        self, message: str, kind: str = "success", duration_ms: int = 2600
    ) -> None:
        """Show ``message`` briefly near the cursor's screen corner."""
        self._label.setText(message)
        self._dot.set_state(kind)
        self.adjustSize()

        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 20, area.bottom() - self.height() - 20)
        self.raise_()
        self.setVisible(True)
        self._timer.start(duration_ms)
