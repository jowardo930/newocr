"""Shared test environment: headless Qt and isolated data directories."""

from __future__ import annotations

import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QUICKOCR_DATA_DIR", tempfile.mkdtemp(prefix="quickocr-tests-"))
