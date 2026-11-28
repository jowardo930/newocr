from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.selection_overlay import SelectionOverlay


def test_drag_emits_selection_rectangle(qtbot) -> None:
    overlay = SelectionOverlay(QApplication.instance())
    try:
        with qtbot.waitSignal(overlay.region_selected, timeout=3000) as blocker:
            assert overlay.start() is True
            window = overlay._windows[0]
            QTest.mouseMove(window, QPoint(40, 40))
            QTest.mousePress(window, Qt.MouseButton.LeftButton, pos=QPoint(40, 40))
            QTest.mouseMove(window, QPoint(180, 120))
            QTest.mouseRelease(window, Qt.MouseButton.LeftButton, pos=QPoint(180, 120))

        rect = blocker.args[0]
        assert rect.width() >= 139
        assert rect.height() >= 79
        assert overlay.is_active is False
    finally:
        overlay.stop()


def test_escape_cancels_selection(qtbot) -> None:
    overlay = SelectionOverlay(QApplication.instance())
    try:
        with qtbot.waitSignal(overlay.cancelled, timeout=3000):
            overlay.start()
            QTest.keyClick(overlay._windows[0], Qt.Key.Key_Escape)
        assert overlay.is_active is False
    finally:
        overlay.stop()


def test_tiny_drag_is_rejected(qtbot) -> None:
    overlay = SelectionOverlay(QApplication.instance())
    try:
        with qtbot.waitSignal(overlay.invalid_selection, timeout=3000):
            overlay.start()
            window = overlay._windows[0]
            QTest.mousePress(window, Qt.MouseButton.LeftButton, pos=QPoint(60, 60))
            QTest.mouseRelease(window, Qt.MouseButton.LeftButton, pos=QPoint(61, 61))
    finally:
        overlay.stop()
