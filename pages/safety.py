"""
Safety Guidelines page for AgriScan.

Provides essential farmer-friendly pesticide safety education including
toxicity color codes, PPE checklists, mixing precautions, emergency first aid,
and REI/PHI explanations.
"""

from __future__ import annotations

import streamlit as st

from modules.translator import t


def render() -> None:
    """Render the Safety Guidelines page."""
    lang = st.session_state.get("language", "English")
    st.markdown(
        f"""
        <div class="agri-hero">
            <h1>{t('nav_safety', lang)}</h1>
            <p>Essential pesticide handling, personal protection, environmental care, and emergency practices for safe farming.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### 1. Understand Toxicity Color Triangles on Labels")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(
            """
            <div class="safety-banner-danger">
                <strong>RED — Extremely Toxic</strong><br>
                Label word: <em>POISON / DANGER</em>. Highest hazard. Handle only with full PPE and strict supervision.
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """
            <div class="safety-banner-warning">
                <strong>YELLOW — Highly Toxic</strong><br>
                Label word: <em>POISON</em>. Serious health risk if inhaled, swallowed, or absorbed through skin.
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            """
            <div class="agri-card" style="border-left: 6px solid #2563EB;">
                <strong>BLUE — Moderately Toxic</strong><br>
                Label word: <em>DANGER / WARNING</em>. Always wear gloves, mask, and protective clothing.
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            """
            <div class="safety-banner-tip">
                <strong>GREEN — Slightly Toxic</strong><br>
                Label word: <em>CAUTION</em>. Still a chemical product—keep away from children, food, and water sources.
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("### 2. Personal Protective Equipment (PPE) Checklist")
    col_a, col_b = st.columns(2, gap="large")
    with col_a:
        st.markdown(
            """
            <div class="agri-card">
                <h4>Before Mixing & Spraying</h4>
                <ul>
                    <li><strong>Nitrile/Rubber Gloves:</strong> Prevent chemical absorption through hands.</li>
                    <li><strong>Mask or Respirator:</strong> Avoid inhaling toxic spray mist or dust.</li>
                    <li><strong>Safety Goggles / Face Shield:</strong> Protect eyes during concentrated mixing.</li>
                    <li><strong>Full-Sleeve Shirt, Long Trousers & Boots:</strong> Cover exposed skin completely.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_b:
        st.markdown(
            """
            <div class="agri-card">
                <h4>Safe Spraying Rules</h4>
                <ul>
                    <li>Always read the <strong>exact dosage</strong> on the physical label—never double the dose.</li>
                    <li>Spray <strong>with the wind</strong> blowing away from your face and body.</li>
                    <li>Never blow clogged sprayer nozzles with your mouth—use a soft brush or clean water.</li>
                    <li>Do not eat, drink, chew tobacco, or smoke while handling pesticides.</li>
                    <li>Wash hands, face, and clothes thoroughly with soap and water immediately after spraying.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("### 3. Waiting Intervals, Storage & Environment")
    st.markdown(
        """
        <div class="agri-card">
            <ul>
                <li><strong>Re-entry Interval (REI):</strong> The minimum time people and livestock must wait before entering a sprayed field.</li>
                <li><strong>Pre-Harvest Interval (PHI / Waiting Period):</strong> The minimum number of days required between the last spray and harvesting crops so residues fall to safe limits.</li>
                <li><strong>Protect Pollinators & Water:</strong> Avoid spraying flowering crops when honey bees are actively foraging, and never wash sprayers in ponds, canals, or rivers.</li>
                <li><strong>Safe Storage & Disposal:</strong> Keep pesticides locked in their original labeled containers away from food, animal feed, and children. Triple-rinse and puncture empty containers before safe disposal.</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### 4. Emergency First-Aid Steps")
    st.markdown(
        """
        <div class="safety-banner-danger">
            <strong>In Case of Accidental Poisoning or Exposure:</strong>
            <ul>
                <li><strong>Skin or Eye Contact:</strong> Immediately flush with clean running water for at least 15 minutes and remove contaminated clothes.</li>
                <li><strong>Inhalation:</strong> Move the person immediately to fresh air and loosen tight clothing.</li>
                <li><strong>Swallowed:</strong> Do NOT induce vomiting unless explicitly instructed on the product label. Seek urgent medical help.</li>
                <li><strong>Always Take the Bottle/Label to the Doctor:</strong> Doctors need the exact chemical name and antidote printed on the label.</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )
