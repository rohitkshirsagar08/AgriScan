"""
Main Dashboard page for AgriScan.

Displays the AgriScan branding, welcome overview, prominent "Scan New Label"
CTA, quick upload/camera scan triggers, recent scan history from SQLite,
and essential pesticide safety reminders.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from modules.ai_explainer import load_ai_config
from modules.database import get_all_scans, get_scan_stats
from modules.image_processing import validate_image_file
from modules.ocr_engine import configure_tesseract
from modules.translator import t

LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "logo.png"


def render() -> None:
    """Render the AgriScan main dashboard."""
    lang = st.session_state.get("language", "English")

    # Hero Section with Logo + Welcome Heading
    logo_col, hero_col = st.columns([0.16, 0.84], vertical_alignment="center")
    with logo_col:
        if LOGO_PATH.is_file():
            st.image(str(LOGO_PATH), width=92)
    with hero_col:
        st.markdown(
            f"""
            <div class="agri-hero">
                <h1>AgriScan — {t('welcome_title', lang)}</h1>
                <p>{t('welcome_desc', lang)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Prominent Primary CTA + System Status Cards
    stats = get_scan_stats()
    ai_cfg = load_ai_config(st.session_state.get("ai_overrides", {}))
    ocr_ready = configure_tesseract() is not None

    cta_col, stat1, stat2, stat3 = st.columns([1.3, 1, 1, 1])
    with cta_col:
        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
        if st.button(f"🔍  {t('scan_new_btn', lang)}", type="primary", width="stretch"):
            st.session_state["current_page"] = "Scan Pesticide"
            st.rerun()
        st.caption("Upload a bottle photo or scan directly with your camera.")

    with stat1:
        st.markdown(
            f"""
            <div class="agri-stat-card">
                <div class="agri-stat-label">Saved Scans</div>
                <div class="agri-stat-value">{stats['total_scans']}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with stat2:
        st.markdown(
            f"""
            <div class="agri-stat-card">
                <div class="agri-stat-label">OCR Engine</div>
                <div class="agri-stat-value">{'Ready' if ocr_ready else 'Missing'}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with stat3:
        st.markdown(
            f"""
            <div class="agri-stat-card">
                <div class="agri-stat-label">AI Explanation</div>
                <div class="agri-stat-value">{'AI Active' if ai_cfg.is_configured else 'Offline Mode'}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Quick Upload & Camera Section directly on Dashboard
    up_col, cam_col = st.columns(2, gap="large")
    with up_col:
        st.markdown('<div class="agri-card"><h4>Quick Image Upload</h4>', unsafe_allow_html=True)
        dash_upload = st.file_uploader(
            "Upload pesticide label (JPG, JPEG, PNG)",
            type=None,
            key="dash_quick_upload",
        )
        if dash_upload is not None:
            raw_bytes = dash_upload.getvalue()
            valid, err = validate_image_file(raw_bytes, dash_upload.name)
            if not valid:
                st.error(err)
            else:
                st.image(raw_bytes, width="stretch")
                if st.button("Proceed to Scan Uploaded Image", type="primary", width="stretch"):
                    st.session_state["active_scan_image"] = raw_bytes
                    st.session_state["active_scan_filename"] = dash_upload.name
                    st.session_state.pop("active_scan_result", None)
                    st.session_state["current_page"] = "Scan Pesticide"
                    st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    with cam_col:
        st.markdown('<div class="agri-card"><h4>Camera Scanning</h4>', unsafe_allow_html=True)
        dash_cam = st.camera_input("Capture bottle or packet label", key="dash_quick_camera")
        if dash_cam is not None:
            cam_bytes = dash_cam.getvalue()
            if st.button("Proceed to Scan Captured Photo", type="primary", width="stretch"):
                st.session_state["active_scan_image"] = cam_bytes
                st.session_state["active_scan_filename"] = dash_cam.name or "camera_capture.jpg"
                st.session_state.pop("active_scan_result", None)
                st.session_state["current_page"] = "Scan Pesticide"
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    # Recent Scan History & Quick Safety Guidelines
    hist_col, safe_col = st.columns([1.3, 1], gap="large")

    with hist_col:
        st.markdown("### Recent Scan History")
        recent_scans = get_all_scans(limit=4)
        if not recent_scans:
            st.markdown(
                """
                <div class="agri-card">
                    <h5>No Scans Saved Yet</h5>
                    <p style="color:#526656; margin-bottom:0;">
                        Your scanned pesticide labels will appear here once you extract and save them.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            for item in recent_scans:
                c1, c2 = st.columns([3, 1], vertical_alignment="center")
                with c1:
                    st.markdown(
                        f"""
                        <div class="agri-field-box">
                            <div class="agri-field-label">{item['created_at']} • {item.get('language', 'English')}</div>
                            <div class="agri-field-value"><strong>{item['product_name']}</strong><br>
                            <span style="font-size:0.85rem; color:#526656;">Active: {item['active_ingredients']}</span></div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with c2:
                    if st.button("Open", key=f"dash_open_{item['id']}", width="stretch"):
                        st.session_state["selected_history_id"] = item["id"]
                        st.session_state["current_page"] = "Scan History"
                        st.rerun()

            if st.button("View All Scan History", width="stretch"):
                st.session_state["current_page"] = "Scan History"
                st.rerun()

    with safe_col:
        st.markdown("### Quick Safety Reminders")
        st.markdown(
            """
            <div class="safety-banner-danger">
                <strong>Always Check Before Mixing</strong><br>
                Never exceed the dosage printed on the official bottle label.
            </div>
            <div class="safety-banner-warning">
                <strong>Wear Protective Gear (PPE)</strong><br>
                Use chemical-resistant gloves, mask/respirator, goggles, and full sleeves while spraying.
            </div>
            <div class="safety-banner-tip">
                <strong>Respect Harvest Waiting Periods</strong><br>
                Follow the Pre-Harvest Interval (PHI) and Re-entry Interval (REI) before harvesting or entering sprayed fields.
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Read Full Safety Guidelines", width="stretch"):
            st.session_state["current_page"] = "Safety Guidelines"
            st.rerun()
