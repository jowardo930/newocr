"""One-time, online setup step: install the local Argos ar→en package.

This script is NEVER imported or called by the application at runtime.  Run it
once on the development machine, then copy ``models/translation`` to the
offline machine together with the rest of the project.

Usage
-----

    .\\.venv\\Scripts\\python.exe tools/download_translation.py
    .\\.venv\\Scripts\\python.exe tools/download_translation.py --verify-only

The package is a zip archive (``.argosmodel``).  It is extracted directly into
``models/translation/packages``; nothing is written to the user profile and no
Argos API call happens while the application runs.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import paths  # noqa: E402

INDEX_URL = "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"
SOURCE_LANG = "ar"
TARGET_LANG = "en"


def package_dir(destination_root: Path) -> Path:
    return destination_root / "packages"


def installed_packages(destination_root: Path) -> list[Path]:
    """Return installed ar→en package folders, newest-looking name first."""
    root = package_dir(destination_root)
    if not root.is_dir():
        return []
    result: list[Path] = []
    for child in root.iterdir():
        if not child.is_dir():
            continue
        metadata = child / "metadata.json"
        if not metadata.is_file():
            continue
        try:
            data = json.loads(metadata.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (
            data.get("type", "translate") == "translate"
            and data.get("from_code") == SOURCE_LANG
            and data.get("to_code") == TARGET_LANG
        ):
            result.append(child)
    return sorted(result, key=lambda p: p.name, reverse=True)


def is_complete(destination_root: Path) -> bool:
    for folder in installed_packages(destination_root):
        if (folder / "model" / "model.bin").is_file():
            return True
        if any(
            (folder / name).is_file()
            for name in ("model.bin", "model.bin.gz")
        ):
            return True
    return False


def _open(url: str):
    """Open a URL with a browser-like User-Agent (argos-net blocks urllib)."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(request, timeout=60)


def find_download_url() -> str:
    with _open(INDEX_URL) as response:
        index = json.load(response)
    matches = [
        package
        for package in index
        if package.get("from_code") == SOURCE_LANG
        and package.get("to_code") == TARGET_LANG
        and package.get("type", "translate") == "translate"
    ]
    if not matches:
        raise RuntimeError(f"No {SOURCE_LANG}->{TARGET_LANG} package in the Argos index")
    package = matches[0]
    urls = [url for url in package.get("links", []) if url.startswith("https://")]
    if not urls:
        raise RuntimeError(f"No HTTPS download URL for {package.get('code')}")
    return urls[0]


def download_package(destination_root: Path, force: bool) -> None:
    if is_complete(destination_root) and not force:
        print("[skip]    ar->en package already installed")
        return

    url = find_download_url()
    print(f"[download] {url}", flush=True)
    with tempfile.TemporaryDirectory() as temp:
        temp_root = Path(temp)
        archive = temp_root / "translate-ar_en.argosmodel"
        with _open(url) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        if not zipfile.is_zipfile(archive):
            raise RuntimeError("Downloaded file is not a valid Argos model archive")

        extracted = temp_root / "extracted"
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(extracted)
        candidates = [
            child
            for child in extracted.iterdir()
            if child.is_dir() and (child / "metadata.json").is_file()
        ]
        if len(candidates) != 1:
            raise RuntimeError(
                f"Expected one package folder in archive, found: "
                f"{sorted(child.name for child in candidates)}"
            )
        source = candidates[0]

        root = package_dir(destination_root)
        root.mkdir(parents=True, exist_ok=True)
        target = root / source.name
        if target.exists():
            if not force:
                raise RuntimeError(f"{target} exists. Re-run with --force.")
            shutil.rmtree(target)
        staging = root / (source.name + ".partial")
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(source, staging)
        staging.rename(target)

    if not is_complete(destination_root):
        raise RuntimeError("Installed package has no model weights")
    size_mb = sum(
        p.stat().st_size for p in installed_packages(destination_root)[0].rglob("*") if p.is_file()
    ) / 1e6
    print(f"[copied]  {installed_packages(destination_root)[0].name} ({size_mb:.1f} MB)")


def verify_only(destination_root: Path) -> int:
    folders = installed_packages(destination_root)
    if is_complete(destination_root):
        folder = folders[0]
        files = ", ".join(sorted(p.name for p in folder.iterdir() if p.is_file()))
        print(f"[OK]      ar->en: {folder.name} ({files})")
        return 0
    print(f"[MISSING] ar->en: {package_dir(destination_root)}")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination",
        type=Path,
        default=paths.translation_models_dir(),
        help=f"Translation model root (default: {paths.translation_models_dir()})",
    )
    parser.add_argument("--force", action="store_true", help="Replace an existing package")
    parser.add_argument(
        "--verify-only", action="store_true", help="Only report the installed package"
    )
    args = parser.parse_args(argv)

    destination = args.destination.expanduser().resolve()
    if args.verify_only:
        return verify_only(destination)

    try:
        download_package(destination, args.force)
    except Exception as exc:
        print(f"[FAILED]  {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return verify_only(destination)


if __name__ == "__main__":
    raise SystemExit(main())
