"""
OCR engine for AgriScan using Tesseract OCR and OpenCV preprocessing.

Extracts real text from uploaded pesticide label photos, automatically handles
90/180/270 degree rotation via Tesseract OSD when possible, evaluates multiple
preprocessed variants to choose the highest-quality extraction, and reports
clear errors when text cannot be detected.
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pytesseract
from pytesseract import Output, TesseractError, TesseractNotFoundError

from modules.image_processing import (
    ImageQualityReport,
    PreprocessedImages,
    get_variant_dict,
    preprocess_for_ocr,
    rotate_image,
    validate_image_file,
)


@dataclass
class OCRResult:
    """Structured result returned by the AgriScan OCR engine."""

    success: bool
    text: str
    confidence: float
    word_count: int
    selected_variant: str
    tesseract_langs: str
    quality: Optional[ImageQualityReport] = None
    warnings: List[str] = field(default_factory=list)
    error_message: str = ""
    preprocessed_preview: Optional[np.ndarray] = None


def configure_tesseract() -> Optional[str]:
    """Locate and configure the Tesseract executable path."""
    env_cmd = os.getenv("TESSERACT_CMD", "").strip()
    candidates = [
        env_cmd,
        shutil.which("tesseract") or "",
        "/opt/homebrew/bin/tesseract",
        "/usr/local/bin/tesseract",
        "/usr/bin/tesseract",
    ]
    for path in candidates:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            pytesseract.pytesseract.tesseract_cmd = path
            return path
    return None


def get_available_tesseract_langs() -> List[str]:
    """Return installed Tesseract language codes, or empty list if unavailable."""
    configure_tesseract()
    try:
        return pytesseract.get_languages(config="")
    except (TesseractNotFoundError, TesseractError, OSError):
        return []


def resolve_ocr_languages(preferred_language: str = "English") -> str:
    """Choose Tesseract language string based on UI language and installed packs."""
    available = set(get_available_tesseract_langs())
    lang_map = {
        "English": ["eng"],
        "Hindi": ["eng", "hin"],
        "Marathi": ["eng", "mar"],
    }
    desired = lang_map.get(preferred_language, ["eng"])
    active = [code for code in desired if code in available]
    if not active and "eng" in available:
        active = ["eng"]
    return "+".join(active) if active else "eng"


def _detect_coarse_rotation(gray_image: np.ndarray) -> int:
    """Use Tesseract OSD to detect 90/180/270 degree sideways or upside-down labels."""
    try:
        osd = pytesseract.image_to_osd(gray_image, output_type=Output.DICT)
        rotate_deg = int(osd.get("rotate", 0))
        if rotate_deg in (90, 180, 270):
            return rotate_deg
    except (TesseractError, ValueError, TypeError):
        return 0
    return 0


def _score_ocr_output(data: Dict[str, List]) -> Tuple[str, float, int, float]:
    """Reconstruct lines from Tesseract word data and score extraction quality."""
    texts = data.get("text", [])
    confs = data.get("conf", [])
    line_nums = data.get("line_num", [])
    block_nums = data.get("block_num", [])
    par_nums = data.get("par_num", [])

    lines_map: Dict[Tuple[int, int, int], List[str]] = {}
    valid_confs: List[float] = []
    alnum_chars = 0
    word_count = 0

    for idx, raw_word in enumerate(texts):
        word = (raw_word or "").strip()
        if not word:
            continue
        try:
            conf = float(confs[idx])
        except (IndexError, TypeError, ValueError):
            conf = -1.0

        # Filter obvious noise tokens with very low confidence and no alphanumeric content
        has_alnum = bool(re.search(r"[A-Za-z0-9\u0900-\u097F]", word))
        if not has_alnum and conf < 30:
            continue

        key = (
            int(block_nums[idx]) if idx < len(block_nums) else 0,
            int(par_nums[idx]) if idx < len(par_nums) else 0,
            int(line_nums[idx]) if idx < len(line_nums) else 0,
        )
        lines_map.setdefault(key, []).append(word)

        if has_alnum:
            word_count += 1
            alnum_chars += len(re.findall(r"[A-Za-z0-9\u0900-\u097F]", word))
            if conf >= 0:
                valid_confs.append(conf)

    ordered_lines = [" ".join(words) for _, words in sorted(lines_map.items())]
    full_text = "\n".join(line for line in ordered_lines if line.strip()).strip()
    mean_conf = float(np.mean(valid_confs)) if valid_confs else 0.0

    # Composite quality score balances confidence and meaningful text quantity
    composite = mean_conf * 0.65 + min(alnum_chars, 500) * 0.08
    return full_text, round(mean_conf, 1), word_count, composite


def extract_text_from_image(
    file_bytes: bytes,
    filename: Optional[str] = None,
    language_hint: str = "English",
) -> OCRResult:
    """Validate, preprocess, and run real Tesseract OCR on an uploaded label image."""
    is_valid, err_msg = validate_image_file(file_bytes, filename)
    if not is_valid:
        return OCRResult(
            success=False,
            text="",
            confidence=0.0,
            word_count=0,
            selected_variant="",
            tesseract_langs="",
            error_message=err_msg,
        )

    tesseract_path = configure_tesseract()
    if not tesseract_path:
        return OCRResult(
            success=False,
            text="",
            confidence=0.0,
            word_count=0,
            selected_variant="",
            tesseract_langs="",
            error_message=(
                "Tesseract OCR binary was not found on this system. "
                "Please install Tesseract OCR (e.g., `brew install tesseract`) or set TESSERACT_CMD in .env."
            ),
        )

    try:
        preprocessed: PreprocessedImages = preprocess_for_ocr(file_bytes)
    except Exception as exc:
        return OCRResult(
            success=False,
            text="",
            confidence=0.0,
            word_count=0,
            selected_variant="",
            tesseract_langs="",
            error_message=f"Could not process the image for OCR: {exc}",
        )

    warnings = list(preprocessed.quality.warnings)
    ocr_langs = resolve_ocr_languages(language_hint)

    # Check if image is rotated 90/180/270 degrees and correct all variants if needed
    coarse_angle = _detect_coarse_rotation(preprocessed.enhanced_gray)
    variants = get_variant_dict(preprocessed)
    if coarse_angle in (90, 180, 270):
        # Tesseract OSD reports clockwise rotation needed to upright the page;
        # OpenCV rotate_image rotates counter-clockwise, so pass negative angle.
        variants = {name: rotate_image(img, -coarse_angle) for name, img in variants.items()}
        warnings.append(f"Detected rotated label ({coarse_angle} deg) and auto-oriented it before OCR.")

    best_score = -1.0
    best_text = ""
    best_conf = 0.0
    best_words = 0
    best_variant = "enhanced_gray"

    # Evaluate primary variants (enhanced_gray, adaptive_binary, otsu_binary)
    candidate_keys = ["enhanced_gray", "adaptive_binary", "otsu_binary"]
    tesseract_config = "--oem 3 --psm 6"

    try:
        for variant_name in candidate_keys:
            img_variant = variants[variant_name]
            data = pytesseract.image_to_data(
                img_variant,
                lang=ocr_langs,
                config=tesseract_config,
                output_type=Output.DICT,
            )
            text, conf, word_count, composite = _score_ocr_output(data)
            if composite > best_score:
                best_score = composite
                best_text = text
                best_conf = conf
                best_words = word_count
                best_variant = variant_name
    except TesseractNotFoundError:
        return OCRResult(
            success=False,
            text="",
            confidence=0.0,
            word_count=0,
            selected_variant="",
            tesseract_langs=ocr_langs,
            quality=preprocessed.quality,
            error_message="Tesseract OCR executable could not be started.",
        )
    except TesseractError as exc:
        return OCRResult(
            success=False,
            text="",
            confidence=0.0,
            word_count=0,
            selected_variant="",
            tesseract_langs=ocr_langs,
            quality=preprocessed.quality,
            error_message=f"OCR engine error: {exc}",
        )

    meaningful_chars = len(re.findall(r"[A-Za-z0-9\u0900-\u097F]", best_text))
    if not best_text or best_words < 2 or meaningful_chars < 6:
        return OCRResult(
            success=False,
            text=best_text,
            confidence=best_conf,
            word_count=best_words,
            selected_variant=best_variant,
            tesseract_langs=ocr_langs,
            quality=preprocessed.quality,
            warnings=warnings,
            preprocessed_preview=variants.get(best_variant),
            error_message=(
                "No readable text could be detected on this image. "
                "Please upload a sharper, well-lit photo focused directly on the pesticide label text."
            ),
        )

    if best_conf < 45.0:
        warnings.append(
            f"OCR confidence is low ({best_conf:.1f}%). Some words may be misread—please verify against the physical label."
        )

    return OCRResult(
        success=True,
        text=best_text,
        confidence=best_conf,
        word_count=best_words,
        selected_variant=best_variant,
        tesseract_langs=ocr_langs,
        quality=preprocessed.quality,
        warnings=warnings,
        preprocessed_preview=variants.get(best_variant),
    )
