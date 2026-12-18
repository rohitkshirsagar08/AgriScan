"""
About AgriScan page.

Explains the project mission, 4-stage processing architecture, technology stack,
and step-by-step instructions for first-time users.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from modules.translator import t

LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "logo.png"


def render() -> None:
    """Render the About AgriScan page."""
    lang = st.session_state.get("language", "English")
    st.markdown(
        f"""
        <div class="agri-hero">
            <h1>{t('nav_about', lang)}</h1>
            <p>Empowering farmers with clear, accessible, and safety-first understanding of agricultural chemical labels.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns([1.4, 1], gap="large")
    with c1:
        st.markdown(
            """
            <div class="agri-card">
                <h3>Why AgriScan?</h3>
                <p>
                    Pesticide bottles and packets contain dense technical terminology, small print, chemical names,
                    formulation codes (like <code>17.8% SL</code> or <code>25% EC</code>), and critical safety warnings.
                    Misreading a label can harm crops, farmers' health, pollinators, or soil safety.
                </p>
                <p>
                    AgriScan combines computer vision, Optical Character Recognition (OCR), structured information
                    extraction, and optional AI explanations in <strong>English, Hindi, and Marathi</strong> so farmers
                    can quickly check ingredients, dosages, safety gear, and waiting periods.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            """
            <div class="agri-card">
                <h3>How AgriScan Works (4-Stage Pipeline)</h3>
                <ol>
                    <li><strong>Image Quality & OpenCV Preprocessing:</strong> Validates image format, checks blur/lighting, corrects rotation, denoises, and enhances contrast.</li>
                    <li><strong>Multi-Pass Tesseract OCR:</strong> Extracts real printed text from the label across enhanced grayscale and adaptive binary variants.</li>
                    <li><strong>Structured Information & Safety Extraction:</strong> Identifies 20 product and safety fields—never fabricating missing values (shows <em>"Not detected on label"</em> instead).</li>
                    <li><strong>Farmer-Friendly Explanation & Translation:</strong> Simplifies technical jargon using an optional LLM service (or deterministic offline summary when no API key is configured).</li>
                </ol>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c2:
        if LOGO_PATH.is_file():
            st.image(str(LOGO_PATH), width=110)
        st.markdown(
            """
            <div class="agri-card">
                <h4>Technology Stack</h4>
                <ul>
                    <li><strong>Frontend:</strong> Streamlit + Custom CSS</li>
                    <li><strong>Image Processing:</strong> OpenCV & Pillow</li>
                    <li><strong>OCR Engine:</strong> Tesseract OCR (<code>pytesseract</code>)</li>
                    <li><strong>Database:</strong> SQLite (<code>database/agriscan.db</code>)</li>
                    <li><strong>AI Service:</strong> Configurable REST integration (OpenAI, Gemini, Ollama, OpenAI-compatible)</li>
                    <li><strong>Exports:</strong> Plain-text (.txt) & PDF (.pdf via <code>fpdf2</code>)</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <div class="safety-banner-warning">
                <strong>Responsible Accuracy Commitment</strong><br>
                AgriScan clearly separates <em>OCR-extracted label facts</em> from <em>AI-generated explanations</em>.
                Always verify critical dosage and safety rules directly on the physical bottle.
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("### First-Time User Guide")
    st.markdown(
        """
        <div class="agri-card">
            <ol>
                <li>Go to <strong>Scan Pesticide</strong> from the sidebar or click <strong>Scan New Label</strong> on the Dashboard.</li>
                <li>Upload a clear <code>JPG</code>, <code>JPEG</code>, or <code>PNG</code> photo—or take one directly with your device camera.</li>
                <li>Click <strong>Extract & Analyze Label</strong> and review the extracted fields, highlighted safety warnings, and simplified explanation.</li>
                <li>Switch between <strong>English</strong>, <strong>Hindi</strong>, or <strong>Marathi</strong> anytime.</li>
                <li>Click <strong>Save Scan to History</strong> to store the scan offline or download a <strong>TXT/PDF</strong> report.</li>
            </ol>
        </div>
        """,
        unsafe_allow_html=True,
    )
