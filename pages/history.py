"""
Scan History page for AgriScan.

Supports searching saved scans in SQLite, viewing full structured scan results,
downloading TXT/PDF reports, and deleting individual or all scan records.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from modules.ai_explainer import ExplanationResult
from modules.database import clear_all_scans, delete_scan, get_all_scans, get_scan_by_id
from modules.information_extractor import NOT_DETECTED, ExtractedLabelData
from modules.translator import t
from pages.scan import render_scan_results


def _record_to_extracted_data(record: dict) -> ExtractedLabelData:
    """Reconstruct an ExtractedLabelData instance from a saved SQLite row."""
    prod = record.get("extracted_info", {})
    safe = record.get("safety_info", {})
    data = ExtractedLabelData(
        product_name=prod.get("product_name", record.get("product_name", NOT_DETECTED)),
        active_ingredients=prod.get("active_ingredients", NOT_DETECTED),
        chemical_composition=prod.get("chemical_composition", NOT_DETECTED),
        concentration=prod.get("concentration", NOT_DETECTED),
        manufacturer=prod.get("manufacturer", NOT_DETECTED),
        registration_number=prod.get("registration_number", NOT_DETECTED),
        recommended_crops=prod.get("recommended_crops", NOT_DETECTED),
        target_pests=prod.get("target_pests", NOT_DETECTED),
        application_instructions=prod.get("application_instructions", NOT_DETECTED),
        dosage_information=prod.get("dosage_information", NOT_DETECTED),
        expiry_date=prod.get("expiry_date", NOT_DETECTED),
        manufacturing_date=prod.get("manufacturing_date", NOT_DETECTED),
        warning_statements=safe.get("warning_statements", NOT_DETECTED),
        protective_equipment=safe.get("protective_equipment", NOT_DETECTED),
        first_aid=safe.get("first_aid", NOT_DETECTED),
        toxicity_warnings=safe.get("toxicity_warnings", NOT_DETECTED),
        storage_precautions=safe.get("storage_precautions", NOT_DETECTED),
        environmental_precautions=safe.get("environmental_precautions", NOT_DETECTED),
        reentry_interval=safe.get("reentry_interval", NOT_DETECTED),
        preharvest_interval=safe.get("preharvest_interval", NOT_DETECTED),
        toxicity_level=record.get("toxicity_level", "Not specified on label"),
    )
    data.detected_product_fields = sum(1 for v in data.product_dict().values() if v != NOT_DETECTED)
    data.detected_safety_fields = sum(1 for v in data.safety_dict().values() if v != NOT_DETECTED)
    return data


def render() -> None:
    """Render the Scan History management page."""
    lang = st.session_state.get("language", "English")
    st.markdown(
        f"""
        <div class="agri-hero">
            <h1>{t('nav_history', lang)}</h1>
            <p>Search, review, export, or delete your previously scanned pesticide labels stored locally in SQLite.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    selected_id = st.session_state.get("selected_history_id")
    if selected_id is not None:
        record = get_scan_by_id(selected_id)
        if record:
            back_col, del_col = st.columns([3, 1])
            with back_col:
                if st.button("← Back to All Saved Scans"):
                    st.session_state.pop("selected_history_id", None)
                    st.rerun()
            with del_col:
                if st.button("Delete This Scan", type="secondary", width="stretch"):
                    delete_scan(selected_id)
                    st.session_state.pop("selected_history_id", None)
                    st.success("Scan deleted from history.")
                    st.rerun()

            img_bytes = None
            img_path = record.get("image_path") or ""
            if img_path and Path(img_path).is_file():
                img_bytes = Path(img_path).read_bytes()

            extracted = _record_to_extracted_data(record)
            explanation = ExplanationResult(
                text=record.get("ai_explanation") or "No explanation saved for this scan.",
                mode="offline_fallback",
                provider_label=f"Saved Explanation ({record.get('language', 'English')})",
            )
            render_scan_results(
                image_bytes=img_bytes,
                image_path=img_path,
                ocr_text=record.get("raw_ocr_text", ""),
                ocr_confidence=float(record.get("ocr_confidence", 0.0)),
                extracted=extracted,
                explanation_result=explanation,
                allow_save=False,
                key_prefix=f"history_{selected_id}",
            )
            return
        st.session_state.pop("selected_history_id", None)

    # Search & Clear Controls
    search_col, clear_col = st.columns([3, 1], vertical_alignment="bottom")
    with search_col:
        search_query = st.text_input(
            "Search scan history",
            placeholder="Search by product name, active ingredient, crop, or OCR text...",
            key="history_search_input",
        )
    with clear_col:
        if st.button("Clear All History", width="stretch"):
            st.session_state["confirm_clear_history"] = True

    if st.session_state.get("confirm_clear_history"):
        st.warning("Are you sure you want to permanently delete all saved scans?")
        c_yes, c_no = st.columns(2)
        with c_yes:
            if st.button("Yes, Delete All Scans", type="primary", width="stretch"):
                deleted_count = clear_all_scans()
                st.session_state.pop("confirm_clear_history", None)
                st.success(f"Deleted {deleted_count} scan(s).")
                st.rerun()
        with c_no:
            if st.button("Cancel", width="stretch"):
                st.session_state.pop("confirm_clear_history", None)
                st.rerun()

    scans = get_all_scans(search_query=search_query)

    if not scans:
        st.markdown(
            """
            <div class="agri-card" style="text-align:center; padding: 2rem;">
                <h4>No Matching Scans Found</h4>
                <p style="color:#526656;">Scan a pesticide bottle or packet and click <strong>Save Scan to History</strong> to store it here.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Scan a New Pesticide Label", type="primary"):
            st.session_state["current_page"] = "Scan Pesticide"
            st.rerun()
        return

    st.caption(f"Showing {len(scans)} saved scan(s).")

    for rec in scans:
        with st.container():
            col_info, col_actions = st.columns([3.2, 1.3], vertical_alignment="center")
            with col_info:
                crops = rec.get("extracted_info", {}).get("recommended_crops", NOT_DETECTED)
                dosage = rec.get("extracted_info", {}).get("dosage_information", NOT_DETECTED)
                st.markdown(
                    f"""
                    <div class="agri-card">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                            <strong style="font-size:1.08rem; color:#1B5E20;">#{rec['id']} — {rec['product_name']}</strong>
                            <span class="badge-pill badge-green">{rec['created_at']} • OCR {float(rec.get('ocr_confidence', 0)):.0f}%</span>
                        </div>
                        <div style="margin-top:0.45rem; font-size:0.9rem; color:#324535;">
                            <strong>Active Ingredient:</strong> {rec['active_ingredients']} &nbsp;|&nbsp;
                            <strong>Toxicity:</strong> {rec['toxicity_level']}<br>
                            <strong>Crops:</strong> {crops} &nbsp;|&nbsp; <strong>Dosage:</strong> {dosage}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with col_actions:
                if st.button("View Details", key=f"hist_view_{rec['id']}", type="primary", width="stretch"):
                    st.session_state["selected_history_id"] = rec["id"]
                    st.rerun()
                if st.button("Delete", key=f"hist_del_{rec['id']}", width="stretch"):
                    delete_scan(rec["id"])
                    st.success(f"Deleted scan #{rec['id']}.")
                    st.rerun()
