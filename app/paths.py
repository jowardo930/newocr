"""Filesystem locations used by QuickOCR.

The application is designed to run both from a source checkout and from a
portable folder on a USB drive.  All paths are derived at call time so tests
and the portable launcher can override them with environment variables.

Environment variables
---------------------
QUICKOCR_DATA_DIR
    Override the writable data directory (settings, logs, optional history).
QUICKOCR_MODELS_DIR
    Override the local model directory.
QUICKOCR_PORTABLE
    Set to ``1`` to force portable mode (data lives next to the application).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "QuickOCR"
APP_ID = "QuickOCR.Desktop.1"
APP_VERSION = "0.1.0"
ORG_NAME = "QuickOCR"

_PORTABLE_MARKER = "portable.marker"


def is_frozen() -> bool:
    """Return True when running from a PyInstaller build."""
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """Directory containing the executable (frozen) or the project root (dev)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def bundle_root() -> Path:
    """Directory containing bundled resources.

    PyInstaller one-file builds unpack resources into ``sys._MEIPASS``.
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return app_root()


def resources_dir() -> Path:
    return bundle_root() / "resources"


def icons_dir() -> Path:
    return resources_dir() / "icons"


def models_dir() -> Path:
    override = os.environ.get("QUICKOCR_MODELS_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return app_root() / "models"


def ocr_models_dir() -> Path:
    return models_dir() / "ocr"


def translation_models_dir() -> Path:
    return models_dir() / "translation"


def is_portable() -> bool:
    if os.environ.get("QUICKOCR_PORTABLE") == "1":
        return True
    try:
        return (app_root() / _PORTABLE_MARKER).is_file()
    except OSError:
        return False


def _local_appdata() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if base:
        return Path(base)
    return Path.home() / "AppData" / "Local"


def data_dir() -> Path:
    """Return the writable application data directory and create it."""
    override = os.environ.get("QUICKOCR_DATA_DIR")
    if override:
        path = Path(override).expanduser().resolve()
    elif is_portable():
        path = app_root() / "data"
    else:
        path = _local_appdata() / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return data_dir() / "config.json"


def history_path() -> Path:
    return data_dir() / "history.json"


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_path() -> Path:
    return logs_dir() / "quickocr.log"


def ensure_runtime_dirs() -> None:
    """Create the directories the application expects to exist."""
    for path in (data_dir(), logs_dir(), ocr_models_dir(), translation_models_dir()):
        path.mkdir(parents=True, exist_ok=True)
