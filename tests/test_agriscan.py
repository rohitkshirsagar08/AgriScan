"""
Automated test suite for AgriScan covering all 10 required verification scenarios:
1. Upload a valid pesticide label
2. Extract text from the image via real OpenCV + Tesseract OCR
3. Display / verify detected information (and "Not detected on label" for missing fields)
4. Handle an unclear / blurry / blank image
5. Handle an unsupported file format
6. Save scan history to SQLite
7. Retrieve and search previous scans
8. Delete a saved scan
9. Generate an explanation when AI service is configured (mocked API response)
10. Verify application works cleanly without an AI API key (offline fallback + reports)
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from api.analyze import process_analyze_payload
from modules.ai_explainer import generate_explanation
from modules.database import delete_scan, get_all_scans, get_scan_by_id, init_db, save_scan
from modules.image_processing import validate_image_file
from modules.information_extractor import NOT_DETECTED, extract_pesticide_info
from modules.ocr_engine import extract_text_from_image
from modules.report_generator import generate_pdf_report, generate_txt_report
from modules.translator import translate_fields


def _create_synthetic_pesticide_label_bytes(rotate_90: bool = False) -> bytes:
    """Render a crisp synthetic pesticide bottle label image for real OCR testing."""
    img = Image.new("RGB", (1400, 1100), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Load a readable TrueType font if available, else default
    font_path = "/System/Library/Fonts/Helvetica.ttc"
    try:
        title_font = ImageFont.truetype(font_path, 38)
        body_font = ImageFont.truetype(font_path, 26)
    except OSError:
        title_font = ImageFont.load_default()
        body_font = ImageFont.load_default()

    lines = [
        ("KISAN GUARD 17.8% SL", title_font),
        ("Active Ingredient: Imidacloprid 17.8% SL", body_font),
        ("Chemical Composition: Imidacloprid a.i. 17.8% w/w, Adjuvants 82.2%", body_font),
        ("Manufactured by: Bharat Agro Chemicals Pvt. Ltd.", body_font),
        ("Reg. No.: CIR-45123/2023-Imidacloprid(SL)-198", body_font),
        ("Recommended Crops: Cotton, Paddy, Chilli, Tomato", body_font),
        ("Target Pests: Aphids, Jassids, Whiteflies, Thrips", body_font),
        ("Dosage: 0.5 ml per litre of water (100 ml per acre)", body_font),
        ("Directions for use: Mix thoroughly and spray uniformly on foliage.", body_font),
        ("Mfg. Date: 10/01/2026   Exp. Date: 09/01/2028", body_font),
        ("WARNING: KEEP OUT OF REACH OF CHILDREN. Do not eat or smoke.", body_font),
        ("Protective Equipment: Wear gloves, mask, goggles and apron.", body_font),
        ("First Aid: Wash with plenty of water. Call a doctor immediately.", body_font),
        ("Toxicity: Moderately Toxic - Yellow Triangle", body_font),
        ("Storage: Store in a cool and dry place away from food.", body_font),
        ("Environmental Precautions: Toxic to honey bees and fish.", body_font),
        ("Re-entry Interval: 24 hours", body_font),
        ("Pre-Harvest Interval: 15 days before harvest", body_font),
    ]

    y = 40
    for text, fnt in lines:
        draw.text((50, y), text, fill=(10, 10, 10), font=fnt)
        y += 55

    if rotate_90:
        img = img.rotate(90, expand=True)

    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_blurry_blank_image_bytes() -> bytes:
    """Create a noisy/blank blurry image containing no readable text."""
    arr = np.full((300, 400, 3), 180, dtype=np.uint8)
    cv2.GaussianBlur(arr, (25, 25), 10)
    ok, encoded = cv2.imencode(".png", arr)
    assert ok
    return encoded.tobytes()


def test_1_2_3_valid_label_ocr_and_extraction():
    """Test valid label upload, real Tesseract OCR extraction, and structured field parsing."""
    img_bytes = _create_synthetic_pesticide_label_bytes()
    valid, err = validate_image_file(img_bytes, "label.png")
    assert valid is True
    assert err == ""

    ocr_res = extract_text_from_image(img_bytes, filename="label.png", language_hint="English")
    assert ocr_res.success is True, f"OCR failed unexpectedly: {ocr_res.error_message}"
    assert ocr_res.confidence > 40.0
    assert "Imidacloprid" in ocr_res.text

    extracted = extract_pesticide_info(ocr_res.text)
    assert "KISAN GUARD" in extracted.product_name.upper()
    assert "Imidacloprid" in extracted.active_ingredients
    assert "17.8%" in extracted.concentration
    assert "Bharat Agro" in extracted.manufacturer
    assert "CIR-45123" in extracted.registration_number
    assert "Cotton" in extracted.recommended_crops
    assert "Aphids" in extracted.target_pests
    assert "0.5 ml" in extracted.dosage_information
    assert "10/01/2026" in extracted.manufacturing_date
    assert "09/01/2028" in extracted.expiry_date
    assert "CHILDREN" in extracted.warning_statements.upper()
    assert "gloves" in extracted.protective_equipment.lower()
    assert "water" in extracted.first_aid.lower()
    assert "24 hours" in extracted.reentry_interval.lower()
    assert "15 days" in extracted.preharvest_interval.lower()


def test_partial_label_does_not_hallucinate_missing_fields():
    """Verify missing fields strictly return 'Not detected on label'."""
    partial_ocr = "ACME SPRAY 20% EC\nTarget Pests: Bollworm"
    extracted = extract_pesticide_info(partial_ocr)
    assert extracted.expiry_date == NOT_DETECTED
    assert extracted.manufacturing_date == NOT_DETECTED
    assert extracted.first_aid == NOT_DETECTED
    assert extracted.registration_number == NOT_DETECTED


def test_rotated_label_ocr():
    """Verify rotated label images are auto-corrected and remain readable."""
    rotated_bytes = _create_synthetic_pesticide_label_bytes(rotate_90=True)
    ocr_res = extract_text_from_image(rotated_bytes, filename="rotated.png")
    assert ocr_res.success is True
    assert "Imidacloprid" in ocr_res.text


def test_4_blurry_or_unreadable_image():
    """Test handling of unclear/blank image without crashing."""
    blank_bytes = _create_blurry_blank_image_bytes()
    ocr_res = extract_text_from_image(blank_bytes, filename="blank.png")
    assert ocr_res.success is False
    assert "No readable text" in ocr_res.error_message


def test_5_unsupported_file_format():
    """Test rejection of unsupported file extensions and non-image bytes."""
    fake_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj"
    valid, err = validate_image_file(fake_pdf, "bottle_label.pdf")
    assert valid is False
    assert "Unsupported" in err

    ocr_res = extract_text_from_image(b"plain text file", filename="notes.txt")
    assert ocr_res.success is False
    assert "Unsupported" in ocr_res.error_message


def test_6_7_8_sqlite_save_retrieve_search_delete(tmp_path: Path):
    """Test saving, retrieving, searching, and deleting scans in SQLite."""
    db_file = tmp_path / "test_agriscan.db"
    init_db(db_file)

    extracted = extract_pesticide_info(
        "KISAN GUARD 17.8% SL\nActive Ingredient: Imidacloprid 17.8% SL\nDosage: 0.5 ml/L"
    )
    scan_id = save_scan(
        product_name=extracted.product_name,
        active_ingredients=extracted.active_ingredients,
        toxicity_level=extracted.toxicity_level,
        raw_ocr_text="KISAN GUARD 17.8% SL",
        ocr_confidence=88.5,
        extracted_info=extracted.product_dict(),
        safety_info=extracted.safety_dict(),
        ai_explanation="Simple farmer summary",
        language="English",
        db_path=db_file,
    )
    assert scan_id > 0

    all_rows = get_all_scans(db_path=db_file)
    assert len(all_rows) == 1
    assert all_rows[0]["product_name"] == extracted.product_name

    # Search match & non-match
    assert len(get_all_scans(search_query="Imidacloprid", db_path=db_file)) == 1
    assert len(get_all_scans(search_query="NonExistentChemXYZ", db_path=db_file)) == 0

    fetched = get_scan_by_id(scan_id, db_path=db_file)
    assert fetched is not None
    assert fetched["ocr_confidence"] == 88.5

    deleted = delete_scan(scan_id, db_path=db_file)
    assert deleted is True
    assert get_scan_by_id(scan_id, db_path=db_file) is None


def test_9_ai_explanation_when_configured():
    """Verify AI explanation uses configured provider cleanly when API key is provided."""
    extracted = extract_pesticide_info(
        "KISAN GUARD 17.8% SL\nActive Ingredient: Imidacloprid 17.8% SL\nDosage: 0.5 ml/L"
    )
    mock_response = MagicMock()
    mock_response.raise_for_status.return_value = None
    mock_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": "Imidacloprid 17.8% SL controls sucking pests. Use strictly 0.5 ml/L as on label."
                }
            }
        ]
    }

    with patch("modules.ai_explainer.requests.post", return_value=mock_response) as mock_post:
        res = generate_explanation(
            extracted=extracted,
            raw_ocr_text="KISAN GUARD 17.8% SL\nActive Ingredient: Imidacloprid 17.8% SL",
            target_language="English",
            config_overrides={
                "provider": "openai",
                "api_key": "test-key-123",
                "model": "gpt-4o-mini",
            },
        )
        assert mock_post.called
        assert res.mode == "ai"
        assert "Imidacloprid" in res.text


def test_10_offline_mode_without_api_key_and_exports(monkeypatch):
    """Verify offline rule-based explanation, translation fallback, and TXT/PDF generation without API key."""
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.setenv("AI_PROVIDER", "openai")

    extracted = extract_pesticide_info(
        "KISAN GUARD 17.8% SL\nActive Ingredient: Imidacloprid 17.8% SL\n"
        "Warning: Keep out of reach of children\nDosage: 0.5 ml/L"
    )
    res = generate_explanation(
        extracted=extracted,
        raw_ocr_text="KISAN GUARD 17.8% SL",
        target_language="English",
    )
    assert res.mode == "offline_fallback"
    assert "Imidacloprid" in res.text
    assert "SL meaning" in res.text

    # Verify translation preserves technical numbers & percentages without crashing
    translated, _ = translate_fields(extracted.product_dict(), "Hindi")
    assert "17.8%" in translated["concentration"]

    # Verify TXT & PDF reports generate valid bytes
    txt = generate_txt_report(
        product_info=extracted.product_dict(),
        safety_info=extracted.safety_dict(),
        explanation=res.text,
        raw_ocr_text="KISAN GUARD 17.8% SL",
    )
    assert "AGRISCAN" in txt

    pdf_bytes = generate_pdf_report(
        product_info=extracted.product_dict(),
        safety_info=extracted.safety_dict(),
        explanation=res.text,
        raw_ocr_text="KISAN GUARD 17.8% SL",
    )
    assert pdf_bytes.startswith(b"%PDF")


def test_11_vercel_analyze_api_endpoint(monkeypatch):
    """Verify Vercel /api/analyze logic works cleanly for valid and empty OCR inputs."""
    monkeypatch.delenv("AI_API_KEY", raising=False)

    empty_res = process_analyze_payload({"ocr_text": "", "language": "English"})
    assert empty_res["success"] is False
    assert "No readable text" in empty_res["error"]

    valid_res = process_analyze_payload(
        {
            "ocr_text": (
                "KISAN GUARD 17.8% SL\n"
                "Active Ingredient: Imidacloprid 17.8% SL\n"
                "Dosage: 0.5 ml/L\n"
                "Warning: Keep out of reach of children"
            ),
            "language": "English",
            "confidence": 87.4,
        }
    )
    assert valid_res["success"] is True
    assert "Imidacloprid" in valid_res["product_info"]["active_ingredients"]
    assert valid_res["explanation_mode"] == "offline_fallback"
    assert valid_res["confidence"] == 87.4

