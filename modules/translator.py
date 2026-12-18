"""
Multi-language support for AgriScan (English, Hindi, Marathi).

Provides:
1. Localized UI labels, headings, and field names across English, Hindi, and Marathi.
2. Safe translation of extracted pesticide fields and explanations that preserves
   technical chemical names, numerical dosages, percentages, dates, and registration numbers.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Tuple

import requests

from modules.ai_explainer import AIConfig, load_ai_config
from modules.information_extractor import NOT_DETECTED

SUPPORTED_LANGUAGES = ["English", "Hindi", "Marathi"]

LANGUAGE_CODES: Dict[str, str] = {
    "English": "en",
    "Hindi": "hi",
    "Marathi": "mr",
}

UI_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "English": {
        "app_subtitle": "AI-Powered Pesticide Label Reader",
        "nav_dashboard": "Dashboard",
        "nav_scan": "Scan Pesticide",
        "nav_history": "Scan History",
        "nav_safety": "Safety Guidelines",
        "nav_about": "About AgriScan",
        "nav_settings": "Settings",
        "welcome_title": "Understand Every Pesticide Label Clearly",
        "welcome_desc": (
            "Upload or capture a photo of any pesticide bottle or packet. "
            "AgriScan extracts label text with OCR, highlights safety warnings, "
            "and translates complex instructions into simple, farmer-friendly guidance."
        ),
        "scan_new_btn": "Scan New Label",
        "not_detected": "Not detected on label",
        "product_info_header": "Extracted Product Information",
        "composition_header": "Chemical Composition & Concentration",
        "dosage_header": "Dosage & Usage Instructions",
        "safety_header": "Safety Warnings & Precautions",
        "ai_header": "Simplified Farmer Explanation",
        "raw_ocr_header": "Raw OCR Extracted Text",
        "save_scan_btn": "Save Scan to History",
        "download_txt_btn": "Download TXT Report",
        "download_pdf_btn": "Download PDF Report",
        "ocr_disclaimer": (
            "Verification Notice: OCR-extracted text may contain misreads on curved or damaged labels. "
            "Always verify dosage, crop suitability, and safety instructions against the physical product label."
        ),
    },
    "Hindi": {
        "app_subtitle": "एआई-संचालित कीटनाशक लेबल रीडर",
        "nav_dashboard": "डैशबोर्ड",
        "nav_scan": "कीटनाशक स्कैन करें",
        "nav_history": "स्कैन इतिहास",
        "nav_safety": "सुरक्षा दिशानिर्देश",
        "nav_about": "AgriScan के बारे में",
        "nav_settings": "सेटिंग्स",
        "welcome_title": "हर कीटनाशक लेबल को आसानी से समझें",
        "welcome_desc": (
            "किसी भी कीटनाशक बोतल या पैकेट की फोटो अपलोड करें या कैमरे से लें। "
            "AgriScan OCR से लेबल पढ़ता है, सुरक्षा चेतावनियाँ दिखाता है, और कठिन निर्देशों को "
            "किसानों के लिए सरल भाषा में समझाता है।"
        ),
        "scan_new_btn": "नया लेबल स्कैन करें",
        "not_detected": "लेबल पर नहीं मिला",
        "product_info_header": "निकाली गई उत्पाद जानकारी",
        "composition_header": "रासायनिक संरचना और सांद्रता",
        "dosage_header": "मात्रा और उपयोग के निर्देश",
        "safety_header": "सुरक्षा चेतावनियाँ और सावधानियाँ",
        "ai_header": "किसानों के लिए सरल व्याख्या",
        "raw_ocr_header": "मूल OCR पाठ",
        "save_scan_btn": "स्कैन इतिहास में सहेजें",
        "download_txt_btn": "TXT रिपोर्ट डाउनलोड करें",
        "download_pdf_btn": "PDF रिपोर्ट डाउनलोड करें",
        "ocr_disclaimer": (
            "सत्यापन सूचना: मुड़े या धुंधले लेबल पर OCR पाठ में त्रुटि हो सकती है। "
            "हमेशा बोतल पर छपे मूल लेबल से मात्रा और सुरक्षा निर्देशों की पुष्टि करें।"
        ),
    },
    "Marathi": {
        "app_subtitle": "एआय-आधारित कीटकनाशक लेबल वाचक",
        "nav_dashboard": "डॅशबोर्ड",
        "nav_scan": "कीटकनाशक स्कॅन करा",
        "nav_history": "स्कॅन इतिहास",
        "nav_safety": "सुरक्षा मार्गदर्शक तत्त्वे",
        "nav_about": "AgriScan विषयी",
        "nav_settings": "सेटिंग्ज",
        "welcome_title": "प्रत्येक कीटकनाशक लेबल सहज समजून घ्या",
        "welcome_desc": (
            "कोणत्याही कीटकनाशकाच्या बाटलीचा किंवा पॅकेटचा फोटो अपलोड करा किंवा कॅमेऱ्याने काढा. "
            "AgriScan OCR द्वारे लेबल वाचते, सुरक्षा सूचना ठळक करते आणि कठीण माहिती "
            "शेतकऱ्यांसाठी सोप्या भाषेत समजावून सांगते."
        ),
        "scan_new_btn": "नवीन लेबल स्कॅन करा",
        "not_detected": "लेबलवर आढळले नाही",
        "product_info_header": "मिळालेली उत्पादन माहिती",
        "composition_header": "रासायनिक रचना आणि प्रमाण",
        "dosage_header": "मात्रा आणि वापरण्याच्या सूचना",
        "safety_header": "सुरक्षा इशारे आणि खबरदारी",
        "ai_header": "शेतकऱ्यांसाठी सोपे स्पष्टीकरण",
        "raw_ocr_header": "मूळ OCR मजकूर",
        "save_scan_btn": "स्कॅन इतिहासात जतन करा",
        "download_txt_btn": "TXT अहवाल डाउनलोड करा",
        "download_pdf_btn": "PDF अहवाल डाउनलोड करा",
        "ocr_disclaimer": (
            "पडताळणी सूचना: वाकलेल्या किंवा अस्पष्ट लेबलवर OCR मजकुरात चूक होऊ शकते. "
            "कृपया नेहमी मूळ बाटलीवरील लेबलवरून मात्रा आणि सुरक्षा सूचनांची खात्री करा."
        ),
    },
}

FIELD_NAME_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "English": {
        "product_name": "Product Name",
        "active_ingredients": "Active Ingredients",
        "chemical_composition": "Chemical Composition",
        "concentration": "Concentration / Formulation",
        "manufacturer": "Manufacturer",
        "registration_number": "Registration Number",
        "recommended_crops": "Recommended Crops",
        "target_pests": "Target Pests",
        "application_instructions": "Application Instructions",
        "dosage_information": "Dosage Information",
        "expiry_date": "Expiry Date",
        "manufacturing_date": "Manufacturing Date",
        "warning_statements": "Warning Statements",
        "protective_equipment": "Protective Equipment (PPE)",
        "first_aid": "First-Aid Instructions",
        "toxicity_warnings": "Toxicity Warnings",
        "storage_precautions": "Storage Precautions",
        "environmental_precautions": "Environmental Precautions",
        "reentry_interval": "Re-entry Interval (REI)",
        "preharvest_interval": "Pre-Harvest Interval (PHI)",
    },
    "Hindi": {
        "product_name": "उत्पाद का नाम",
        "active_ingredients": "सक्रिय तत्व",
        "chemical_composition": "रासायनिक संरचना",
        "concentration": "सांद्रता / फॉर्मूलेशन",
        "manufacturer": "निर्माता कंपनी",
        "registration_number": "पंजीकरण संख्या",
        "recommended_crops": "अनुशंसित फसलें",
        "target_pests": "लक्षित कीट / रोग",
        "application_instructions": "छिड़काव / उपयोग के निर्देश",
        "dosage_information": "मात्रा (डोज़)",
        "expiry_date": "समाप्ति तिथि (Expiry)",
        "manufacturing_date": "निर्माण तिथि (Mfg)",
        "warning_statements": "चेतावनी कथन",
        "protective_equipment": "सुरक्षा उपकरण (PPE)",
        "first_aid": "प्राथमिक चिकित्सा (First Aid)",
        "toxicity_warnings": "विषाक्तता चेतावनी",
        "storage_precautions": "भंडारण सावधानियाँ",
        "environmental_precautions": "पर्यावरण सावधानियाँ",
        "reentry_interval": "पुनः प्रवेश अंतराल (REI)",
        "preharvest_interval": "कटाई पूर्व प्रतीक्षा अवधि (PHI)",
    },
    "Marathi": {
        "product_name": "उत्पादनाचे नाव",
        "active_ingredients": "सक्रिय घटक",
        "chemical_composition": "रासायनिक रचना",
        "concentration": "प्रमाण / फॉर्म्युलेशन",
        "manufacturer": "उत्पादक कंपनी",
        "registration_number": "नोंदणी क्रमांक",
        "recommended_crops": "शिफारस केलेली पिके",
        "target_pests": "लक्ष्य कीड / रोग",
        "application_instructions": "फवारणी / वापरण्याच्या सूचना",
        "dosage_information": "मात्रा (डोस)",
        "expiry_date": "अंतिम तारीख (Expiry)",
        "manufacturing_date": "उत्पादन तारीख (Mfg)",
        "warning_statements": "धोका इशारे",
        "protective_equipment": "संरक्षक साधने (PPE)",
        "first_aid": "प्रथमोपचार (First Aid)",
        "toxicity_warnings": "विषारीपणा इशारे",
        "storage_precautions": "साठवणूक खबरदारी",
        "environmental_precautions": "पर्यावरणीय खबरदारी",
        "reentry_interval": "पुन्हा प्रवेश कालावधी (REI)",
        "preharvest_interval": "काढणीपूर्वी प्रतीक्षा कालावधी (PHI)",
    },
}

# Built-in common pesticide label phrase glossary for offline translation fallback
COMMON_PHRASE_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "Hindi": {
        "keep out of reach of children": "बच्चों की पहुँच से दूर रखें",
        "wear protective clothing": "सुरक्षात्मक कपड़े पहनें",
        "wear gloves and mask": "दस्ताने और मास्क पहनें",
        "do not eat, drink or smoke": "खाएं, पिएं या धूम्रपान न करें",
        "store in a cool and dry place": "ठंडी और सूखी जगह पर रखें",
        "toxic to honey bees": "मधुमक्खियों के लिए विषैला",
        "toxic to fish": "मछलियों के लिए विषैला",
        "if swallowed": "निगलने की स्थिति में",
        "wash with plenty of water": "खूब पानी से धोएं",
        "call a doctor immediately": "तुरंत डॉक्टर को बुलाएं",
    },
    "Marathi": {
        "keep out of reach of children": "लहान मुलांच्या आवाक्याबाहेर ठेवा",
        "wear protective clothing": "संरक्षक कपडे घाला",
        "wear gloves and mask": "हातमोजे आणि मास्क वापरा",
        "do not eat, drink or smoke": "खाऊ, पिऊ किंवा धूम्रपान करू नका",
        "store in a cool and dry place": "थंड आणि कोरड्या जागी साठवा",
        "toxic to honey bees": "मधमाशांसाठी विषारी",
        "toxic to fish": "माशांच्या जीवासाठी धोकादायक",
        "if swallowed": "गिळल्यास",
        "wash with plenty of water": "भरपूर पाण्याने धुवा",
        "call a doctor immediately": "तात्काळ डॉक्टरांना बोलवा",
    },
}


def t(key: str, language: str = "English") -> str:
    """Return a localized UI string for the requested language."""
    lang_dict = UI_TRANSLATIONS.get(language, UI_TRANSLATIONS["English"])
    return lang_dict.get(key, UI_TRANSLATIONS["English"].get(key, key))


def field_label(field_key: str, language: str = "English") -> str:
    """Return localized field title for product or safety dictionary keys."""
    lang_dict = FIELD_NAME_TRANSLATIONS.get(language, FIELD_NAME_TRANSLATIONS["English"])
    return lang_dict.get(field_key, FIELD_NAME_TRANSLATIONS["English"].get(field_key, field_key))


def _mask_technical_tokens(text: str) -> Tuple[str, Dict[str, str]]:
    """Replace numbers, percentages, dosage units, and codes with placeholders before translation."""
    tokens: Dict[str, str] = {}
    counter = 0

    pattern = re.compile(
        r"(?:\b\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?\s*(?:%|ml/L|ml/acre|g/L|g/acre|kg/ha|ppm|EC|SL|WP|WG|WDG|SC|SG|SP|FS|GR)\b"
        r"|\b\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}\b"
        r"|\bCIR[-\s]?\d+[A-Z0-9\-\/]*\b)",
        flags=re.IGNORECASE,
    )

    def replacer(match: re.Match) -> str:
        nonlocal counter
        placeholder = f"__TECH_{counter}__"
        tokens[placeholder] = match.group(0)
        counter += 1
        return placeholder

    masked = pattern.sub(replacer, text)
    return masked, tokens


def _unmask_technical_tokens(text: str, tokens: Dict[str, str]) -> str:
    """Restore preserved technical values back into translated text."""
    restored = text
    for placeholder, original in tokens.items():
        restored = restored.replace(placeholder, original)
    return restored


def _translate_via_ai(
    fields: Dict[str, str],
    target_language: str,
    config: AIConfig,
) -> Optional[Dict[str, str]]:
    """Translate field dictionary via configured LLM while preserving numbers and chemical names."""
    if not config.is_configured:
        return None

    to_translate = {k: v for k, v in fields.items() if v and v != NOT_DETECTED}
    if not to_translate:
        return None

    prompt = (
        f"Translate the JSON values below from English into {target_language} for farmers.\n"
        "Rules:\n"
        "1. Preserve technical chemical names (e.g., Imidacloprid, Chlorpyrifos, Glyphosate), "
        "formulation codes (EC, SL, WP, WG, SC), registration numbers, dates, and ALL numerical dosages/intervals accurately.\n"
        "2. Return ONLY valid JSON with the exact same keys.\n\n"
        f"{json.dumps(to_translate, ensure_ascii=False, indent=2)}"
    )

    try:
        if config.provider == "gemini":
            model = config.model or "gemini-2.0-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            resp = requests.post(
                url,
                params={"key": config.api_key},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1}},
                timeout=25,
            )
            resp.raise_for_status()
            parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            raw = "".join(p.get("text", "") for p in parts).strip()
        else:
            base = config.base_url.rstrip("/") if config.base_url else "https://api.openai.com/v1"
            if config.provider == "ollama" and not config.base_url:
                base = "http://localhost:11434/v1"
            headers = {"Content-Type": "application/json"}
            if config.api_key:
                headers["Authorization"] = f"Bearer {config.api_key}"
            resp = requests.post(
                f"{base}/chat/completions",
                headers=headers,
                json={
                    "model": config.model or "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                },
                timeout=25,
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"].strip()

        json_match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not json_match:
            return None
        parsed = json.loads(json_match.group(0))
        if isinstance(parsed, dict):
            return {k: str(parsed.get(k, v)) for k, v in fields.items()}
    except Exception:
        return None
    return None


def _translate_single_offline_or_web(text: str, target_language: str) -> str:
    """Translate text safely using built-in glossary and optional Google Translate web fallback."""
    if not text or text == NOT_DETECTED:
        return t("not_detected", target_language)

    masked, tokens = _mask_technical_tokens(text)

    # Try lightweight public translate endpoint if network is available
    lang_code = LANGUAGE_CODES.get(target_language, "en")
    try:
        resp = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": lang_code, "dt": "t", "q": masked},
            timeout=5,
        )
        if resp.status_code == 200:
            payload = resp.json()
            translated_chunks = [seg[0] for seg in payload[0] if seg and seg[0]]
            translated = "".join(translated_chunks).strip()
            if translated:
                return _unmask_technical_tokens(translated, tokens)
    except Exception:
        pass

    # Offline glossary substitution so key safety phrases are localized even without internet
    localized = masked
    glossary = COMMON_PHRASE_TRANSLATIONS.get(target_language, {})
    for eng_phrase, local_phrase in glossary.items():
        localized = re.sub(re.escape(eng_phrase), local_phrase, localized, flags=re.IGNORECASE)
    return _unmask_technical_tokens(localized, tokens)


def translate_fields(
    fields: Dict[str, str],
    target_language: str,
    config_overrides: Optional[Dict[str, str]] = None,
) -> Tuple[Dict[str, str], str]:
    """Translate extracted field values into target_language.

    Returns:
        Tuple of (translated_dict, note_message).
    """
    if target_language == "English":
        return dict(fields), ""

    localized_not_detected = t("not_detected", target_language)
    config = load_ai_config(config_overrides)

    if config.is_configured:
        ai_translated = _translate_via_ai(fields, target_language, config)
        if ai_translated:
            final = {
                k: (localized_not_detected if fields.get(k) == NOT_DETECTED else v)
                for k, v in ai_translated.items()
            }
            return final, f"Translated to {target_language} using configured AI service (technical values preserved)."

    # Fallback translation (preserving numbers & technical names)
    translated_dict: Dict[str, str] = {}
    for key, val in fields.items():
        if not val or val == NOT_DETECTED:
            translated_dict[key] = localized_not_detected
        elif key in ("registration_number", "expiry_date", "manufacturing_date"):
            # Keep dates and registration numbers exact
            translated_dict[key] = val
        else:
            translated_dict[key] = _translate_single_offline_or_web(val, target_language)

    return (
        translated_dict,
        f"Showing {target_language} labels with technical names and numerical values preserved.",
    )


def translate_text_block(
    text: str,
    target_language: str,
) -> str:
    """Translate a free-form explanation block while preserving technical codes and numbers."""
    if target_language == "English" or not text.strip():
        return text
    lines: List[str] = []
    for line in text.splitlines():
        if not line.strip():
            lines.append("")
        else:
            lines.append(_translate_single_offline_or_web(line, target_language))
    return "\n".join(lines)
