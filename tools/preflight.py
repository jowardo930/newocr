"""Pre-packaging checks for the offline portable build.

Run before PyInstaller:

    .\\.venv\\Scripts\\python.exe tools/preflight.py

The checks are deliberately conservative: they fail the build if a runtime
module imports a network client, if a local model is incomplete, or if logging
could include extracted text.  Only the application's own source is scanned;
third-party libraries are trusted because they are configured for local files.
"""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import paths  # noqa: E402
from app.config import AppSettings  # noqa: E402
from engines.paddle_ocr_engine import REQUIRED_MODELS  # noqa: E402
from tools.download_models import is_complete as ocr_model_complete  # noqa: E402
from tools.download_translation import is_complete as translation_complete  # noqa: E402

RUNTIME_PACKAGES = ("app", "core", "engines", "ui", "workers")
NETWORK_ROOTS = {
    "urllib", "requests", "http", "socket", "httpx", "aiohttp",
    "ftplib", "smtplib", "telnetlib", "xmlrpc",
}
LOG_METHODS = {"debug", "info", "warning", "error", "critical", "exception"}


def _runtime_files() -> list[Path]:
    files = [PROJECT_ROOT / "main.py"]
    for package in RUNTIME_PACKAGES:
        files.extend(sorted((PROJECT_ROOT / package).rglob("*.py")))
    return files


def check_python() -> None:
    if sys.version_info[:2] != (3, 11):
        raise RuntimeError(f"Python 3.11 is required (found {sys.version.split()[0]})")


def check_imports() -> None:
    # Order matters on Windows: paddleocr must initialize Paddle's DLLs before
    # torch is imported, otherwise torch\lib\shm.dll fails with WinError 127.
    # This mirrors the real application's import order.
    required = (
        "PySide6", "mss", "cv2", "numpy", "PIL",
        "paddleocr", "paddle",
        "argostranslate", "stanza", "spacy", "ctranslate2", "onnxruntime", "torch",
    )
    missing = []
    for name in required:
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001 - report any import failure
            missing.append(f"{name} ({type(exc).__name__})")
    if missing:
        raise RuntimeError("Missing runtime imports: " + ", ".join(missing))


def check_models() -> None:
    root = paths.ocr_models_dir()
    missing = [name for name in REQUIRED_MODELS if not ocr_model_complete(root / name)]
    if missing:
        raise RuntimeError("Incomplete OCR models: " + ", ".join(missing))
    if not translation_complete(paths.translation_models_dir()):
        raise RuntimeError("Local ar->en translation package is incomplete")


def check_resources() -> None:
    icon = paths.resources_dir() / "icons" / "quickocr.svg"
    if not icon.is_file():
        raise RuntimeError(f"Missing app icon: {icon}")


def check_privacy_defaults() -> None:
    settings = AppSettings()
    if settings.save_history:
        raise RuntimeError("History must be disabled by default")
    if not settings.copy_to_clipboard:
        raise RuntimeError("Automatic clipboard copy should be enabled by default")


def _module_root(node: ast.AST) -> str:
    if isinstance(node, ast.Import):
        return node.names[0].name.split(".")[0]
    if isinstance(node, ast.ImportFrom):
        return (node.module or "").split(".")[0]
    return ""


def _logs_sensitive(node: ast.Call) -> bool:
    func = node.func
    if not isinstance(func, ast.Attribute) or func.attr not in LOG_METHODS:
        return False
    for argument in list(node.args) + [kw.value for kw in node.keywords]:
        for child in ast.walk(argument):
            if isinstance(child, ast.Attribute) and child.attr in {"text", "clipboard"}:
                return True
    return False


def check_no_network_or_text_logging() -> None:
    violations: list[str] = []
    for path in _runtime_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if _module_root(node) in NETWORK_ROOTS:
                    violations.append(f"{path.name}: network import")
            elif isinstance(node, ast.Call) and _logs_sensitive(node):
                violations.append(f"{path.name}: logging may include text/clipboard")
    if violations:
        raise RuntimeError("; ".join(sorted(set(violations))))


def main() -> int:
    checks = (
        ("Python 3.11", check_python),
        ("Runtime imports", check_imports),
        ("Local models", check_models),
        ("Resources", check_resources),
        ("Privacy defaults", check_privacy_defaults),
        ("No network / text logging", check_no_network_or_text_logging),
    )
    failed = False
    for label, check in checks:
        try:
            check()
            print(f"[OK]   {label}")
        except Exception as exc:  # noqa: BLE001 - preflight must report everything
            failed = True
            print(f"[FAIL] {label}: {exc}")
    if failed:
        print("Preflight failed — fix the issues above before packaging.")
        return 1
    print("Preflight passed: the source tree is ready for an offline build.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
