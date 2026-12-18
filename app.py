"""
AgriScan – AI-Powered Pesticide Label Reader
Main Streamlit application entrypoint and navigation shell.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from modules.ai_explainer import load_ai_config
from modules.database import init_db
from modules.translator import SUPPORTED_LANGUAGES, t
from pages import about, dashboard, history, safety, scan, settings

# Load environment variables from .env if present (never hardcode secrets)
load_dotenv()

APP_DIR = Path(__file__).resolve().parent
CSS_PATH = APP_DIR / "assets" / "styles.css"
LOGO_PATH = APP_DIR / "assets" / "logo.png"

NAV_ITEMS = [
    ("Dashboard", "🏠", "nav_dashboard"),
    ("Scan Pesticide", "📷", "nav_scan"),
    ("Scan History", "🗂️", "nav_history"),
    ("Safety Guidelines", "🛡️", "nav_safety"),
    ("About AgriScan", "ℹ️", "nav_about"),
    ("Settings", "⚙️", "nav_settings"),
]


def _inject_custom_css() -> None:
    """Load custom stylesheet from assets/styles.css."""
    if CSS_PATH.is_file():
        css_content = CSS_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css_content}</style>", unsafe_allow_html=True)


def _init_session_state() -> None:
    """Ensure required session state keys and SQLite database exist."""
    init_db()
    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "Dashboard"
    if "language" not in st.session_state:
        st.session_state["language"] = "English"


def _render_sidebar() -> None:
    """Render AgriScan branding, navigation menu, language selector, and AI status."""
    current_lang = st.session_state["language"]
    current_page = st.session_state["current_page"]

    with st.sidebar:
        brand_col1, brand_col2 = st.columns([0.32, 0.68], vertical_alignment="center")
        with brand_col1:
            if LOGO_PATH.is_file():
                st.image(str(LOGO_PATH), width=58)
        with brand_col2:
            st.markdown(
                f"""
                <div style="line-height:1.2;">
                    <div style="font-size:1.3rem; font-weight:700; color:#FFFFFF;">AgriScan</div>
                    <div style="font-size:0.75rem; color:#D1D5DB;">{t('app_subtitle', current_lang)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("<hr style='border-color: rgba(255,255,255,0.18); margin: 0.9rem 0;'>", unsafe_allow_html=True)

        for page_key, icon, label_key in NAV_ITEMS:
            is_active = current_page == page_key
            btn_type = "primary" if is_active else "secondary"
            if st.button(
                f"{icon}  {t(label_key, current_lang)}",
                key=f"nav_btn_{page_key}",
                type=btn_type,
                width="stretch",
            ):
                st.session_state["current_page"] = page_key
                if page_key != "Scan History":
                    st.session_state.pop("selected_history_id", None)
                st.rerun()

        st.markdown("<hr style='border-color: rgba(255,255,255,0.18); margin: 1rem 0;'>", unsafe_allow_html=True)

        selected_lang = st.selectbox(
            "Language / भाषा",
            SUPPORTED_LANGUAGES,
            index=SUPPORTED_LANGUAGES.index(current_lang),
            key="sidebar_language_selector",
        )
        if selected_lang != current_lang:
            st.session_state["language"] = selected_lang
            st.rerun()

        ai_cfg = load_ai_config(st.session_state.get("ai_overrides", {}))
        status_text = (
            f"AI Active ({ai_cfg.provider}: {ai_cfg.model})"
            if ai_cfg.is_configured
            else "Offline Mode (OCR + Rules)"
        )
        st.markdown(
            f"""
            <div style="background: rgba(255,255,255,0.1); border-radius: 10px; padding: 0.65rem 0.8rem; margin-top: 0.6rem; font-size: 0.78rem;">
                <strong>Service Status:</strong><br>{status_text}
            </div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    """Configure page settings, load CSS, render sidebar and active page."""
    st.set_page_config(
        page_title="AgriScan – AI Pesticide Label Reader",
        page_icon=str(LOGO_PATH) if LOGO_PATH.is_file() else "🌿",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _init_session_state()
    _inject_custom_css()
    _render_sidebar()

    page_routes = {
        "Dashboard": dashboard.render,
        "Scan Pesticide": scan.render,
        "Scan History": history.render,
        "Safety Guidelines": safety.render,
        "About AgriScan": about.render,
        "Settings": settings.render,
    }
    active_renderer = page_routes.get(st.session_state["current_page"], dashboard.render)
    active_renderer()


if __name__ == "__main__":
    main()
