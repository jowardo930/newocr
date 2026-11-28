"""Local PaddleOCR 3.x engine with Arabic + English recognition passes.

Models are never fetched at runtime: each pipeline is constructed from a local
model directory under ``models/ocr``.  Detection is shared by both recognizers,
and the better recognizer is chosen per line using script and confidence
scores, which preserves mixed Arabic/English content.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from core.image_preprocessor import ImagePreprocessor, PreprocessResult
from core.language_detector import analyze

log = logging.getLogger(__name__)

DETECTION_MODEL = "PP-OCRv5_mobile_det"
ARABIC_MODEL = "arabic_PP-OCRv5_mobile_rec"
ENGLISH_MODEL = "en_PP-OCRv5_mobile_rec"

REQUIRED_MODELS = (DETECTION_MODEL, ARABIC_MODEL, ENGLISH_MODEL)


@dataclass
class OcrLine:
    text: str
    confidence: float
    box: tuple[int, int, int, int] | None = None
    low_confidence: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "confidence": round(self.confidence, 4),
            "box": list(self.box) if self.box else None,
            "low_confidence": self.low_confidence,
        }


@dataclass
class OcrResult:
    lines: list[OcrLine] = field(default_factory=list)
    text: str = ""
    mean_confidence: float = 0.0
    strategy: str = "original"
    elapsed_ms: int = 0
    low_confidence_count: int = 0

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


class MissingModelError(RuntimeError):
    """Raised when a required local model directory is absent."""


def models_available(root: Path) -> tuple[bool, list[str]]:
    """Return ``(all_present, missing_names)`` for the required model dirs."""
    missing = [name for name in REQUIRED_MODELS if not (root / name).is_dir()]
    return not missing, missing


class PaddleOcrEngine:
    """Loads local PaddleOCR pipelines once and recognizes images on demand."""

    def __init__(self, models_root: Path, min_confidence: float = 0.30) -> None:
        self.models_root = Path(models_root)
        self.min_confidence = float(min_confidence)
        self._pipelines: dict[str, Any] = {}
        self._loaded = False

    @property
    def loaded(self) -> bool:
        return self._loaded

    def ensure_loaded(self) -> None:
        """Instantiate the pipelines from local model folders (once)."""
        if self._loaded:
            return

        available, missing = models_available(self.models_root)
        if not available:
            raise MissingModelError(
                "Missing OCR models: "
                + ", ".join(missing)
                + f". Download them into {self.models_root}."
            )

        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise RuntimeError("PaddleOCR is not installed.") from exc

        det_dir = str((self.models_root / DETECTION_MODEL).resolve())
        for key, rec_name in (("arabic", ARABIC_MODEL), ("english", ENGLISH_MODEL)):
            rec_dir = str((self.models_root / rec_name).resolve())
            log.info("Loading local OCR model: %s", rec_name)
            self._pipelines[key] = PaddleOCR(
                text_detection_model_name=DETECTION_MODEL,
                text_detection_model_dir=det_dir,
                text_recognition_model_name=rec_name,
                text_recognition_model_dir=rec_dir,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                device="cpu",
                # PaddlePaddle 3.3.1's bundled oneDNN cannot convert some
                # PP-OCRv5 PIR attributes, which makes inference fail at
                # runtime.  The plain CPU executor is reliable and offline.
                enable_mkldnn=False,
                cpu_threads=4,
            )
        self._loaded = True
        log.info("PaddleOCR pipelines loaded from %s", self.models_root)

    def recognize(
        self,
        bgr: np.ndarray,
        settings: Any,
        ocr_model: str = "auto",
        min_confidence: float | None = None,
    ) -> OcrResult:
        """Recognize ``bgr`` and return the best text lines.

        ``settings`` is a :class:`PreprocessingSettings` instance.  Both the
        original and an enhanced variant are tried when preprocessing changes
        the image; the variant with the highest average confidence wins.
        """
        started = time.perf_counter()
        self.ensure_loaded()
        threshold = self.min_confidence if min_confidence is None else float(min_confidence)

        keys = self._recognizer_keys(ocr_model)
        preprocessor = ImagePreprocessor(settings)
        candidates: list[OcrResult] = [
            self._evaluate(variant, keys, threshold)
            for variant in preprocessor.variants(bgr)
        ]

        # National-ID cards often print the ID number vertically.  A narrow or
        # tall selection then gives PaddleOCR a column of glyphs instead of a
        # text line, which is read as fragments.  Try both quarter turns and
        # keep whichever orientation yields the most high-confidence text.
        if _should_try_rotation(bgr, candidates[0].lines):
            for label, rotated in (
                ("rot90-cw", cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)),
                ("rot90-ccw", cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)),
            ):
                for variant in preprocessor.variants(rotated):
                    result = self._evaluate(variant, keys, threshold)
                    result.strategy = f"{label}/{variant.strategy}"
                    candidates.append(result)

        best = max(candidates, key=_candidate_score)
        best.elapsed_ms = int((time.perf_counter() - started) * 1000)
        log.info(
            "OCR produced %d line(s), mean confidence %.3f, strategy %s, %d ms",
            len(best.lines),
            best.mean_confidence,
            best.strategy,
            best.elapsed_ms,
        )
        return best

    def _evaluate(
        self, variant: PreprocessResult, keys: tuple[str, ...], threshold: float
    ) -> OcrResult:
        passes = {
            key: self._recognize_pass(key, variant.image, threshold) for key in keys
        }
        return self._build_result(
            self._combine(passes, keys), threshold, variant.strategy
        )

    # -- internals --------------------------------------------------------

    @staticmethod
    def _recognizer_keys(ocr_model: str) -> tuple[str, ...]:
        if ocr_model == "english":
            return ("english",)
        if ocr_model == "arabic_english":
            return ("arabic", "english")
        return ("arabic", "english")

    def _recognize_pass(
        self, key: str, image: np.ndarray, threshold: float
    ) -> list[OcrLine]:
        try:
            outputs = self._pipelines[key].predict(image)
            lines: list[OcrLine] = []
            for output in outputs:
                lines.extend(_parse_result(output, threshold))
            return sorted(lines, key=_reading_order)
        except Exception as exc:
            # A failed pass must not destroy the result of the other pass.
            log.warning("OCR pass '%s' failed: %s: %s", key, type(exc).__name__, exc)
            return []

    @staticmethod
    def _combine(passes: dict[str, list[OcrLine]], keys: tuple[str, ...]) -> list[OcrLine]:
        """Choose the better recognizer for each detected line.

        Lines are paired by box geometry, not by sorted position: the two
        recognizers can detect a different number of lines, and index-based
        pairing previously let one physical line appear twice (for example a
        correct Arabic ID plus a garbled Latin reading of the same digits).
        """
        canonical = passes.get("arabic") or passes.get("english") or []
        if not canonical:
            for key in keys:
                if passes.get(key):
                    canonical = passes[key]
                    break

        tables = [
            (key, passes[key]) for key in ("arabic", "english") if passes.get(key)
        ]

        combined: list[OcrLine] = []
        seen: set[tuple[object, str]] = set()
        for base in canonical:
            candidates: list[tuple[float, OcrLine]] = []
            for key, lines in tables:
                match = _match_line(base, lines)
                if match is not None:
                    candidates.append((_score(match, key, base), match))
            if not candidates:
                chosen = base
            else:
                candidates.sort(key=lambda pair: pair[0], reverse=True)
                chosen = candidates[0][1]
            marker = (chosen.box, chosen.text)
            if marker in seen:
                continue
            seen.add(marker)
            combined.append(chosen)
        return sorted(combined, key=_reading_order)

    @staticmethod
    def _build_result(
        lines: list[OcrLine], threshold: float, strategy: str
    ) -> OcrResult:
        text = "\n".join(line.text for line in lines if line.text)
        confidences = [line.confidence for line in lines]
        mean = float(np.mean(confidences)) if confidences else 0.0
        low = sum(1 for line in lines if line.confidence < threshold)
        return OcrResult(
            lines=lines,
            text=text,
            mean_confidence=mean,
            strategy=strategy,
            low_confidence_count=low,
        )


def _reading_order(line: OcrLine) -> tuple[int, int]:
    """Top-to-bottom, then left-to-right (with tolerance for skew)."""
    if line.box is None:
        return (0, 0)
    x1, y1, _, _ = line.box
    return (y1 // 12, x1)


def _match_line(base: OcrLine, lines: list[OcrLine]) -> OcrLine | None:
    """Find the same physical text line in another recognizer's output."""
    best: OcrLine | None = None
    best_overlap = 0.0
    for line in lines:
        overlap = _box_overlap(base.box, line.box)
        if overlap > best_overlap:
            best, best_overlap = line, overlap
    if best_overlap >= 0.45:
        return best
    return _nearest({index: line for index, line in enumerate(lines)}, base.box)


