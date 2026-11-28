"""Adaptive OpenCV image preparation for OCR.

The guiding rule is "do no harm": every operation is applied only when image
statistics suggest it will help, and the untouched image is always kept as a
fallback.  :meth:`ImagePreprocessor.variants` exposes both versions so the OCR
engine can compare recognition confidence before choosing a result.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np

from app.config import PreprocessingSettings

log = logging.getLogger(__name__)

MAX_DIMENSION = 4000
MIN_DIMENSION = 24


@dataclass
class ImageStats:
    height: int
    width: int
    sharpness: float
    contrast: float
    noise: float
    brightness: float

    @property
    def is_small(self) -> bool:
        return self.height < 360 or self.width < 640

    @property
    def is_blurry(self) -> bool:
        return self.sharpness < 90.0

    @property
    def is_low_contrast(self) -> bool:
        return self.contrast < 42.0

    @property
    def is_noisy(self) -> bool:
        return self.noise > 7.0


@dataclass
class PreprocessResult:
    image: np.ndarray
    strategy: str
    applied: list[str] = field(default_factory=list)
    stats: ImageStats | None = None

    @property
    def changed(self) -> bool:
        return bool(self.applied)


def measure(bgr: np.ndarray) -> ImageStats:
    """Compute cheap image-quality statistics."""
    if bgr is None or bgr.ndim != 3 or bgr.shape[2] != 3:
        raise ValueError("Preprocessing expects a BGR image.")
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast = float(gray.std())
    brightness = float(gray.mean())
    small = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    denoised = cv2.medianBlur(small, 3)
    noise = float(np.mean(cv2.absdiff(small, denoised)))
    return ImageStats(
        height=int(bgr.shape[0]),
        width=int(bgr.shape[1]),
        sharpness=sharpness,
        contrast=contrast,
        noise=noise,
        brightness=brightness,
    )


class ImagePreprocessor:
    """Apply only the preprocessing steps that the image appears to need."""

    def __init__(self, settings: PreprocessingSettings | None = None) -> None:
        self.settings = settings or PreprocessingSettings()

    def prepare(self, bgr: np.ndarray) -> PreprocessResult:
        stats = measure(bgr)
        if self.settings.mode == "off":
            return PreprocessResult(bgr, "off", [], stats)

        if self.settings.mode == "auto":
            plan = self._auto_plan(stats)
        else:
            plan = self._custom_plan()

        image = bgr
        applied: list[str] = []
        for step in plan:
            try:
                candidate = self._apply(step, image, stats)
            except Exception as exc:  # never lose the original image
                log.debug("Preprocessing step %s failed: %s", step, type(exc).__name__)
                continue
            if candidate is not None:
                image = candidate
                applied.append(step)

        return PreprocessResult(image, self.settings.mode, applied, stats)

    def variants(self, bgr: np.ndarray) -> list[PreprocessResult]:
        """Return the original image plus a processed variant when it differs."""
        original = PreprocessResult(bgr, "original", [])
        prepared = self.prepare(bgr)
        if not prepared.changed:
            return [original]
        return [original, prepared]

    # -- planning ---------------------------------------------------------

    def _auto_plan(self, stats: ImageStats) -> list[str]:
        plan: list[str] = []
        if self.settings.upscale_small_text and stats.is_small:
            plan.append("upscale")
        if self.settings.deskew:
            plan.append("deskew")
        if self.settings.enhance_contrast and stats.is_low_contrast:
            plan.append("contrast")
        if self.settings.denoise and stats.is_noisy:
            plan.append("denoise")
        if self.settings.sharpen and stats.is_blurry:
            plan.append("sharpen")
        if self.settings.adaptive_threshold == "always" or (
            self.settings.adaptive_threshold == "auto"
            and stats.is_low_contrast
            and stats.contrast < 30.0
        ):
            plan.append("threshold")
        return plan

    def _custom_plan(self) -> list[str]:
        plan: list[str] = []
        if self.settings.upscale_small_text:
            plan.append("upscale")
        if self.settings.deskew:
            plan.append("deskew")
        if self.settings.enhance_contrast:
            plan.append("contrast")
        if self.settings.denoise:
            plan.append("denoise")
        if self.settings.sharpen:
            plan.append("sharpen")
        if self.settings.adaptive_threshold == "always":
            plan.append("threshold")
        return plan

    # -- steps ------------------------------------------------------------

    def _apply(self, step: str, image: np.ndarray, stats: ImageStats) -> np.ndarray | None:
        if step == "upscale":
            return self._upscale(image)
        if step == "deskew":
            return self._deskew(image)
        if step == "contrast":
            return self._contrast(image)
        if step == "denoise":
            return self._denoise(image)
        if step == "sharpen":
            return self._sharpen(image)
        if step == "threshold":
            return self._threshold(image)
        return None

    @staticmethod
    def _upscale(image: np.ndarray) -> np.ndarray | None:
        height, width = image.shape[:2]
        scale = min(2.0, MAX_DIMENSION / max(height, width))
        if scale <= 1.05:
            return None
        return cv2.resize(
            image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
        )

    @staticmethod
    def _deskew(image: np.ndarray) -> np.ndarray | None:
        height, width = image.shape[:2]
        if min(height, width) < MIN_DIMENSION:
            return None
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)
        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 180, threshold=40, minLineLength=max(24, width // 8), maxLineGap=8
        )
        if lines is None:
            return None

        angles: list[float] = []
        weights: list[float] = []
        for x1, y1, x2, y2 in lines[:, 0, :]:
            dx, dy = int(x2) - int(x1), int(y2) - int(y1)
            if abs(dx) < 1:
                continue
            angle = float(np.degrees(np.arctan2(dy, dx)))
            if abs(angle) > 15.0:  # ignore vertical strokes
                continue
            angles.append(angle)
            weights.append(float(np.hypot(dx, dy)))
        if not angles:
            return None

        angle = float(np.average(angles, weights=weights))
        if abs(angle) < 0.7:
            return None

        center = (width / 2.0, height / 2.0)
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        return cv2.warpAffine(
            image,
            matrix,
            (width, height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

    @staticmethod
    def _contrast(image: np.ndarray) -> np.ndarray:
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        lightness, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(lightness)
        return cv2.cvtColor(cv2.merge((enhanced, a, b)), cv2.COLOR_LAB2BGR)

    @staticmethod
    def _denoise(image: np.ndarray) -> np.ndarray:
        if image.shape[0] * image.shape[1] < 1_500_000:
            return cv2.fastNlMeansDenoisingColored(image, None, 5, 5, 7, 21)
        return cv2.medianBlur(image, 3)

    @staticmethod
    def _sharpen(image: np.ndarray) -> np.ndarray:
        blurred = cv2.GaussianBlur(image, (0, 0), 1.2)
        return cv2.addWeighted(image, 1.6, blurred, -0.6, 0)

    @staticmethod
    def _threshold(image: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        block = max(15, (min(gray.shape[:2]) // 20) | 1)
        binary = cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            block,
            9,
        )
        return cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR)
