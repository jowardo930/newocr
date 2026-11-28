"""Windows system tray integration."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QSignalBlocker, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app import paths
from ui.icons import app_icon

log = logging.getLogger(__name__)


class TrayManager(QObject):
    show_window_requested = Signal()
    capture_requested = Signal()
    open_settings_requested = Signal()
    open_history_requested = Signal()
    ocr_toggle_requested = Signal(bool)
    quit_requested = Signal()

    def __init__(self, hotkey: str, ocr_enabled: bool, parent: QObject | None = None):
        super().__init__(parent)
        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        self._tray = QSystemTrayIcon(app_icon(), self)
        self._menu = QMenu()

        self._open_action = self._menu.addAction("Open QuickOCR")
        self._open_action.triggered.connect(self.show_window_requested.emit)
        self._capture_action = self._menu.addAction(f"Capture text\t{hotkey}")
        self._capture_action.triggered.connect(self.capture_requested.emit)
        self._menu.addSeparator()

        self._enabled_action = self._menu.addAction("Enable OCR")
        self._enabled_action.setCheckable(True)
        self._enabled_action.setChecked(ocr_enabled)
        self._enabled_action.triggered.connect(self.ocr_toggle_requested.emit)

        settings_action = self._menu.addAction("Settings")
        settings_action.triggered.connect(self.open_settings_requested.emit)
        history_action = self._menu.addAction("History")
        history_action.triggered.connect(self.open_history_requested.emit)
        self._menu.addSeparator()
        quit_action = self._menu.addAction("Exit")
        quit_action.triggered.connect(self.quit_requested.emit)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        self.set_ocr_enabled(ocr_enabled)
        self.set_tooltip("Ready")

        if self.available:
            self._tray.show()
        else:
            log.warning("System tray is not available in this session")

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window_requested.emit()

    def set_hotkey(self, hotkey: str) -> None:
        self._capture_action.setText(f"Capture text\t{hotkey}")

    def set_ocr_enabled(self, enabled: bool) -> None:
        with QSignalBlocker(self._enabled_action):
            self._enabled_action.setChecked(enabled)
        icon = app_icon()
        self._tray.setIcon(icon)

    def set_tooltip(self, status: str) -> None:
        self._tray.setToolTip(f"QuickOCR — {status}")

    def notify(
        self,
        title: str,
        message: str,
        level: str = "info",
        duration_ms: int = 4000,
    ) -> None:
        if not self.available:
            return
        icons = {
            "error": QSystemTrayIcon.MessageIcon.Critical,
            "busy": QSystemTrayIcon.MessageIcon.Warning,
            "warn": QSystemTrayIcon.MessageIcon.Warning,
            "success": QSystemTrayIcon.MessageIcon.Information,
            "info": QSystemTrayIcon.MessageIcon.Information,
        }
        self._tray.showMessage(title, message, icons.get(level, icons["info"]), duration_ms)

    def hide(self) -> None:
        self._tray.hide()