def _box_overlap(
    first: tuple[int, int, int, int] | None,
    second: tuple[int, int, int, int] | None,
) -> float:
    """Overlap of two boxes relative to the smaller one (0.0–1.0)."""
    if first is None or second is None:
        return 0.0
    ax1, ay1, ax2, ay2 = first
    bx1, by1, bx2, by2 = second
    width = min(ax2, bx2) - max(ax1, bx1)
    height = min(ay2, by2) - max(ay1, by1)
    if width <= 0 or height <= 0:
        return 0.0
    area_first = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_second = max(1, (bx2 - bx1) * (by2 - by1))
    return (width * height) / min(area_first, area_second)


def _is_vertical_box(box: tuple[int, int, int, int] | None) -> bool:
    """True for a tall, narrow text region such as a rotated ID number."""
    if box is None:
        return False
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    return height >= 40 and height >= width * 1.5


def _should_try_rotation(image: np.ndarray, lines: list[OcrLine]) -> bool:
    """Decide whether quarter-turn OCR candidates are worth their cost."""
    height, width = image.shape[:2]
    if min(height, width) < 60:
        return False
    if any(_is_vertical_box(line.box) for line in lines):
        return True
    if not lines and height > width * 1.25:
        return True
    return height / width >= 1.6


def _candidate_score(result: OcrResult) -> float:
    """Rank orientation/preprocessing candidates by useful text, not confidence alone.

    A rotation that turns one tall fragment into a full 14-digit ID should win
    even if a different pass has a marginally higher mean confidence on fewer
    characters.
    """
    if not result.lines:
        return -1.0
    characters = sum(len(line.text.replace(" ", "")) for line in result.lines)
    return result.mean_confidence * (
        0.6
        + 0.2 * min(len(result.lines), 10) / 10
        + 0.2 * min(characters, 80) / 80
    )


