"""Global hotkeys through the Windows RegisterHotKey API.

The Qt event loop already pumps Windows messages, so a native event filter can
observe ``WM_HOTKEY`` without a second thread.  Registering with ``hWnd=None``
delivers the message to the calling thread's queue.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes
from dataclasses import dataclass

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QWidget

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

ERROR_HOTKEY_ALREADY_REGISTERED = 1409
_HOTKEY_ID = 0x4F51  # "O1"


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
        ("lPrivate", wintypes.DWORD),
    ]


@dataclass(frozen=True)
class HotkeySpec:
    modifiers: int
    virtual_key: int
    description: str

    @property
    def win_modifiers(self) -> int:
        return self.modifiers | MOD_NOREPEAT


_VK_SPECIAL = {
    Qt.Key.Key_Backspace: 0x08,
    Qt.Key.Key_Tab: 0x09,
    Qt.Key.Key_Return: 0x0D,
    Qt.Key.Key_Enter: 0x0D,
    Qt.Key.Key_Shift: 0x10,
    Qt.Key.Key_Control: 0x11,
    Qt.Key.Key_Alt: 0x12,
    Qt.Key.Key_Pause: 0x13,
    Qt.Key.Key_CapsLock: 0x14,
    Qt.Key.Key_Escape: 0x1B,
    Qt.Key.Key_Space: 0x20,
    Qt.Key.Key_PageUp: 0x21,
    Qt.Key.Key_PageDown: 0x22,
    Qt.Key.Key_End: 0x23,
    Qt.Key.Key_Home: 0x24,
    Qt.Key.Key_Left: 0x25,
    Qt.Key.Key_Up: 0x26,
    Qt.Key.Key_Right: 0x27,
    Qt.Key.Key_Down: 0x28,
    Qt.Key.Key_Insert: 0x2D,
    Qt.Key.Key_Delete: 0x2E,
    Qt.Key.Key_Help: 0x2F,
    Qt.Key.Key_NumLock: 0x90,
    Qt.Key.Key_ScrollLock: 0x91,
}


def parse_hotkey(text: str) -> HotkeySpec:
    """Translate a Qt-style shortcut into Windows modifier + virtual key.

    Raises ``ValueError`` with a user-facing message for unusable shortcuts.
    """
    normalized = text.strip().replace("Win+", "Meta+").replace("WIN+", "Meta+")
    sequence = QKeySequence.fromString(normalized, QKeySequence.SequenceFormat.PortableText)
    if sequence.isEmpty():
        raise ValueError(f"'{text}' is not a valid shortcut.")

    combination = sequence[0]
    key = combination.key() if callable(combination.key) else combination.key
    qt_mods = (
        combination.keyboardModifiers()
        if callable(combination.keyboardModifiers)
        else combination.keyboardModifiers
    )

    modifiers = 0
    if qt_mods & Qt.KeyboardModifier.ControlModifier:
        modifiers |= MOD_CONTROL
    if qt_mods & Qt.KeyboardModifier.AltModifier:
        modifiers |= MOD_ALT
    if qt_mods & Qt.KeyboardModifier.ShiftModifier:
        modifiers |= MOD_SHIFT
    if qt_mods & Qt.KeyboardModifier.MetaModifier:
        modifiers |= MOD_WIN

    if not modifiers:
        raise ValueError("Include Ctrl, Alt, Shift or Win in the shortcut.")
    if qt_mods & Qt.KeyboardModifier.KeypadModifier:
        raise ValueError("Keypad-only shortcuts are not supported.")

    virtual_key = _key_to_virtual_key(key)
    if virtual_key is None:
        raise ValueError(f"'{text}' uses a key that cannot be registered globally.")

    description = sequence.toString(QKeySequence.SequenceFormat.NativeText) or text
    return HotkeySpec(modifiers=modifiers, virtual_key=virtual_key, description=description)


def _key_to_virtual_key(key: int) -> int | None:
    if 0x30 <= key <= 0x39 or 0x41 <= key <= 0x5A:  # digits / letters
        return key
    if key in _VK_SPECIAL:
        return _VK_SPECIAL[key]
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
        return 0x70 + (key - Qt.Key.Key_F1)
    if key in (Qt.Key.Key_Comma, Qt.Key.Key_Period, Qt.Key.Key_Slash, Qt.Key.Key_Semicolon,
               Qt.Key.Key_Apostrophe, Qt.Key.Key_BracketLeft, Qt.Key.Key_BracketRight,
               Qt.Key.Key_Backslash, Qt.Key.Key_Minus, Qt.Key.Key_Equal, Qt.Key.Key_QuoteLeft):
        return key
    return None


class HotkeyManager(QAbstractNativeEventFilter, QObject):
    """Registers, unregisters and dispatches one global hotkey."""

    activated = Signal()

    def __init__(self, app: QObject, parent: QObject | None = None) -> None:
        QObject.__init__(self, parent)
        QAbstractNativeEventFilter.__init__(self)
        self._app = app
        self._registered: HotkeySpec | None = None
        self._display_text = ""
        self._windows = sys.platform == "win32"
        self._user32 = ctypes.windll.user32 if self._windows else None

        # WM_HOTKEY must be delivered to a window handle.  Registering with a
        # NULL handle posts to the thread queue, which Qt's Windows dispatcher
        # does not handle reliably.
        self._hidden_window = QWidget(None, Qt.WindowType.Tool)
        self._hidden_window.setAttribute(
            Qt.WidgetAttribute.WA_DontShowOnScreen, True
        )
        self._hwnd = wintypes.HWND(int(self._hidden_window.winId()))

        if self._windows:
            self._user32.RegisterHotKey.argtypes = [
                wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT
            ]
            self._user32.RegisterHotKey.restype = wintypes.BOOL
            self._user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            self._user32.UnregisterHotKey.restype = wintypes.BOOL
        app.installNativeEventFilter(self)

    @property
    def registered(self) -> bool:
        return self._registered is not None

    @property
    def display_text(self) -> str:
        return self._display_text

    def register(self, text: str) -> tuple[bool, str]:
        """Register ``text``, replacing any previous registration.

        Returns ``(success, message)``.  Failures never raise.
        """
        self.unregister()
        if not self._windows:
            return False, "Global hotkeys are only available on Windows."

        try:
            spec = parse_hotkey(text)
        except ValueError as exc:
            return False, str(exc)

        ok = self._user32.RegisterHotKey(
            self._hwnd, _HOTKEY_ID, spec.win_modifiers, spec.virtual_key
        )
        if not ok:
            # GetLastError lives in kernel32, not user32.  ctypes.get_last_error()
            # only works for functions loaded with use_last_error=True, so read
            # the thread's last-error value from kernel32 directly.
            error = int(ctypes.windll.kernel32.GetLastError())
            if error == ERROR_HOTKEY_ALREADY_REGISTERED:
                message = f"'{text}' is already used by another application."
            else:
                message = f"Windows could not register '{text}' (error {error})."
            log.warning("Hotkey registration failed: %s", message)
            return False, message

        self._registered = spec
        self._display_text = text
        log.info("Global hotkey registered: %s", text)
        return True, f"Registered {text}"

    def unregister(self) -> None:
        if self._registered is None:
            return
        if self._windows:
            self._user32.UnregisterHotKey(self._hwnd, _HOTKEY_ID)
        log.info("Global hotkey unregistered: %s", self._display_text)
        self._registered = None
        self._display_text = ""

    def close(self) -> None:
        """Remove the native filter and release the hidden window."""
        self.unregister()
        self._app.removeNativeEventFilter(self)
        if self._hidden_window is not None:
            self._hidden_window.hide()
            self._hidden_window.deleteLater()
            self._hidden_window = None

    def nativeEventFilter(self, event_type, message):  # noqa: N802 - Qt override
        if event_type not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return False, 0
        if not self._registered:
            return False, 0
        # PySide6 passes a shiboken VoidPtr; ``int()`` yields its address.
        # Never raise inside the native callback: a Python exception there
        # destabilises Qt's Windows event loop.
        try:
            address = int(message)
        except (TypeError, ValueError, OverflowError):
            return False, 0
        msg = ctypes.cast(ctypes.c_void_p(address), ctypes.POINTER(MSG)).contents
        if msg.message == WM_HOTKEY and int(msg.wParam) == _HOTKEY_ID:
            self.activated.emit()
            return True, 0
        return False, 0
