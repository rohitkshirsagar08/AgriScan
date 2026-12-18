"""
Image preprocessing and quality assessment utilities for AgriScan.

Handles image validation, EXIF orientation correction, quality diagnostics
(blur, brightness, resolution), deskewing, and OpenCV preprocessing pipelines
to maximize OCR accuracy on real-world pesticide bottle and packet photographs.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
SUPPORTED_FORMATS = {"JPEG", "JPG", "PNG"}
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB


@dataclass
class ImageQualityReport:
    """Quality diagnostics for an uploaded pesticide label image."""

    width: int
    height: int
    blur_score: float
    brightness: float
    is_blurry: bool
    is_low_resolution: bool
    is_poor_lighting: bool
    warnings: List[str]


@dataclass
class PreprocessedImages:
    """Container holding the original RGB image and OCR-ready variants."""

    original_bgr: np.ndarray
    original_rgb: np.ndarray
    enhanced_gray: np.ndarray
    clahe_gray: np.ndarray
    adaptive_binary: np.ndarray
    otsu_binary: np.ndarray
    quality: ImageQualityReport


def validate_image_file(
    file_bytes: bytes,
    filename: Optional[str] = None,
) -> Tuple[bool, str]:
    """Validate uploaded image bytes, format, and size.

    Args:
        file_bytes: Raw bytes of the uploaded image.
        filename: Optional original filename for extension checks.

    Returns:
        Tuple of (is_valid, error_message).
    """
    if not file_bytes:
        return False, "The uploaded file is empty. Please select a valid JPG or PNG image."

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        return False, "Image exceeds the 15 MB size limit. Please upload a smaller image."

    if filename:
        ext = Path(filename).suffix.lower()
        if ext and ext not in SUPPORTED_EXTENSIONS:
            return (
                False,
                f"Unsupported file format '{ext}'. Please upload a JPG, JPEG, or PNG image.",
            )

    try:
        with Image.open(BytesIO(file_bytes)) as img:
            img_format = (img.format or "").upper()
            img.verify()
        if img_format not in SUPPORTED_FORMATS:
            return (
                False,
                f"Unsupported image format '{img_format or 'unknown'}'. Only JPG, JPEG, and PNG are supported.",
            )
    except (UnidentifiedImageError, OSError, ValueError):
        return False, "The file could not be decoded as a valid image. Please upload a clear JPG or PNG photo."

    return True, ""


def load_image_bgr(file_bytes: bytes) -> np.ndarray:
    """Decode image bytes into an orientation-corrected OpenCV BGR array."""
    with Image.open(BytesIO(file_bytes)) as pil_img:
        pil_img = ImageOps.exif_transpose(pil_img)
        rgb_img = pil_img.convert("RGB")
        rgb_array = np.array(rgb_img)
    return cv2.cvtColor(rgb_array, cv2.COLOR_RGB2BGR)


def assess_image_quality(image_bgr: np.ndarray) -> ImageQualityReport:
    """Evaluate resolution, blur (Laplacian variance), and brightness."""
    height, width = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))

    is_blurry = blur_score < 65.0
    is_low_resolution = min(width, height) < 350
    is_poor_lighting = brightness < 45.0 or brightness > 235.0

    warnings: List[str] = []
    if is_low_resolution:
        warnings.append(
            f"Low image resolution ({width}x{height}px). Capture closer to the label for better accuracy."
        )
    if is_blurry:
        warnings.append(
            "Image appears blurry or out of focus. Hold the camera steady and retake if text looks inaccurate."
        )
    if brightness < 45.0:
        warnings.append("Image is quite dark. Use brighter lighting or flash when scanning labels.")
    elif brightness > 235.0:
        warnings.append("Image appears overexposed or has strong glare. Avoid direct reflections on glossy bottles.")

    return ImageQualityReport(
        width=width,
        height=height,
        blur_score=round(blur_score, 2),
        brightness=round(brightness, 2),
        is_blurry=is_blurry,
        is_low_resolution=is_low_resolution,
        is_poor_lighting=is_poor_lighting,
        warnings=warnings,
    )


def _upscale_if_needed(image: np.ndarray, min_width: int = 1400) -> np.ndarray:
    """Upscale small label photos so small ingredient/dosage fonts remain legible."""
    height, width = image.shape[:2]
    if width >= min_width or width <= 0:
        return image
    scale = min(min_width / float(width), 3.0)
    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_CUBIC)


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle (-15 to +15 degrees) from text edges."""
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180.0,
        threshold=80,
        minLineLength=max(40, gray.shape[1] // 8),
        maxLineGap=20,
    )
    if lines is None:
        return 0.0

    angles: List[float] = []
    for line in np.asarray(lines).reshape(-1, 4)[:100]:
        x1, y1, x2, y2 = line
        dx = x2 - x1
        dy = y2 - y1
        if abs(dx) < 10:
            continue
        angle = float(np.degrees(np.arctan2(dy, dx)))
        if -15.0 <= angle <= 15.0:
            angles.append(angle)

    if len(angles) < 3:
        return 0.0
    median_angle = float(np.median(angles))
    return median_angle if abs(median_angle) >= 0.7 else 0.0


