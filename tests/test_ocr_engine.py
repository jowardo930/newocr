from __future__ import annotations

import cv2
import numpy as np
import pytest

from app import paths
from app.config import PreprocessingSettings
from engines.paddle_ocr_engine import (
    OcrLine,
    OcrResult,
    PaddleOcrEngine,
    _box_overlap,
    _candidate_score,
    _is_vertical_box,
    _parse_result,
    _should_try_rotation,
    models_available,
)


def test_parse_result_extracts_text_confidence_and_box() -> None:
    payload = {
        "rec_texts": ["Employee Name: Ahmed", ""],
        "rec_scores": [0.93, 0.10],
        "rec_polys": [
            np.array([[10, 5], [300, 5], [300, 40], [10, 40]]),
            np.array([[10, 50], [50, 50], [50, 70], [10, 70]]),
        ],
    }
    lines = _parse_result(payload, 0.50)
    assert len(lines) == 1
    assert lines[0].text == "Employee Name: Ahmed"
    assert lines[0].confidence == pytest.approx(0.93)
    assert lines[0].box == (10, 5, 300, 40)
    assert lines[0].low_confidence is False


def test_low_confidence_is_flagged_without_changing_text() -> None:
    payload = {"rec_texts": ["2٩٨٠١٢٣"], "rec_scores": [0.12], "rec_polys": []}
    lines = _parse_result(payload, 0.30)
    assert lines[0].text == "2٩٨٠١٢٣"
    assert lines[0].low_confidence is True
    assert lines[0].box is None


def test_combine_prefers_arabic_recognizer_for_arabic_line() -> None:
    arabic = OcrLine("الاسم: أحمد", 0.80, (0, 0, 100, 30))
    english = OcrLine("?????", 0.95, (0, 0, 100, 30))
    combined = PaddleOcrEngine._combine(
        {"arabic": [arabic], "english": [english]}, ("arabic", "english")
    )
    assert combined[0].text == "الاسم: أحمد"


def test_combine_prefers_english_recognizer_for_latin_line() -> None:
    arabic = OcrLine("N@me", 0.70, (0, 0, 100, 30))
    english = OcrLine("Name: Ahmed", 0.85, (0, 0, 100, 30))
    combined = PaddleOcrEngine._combine(
        {"arabic": [arabic], "english": [english]}, ("arabic", "english")
    )
    assert combined[0].text == "Name: Ahmed"


def test_lines_are_returned_in_top_to_bottom_reading_order() -> None:
    lines = [
        OcrLine("second line", 0.91, (10, 130, 200, 160)),
        OcrLine("first line", 0.92, (20, 20, 300, 60)),
    ]
    combined = PaddleOcrEngine._combine(
        {"arabic": lines, "english": []}, ("arabic", "english")
    )
    assert [line.text for line in combined] == ["first line", "second line"]


def test_models_available_reports_missing_directories(tmp_path) -> None:
    available, missing = models_available(tmp_path)
    assert available is False
    assert len(missing) == 3

    for name in missing:
        (tmp_path / name).mkdir()
    available, missing = models_available(tmp_path)
    assert available is True
    assert missing == []


@pytest.mark.skipif(
    not models_available(paths.ocr_models_dir())[0],
    reason="Local OCR models have not been downloaded yet",
)
def test_engine_recognizes_synthetic_english_image() -> None:
    image = np.full((200, 900, 3), 255, dtype=np.uint8)
    cv2.putText(
        image,
        "EMPLOYEE NAME: AHMED MOHAMED",
        (20, 80),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.5,
        (15, 15, 15),
        3,
        cv2.LINE_AA,
    )
    cv2.putText(
        image,
        "NATIONAL ID: 29801012345678",
        (20, 150),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.5,
        (15, 15, 15),
        3,
        cv2.LINE_AA,
    )

    engine = PaddleOcrEngine(paths.ocr_models_dir())
    result = engine.recognize(
        image, PreprocessingSettings(mode="off", deskew=False), ocr_model="english"
    )
    assert result.text.strip()
    assert result.lines
    assert result.elapsed_ms >= 0