def _nearest(table: dict[int, OcrLine], box: tuple[int, int, int, int] | None) -> OcrLine | None:
    if box is None or not table:
        return None
    x1, y1, x2, y2 = box
    center = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
    best: OcrLine | None = None
    best_distance = float("inf")
    for line in table.values():
        if line.box is None:
            continue
        lx1, ly1, lx2, ly2 = line.box
        distance = (
            ((lx1 + lx2) / 2.0 - center[0]) ** 2
            + ((ly1 + ly2) / 2.0 - center[1]) ** 2
        )
        if distance < best_distance:
            best_distance = distance
            best = line
    return best if best_distance < 60.0**2 else None


def _score(line: OcrLine, recognizer: str, base: OcrLine | None = None) -> float:
    """Rank a recognizer's line by confidence and script plausibility.

    ``base`` is the line from the canonical pass occupying the same box.  A
    digit-only national ID must never be replaced by a garbled letter reading
    from the other recognizer, so digit lines are scored against each other on
    confidence alone rather than receiving a script bonus.
    """
    stats = analyze(line.text)
    score = line.confidence
    base_stats = analyze(base.text) if base is not None else None
    if base_stats is not None and base_stats.digits and base_stats.total_letters == 0:
        if stats.digits and stats.total_letters == 0:
            score += 0.30
        else:
            score -= 0.50
    elif recognizer == "arabic":
        if stats.arabic_letters:
            score += 0.30
        if stats.latin_letters and not stats.arabic_letters:
            score -= 0.10
    else:
        if stats.arabic_letters:
            score -= 0.50  # English model must not be trusted for Arabic glyphs
        elif stats.latin_letters:
            score += 0.20
    if not line.text:
        score -= 1.0
    return score


def _parse_result(output: Any, threshold: float) -> list[OcrLine]:
    """Normalize a PaddleOCR 3.x result object into :class:`OcrLine` objects."""
    payload = getattr(output, "json", None)
    if isinstance(payload, dict):
        data = payload.get("res", payload)
    elif isinstance(output, dict):
        data = output
    else:
        data = {}

    texts = list(data.get("rec_texts") or [])
    scores = list(data.get("rec_scores") or [])
    polys = list(data.get("rec_polys") or data.get("dt_polys") or [])

    lines: list[OcrLine] = []
    for index, text in enumerate(texts):
        text = str(text).strip()
        if not text:
            continue
        confidence = float(scores[index]) if index < len(scores) else 0.0
        box = _polygon_to_box(polys[index]) if index < len(polys) else None
        lines.append(
            OcrLine(
                text=text,
                confidence=confidence,
                box=box,
                low_confidence=confidence < threshold,
            )
        )
    return lines


def _polygon_to_box(polygon: Any) -> tuple[int, int, int, int] | None:
    try:
        points = np.asarray(polygon, dtype=float).reshape(-1, 2)
        if points.size < 4:
            return None
        xs, ys = points[:, 0], points[:, 1]
        return (
            int(round(float(xs.min()))),
            int(round(float(ys.min()))),
            int(round(float(xs.max()))),
            int(round(float(ys.max()))),
        )
    except (TypeError, ValueError):
        return None
