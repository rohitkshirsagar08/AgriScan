"""
Configurable AI explanation service for AgriScan.

Generates farmer-friendly explanations grounded strictly in OCR-extracted label
data. Supports OpenAI, Google Gemini, OpenAI-compatible APIs, and local Ollama.
Falls back gracefully to an offline rule-based summary when no AI API key is
configured or if the external service is unavailable.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

import requests

from modules.information_extractor import NOT_DETECTED, ExtractedLabelData

FORMULATION_GLOSSARY: Dict[str, str] = {
    "EC": "Emulsifiable Concentrate (liquid mixed with water to form a milky spray)",
    "SL": "Soluble Liquid (dissolves completely in water)",
    "WP": "Wettable Powder (powder mixed with water; stir continuously while spraying)",
    "WG": "Water Dispersible Granules (dust-free granules mixed in water)",
    "WDG": "Water Dispersible Granules (dust-free granules mixed in water)",
    "SC": "Suspension Concentrate (thick liquid concentrate mixed with water)",
    "SG": "Soluble Granules (granules that dissolve in water)",
    "SP": "Soluble Powder (fine powder that dissolves in water)",
    "FS": "Flowable Concentrate for Seed Treatment",
    "GR": "Granules (applied directly to soil, not sprayed)",
}


@dataclass
class AIConfig:
    """Runtime configuration for the optional LLM explanation service."""

    provider: str = "openai"
    api_key: str = ""
    model: str = "gpt-4o-mini"
    base_url: str = ""

    @property
    def is_configured(self) -> bool:
        provider_norm = (self.provider or "").strip().lower()
        if provider_norm == "ollama":
            return bool(self.model.strip())
        if provider_norm == "openai_compatible":
            return bool(self.base_url.strip() and self.model.strip())
        return bool(self.api_key.strip())


@dataclass
class ExplanationResult:
    """Result from the AI explainer or offline fallback generator."""

    text: str
    mode: str  # "ai" or "offline_fallback"
    provider_label: str
    warning: str = ""


def load_ai_config(overrides: Optional[Dict[str, str]] = None) -> AIConfig:
    """Load AI settings from environment variables with optional runtime overrides."""
    overrides = overrides or {}
    provider = (overrides.get("provider") or os.getenv("AI_PROVIDER", "openai")).strip().lower()
    api_key = (overrides.get("api_key") or os.getenv("AI_API_KEY", "")).strip()
    default_model = "gemini-2.0-flash" if provider == "gemini" else "gpt-4o-mini"
    model = (overrides.get("model") or os.getenv("AI_MODEL", default_model)).strip()
    base_url = (overrides.get("base_url") or os.getenv("AI_BASE_URL", "")).strip()
    return AIConfig(provider=provider, api_key=api_key, model=model, base_url=base_url)


def _build_grounding_prompt(
    extracted: ExtractedLabelData,
    raw_ocr_text: str,
    target_language: str,
) -> str:
    """Construct a strict prompt so the LLM never invents missing label details."""
    product_lines = "\n".join(f"- {k}: {v}" for k, v in extracted.product_dict().items())
    safety_lines = "\n".join(f"- {k}: {v}" for k, v in extracted.safety_dict().items())

    return f"""You are AgriScan, an agricultural safety assistant helping farmers understand pesticide bottle labels.

STRICT GROUNDING RULES:
1. Explain ONLY information supported by the extracted label fields and raw OCR text below.
2. NEVER invent, guess, or recommend dosages, crops, pests, waiting periods, or chemical facts that are not on the label.
3. For any missing field marked "{NOT_DETECTED}", clearly state that it was not detected on the scanned label and advise checking the physical bottle.
4. Preserve all exact chemical names, percentages, dates, registration numbers, and numerical dosage/interval values without changing them.
5. Use clear, respectful, farmer-friendly language in {target_language}.
6. Separate your explanation cleanly into:
   - What This Product Is & Purpose of Active Ingredients (explain chemical/formulation terms simply)
   - How to Use & Dosage Summary (strictly from label; highlight missing details if any)
   - Key Safety Precautions & Waiting Periods (PPE, first aid, storage, environment, REI/PHI)
   - Missing or Unclear Label Details (list important fields not detected by OCR)

EXTRACTED PRODUCT FIELDS:
{product_lines}

EXTRACTED SAFETY FIELDS:
{safety_lines}