def test_vertical_box_detection() -> None:
    # Box measured from the real national-ID image.
    assert _is_vertical_box((77, 292, 114, 633)) is True
    assert _is_vertical_box((10, 10, 300, 40)) is False  # normal text line
    assert _is_vertical_box((10, 10, 30, 35)) is False  # too short to matter
    assert _is_vertical_box(None) is False


def test_box_overlap_relative_to_smaller_box() -> None:
    box = (10, 10, 110, 40)
    assert _box_overlap(box, box) == pytest.approx(1.0)
    assert _box_overlap(box, (200, 200, 300, 230)) == pytest.approx(0.0)
    assert _box_overlap(box, None) == pytest.approx(0.0)
    # A line that covers only half of a wider box still overlaps fully.
    assert _box_overlap(box, (30, 10, 90, 40)) == pytest.approx(1.0)


def test_should_try_rotation_for_tall_or_vertical_selection() -> None:
    tall = np.full((400, 100, 3), 255, dtype=np.uint8)
    assert _should_try_rotation(tall, []) is True

    landscape = np.full((200, 400, 3), 255, dtype=np.uint8)
    assert _should_try_rotation(landscape, []) is False
    # A tall narrow detection box triggers rotation even on a landscape image.
    vertical_line = OcrLine("٢٨٧٠", 0.9, (20, 30, 50, 180))
    assert _should_try_rotation(landscape, [vertical_line]) is True

    tiny = np.full((50, 40, 3), 255, dtype=np.uint8)
    assert _should_try_rotation(tiny, []) is False


def test_candidate_score_prefers_full_id_over_short_fragment() -> None:
    fragment = OcrResult(
        lines=[OcrLine("٢٨١", 0.99, (24, 19, 44, 82))],
        text="٢٨١",
        mean_confidence=0.99,
    )
    full_id = OcrResult(
        lines=[OcrLine("٢٨٧٠٥١٦١٧٠٣٤٣٤", 0.97, (22, 16, 355, 47))],
        text="٢٨٧٠٥١٦١٧٠٣٤٣٤",
        mean_confidence=0.97,
    )
    assert _candidate_score(full_id) > _candidate_score(fragment)
    assert _candidate_score(OcrResult()) == -1.0


def test_combine_emits_one_best_line_per_physical_box() -> None:
    # The Arabic pass reads the national ID correctly; the English pass garbles
    # the same box into Latin letters.  Geometry-based pairing keeps only the
    # better reading instead of emitting both under different line indices.
    name = OcrLine("الاسم: أحمد", 0.97, (20, 20, 300, 60))
    digits = OcrLine("٢٨٧٠٥١٦١٧٠٣٤٣٤", 0.98, (20, 300, 350, 330))
    garbled = OcrLine("PAVOITIVFEPE", 0.95, (20, 300, 350, 330))
    extra = OcrLine("LN7270419", 0.99, (20, 380, 300, 420))

    combined = PaddleOcrEngine._combine(
        {"arabic": [name, digits], "english": [extra, garbled]},
        ("arabic", "english"),
    )
    assert [line.text for line in combined] == ["الاسم: أحمد", "٢٨٧٠٥١٦١٧٠٣٤٣٤"]
    assert len({line.box for line in combined}) == 2


@pytest.mark.skipif(
    not models_available(paths.ocr_models_dir())[0],
    reason="Local OCR models have not been downloaded yet",
)
def test_engine_recognizes_rotated_vertical_id_number() -> None:
    number = "28705161703434"
    wide = np.full((200, 1000, 3), 255, dtype=np.uint8)
    cv2.putText(
        wide,
        number,
        (20, 120),
        cv2.FONT_HERSHEY_SIMPLEX,
        2.0,
        (15, 15, 15),
        3,
        cv2.LINE_AA,
    )
    # Render the number vertically, as printed on some national-ID cards.
    vertical = cv2.rotate(wide, cv2.ROTATE_90_CLOCKWISE)

    engine = PaddleOcrEngine(paths.ocr_models_dir())
    result = engine.recognize(
        vertical, PreprocessingSettings(mode="off", deskew=False), ocr_model="english"
    )
    assert number in result.text.replace(" ", "")
    assert "rot90" in result.strategy
