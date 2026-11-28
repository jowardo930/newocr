"""Build a portable, offline-ready QuickOCR folder with PyInstaller.

Usage (from the project root)::

    .\\.venv\\Scripts\\python.exe tools/build_portable.py

Output::

    dist/QuickOCR/QuickOCR.exe
    dist/QuickOCR/models/...          (OCR + translation models, external)
    dist/QuickOCR/portable.marker     (keeps settings/data beside the exe)
    dist/QuickOCR/data/               (created on first run)

Nothing in this script is needed at runtime.  Copy the whole ``dist/QuickOCR``
folder to the offline machine; do not split the executable from ``models``.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DIST_ROOT = PROJECT_ROOT / "dist"
OUTPUT = DIST_ROOT / "QuickOCR"
BUILD_ROOT = PROJECT_ROOT / "build"


def make_icon() -> Path:
    """Create a Windows .ico from the same design as the Qt fallback icon."""
    from PIL import Image, ImageDraw

    icon = PROJECT_ROOT / "resources" / "icons" / "quickocr.ico"
    if icon.is_file():
        return icon
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (10, 10, 246, 246), radius=46, fill="#101B24", outline="#2DD4BF", width=8
    )
    for coords in ((64, 104, 104, 64), (152, 64, 192, 104), (192, 152, 152, 192), (104, 192, 64, 152)):
        draw.line(coords, fill="#2DD4BF", width=10)
    draw.line((82, 108, 174, 108), fill="#E8EEF4", width=11)
    draw.line((82, 136, 150, 136), fill="#9FB0BE", width=11)
    draw.line((82, 164, 128, 164), fill="#2DD4BF", width=11)
    image.save(
        icon,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    return icon


def run_preflight() -> None:
    from tools.preflight import main as preflight_main

    if preflight_main() != 0:
        raise RuntimeError("Preflight failed; no build was started")


def clean() -> None:
    for path in (BUILD_ROOT, OUTPUT):
        if path.exists():
            print(f"[clean]  {path.relative_to(PROJECT_ROOT)}")
            shutil.rmtree(path)


def run_pyinstaller(console: bool, clean_cache: bool = True) -> None:
    env = os.environ.copy()
    env["QUICKOCR_BUILD_CONSOLE"] = "1" if console else "0"
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm"]
    if clean_cache:
        command.append("--clean")
    command.extend(
        [
            "--distpath", str(DIST_ROOT),
            "--workpath", str(BUILD_ROOT),
            str(PROJECT_ROOT / "QuickOCR.spec"),
        ]
    )
    print("[build]  PyInstaller onedir folder", flush=True)
    subprocess.run(command, cwd=PROJECT_ROOT, env=env, check=True)


def stage_portable_files() -> None:
    shutil.copytree(PROJECT_ROOT / "models", OUTPUT / "models", dirs_exist_ok=True)
    (OUTPUT / "portable.marker").write_text(
        "QuickOCR portable build — settings and history live in .\\data\n",
        encoding="utf-8",
    )
    (OUTPUT / "data").mkdir(exist_ok=True)
    (OUTPUT / "README-PORTABLE.txt").write_text(
        "QuickOCR (portable, offline)\n"
        "===========================\n\n"
        "Run QuickOCR.exe. Press Ctrl+Shift+O (or use the tray icon), drag over\n"
        "the text you want, and the result is copied to the clipboard.\n\n"
        "Everything needed is in this folder. Keep QuickOCR.exe, _internal/ and\n"
        "models/ together. Settings, logs and optional text-only history are\n"
        "written to data/ beside the executable. History is off by default.\n\n"
        "No internet connection is required or used.\n",
        encoding="utf-8",
    )


def verify_output() -> None:
    exe = OUTPUT / "QuickOCR.exe"
    if not exe.is_file():
        raise RuntimeError(f"Executable missing: {exe}")
    required = (
        OUTPUT / "_internal" / "resources" / "icons" / "quickocr.svg",
        OUTPUT / "models" / "ocr" / "PP-OCRv5_mobile_det" / "inference.json",
        OUTPUT / "models" / "ocr" / "arabic_PP-OCRv5_mobile_rec" / "inference.json",
        OUTPUT / "models" / "ocr" / "en_PP-OCRv5_mobile_rec" / "inference.json",
        OUTPUT / "models" / "translation" / "packages" / "ar_en" / "model" / "model.bin",
        OUTPUT / "portable.marker",
    )
    missing = [str(path.relative_to(OUTPUT)) for path in required if not path.is_file()]
    if missing:
        raise RuntimeError("Portable folder is missing: " + ", ".join(missing))
    total = sum(path.stat().st_size for path in OUTPUT.rglob("*") if path.is_file())
    print(f"[ready]  {OUTPUT.relative_to(PROJECT_ROOT)} ({total / 1e9:.2f} GB)")
    print("[next]   Run: .\\dist\\QuickOCR\\QuickOCR.exe")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--console", action="store_true", help="keep a console window for debugging"
    )
    parser.add_argument("--skip-preflight", action="store_true")
    parser.add_argument(
        "--no-clean", action="store_true", help="reuse the previous analysis cache"
    )
    args = parser.parse_args(argv)

    try:
        make_icon()
        if not args.skip_preflight:
            run_preflight()
        if not args.no_clean:
            clean()
        run_pyinstaller(args.console, clean_cache=not args.no_clean)
        stage_portable_files()
        verify_output()
    except Exception as exc:  # noqa: BLE001 - build tool should fail clearly
        print(f"[FAILED] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
