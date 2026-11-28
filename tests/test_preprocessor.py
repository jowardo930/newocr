from __future__ import annotations

import cv2
import numpy as np

from app.config import PreprocessingSettings
from core.image_preprocessor import ImagePreprocessor, measure


def _text_image(width: int = 640, height: int = 240) -> np.ndarray:
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    cv2.putText(
        image,
        "Employee Name: Ahmed Mohamed",
        (18, 90),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        (10, 10, 10),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        image,
        "National ID: 29801012345678",
        (18, 160),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        (10, 10, 10),
        2,
        cv2.LINE_AA,
    )
    return image


def test_measure_reports_sane_statistics() -> None:
    stats = measure(_text_image())
    assert stats.width == 640
    assert stats.height == 240
    assert stats.contrast > 0
    assert stats.sharpness >= 0


def test_off_mode_never_changes_image() -> None:
    image = _text_image()
    result = ImagePreprocessor(PreprocessingSettings(mode="off")).prepare(image)
    assert result.applied == []
    assert result.image is image
    assert result.changed is False


def test_auto_mode_upscales_small_images() -> None:
    image = _text_image(width=320, height=120)
    result = ImagePreprocessor(PreprocessingSettings(mode="auto")).prepare(image)
    assert "upscale" in result.applied
    assert result.image.shape[0] > image.shape[0]


def test_variants_include_original_and_enhanced() -> None:
    image = _text_image(width=320, height=120)
    variants = ImagePreprocessor(PreprocessingSettings(mode="auto")).variants(image)
    assert variants[0].image is image
    assert any(variant.changed for variant in variants[1:])


def test_deskew_does_not_corrupt_image() -> None:
    image = _text_image()
    rotated = cv2.warpAffine(
        image,
        cv2.getRotationMatrix2D((image.shape[1] / 2, image.shape[0] / 2), 4.0, 1.0),
        (image.shape[1], image.shape[0]),
    )
    result = ImagePreprocessor(
        PreprocessingSettings(mode="custom", deskew=True, upscale_small_text=False,
                              enhance_contrast=False, denoise=False, sharpen=False)
    ).prepare(rotated)
    assert result.image.shape == rotated.shape
    assert result.image.dtype == np.uint8
