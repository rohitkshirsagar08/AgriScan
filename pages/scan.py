"""
Scan Pesticide page and reusable Scan Results renderer for AgriScan.

Handles JPG/JPEG/PNG upload, camera capture, image preview, remove/replace,
real OpenCV + Tesseract OCR processing, structured field extraction, safety
highlighting, configurable AI explanation, multi-language translation, SQLite
saving, copyable text, and TXT/PDF report downloads.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

import streamlit as st

from modules.ai_explainer import ExplanationResult, generate_explanation
from modules.database import save_scan
from modules.image_processing import validate_image_file
from modules.information_extractor import (
    NOT_DETECTED,
    PRODUCT_FIELD_LABELS,
    SAFETY_FIELD_LABELS,
    ExtractedLabelData,
    extract_pesticide_info,
)
from modules.ocr_engine import OCRResult, extract_text_from_image
from modules.report_generator import generate_pdf_report, generate_txt_report
from modules.translator import SUPPORTED_LANGUAGES, field_label, t, translate_fields, translate_text_block

UPLOADS_DIR = Path(__file__).resolve().parent.parent / "uploads"


def _toxicity_badge_html(toxicity_level: str) -> str:
    """Return a color-coded HTML badge matching the detected toxicity level."""
    lower = (toxicity_level or "").lower()
    if "extremely" in lower or "highly" in lower:
        css_class = "badge-red"
    elif "moderately" in lower:
        css_class = "badge-amber"
    elif "slightly" in lower or "caution" in lower:
        css_class = "badge-green"
    else:
        css_class = "badge-amber"
    return f'<span class="badge-pill {css_class}">Toxicity: {toxicity_level}</span>'


def _render_field_grid(
    fields: Dict[str, str],
    keys_subset: list[str],
    language: str,
    columns: int = 2,
) -> None:
    """Render structured label fields inside clean rounded cards."""
    not_detected_localized = t("not_detected", language)
    cols = st.columns(columns)
    for idx, key in enumerate(keys_subset):
        label = field_label(key, language)
        value = fields.get(key, NOT_DETECTED)
        is_missing = value in (NOT_DETECTED, not_detected_localized, "")
        display_val = not_detected_localized if is_missing else value
        val_class = "agri-field-value agri-field-missing" if is_missing else "agri-field-value"
        with cols[idx % columns]:
            st.markdown(
                f"""
                <div class="agri-field-box">
                    <div class="agri-field-label">{label}</div>
                    <div class="{val_class}">{display_val}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _save_uploaded_image_file(file_bytes: bytes, original_name: str) -> str:
    """Persist scanned image into uploads/ and return its file path string."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    ext = Path(original_name or "scan.png").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png"}:
        ext = ".png"
    filename = f"scan_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}{ext}"
    dest = UPLOADS_DIR / filename
    dest.write_bytes(file_bytes)
    return str(dest)


def _get_ai_overrides() -> Dict[str, str]:
    """Return session-level AI settings overrides if configured in Settings."""
    return st.session_state.get("ai_overrides", {})


def render_scan_results(
    image_bytes: Optional[bytes],
    image_path: str,
    ocr_text: str,
    ocr_confidence: float,
    extracted: ExtractedLabelData,
    explanation_result: ExplanationResult,
    warnings: Optional[list[str]] = None,
    preprocessed_preview=None,
    allow_save: bool = True,
    original_filename: str = "label.png",
    key_prefix: str = "scan",
) -> None:
    """Render full structured scan results with translation, save, copy, and download."""
    warnings = warnings or []
    current_lang = st.session_state.get("language", "English")

    # Top verification disclaimer
    st.warning(t("ocr_disclaimer", current_lang))

    for warn in warnings:
        st.info(f"Image/OCR Note: {warn}")

    # Header bar with language selector right on the results view
    top_col1, top_col2 = st.columns([2.2, 1])
    with top_col1:
        st.markdown(
            f"### {extracted.product_name if extracted.product_name != NOT_DETECTED else 'Scanned Pesticide Label'}"
        )
        st.markdown(
            f"{_toxicity_badge_html(extracted.toxicity_level)} &nbsp; "
            f'<span class="badge-pill badge-green">OCR Confidence: {ocr_confidence:.1f}%</span> &nbsp; '
            f'<span class="badge-pill badge-green">Detected Fields: {extracted.detected_product_fields + extracted.detected_safety_fields}/20</span>',
            unsafe_allow_html=True,
        )
    with top_col2:
        selected_lang = st.selectbox(
            "Translate Results Language",
            SUPPORTED_LANGUAGES,
            index=SUPPORTED_LANGUAGES.index(current_lang) if current_lang in SUPPORTED_LANGUAGES else 0,
            key=f"{key_prefix}_results_lang",
        )
        if selected_lang != current_lang:
            st.session_state["language"] = selected_lang
            current_lang = selected_lang

    # Translate fields if Hindi or Marathi is selected
    product_fields = extracted.product_dict()
    safety_fields = extracted.safety_dict()
    explanation_text = explanation_result.text

    if current_lang != "English":
        cache_key = f"{key_prefix}_trans_{current_lang}_{hash(ocr_text)}_{hash(explanation_text)}"
        if cache_key not in st.session_state:
            with st.spinner(f"Translating extracted information into {current_lang}..."):
                tr_prod, note_prod = translate_fields(product_fields, current_lang, _get_ai_overrides())
                tr_safe, _ = translate_fields(safety_fields, current_lang, _get_ai_overrides())
                tr_exp = (
                    explanation_text
                    if explanation_result.mode == "ai"
                    else translate_text_block(explanation_text, current_lang)
                )
                st.session_state[cache_key] = (tr_prod, tr_safe, tr_exp, note_prod)
        product_fields, safety_fields, explanation_text, trans_note = st.session_state[cache_key]
        if trans_note:
            st.caption(trans_note)

    # Preview + Quick Summary Row
    preview_col, summary_col = st.columns([1, 1.8], gap="large")
    with preview_col:
        st.markdown("#### Label Image Preview")
        if image_bytes:
            st.image(image_bytes, width="stretch", caption="Uploaded pesticide label")
        elif image_path and Path(image_path).is_file():
            st.image(image_path, width="stretch", caption="Saved pesticide label")
        else:
            st.info("No image preview stored for this record.")

        if preprocessed_preview is not None:
            with st.expander("View OpenCV Preprocessed Image (for OCR)"):
                st.image(preprocessed_preview, width="stretch", caption="Enhanced OCR input")

    with summary_col:
        st.markdown(f"#### {t('product_info_header', current_lang)} *(From OCR)*")
        _render_field_grid(
            product_fields,
            ["product_name", "manufacturer", "registration_number", "manufacturing_date", "expiry_date"],
            current_lang,
            columns=2,
        )

        st.markdown(f"#### {t('composition_header', current_lang)} *(From OCR)*")
        _render_field_grid(
            product_fields,
            ["active_ingredients", "concentration", "chemical_composition"],
            current_lang,
            columns=2,
        )

    st.divider()

    # Dosage & Usage Section
    st.markdown(f"#### {t('dosage_header', current_lang)} *(From OCR)*")
    _render_field_grid(
        product_fields,
        ["recommended_crops", "target_pests", "dosage_information", "application_instructions"],
        current_lang,
        columns=2,
    )

    # Safety Warnings Section
    st.markdown(f"#### {t('safety_header', current_lang)} *(From OCR)*")
    warn_val = safety_fields.get("warning_statements", NOT_DETECTED)
    tox_val = safety_fields.get("toxicity_warnings", NOT_DETECTED)
    if warn_val not in (NOT_DETECTED, t("not_detected", current_lang)):
        st.markdown(
            f'<div class="safety-banner-danger"><strong>Warning Statements:</strong><br>{warn_val}</div>',
            unsafe_allow_html=True,
        )
    if tox_val not in (NOT_DETECTED, t("not_detected", current_lang)):
        st.markdown(
            f'<div class="safety-banner-warning"><strong>Toxicity Alert:</strong><br>{tox_val}</div>',
            unsafe_allow_html=True,
        )

    _render_field_grid(
        safety_fields,
        list(SAFETY_FIELD_LABELS.keys()),
        current_lang,
        columns=2,
    )

    st.divider()

    # AI Explanation Section (clearly distinguished from OCR facts)
    st.markdown(f"#### {t('ai_header', current_lang)}")
    if explanation_result.mode == "ai":
        st.caption(f"Source: AI-Generated Explanation via {explanation_result.provider_label} (grounded strictly in extracted OCR text)")
    else:
        st.caption(f"Source: {explanation_result.provider_label}")
        if explanation_result.warning:
            st.info(explanation_result.warning)

    st.markdown(f'<div class="agri-card">{explanation_text}</div>', unsafe_allow_html=True)

    # Raw OCR text expander
    with st.expander(t("raw_ocr_header", current_lang)):
        st.text_area(
            "OCR Text",
            value=ocr_text,
            height=200,
            disabled=True,
            key=f"{key_prefix}_raw_ocr_view",
            label_visibility="collapsed",
        )

    # Generate downloadable reports
    txt_report = generate_txt_report(
        product_info=product_fields,
        safety_info=safety_fields,
        explanation=explanation_text,
        raw_ocr_text=ocr_text,
        language=current_lang,
        explanation_source=explanation_result.provider_label,
        toxicity_level=extracted.toxicity_level,
    )
    pdf_bytes = generate_pdf_report(
        product_info=product_fields,
        safety_info=safety_fields,
        explanation=explanation_text,
        raw_ocr_text=ocr_text,
        language=current_lang,
        explanation_source=explanation_result.provider_label,
        toxicity_level=extracted.toxicity_level,
    )

    # Action bar: Save, Download TXT, Download PDF, Copy text
    st.markdown("#### Actions & Export")
    act1, act2, act3, act4 = st.columns(4)

    with act1:
        if allow_save:
            already_saved = st.session_state.get("last_saved_scan_hash") == hash(ocr_text)
            if st.button(
                "Saved to History" if already_saved else t("save_scan_btn", current_lang),
                type="primary",
                width="stretch",
                disabled=already_saved,
                key=f"{key_prefix}_save_btn",
            ):
                saved_path = ""
                if image_bytes:
                    saved_path = _save_uploaded_image_file(image_bytes, original_filename)
                scan_id = save_scan(
                    product_name=extracted.product_name,
                    active_ingredients=extracted.active_ingredients,
                    toxicity_level=extracted.toxicity_level,
                    raw_ocr_text=ocr_text,
                    ocr_confidence=ocr_confidence,
                    extracted_info=extracted.product_dict(),
                    safety_info=extracted.safety_dict(),
                    ai_explanation=explanation_text,
                    language=current_lang,
                    image_path=saved_path,
                )
                st.session_state["last_saved_scan_hash"] = hash(ocr_text)
                st.success(f"Scan saved to history (ID #{scan_id}).")
        else:
            st.button("Saved Record", disabled=True, width="stretch", key=f"{key_prefix}_saved_disabled")

    with act2:
        safe_name = (extracted.product_name if extracted.product_name != NOT_DETECTED else "agriscan_report").replace(" ", "_")[:30]
        st.download_button(
            label=t("download_txt_btn", current_lang),
            data=txt_report.encode("utf-8"),
            file_name=f"{safe_name}_report.txt",
            mime="text/plain",
            width="stretch",
            key=f"{key_prefix}_dl_txt",
        )

    with act3:
        st.download_button(
            label=t("download_pdf_btn", current_lang),
            data=pdf_bytes,
            file_name=f"{safe_name}_report.pdf",
            mime="application/pdf",
            width="stretch",
            key=f"{key_prefix}_dl_pdf",
        )

    with act4:
        if st.button("Copy Extracted Info", width="stretch", key=f"{key_prefix}_copy_toggle"):
            st.session_state[f"{key_prefix}_show_copy_box"] = not st.session_state.get(
                f"{key_prefix}_show_copy_box", False
            )

    if st.session_state.get(f"{key_prefix}_show_copy_box", False):
        st.caption("Click the copy icon in the top-right corner of the box below to copy the full summary:")
        st.code(txt_report, language="text")


def render() -> None:
    """Render the Scan Pesticide page."""
    current_lang = st.session_state.get("language", "English")
    st.markdown(
        f"""
        <div class="agri-hero">
            <h1>{t('nav_scan', current_lang)}</h1>
            <p>Upload a clear photo (JPG, JPEG, PNG) or capture one with your camera to extract product details, safety warnings, and simple guidance.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("Tips for Best Scanning Accuracy", expanded=False):
        st.markdown(
            """
            1. **Good Lighting:** Scan in bright daylight or under indoor lighting without glare.
            2. **Flat & Sharp Focus:** Hold the camera steady directly facing the label text.
            3. **Scan Key Sections:** If the bottle is curved, take a close photo of the **Ingredients / Dosage / Safety** section.
            """
        )

    tab_upload, tab_camera = st.tabs(["Upload Label Image", "Camera Capture"])

    with tab_upload:
        uploaded_file = st.file_uploader(
            "Choose a pesticide label image (JPG, JPEG, PNG)",
            type=None,  # Accept any so we validate explicitly with a clear user error message
            key="scan_file_uploader",
            help="Supported formats: JPG, JPEG, PNG (max 15 MB).",
        )
        if uploaded_file is not None:
            file_bytes = uploaded_file.getvalue()
            is_valid, err = validate_image_file(file_bytes, uploaded_file.name)
            if not is_valid:
                st.error(err)
            else:
                st.session_state["active_scan_image"] = file_bytes
                st.session_state["active_scan_filename"] = uploaded_file.name

    with tab_camera:
        camera_photo = st.camera_input("Take a photo of the pesticide label", key="scan_camera_input")
        if camera_photo is not None:
            st.session_state["active_scan_image"] = camera_photo.getvalue()
            st.session_state["active_scan_filename"] = camera_photo.name or "camera_capture.jpg"

    active_bytes = st.session_state.get("active_scan_image")
    active_filename = st.session_state.get("active_scan_filename", "label.png")

    if not active_bytes:
        st.markdown(
            """
            <div class="agri-card" style="text-align:center; padding: 2rem;">
                <h4>No Image Selected Yet</h4>
                <p style="color:#526656;">Upload a JPG/PNG pesticide label image or use Camera Capture above to get started.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # Preview & action controls before running OCR
    st.markdown("### Image Preview")
    prev_col, ctrl_col = st.columns([1.2, 1], gap="large")
    with prev_col:
        st.image(active_bytes, width="stretch", caption=f"Selected: {active_filename}")

    with ctrl_col:
        st.markdown("#### Ready to Scan")
        ocr_lang_hint = st.selectbox(
            "Label Text Language (OCR)",
            SUPPORTED_LANGUAGES,
            index=SUPPORTED_LANGUAGES.index(current_lang) if current_lang in SUPPORTED_LANGUAGES else 0,
            key="ocr_lang_hint",
        )
        run_clicked = st.button("Extract & Analyze Label", type="primary", width="stretch")
        if st.button("Remove / Replace Image", width="stretch"):
            for k in (
                "active_scan_image",
                "active_scan_filename",
                "active_scan_result",
                "last_saved_scan_hash",
            ):
                st.session_state.pop(k, None)
            st.rerun()

    if run_clicked:
        with st.spinner("Preprocessing image, running OCR extraction, and building farmer-friendly summary..."):
            ocr_result: OCRResult = extract_text_from_image(
                active_bytes,
                filename=active_filename,
                language_hint=ocr_lang_hint,
            )
            if not ocr_result.success:
                st.session_state["active_scan_result"] = {"ocr_result": ocr_result}
            else:
                extracted = extract_pesticide_info(ocr_result.text)
                explanation = generate_explanation(
                    extracted=extracted,
                    raw_ocr_text=ocr_result.text,
                    target_language=current_lang,
                    config_overrides=_get_ai_overrides(),
                )
                st.session_state["active_scan_result"] = {
                    "ocr_result": ocr_result,
                    "extracted": extracted,
                    "explanation": explanation,
                    "image_hash": hash(active_bytes),
                }
                st.session_state.pop("last_saved_scan_hash", None)

    result_bundle = st.session_state.get("active_scan_result")
    if result_bundle:
        ocr_res: OCRResult = result_bundle["ocr_result"]
        if not ocr_res.success:
            st.error(ocr_res.error_message)
            for warn in ocr_res.warnings:
                st.warning(warn)
            if ocr_res.preprocessed_preview is not None:
                with st.expander("View Preprocessed Image"):
                    st.image(ocr_res.preprocessed_preview, width="stretch")
        else:
            st.divider()
            render_scan_results(
                image_bytes=active_bytes,
                image_path="",
                ocr_text=ocr_res.text,
                ocr_confidence=ocr_res.confidence,
                extracted=result_bundle["extracted"],
                explanation_result=result_bundle["explanation"],
                warnings=ocr_res.warnings,
                preprocessed_preview=ocr_res.preprocessed_preview,
                allow_save=True,
                original_filename=active_filename,
                key_prefix="live_scan",
            )
