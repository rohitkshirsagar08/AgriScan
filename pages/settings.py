"""
Settings & Diagnostics page for AgriScan.

Allows configuring preferred language, testing or setting session-level AI
credentials (without writing secrets to disk), and viewing OCR/database status.
"""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

from modules.ai_explainer import load_ai_config
from modules.database import DEFAULT_DB_PATH, get_scan_stats
from modules.ocr_engine import configure_tesseract, get_available_tesseract_langs
from modules.translator import SUPPORTED_LANGUAGES, t


def render() -> None:
    """Render the Settings page."""
    lang = st.session_state.get("language", "English")
    st.markdown(
        f"""
        <div class="agri-hero">
            <h1>{t('nav_settings', lang)}</h1>
            <p>Configure language preferences, optional AI explanation provider, and inspect OCR/database diagnostics.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Language preference
    st.markdown("### Language Settings")
    selected_lang = st.selectbox(
        "Default Application Language",
        SUPPORTED_LANGUAGES,
        index=SUPPORTED_LANGUAGES.index(lang) if lang in SUPPORTED_LANGUAGES else 0,
        key="settings_language_select",
    )
    if selected_lang != lang:
        st.session_state["language"] = selected_lang
        st.success(f"Language updated to {selected_lang}.")
        st.rerun()

    st.divider()

    # Optional AI Configuration (session-only overrides + .env status)
    st.markdown("### AI Explanation Service Configuration")
    st.caption(
        "For production use, set `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, and `AI_BASE_URL` in your `.env` file. "
        "Any values entered below apply only to your current browser session and are never written to disk."
    )

    current_cfg = load_ai_config(st.session_state.get("ai_overrides", {}))
    if current_cfg.is_configured:
        st.success(f"AI Explanation Active: `{current_cfg.provider}` using model `{current_cfg.model}`")
    else:
        st.info(
            "Running in **Offline OCR + Rule-Based Summary Mode** (no AI API key configured). "
            "All OCR, extraction, safety warnings, and scan history features work normally."
        )

    with st.form("ai_settings_form"):
        providers = ["openai", "gemini", "openai_compatible", "ollama"]
        prov_idx = providers.index(current_cfg.provider) if current_cfg.provider in providers else 0
        provider = st.selectbox("AI Provider", providers, index=prov_idx)
        model = st.text_input("Model Name", value=current_cfg.model)
        api_key = st.text_input(
            "Session API Key (optional; leave blank to use .env or offline mode)",
            value=st.session_state.get("ai_overrides", {}).get("api_key", ""),
            type="password",
        )
        base_url = st.text_input(
            "Custom Base URL (for openai_compatible or ollama, e.g. http://localhost:11434/v1)",
            value=current_cfg.base_url,
        )

        col1, col2 = st.columns(2)
        with col1:
            save_btn = st.form_submit_button("Apply Session AI Settings", type="primary", width="stretch")
        with col2:
            reset_btn = st.form_submit_button("Reset to .env Defaults", width="stretch")

        if save_btn:
            st.session_state["ai_overrides"] = {
                "provider": provider,
                "model": model.strip(),
                "api_key": api_key.strip(),
                "base_url": base_url.strip(),
            }
            st.success("Session AI configuration updated.")
            st.rerun()
        if reset_btn:
            st.session_state.pop("ai_overrides", None)
            st.info("Reverted to environment (.env) defaults.")
            st.rerun()

    st.divider()

    # System Diagnostics
    st.markdown("### System & OCR Diagnostics")
    tess_path = configure_tesseract()
    avail_langs = get_available_tesseract_langs()
    stats = get_scan_stats()
    db_size_kb = (DEFAULT_DB_PATH.stat().st_size / 1024.0) if DEFAULT_DB_PATH.is_file() else 0.0

    d1, d2 = st.columns(2)
    with d1:
        st.markdown(
            f"""
            <div class="agri-card">
                <h4>Tesseract OCR Status</h4>
                <p><strong>Binary Path:</strong> <code>{tess_path or 'Not Found'}</code></p>
                <p><strong>English Pack (eng):</strong> {'Installed' if 'eng' in avail_langs else 'Missing'}</p>
                <p><strong>Hindi Pack (hin):</strong> {'Installed' if 'hin' in avail_langs else 'Not installed'}</p>
                <p><strong>Marathi Pack (mar):</strong> {'Installed' if 'mar' in avail_langs else 'Not installed'}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with d2:
        env_key_present = bool(os.getenv("AI_API_KEY", "").strip())
        st.markdown(
            f"""
            <div class="agri-card">
                <h4>Database & Environment</h4>
                <p><strong>SQLite Path:</strong> <code>{DEFAULT_DB_PATH}</code></p>
                <p><strong>Database Size:</strong> {db_size_kb:.1f} KB ({stats['total_scans']} saved scans)</p>
                <p><strong>.env AI_API_KEY:</strong> {'Configured' if env_key_present else 'Not set (Offline fallback enabled)'}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
