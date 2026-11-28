"""One-time, online setup step: fetch PaddleOCR models into ``models/ocr``.

This script is NEVER imported or called by the application at runtime.  Run it
once on the development machine, then copy the whole project (including the
model folders) to the offline machine.

Usage
-----

    # default source (Hugging Face)
    .\\.venv\\Scripts\\python.exe tools/download_models.py

    # if Hugging Face is unavailable in your network
    $env:PADDLE_PDX_MODEL_SOURCE = "BOS"
    .\\.venv\\Scripts\\python.exe tools/download_models.py

    # inspect what is already installed
    .\\.venv\\Scripts\\python.exe tools/download_models.py --verify-only

PaddleX downloads into ``~/.paddlex/official_models/<name>``; this script then
copies the self-contained inference folder into ``models/ocr/<name>`` so the
application never depends on the user profile cache.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path
from typing import Iterable

# The source is selected by paddlex.flags.MODEL_SOURCE at import time.  Leave
# the connectivity check enabled so an unreachable host can be bypassed
# automatically in favour of the other official model sources.

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import paths  # noqa: E402
from engines.paddle_ocr_engine import REQUIRED_MODELS  # noqa: E402

REQUIRED_FILES = ("inference.json", "inference.yml")


def _weight_files(directory: Path) -> list[str]:
    """Return model weight files that PaddleX/PaddleOCR can load."""
    return [
        name
        for name in ("inference.pdiparams", "inference.pdmodel", "inference.json")
        if (directory / name).is_file()
    ]


def is_complete(directory: Path) -> bool:
    """A model folder is usable when it has config plus at least one weight."""
    return (
        directory.is_dir()
        and all((directory / name).is_file() for name in REQUIRED_FILES)
        and bool(_weight_files(directory))
    )


def _copy_model(source: Path, destination: Path, force: bool) -> None:
    if is_complete(destination) and not force:
        print(f"[skip]    {destination.name} (already present)")
        return

    if destination.exists():
        if not force:
            raise RuntimeError(
                f"{destination} exists but is incomplete. Re-run with --force."
            )
        shutil.rmtree(destination)

    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".partial")
    if temp.exists():
        shutil.rmtree(temp)
    shutil.copytree(source, temp)
    temp.rename(destination)

    if not is_complete(destination):
        raise RuntimeError(
            f"Downloaded package {source} is missing expected inference files. "
            f"Contents: {sorted(p.name for p in destination.iterdir())}"
        )
    size_mb = sum(p.stat().st_size for p in destination.rglob("*") if p.is_file()) / 1e6
    print(f"[copied]  {destination.name} ({size_mb:.1f} MB)")


def download_models(names: Iterable[str], destination_root: Path, force: bool) -> int:
    try:
        from paddlex.inference.utils.official_models import official_models
    except ImportError as exc:
        raise RuntimeError(
            "PaddleX is not installed. Run: .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt"
        ) from exc

    source = os.environ.get("PADDLE_PDX_MODEL_SOURCE", "huggingface").lower()
    print(f"Model source: {source}")
    print(f"Destination:  {destination_root}\n")

    destination_root.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []

    for name in names:
        destination = destination_root / name
        if is_complete(destination) and not force:
            print(f"[skip]    {name} (already present)")
            continue

        print(f"[download] {name} ...", flush=True)
        try:
            cached = Path(official_models.get_model_path(name))
            _copy_model(cached, destination, force)
        except Exception as exc:
            failures.append(name)
            print(f"[FAILED]  {name}: {type(exc).__name__}: {exc}", file=sys.stderr)

    return len(failures)


def verify_only(destination_root: Path) -> int:
    missing = 0
    for name in REQUIRED_MODELS:
        directory = destination_root / name
        if is_complete(directory):
            files = ", ".join(sorted(p.name for p in directory.iterdir() if p.is_file()))
            print(f"[OK]      {name} — {files}")
        else:
            print(f"[MISSING] {name} — {directory}")
            missing += 1
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination",
        type=Path,
        default=paths.ocr_models_dir(),
        help=f"Model output directory (default: {paths.ocr_models_dir()})",
    )
    parser.add_argument("--force", action="store_true", help="Re-download and replace")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only report the state of the model folders",
    )
    args = parser.parse_args(argv)

    destination = args.destination.expanduser().resolve()

    if args.verify_only:
        missing = verify_only(destination)
        print(f"\n{len(REQUIRED_MODELS) - missing}/{len(REQUIRED_MODELS)} models ready.")
        return 1 if missing else 0

    failures = download_models(REQUIRED_MODELS, destination, args.force)
    print()
    missing = verify_only(destination)
    if failures or missing:
        print(
            "\nSetup incomplete. If Hugging Face is blocked, set "
            'PADDLE_PDX_MODEL_SOURCE="BOS" and run this script again.',
            file=sys.stderr,
        )
        return 1
    print("\nAll OCR models installed. QuickOCR can now run offline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
