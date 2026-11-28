"""Plain-text clipboard writes with a clear success/failure result.

The clipboard is never cleared before writing: if a write fails, the previous
content stays untouched.  No clipboard content is ever logged.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QClipboard, QGuiApplication

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CopyResult:
    ok: bool
    error: str | None = None


def clipboard() -> QClipboard:
    """Return the application clipboard (requires a QApplication)."""
    return QGuiApplication.clipboard()


def copy_text(text: str, target: QClipboard | None = None) -> CopyResult:
    """Copy ``text`` as plain text; never clear the clipboard on failure."""
    if not text.strip():
        return CopyResult(False, "empty")

    board = target if target is not None else clipboard()
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            # Deliberately no clear(): a failed setText must leave the old
            # clipboard content alone.
            board.setText(text, QClipboard.Mode.Clipboard)
            return CopyResult(True)
        except Exception as exc:  # noqa: BLE001 - clipboard APIs vary by platform
            last_error = exc
            if attempt < 2:
                QCoreApplication.processEvents()

    detail = f"{type(last_error).__name__}: {last_error}" if last_error else "unknown error"
    log.error("Clipboard write failed: %s", detail)
    return CopyResult(False, detail)
