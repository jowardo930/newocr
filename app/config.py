"""Typed, validated application settings with atomic JSON persistence.

Settings deliberately contain no OCR output.  The file is small, human
readable, and safe to copy between machines in portable mode.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from app import paths

log = logging.getLogger(__name__)

OCR_MODEL_CHOICES = ("auto", "arabic_english", "english")
PREPROCESSING_MODES = ("auto", "off", "custom")
THRESHOLD_MODES = ("auto", "always", "never")
THEMES = ("dark", "light")


@dataclass
class PreprocessingSettings:
    """Controls the OpenCV preprocessing pipeline used before OCR."""

    mode: str = "auto"
    upscale_small_text: bool = True
    deskew: bool = True
    enhance_contrast: bool = True
    denoise: bool = True
    sharpen: bool = True
    adaptive_threshold: str = "auto"


@dataclass
class NotificationSettings:
    enabled: bool = True
    on_success: bool = True
    on_error: bool = True
    sound: bool = False


@dataclass
class AppSettings:
    schema_version: int = 1

    # Input / processing
    hotkey: str = "Ctrl+Shift+O"
    ocr_enabled: bool = True
    copy_to_clipboard: bool = True
    translate_arabic: bool = True
    normalize_digits: bool = True
    ocr_model: str = "auto"
    min_confidence: float = 0.30

    # Privacy
    save_history: bool = False
    max_history_items: int = 100

    # Startup / appearance
    start_minimized: bool = False
    theme: str = "dark"

    preprocessing: PreprocessingSettings = field(default_factory=PreprocessingSettings)
    notifications: NotificationSettings = field(default_factory=NotificationSettings)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Any) -> "AppSettings":
        """Build settings from untrusted JSON, falling back per-field."""
        defaults = cls()
        if not isinstance(raw, dict):
            return defaults

        def pick(name: str, default: Any) -> Any:
            return raw.get(name, default)

        preprocessing = _coerce_preprocessing(pick("preprocessing", {}))
        notifications = _coerce_notifications(pick("notifications", {}))

        return cls(
            schema_version=_as_int(pick("schema_version", 1), 1, 1, 1000),
            hotkey=_as_hotkey(pick("hotkey", defaults.hotkey)),
            ocr_enabled=_as_bool(pick("ocr_enabled", defaults.ocr_enabled), defaults.ocr_enabled),
            copy_to_clipboard=_as_bool(
                pick("copy_to_clipboard", defaults.copy_to_clipboard),
                defaults.copy_to_clipboard,
            ),
            translate_arabic=_as_bool(
                pick("translate_arabic", defaults.translate_arabic),
                defaults.translate_arabic,
            ),
            normalize_digits=_as_bool(
                pick("normalize_digits", defaults.normalize_digits),
                defaults.normalize_digits,
            ),
            ocr_model=_as_choice(
                pick("ocr_model", defaults.ocr_model), OCR_MODEL_CHOICES, defaults.ocr_model
            ),
            min_confidence=_as_float(
                pick("min_confidence", defaults.min_confidence),
                defaults.min_confidence,
                0.0,
                1.0,
            ),
            save_history=_as_bool(
                pick("save_history", defaults.save_history), defaults.save_history
            ),
            max_history_items=_as_int(
                pick("max_history_items", defaults.max_history_items),
                defaults.max_history_items,
                1,
                10000,
            ),
            start_minimized=_as_bool(
                pick("start_minimized", defaults.start_minimized), defaults.start_minimized
            ),
            theme=_as_choice(pick("theme", defaults.theme), THEMES, defaults.theme),
            preprocessing=preprocessing,
            notifications=notifications,
        )

    def copy(self) -> "AppSettings":
        return replace(self)


def _coerce_preprocessing(raw: Any) -> PreprocessingSettings:
    defaults = PreprocessingSettings()
    if not isinstance(raw, dict):
        return defaults
    return PreprocessingSettings(
        mode=_as_choice(raw.get("mode"), PREPROCESSING_MODES, defaults.mode),
        upscale_small_text=_as_bool(
            raw.get("upscale_small_text"), defaults.upscale_small_text
        ),
        deskew=_as_bool(raw.get("deskew"), defaults.deskew),
        enhance_contrast=_as_bool(raw.get("enhance_contrast"), defaults.enhance_contrast),
        denoise=_as_bool(raw.get("denoise"), defaults.denoise),
        sharpen=_as_bool(raw.get("sharpen"), defaults.sharpen),
        adaptive_threshold=_as_choice(
            raw.get("adaptive_threshold"), THRESHOLD_MODES, defaults.adaptive_threshold
        ),
    )


def _coerce_notifications(raw: Any) -> NotificationSettings:
    defaults = NotificationSettings()
    if not isinstance(raw, dict):
        return defaults
    return NotificationSettings(
        enabled=_as_bool(raw.get("enabled"), defaults.enabled),
        on_success=_as_bool(raw.get("on_success"), defaults.on_success),
        on_error=_as_bool(raw.get("on_error"), defaults.on_error),
        sound=_as_bool(raw.get("sound"), defaults.sound),
    )


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    return default


def _as_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(minimum, min(maximum, value))


def _as_float(value: Any, default: float, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return max(minimum, min(maximum, float(value)))


def _as_choice(value: Any, choices: tuple[str, ...], default: str) -> str:
    return value if isinstance(value, str) and value in choices else default


def _as_hotkey(value: Any) -> str:
    if not isinstance(value, str):
        return AppSettings.hotkey
    value = value.strip()
    if not value or len(value) > 80:
        return AppSettings.hotkey
    return value


class SettingsStore(QObject):
    """Loads/saves :class:`AppSettings` and notifies listeners on change."""

    changed = Signal(object)

    def __init__(self, path: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._path = Path(path) if path else paths.config_path()
        self._lock = threading.RLock()
        self._settings = AppSettings()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def settings(self) -> AppSettings:
        with self._lock:
            return self._settings

    def load(self) -> AppSettings:
        with self._lock:
            if not self._path.exists():
                self._settings = AppSettings()
                return self._settings

            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                log.warning("Settings file could not be read (%s); using defaults", type(exc).__name__)
                self._quarantine_corrupt_file()
                self._settings = AppSettings()
                return self._settings

            if not isinstance(raw, dict):
                log.warning("Settings file has an unexpected structure; using defaults")
                self._quarantine_corrupt_file()
                self._settings = AppSettings()
                return self._settings

            self._settings = AppSettings.from_dict(raw)
            return self._settings

    def save(self, settings: AppSettings | None = None) -> None:
        with self._lock:
            if settings is not None:
                self._settings = settings
            payload = json.dumps(
                self._settings.to_dict(), indent=2, ensure_ascii=False, sort_keys=True
            )
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_name: str | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    "w",
                    encoding="utf-8",
                    dir=self._path.parent,
                    prefix=".config-",
                    suffix=".tmp",
                    delete=False,
                    newline="\n",
                ) as handle:
                    tmp_name = handle.name
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_name, self._path)
                tmp_name = None
            finally:
                if tmp_name:
                    try:
                        os.unlink(tmp_name)
                    except OSError:
                        pass

    def set(self, settings: AppSettings) -> AppSettings:
        """Persist ``settings`` and emit :attr:`changed`."""
        self.save(settings)
        self.changed.emit(self._settings)
        return self._settings

    def update(self, **changes: Any) -> AppSettings:
        """Apply top-level changes, persist, and notify listeners."""
        with self._lock:
            updated = replace(self._settings, **changes)
        return self.set(updated)

    def reset(self) -> AppSettings:
        return self.set(AppSettings())

    def _quarantine_corrupt_file(self) -> None:
        try:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            target = self._path.with_name(f"{self._path.name}.corrupt-{stamp}")
            self._path.replace(target)
            log.warning("Corrupt settings preserved as %s", target.name)
        except OSError:
            pass


def field_names(cls: type = AppSettings) -> tuple[str, ...]:
    return tuple(item.name for item in fields(cls))