RAW OCR TEXT FROM LABEL:
\"\"\"
{raw_ocr_text[:4000]}
\"\"\"
"""


def _call_openai_chat(config: AIConfig, prompt: str) -> str:
    """Call OpenAI or any OpenAI-compatible Chat Completions endpoint."""
    base = config.base_url.rstrip("/") if config.base_url else "https://api.openai.com/v1"
    if config.provider == "ollama" and not config.base_url:
        base = "http://localhost:11434/v1"

    url = f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    payload = {
        "model": config.model or "gpt-4o-mini",
        "messages": [
            {
                "role": "system",
                "content": "You explain pesticide labels accurately in simple farmer-friendly language without ever fabricating missing data.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 900,
    }
    response = requests.post(url, headers=headers, json=payload, timeout=30)
    response.raise_for_status()
    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("AI service returned an empty response.")
    return (choices[0].get("message", {}).get("content") or "").strip()


def _call_gemini(config: AIConfig, prompt: str) -> str:
    """Call Google Gemini generateContent REST API."""
    model = config.model or "gemini-2.0-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    params = {"key": config.api_key}
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 900},
    }
    response = requests.post(url, params=params, json=payload, timeout=30)
    response.raise_for_status()
    data = response.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini API returned no candidates.")
    parts = candidates[0].get("content", {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise ValueError("Gemini API returned empty text.")
    return text


def build_offline_explanation(
    extracted: ExtractedLabelData,
    raw_ocr_text: str,
    target_language: str = "English",
) -> str:
    """Generate a deterministic, zero-hallucination farmer summary without an LLM."""
    lines: List[str] = []

    lines.append("### 1. Product & Active Ingredient Overview")
    if extracted.product_name != NOT_DETECTED:
        lines.append(f"- **Product detected:** {extracted.product_name}")
    else:
        lines.append("- **Product name:** Not detected on label (verify bottle front).")

    if extracted.active_ingredients != NOT_DETECTED:
        lines.append(
            f"- **Active ingredient(s):** {extracted.active_ingredients} — this is the main chemical responsible for controlling the target pest/disease/weed listed on the label."
        )
    else:
        lines.append("- **Active ingredient(s):** Not detected on label.")

    if extracted.concentration != NOT_DETECTED:
        lines.append(f"- **Concentration / Formulation:** {extracted.concentration}")
        matched_codes = re.findall(r"\b(EC|SL|WP|WG|WDG|SC|SG|SP|FS|GR)\b", extracted.concentration.upper())
        for code in dict.fromkeys(matched_codes):
            if code in FORMULATION_GLOSSARY:
                lines.append(f"  - *{code} meaning:* {FORMULATION_GLOSSARY[code]}")

    lines.append("\n### 2. Usage & Dosage Summary (Strictly From Label)")
    lines.append(f"- **Recommended crops:** {extracted.recommended_crops}")
    lines.append(f"- **Target pests:** {extracted.target_pests}")
    lines.append(f"- **Dosage information:** {extracted.dosage_information}")
    lines.append(f"- **Application instructions:** {extracted.application_instructions}")
    if extracted.dosage_information == NOT_DETECTED:
        lines.append(
            "- *Important:* Dosage was not detected clearly by OCR. Do NOT guess a dosage—check the printed dosage table or leaflet on the physical product."
        )

    lines.append("\n### 3. Key Safety Precautions")
    lines.append(f"- **Toxicity classification:** {extracted.toxicity_level}")
    lines.append(f"- **Warnings:** {extracted.warning_statements}")
    lines.append(f"- **Protective gear (PPE):** {extracted.protective_equipment}")
    lines.append(f"- **First aid:** {extracted.first_aid}")
    lines.append(f"- **Re-entry / Pre-harvest intervals:** REI: {extracted.reentry_interval} | PHI: {extracted.preharvest_interval}")

    missing_important = []
    if extracted.expiry_date == NOT_DETECTED:
        missing_important.append("Expiry Date")
    if extracted.dosage_information == NOT_DETECTED:
        missing_important.append("Dosage Information")
    if extracted.first_aid == NOT_DETECTED:
        missing_important.append("First-Aid Instructions")
    if extracted.protective_equipment == NOT_DETECTED:
        missing_important.append("Protective Equipment")

    lines.append("\n### 4. Missing or Unverified Details")
    if missing_important:
        lines.append(
            "- The following important items were **not detected** in the scanned text: "
            + ", ".join(missing_important)
            + ". Please inspect the original bottle label or folded leaflet."
        )
    else:
        lines.append("- Key usage and safety fields were detected, but always double-check numbers against the physical bottle.")

    if target_language in ("Hindi", "Marathi"):
        lines.append(
            f"\n*(Note: Offline rule-based summary generated in English; configure an AI API key or translate view in {target_language} to localize full explanations.)*"
        )

    return "\n".join(lines)


def generate_explanation(
    extracted: ExtractedLabelData,
    raw_ocr_text: str,
    target_language: str = "English",
    config_overrides: Optional[Dict[str, str]] = None,
) -> ExplanationResult:
    """Generate a simple farmer-friendly explanation using AI if configured, else offline summary."""
    config = load_ai_config(config_overrides)

    if not config.is_configured:
        offline_text = build_offline_explanation(extracted, raw_ocr_text, target_language)
        return ExplanationResult(
            text=offline_text,
            mode="offline_fallback",
            provider_label="Offline Rule-Based Summary (No AI API key configured)",
            warning=(
                "AI explanation service is not configured (AI_API_KEY is empty). "
                "Showing a rule-based summary built strictly from the OCR-extracted label data."
            ),
        )

    prompt = _build_grounding_prompt(extracted, raw_ocr_text, target_language)
    try:
        if config.provider == "gemini":
            ai_text = _call_gemini(config, prompt)
            label = f"Google Gemini ({config.model})"
        elif config.provider in ("openai", "openai_compatible", "ollama"):
            ai_text = _call_openai_chat(config, prompt)
            label = f"{config.provider.replace('_', ' ').title()} ({config.model})"
        else:
            raise ValueError(f"Unsupported AI_PROVIDER '{config.provider}'.")

        if not ai_text:
            raise ValueError("AI service returned empty explanation.")

        return ExplanationResult(
            text=ai_text,
            mode="ai",
            provider_label=label,
        )
    except Exception as exc:
        offline_text = build_offline_explanation(extracted, raw_ocr_text, target_language)
        return ExplanationResult(
            text=offline_text,
            mode="offline_fallback",
            provider_label="Offline Rule-Based Summary (AI service unavailable)",
            warning=f"Could not reach AI service ({exc}). Showing offline summary based strictly on extracted text.",
        )
