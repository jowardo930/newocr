from __future__ import annotations

import pytest
from PySide6.QtCore import QRect

from core.screen_capture import CaptureError, ScreenCapture


def test_empty_selection_is_rejected(qtbot) -> None:
    capture = ScreenCapture()
    with pytest.raises(CaptureError):
        capture.grab(QRect())


def test_selection_outside_desktop_is_rejected(qtbot) -> None:
    capture = ScreenCapture()
    far_away = QRect(100000, 100000, 100, 100)
    with pytest.raises(CaptureError):
        capture.grab(far_away)


def test_logical_to_physical_mapping_is_sane(qtbot) -> None:
    layout = ScreenCapture().layout
    assert layout.screens
    mapped = layout.point_to_physical(layout.screens[0].geometry().center())
    assert mapped.x() != 0 or mapped.y() != 0
