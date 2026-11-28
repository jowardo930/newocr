"""Logging configuration.

QuickOCR never logs recognized text, translations, clipboard contents, or
screenshots.  Logs are intentionally limited to lifecycle and error metadata.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from app import paths

_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"
_CONFIGURING = False
_configured = False


class _TextPrivacyFilter(logging.Filter):
    """Drop low-severity records from libraries that log their text input.

    Argos and Stanza emit the recognized paragraphs/tokens at INFO.  A handler
    filter is used instead of relying only on logger levels, because those
    libraries can be imported (and set their own levels) after this setup runs.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.WARNING:
            return True
        return not any(
            record.name == name or record.name.startswith(name + ".")
            for name in ("argostranslate", "stanza")
        )


def setup_logging(verbose: bool = False) -> None:
    global _configured, _CONFIGURING
    if _configured or _CONFIGURING:
        return
    _CONFIGURING = True

    try:
        root = logging.getLogger()
        root.setLevel(logging.DEBUG if verbose else logging.INFO)

        formatter = logging.Formatter(_FORMAT, datefmt=_DATEFMT)
        privacy_filter = _TextPrivacyFilter()

        try:
            file_handler = RotatingFileHandler(
                paths.log_path(),
                maxBytes=2 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
                delay=True,
            )
            file_handler.setFormatter(formatter)
            file_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
            file_handler.addFilter(privacy_filter)
            root.addHandler(file_handler)
        except OSError:
            # Logging must never prevent the application from starting.
            pass

        if not paths.is_frozen() or verbose:
            stream = logging.StreamHandler(sys.stderr)
            stream.setFormatter(formatter)
            stream.setLevel(logging.DEBUG if verbose else logging.INFO)
            stream.addFilter(privacy_filter)
            root.addHandler(stream)

        # Paddle and Qt are noisy at INFO level in normal operation.
        logging.getLogger("PIL").setLevel(logging.WARNING)
        logging.getLogger("paddle").setLevel(logging.WARNING)
        logging.getLogger("paddleocr").setLevel(logging.WARNING)
        logging.getLogger("argostranslate").setLevel(logging.WARNING)
        logging.getLogger("stanza").setLevel(logging.WARNING)

        _configured = True
        logging.getLogger(__name__).info(
            "Logging initialised (version=%s, frozen=%s)", paths.APP_VERSION, paths.is_frozen()
        )
    finally:
        _CONFIGURING = False
