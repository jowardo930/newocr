"""Screen capture with logical-to-physical coordinate mapping.

Qt reports geometry in logical pixels (DPI-scaled); ``mss`` works in physical
pixels.  :class:`ScreenLayout` translates between the two, per monitor, so a
selection spanning monitors with different scaling factors is captured
correctly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import mss
import numpy as np
from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QGuiApplication

log = logging.getLogger(__name__)


class CaptureError(RuntimeError):
    """Raised when a region cannot be captured."""


@dataclass
class _ScreenPair:
    screen: object
    geometry: QRect
    ratio: float
    physical: dict


class ScreenLayout:
    """Maps Qt logical coordinates onto ``mss`` physical monitor rectangles."""

    def __init__(self) -> None:
        self.screens = list(QGuiApplication.screens())
        with mss.MSS() as sct:
            monitors = [dict(m) for m in sct.monitors[1:]]
        self._pairs: list[_ScreenPair] = []
        for index, screen in enumerate(self.screens):
            if not monitors:
                break
            monitor = monitors[index] if index < len(monitors) else monitors[0]
            geometry = screen.geometry()
            self._pairs.append(
                _ScreenPair(
                    screen=screen,
                    geometry=QRect(geometry),
                    ratio=float(screen.devicePixelRatio() or 1.0),
                    physical=monitor,
                )
            )

    @staticmethod
    def virtual_geometry() -> QRect:
        """Union of all Qt screen geometries, in logical pixels."""
        screens = QGuiApplication.screens()
        if not screens:
            return QRect()
        result = QRect(screens[0].geometry())
        for screen in screens[1:]:
            result = result.united(screen.geometry())
        return result

    def point_to_physical(self, point: QPoint) -> QPoint:
        pair = self._pair_for(point)
        if pair is None:
            return QPoint(point)
        return QPoint(
            int(round(pair.physical["left"] + (point.x() - pair.geometry.left()) * pair.ratio)),
            int(round(pair.physical["top"] + (point.y() - pair.geometry.top()) * pair.ratio)),
        )

    def rect_to_physical(self, rect: QRect) -> QRect:
        """Convert a logical rectangle, clipping it at monitor boundaries."""
        rect = QRect(rect).normalized()
        if rect.isEmpty():
            return QRect()

        parts: list[QRect] = []
        for pair in self._pairs:
            intersection = pair.geometry.intersected(rect)
            if intersection.isEmpty():
                continue
            parts.append(
                QRect(
                    int(round(pair.physical["left"] + (intersection.left() - pair.geometry.left()) * pair.ratio)),
                    int(round(pair.physical["top"] + (intersection.top() - pair.geometry.top()) * pair.ratio)),
                    int(round(intersection.width() * pair.ratio)),
                    int(round(intersection.height() * pair.ratio)),
                )
            )

        if not parts:
            # Selection outside every screen: fall back to the nearest screen.
            top_left = self.point_to_physical(rect.topLeft())
            bottom_right = self.point_to_physical(QPoint(rect.right(), rect.bottom()))
            return QRect(top_left, bottom_right).normalized()

        result = parts[0]
        for part in parts[1:]:
            result = result.united(part)
        return result

    def _pair_for(self, point: QPoint) -> _ScreenPair | None:
        for pair in self._pairs:
            if pair.geometry.contains(point):
                return pair
        return self._pairs[0] if self._pairs else None


class ScreenCapture:
    """Captures a logical desktop rectangle as a NumPy BGR image."""

    def __init__(self) -> None:
        self.layout = ScreenLayout()

    @staticmethod
    def validate(rect: QRect) -> None:
        if rect.isNull() or not rect.isValid() or rect.width() < 2 or rect.height() < 2:
            raise CaptureError("The selected area is empty or too small.")
        desktop = ScreenLayout.virtual_geometry()
        if not desktop.intersects(rect):
            raise CaptureError("The selected area is outside all monitors.")

    def grab(self, logical_rect: QRect) -> np.ndarray:
        """Return an ``H×W×3`` uint8 BGR array for ``logical_rect``."""
        self.validate(logical_rect)
        physical = self.layout.rect_to_physical(logical_rect)
        if physical.width() < 1 or physical.height() < 1:
            raise CaptureError("Could not map the selection to a physical monitor.")

        monitor = {
            "left": physical.left(),
            "top": physical.top(),
            "width": physical.width(),
            "height": physical.height(),
        }
        try:
            with mss.MSS() as sct:
                shot = sct.grab(monitor)
        except Exception as exc:  # mss.ScreenShotError and platform errors
            raise CaptureError(f"Screen capture failed: {type(exc).__name__}") from exc

        try:
            bgra = np.frombuffer(shot.raw, dtype=np.uint8).reshape(
                shot.height, shot.width, 4
            )
            import cv2

            bgr = cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR)
        except Exception as exc:  # pragma: no cover - defensive
            raise CaptureError("Captured image could not be decoded.") from exc

        log.debug("Captured %dx%d physical pixels", bgr.shape[1], bgr.shape[0])
        return np.ascontiguousarray(bgr)
