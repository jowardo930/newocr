"""Icon loading with a programmatic fallback for missing resources."""

from __future__ import annotations

from functools import lru_cache

from PySide6 import QtSvg  # noqa: F401  - registers the SVG image plugin
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPen, QPixmap

from app import paths

_ICON_NAME = "quickocr.svg"


@lru_cache(maxsize=2)
def app_icon() -> QIcon:
    """Return the QuickOCR icon, falling back to a painted icon."""
    path = paths.icons_dir() / _ICON_NAME
    if path.is_file():
        icon = QIcon(str(path))
        if not icon.isNull():
            return icon
    return _painted_icon()


def _painted_icon() -> QIcon:
    pixmap = QPixmap(256, 256)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QBrush(QColor("#101B24")))
    painter.setPen(QPen(QColor("#2DD4BF"), 8))
    painter.drawRoundedRect(QRectF(10, 10, 236, 236), 46, 46)

    pen = QPen(QColor("#2DD4BF"), 10)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    for line in ((64, 104, 104, 64), (152, 64, 192, 104), (192, 152, 152, 192), (104, 192, 64, 152)):
        painter.drawLine(*line)

    painter.setPen(QPen(QColor("#E8EEF4"), 11))
    painter.drawLine(QPoint(82, 108), QPoint(174, 108))
    painter.setPen(QPen(QColor("#9FB0BE"), 11))
    painter.drawLine(QPoint(82, 136), QPoint(150, 136))
    painter.setPen(QPen(QColor("#2DD4BF"), 11))
    painter.drawLine(QPoint(82, 164), QPoint(128, 164))
    painter.end()
    return QIcon(pixmap)