def rotate_image(image: np.ndarray, angle_degrees: float) -> np.ndarray:
    """Rotate an image around its center without clipping corners."""
    if abs(angle_degrees) < 0.1:
        return image
    height, width = image.shape[:2]
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle_degrees, 1.0)
    cos = abs(matrix[0, 0])
    sin = abs(matrix[0, 1])
    new_w = int((height * sin) + (width * cos))
    new_h = int((height * cos) + (width * sin))
    matrix[0, 2] += (new_w / 2.0) - center[0]
    matrix[1, 2] += (new_h / 2.0) - center[1]
    border_value = (255, 255, 255) if image.ndim == 3 else 255
    return cv2.warpAffine(
        image,
        matrix,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_value,
    )


def preprocess_for_ocr(
    file_bytes: bytes,
    deskew: bool = True,
) -> PreprocessedImages:
    """Run full OpenCV preprocessing pipeline and return OCR-ready image variants.

    Steps:
    1. Decode image with EXIF orientation correction.
    2. Assess quality (blur, brightness, resolution).
    3. Upscale small images for fine print readability.
    4. Deskew tilted text lines.
    5. Apply denoising, CLAHE contrast normalization, sharpening, and thresholding.
    """
    original_bgr = load_image_bgr(file_bytes)
    quality = assess_image_quality(original_bgr)
    original_rgb = cv2.cvtColor(original_bgr, cv2.COLOR_BGR2RGB)

    working = _upscale_if_needed(original_bgr)
    gray = cv2.cvtColor(working, cv2.COLOR_BGR2GRAY)

    if deskew:
        skew_angle = _estimate_skew_angle(gray)
        if abs(skew_angle) >= 0.7:
            gray = rotate_image(gray, -skew_angle)

    # Denoise while preserving character edges
    denoised = cv2.fastNlMeansDenoising(gray, None, h=9, templateWindowSize=7, searchWindowSize=21)

    # Contrast Limited Adaptive Histogram Equalization handles uneven lighting on bottles
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    clahe_gray = clahe.apply(denoised)

    # Gentle unsharp mask to crisp up slightly soft text
    gaussian = cv2.GaussianBlur(clahe_gray, (0, 0), sigmaX=1.5)
    enhanced_gray = cv2.addWeighted(clahe_gray, 1.45, gaussian, -0.45, 0)

    # Adaptive thresholding handles curved bottle shadows
    adaptive_binary = cv2.adaptiveThreshold(
        enhanced_gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )

    # Otsu binarization works cleanly on flat, well-lit labels
    _, otsu_binary = cv2.threshold(enhanced_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    return PreprocessedImages(
        original_bgr=original_bgr,
        original_rgb=original_rgb,
        enhanced_gray=enhanced_gray,
        clahe_gray=clahe_gray,
        adaptive_binary=adaptive_binary,
        otsu_binary=otsu_binary,
        quality=quality,
    )


def get_variant_dict(preprocessed: PreprocessedImages) -> Dict[str, np.ndarray]:
    """Return named grayscale/binary variants for multi-pass OCR selection."""
    return {
        "enhanced_gray": preprocessed.enhanced_gray,
        "clahe_gray": preprocessed.clahe_gray,
        "adaptive_binary": preprocessed.adaptive_binary,
        "otsu_binary": preprocessed.otsu_binary,
    }
