# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec for QuickOCR.

Code, the Python runtime and resources live in ``_internal``.  Local models are
copied next to ``QuickOCR.exe`` by tools/build_portable.py so the portable
folder stays easy to inspect and verify offline.
"""

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

ROOT = Path(SPECPATH)  # noqa: F821 - provided by PyInstaller
CONSOLE = os.environ.get("QUICKOCR_BUILD_CONSOLE", "0") == "1"

datas = [(str(ROOT / "resources"), "resources")]
for package in ("paddleocr", "paddlex", "argostranslate", "stanza", "onnxruntime"):
    datas.extend(collect_data_files(package, include_py_files=False))

# PaddleOCR 3.x asks PaddleX for the "ocr"/"ocr-core" extra at pipeline
# creation time.  PaddleX validates that extra with importlib.metadata, and
# PyInstaller omits most .dist-info folders by default.  Copy the metadata for
# the small "ocr-core" set so the check sees the dependencies we bundled.
for package in (
    "imagesize", "opencv-contrib-python", "pyclipper", "pypdfium2",
    "python-bidi", "shapely",
):
    try:
        datas.extend(copy_metadata(package))
    except Exception:
        pass

binaries = list(collect_dynamic_libs("paddle"))
paddle_libs = ROOT / ".venv" / "Lib" / "site-packages" / "paddle" / "libs"
if paddle_libs.is_dir():
    for dll in paddle_libs.glob("*.dll"):
        binaries.append((str(dll), "paddle/libs"))
# Duplicate paths can arrive from the hook and the explicit glob above.
binaries = list(dict.fromkeys(binaries))

hiddenimports = [
    "PySide6.QtNetwork",
    "PySide6.QtSvg",
    "mss", "mss.windows",
    "cv2", "numpy", "PIL", "imagesize", "bidi", "pyclipper", "pypdfium2", "shapely",
    "paddle", "paddle.base", "paddle.base.libpaddle", "paddle.utils.cpp_extension",
    "paddleocr", "paddlex", "paddlex.inference",
    "argostranslate", "argostranslate.settings", "argostranslate.translate",
    "argostranslate.package", "argostranslate.sbd", "argostranslate.apis",
    "stanza", "spacy", "ctranslate2", "onnxruntime", "torch",
    "sentencepiece", "sacremoses",
]

excludes = [
    "pytest", "_pytest", "pytest_qt", "PyInstaller",
    "tkinter", "matplotlib", "IPython", "jupyter", "notebook",
    "pydoc", "doctest", "curses", "email.mime",
]

icon_path = ROOT / "resources" / "icons" / "quickocr.ico"

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="QuickOCR",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=CONSOLE,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.is_file() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="QuickOCR",
)
