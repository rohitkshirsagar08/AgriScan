"""
Downloadable TXT and PDF report generator for AgriScan.

Produces structured reports that clearly separate OCR-extracted label data
from AI-generated or simplified explanations, and always include a verification
disclaimer.
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Dict

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from modules.information_extractor import PRODUCT_FIELD_LABELS, SAFETY_FIELD_LABELS


def generate_txt_report(
    product_info: Dict[str, str],
    safety_info: Dict[str, str],
    explanation: str,
    raw_ocr_text: str,
    language: str = "English",
    explanation_source: str = "Simplified Explanation",
    toxicity_level: str = "Not specified on label",
) -> str:
    """Build a plain-text report suitable for download or clipboard copying."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "============================================================",
        "AGRISCAN - PESTICIDE LABEL ANALYSIS REPORT",
        "============================================================",
        f"Generated At : {timestamp}",
        f"Language     : {language}",
        f"Toxicity Tag : {toxicity_level}",
        "",
        "IMPORTANT DISCLAIMER:",
        "OCR-extracted text is NOT guaranteed to be 100% error-free.",
        "Always verify dosage, crop suitability, and safety instructions",
        "against the physical product label before mixing or spraying.",
        "",
        "------------------------------------------------------------",
        "1. EXTRACTED PRODUCT INFORMATION (FROM OCR)",
        "------------------------------------------------------------",
    ]
    for key, label in PRODUCT_FIELD_LABELS.items():
        lines.append(f"{label}: {product_info.get(key, 'Not detected on label')}")

    lines.extend(
        [
            "",
            "------------------------------------------------------------",
            "2. SAFETY INFORMATION & WARNINGS (FROM OCR)",
            "------------------------------------------------------------",
        ]
    )
    for key, label in SAFETY_FIELD_LABELS.items():
        lines.append(f"{label}: {safety_info.get(key, 'Not detected on label')}")

    lines.extend(
        [
            "",
            "------------------------------------------------------------",
            f"3. SIMPLIFIED EXPLANATION ({explanation_source.upper()})",
            "------------------------------------------------------------",
            explanation or "No explanation generated.",
            "",
            "------------------------------------------------------------",
            "4. RAW OCR TEXT",
            "------------------------------------------------------------",
            raw_ocr_text or "(empty)",
            "",
        ]
    )
    return "\n".join(lines)


def _find_unicode_font() -> str:
    """Locate a system TrueType font supporting Unicode (including Devanagari if available)."""
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/Kohinoor.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path) and path.lower().endswith(".ttf"):
            return path
    return ""


def _safe_latin1(text: str) -> str:
    """Fallback sanitizer when only built-in Latin-1 PDF fonts are available."""
    replacements = {
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u00b0": " deg ",
    }
    cleaned = text or ""
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


def generate_pdf_report(
    product_info: Dict[str, str],
    safety_info: Dict[str, str],
    explanation: str,
    raw_ocr_text: str,
    language: str = "English",
    explanation_source: str = "Simplified Explanation",
    toxicity_level: str = "Not specified on label",
) -> bytes:
    """Generate a formatted PDF report and return raw PDF bytes."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    unicode_font_path = _find_unicode_font()
    use_unicode = False
    if unicode_font_path:
        try:
            pdf.add_font("AgriUnicode", "", unicode_font_path)
            pdf.add_font("AgriUnicode", "B", unicode_font_path)
            use_unicode = True
        except Exception:
            use_unicode = False

    font_family = "AgriUnicode" if use_unicode else "Helvetica"

    def write_text(txt: str) -> str:
        return txt if use_unicode else _safe_latin1(txt)

    # Header banner
    pdf.set_fill_color(27, 94, 32)
    pdf.rect(0, 0, 210, 28, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(font_family, "B", 16)
    pdf.set_xy(12, 8)
    pdf.cell(
        0,
        8,
        write_text("AgriScan - Pesticide Label Report"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_font(font_family, "", 9)
    pdf.set_x(12)
    pdf.cell(
        0,
        6,
        write_text(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Language: {language} | Toxicity: {toxicity_level}"
        ),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    pdf.ln(10)
    pdf.set_text_color(120, 40, 20)
    pdf.set_font(font_family, "B", 9)
    pdf.multi_cell(
        0,
        5,
        write_text(
            "Verification Notice: OCR-extracted results are not guaranteed verified facts. "
            "Always confirm dosage and safety warnings on the physical pesticide bottle."
        ),
    )
    pdf.ln(4)

    def add_section_heading(title: str) -> None:
        pdf.set_fill_color(232, 245, 233)
        pdf.set_text_color(27, 94, 32)
        pdf.set_font(font_family, "B", 12)
        pdf.cell(
            0,
            8,
            write_text(f"  {title}"),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
            fill=True,
        )
        pdf.ln(2)
        pdf.set_text_color(30, 30, 30)

    add_section_heading("1. Extracted Product Information (OCR)")
    for key, label in PRODUCT_FIELD_LABELS.items():
        val = product_info.get(key, "Not detected on label")
        pdf.set_font(font_family, "B", 10)
        pdf.write(5, write_text(f"{label}: "))
        pdf.set_font(font_family, "", 10)
        pdf.multi_cell(0, 5, write_text(val))

    pdf.ln(4)
    add_section_heading("2. Safety Information & Warnings (OCR)")
    for key, label in SAFETY_FIELD_LABELS.items():
        val = safety_info.get(key, "Not detected on label")
        pdf.set_font(font_family, "B", 10)
        pdf.write(5, write_text(f"{label}: "))
        pdf.set_font(font_family, "", 10)
        pdf.multi_cell(0, 5, write_text(val))

    pdf.ln(4)
    add_section_heading(f"3. Farmer-Friendly Explanation ({explanation_source})")
    pdf.set_font(font_family, "", 10)
    clean_exp = (explanation or "No explanation generated.").replace("### ", "").replace("**", "")
    pdf.multi_cell(0, 5, write_text(clean_exp))

    pdf.ln(4)
    add_section_heading("4. Raw OCR Extracted Text")
    pdf.set_font(font_family, "", 9)
    pdf.multi_cell(0, 4.5, write_text(raw_ocr_text or "(empty)"))

    raw_output = pdf.output()
    return bytes(raw_output) if isinstance(raw_output, (bytes, bytearray)) else raw_output.encode("latin-1")
