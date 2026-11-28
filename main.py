"""QuickOCR executable entry point."""

from __future__ import annotations

import argparse
import logging
import sys
import traceback

from PySide6.QtGui import QGuiApplication, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from app import paths
from app.application import QuickOCRApp
from app.logging_setup import setup_logging

log = logging.getLogger("quickocr")


def _set_app_user_model_id() -> None:
    """Give the process a distinct Windows taskbar identity."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(paths.APP_ID)
    except Exception:  # pragma: no cover - platform specific
        log.debug("Could not set AppUserModelID", exc_info=True)


def _set_dpi_awareness() -> None:
    """Use per-monitor DPI awareness so Qt and mss agree on pixel coordinates."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        # PROCESS_PER_MONITOR_DPI_AWARE_V2
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:  # pragma: no cover - older Windows
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            log.debug("Could not set DPI awareness", exc_info=True)

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )


def _install_exception_hook() -> None:
    def hook(exc_type, exc_value, exc_tb) -> None:
        log.error(
            "Unhandled exception: %s",
            "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
        )
        if QApplication.instance() is not None:
            QMessageBox.critical(
                None,
                "QuickOCR",
                "An unexpected error occurred. Details were written to the QuickOCR log.",
            )
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def _verify_offline() -> int:
    """Check bundled models end to end and write a small report to data/.

    This mode is intended for the offline machine: it uses only local files and
    never starts the GUI.  The report contains pass/fail metadata, not user
    text.
    """
    from PIL import Image, ImageDraw, ImageFont
    import cv2
    import numpy as np

    from app.config import AppSettings
    from core.text_normalizer import normalize_digits
    from engines.paddle_ocr_engine import PaddleOcrEngine, models_available
    from engines.translation_engine import TranslationEngine, translation_available

    report: list[str] = ["QuickOCR offline verification"]
    ok = True

    ocr_root = paths.ocr_models_dir()
    available, missing = models_available(ocr_root)
    report.append(f"OCR models: {'PASS' if available else 'FAIL'} ({', '.join(missing) or 'all present'})")
    ok &= available

    translation_root = paths.translation_models_dir()
    ar_en = translation_available(translation_root)
    report.append(f"Translation package: {'PASS' if ar_en else 'FAIL'}")
    ok &= ar_en

    if available:
        try:
            image = Image.new("RGB", (900, 160), "white")
            draw = ImageDraw.Draw(image)
            try:
                font = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 46)
            except OSError:
                font = ImageFont.load_default()
            draw.text((20, 40), "ID 29801012345678", font=font, fill=(10, 10, 10))
            bgr = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            settings = AppSettings()
            result = PaddleOcrEngine(ocr_root).recognize(
                bgr, settings.preprocessing, settings.ocr_model, settings.min_confidence
            )
            digits = sum(character.isdigit() for character in normalize_digits(result.text))
            passed = digits >= 8
            report.append(f"OCR inference: {'PASS' if passed else 'FAIL'} ({len(result.lines)} line(s), {digits} digit(s))")
            ok &= passed
        except Exception as exc:  # noqa: BLE001 - report, never crash silently
            report.append(f"OCR inference: FAIL ({type(exc).__name__}: {exc})")
            log.error("Offline OCR inference failed", exc_info=True)
            ok = False

    if ar_en:
        try:
            translated = TranslationEngine(translation_root).translate("الاسم: أحمد")
            passed = bool(translated.translated)
            report.append(f"Local translation: {'PASS' if passed else 'FAIL'} ({translated.source})")
            ok &= passed
        except Exception as exc:  # noqa: BLE001
            report.append(f"Local translation: FAIL ({type(exc).__name__}: {exc})")
            log.error("Offline translation check failed", exc_info=True)
            ok = False

    report.append("Overall: " + ("PASS" if ok else "FAIL"))
    destination = paths.data_dir() / "offline_check.txt"
    destination.write_text("\n".join(report) + "\n", encoding="utf-8")
    for line in report:
        print(line)
    log.info("Offline verification wrote %s", destination.name)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="QuickOCR — offline screen OCR and translation")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    parser.add_argument(
        "--verify-offline",
        action="store_true",
        help="check bundled models locally and write data/offline_check.txt, then exit",
    )
    args = parser.parse_args(argv)

    setup_logging(verbose=args.verbose)
    if args.verify_offline:
        return _verify_offline()
    _set_app_user_model_id()
    _set_dpi_awareness()
    _install_exception_hook()

    application = QuickOCRApp(sys.argv)
    return application.run()


if __name__ == "__main__":
    raise SystemExit(main())
