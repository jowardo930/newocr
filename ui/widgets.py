"""Small reusable UI pieces used by the dashboard and settings pages."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.theme import DARK

_STATE_COLORS = {
    "ready": DARK["success"],
    "ok": DARK["success"],
    "busy": DARK["warning"],
    "idle": DARK["muted"],
    "error": DARK["danger"],
    "off": DARK["muted"],
}


class Card(QFrame):
    """A rounded panel with an optional heading."""

    def __init__(self, title: str | None = None, subtitle: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        if title:
            heading = QLabel(title)
            heading.setObjectName("SectionTitle")
            layout.addWidget(heading)
        if subtitle:
            note = QLabel(subtitle)
            note.setObjectName("Muted")
            note.setWordWrap(True)
            layout.addWidget(note)
        self.body = layout

    def add(self, widget: QWidget | QHBoxLayout | QVBoxLayout, stretch: int = 0) -> None:
        if isinstance(widget, (QHBoxLayout, QVBoxLayout)):
            self.body.addLayout(widget)
        else:
            self.body.addWidget(widget, stretch)


class StatusIndicator(QWidget):
    """A small coloured status dot."""

    def __init__(self, state: str = "idle", parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self.setToolTip(state)
        self._state = state
        self._color = QColor(_STATE_COLORS.get(state, DARK["muted"]))

    def state(self) -> str:
        return self._state

    def set_state(self, state: str) -> None:
        self._state = state
        self._color = QColor(_STATE_COLORS.get(state, DARK["muted"]))
        self.setToolTip(state)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(1, 1, 10, 10)


class InfoCard(Card):
    """Dashboard tile: title, dot, primary value and secondary caption."""

    def __init__(self, title: str, value: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent=parent)
        header = QHBoxLayout()
        header.setSpacing(8)
        self.dot = StatusIndicator("idle")
        caption = QLabel(title)
        caption.setObjectName("CardTitle")
        header.addWidget(self.dot)
        header.addWidget(caption)
        header.addStretch(1)
        self.body.addLayout(header)

        self.value_label = QLabel(value)
        self.value_label.setObjectName("CardValue")
        self.body.addWidget(self.value_label)

        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("Muted")
        self.subtitle_label.setWordWrap(True)
        self.body.addWidget(self.subtitle_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)

    def set_subtitle(self, subtitle: str) -> None:
        self.subtitle_label.setText(subtitle)

    def set_state(self, state: str) -> None:
        self.dot.set_state(state)


class NavButton(QPushButton):
    """Sidebar navigation entry."""

    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setObjectName("NavButton")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class Toast(QFrame):
    """Short-lived in-app notification anchored to the parent's corner."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setVisible(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)
        self._dot = StatusIndicator("ready")
        self._label = QLabel()
        self._label.setWordWrap(True)
        layout.addWidget(self._dot)
        layout.addWidget(self._label, 1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, message: str, kind: str = "info", duration_ms: int = 3500) -> None:
        self._label.setText(message)
        self._dot.set_state(kind)
        self.adjustSize()
        self.reposition()
        self.raise_()
        self.setVisible(True)
        self._timer.start(duration_ms)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        x = max(12, parent.width() - self.width() - 24)
        y = max(12, parent.height() - self.height() - 24)
        self.move(x, y)
