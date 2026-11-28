"""Single place where success/error notifications are decided and emitted."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from app.config import SettingsStore

from .tray_manager import TrayManager


class NotificationCenter(QObject):
    toast_requested = Signal(str, str)

    def __init__(self, store: SettingsStore, tray: TrayManager | None, parent: QObject | None = None):
        super().__init__(parent)
        self._store = store
        self._tray = tray

    def success(self, message: str, title: str = "QuickOCR") -> None:
        settings = self._store.settings.notifications
        if not settings.enabled or not settings.on_success:
            return
        self._emit(title, message, "success")

    def error(self, message: str, title: str = "QuickOCR") -> None:
        settings = self._store.settings.notifications
        if not settings.enabled or not settings.on_error:
            return
        self._emit(title, message, "error")

    def info(self, message: str, title: str = "QuickOCR", level: str = "info") -> None:
        if not self._store.settings.notifications.enabled:
            return
        self._emit(title, message, level)

    def _emit(self, title: str, message: str, level: str) -> None:
        if self._tray is not None:
            self._tray.notify(title, message, level)
        self.toast_requested.emit(message, level)
        if self._store.settings.notifications.sound:
            QApplication.beep()
