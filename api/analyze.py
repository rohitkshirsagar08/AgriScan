"""
Vercel Python Serverless endpoint: POST /api/analyze

Processes OCR text extracted in the browser (via Tesseract.js) or optionally
runs Vision OCR when an AI API key is configured, extracts structured pesticide
and safety fields, translates into English/Hindi/Marathi, and generates a
farmer-friendly explanation with offline rule-based fallback.
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from modules.ai_explainer import AIConfig, generate_explanation, load_ai_config  # noqa: E402
from modules.information_extractor import (  # noqa: E402
    NOT_DETECTED,
    PRODUCT_FIELD_LABELS,
    SAFETY_FIELD_LABELS,
    extract_pesticide_info,
)
from modules.translator import (  # noqa: E402
    SUPPORTED_LANGUAGES,
    field_label,
    t,
    translate_fields,
    translate_text_block,
)


def _vision_ocr_fallback(image_data_url: str, config: AIConfig) -> str:
    """Use configured multimodal AI (Gemini or OpenAI Vision) if browser OCR text is empty."""
    if not config.is_configured or not image_data_url.startswith("data:image/"):
        return ""

    try:
        header, b64_data = image_data_url.split(",", 1)
        mime_type = header.split(";")[0].replace("data:", "").strip() or "image/jpeg"

        if config.provider == "gemini":
            model = config.model or "gemini-2.0-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            payload = {
                "contents": [
                    {
                        "parts": [
                            {
                                "text": (
                                    "Transcribe all visible text on this pesticide label accurately. "
                                    "Do not invent any missing text. Return plain text only."
                                )
                            },
                            {"inline_data": {"mime_type": mime_type, "data": b64_data}},
                        ]
                    }
                ],
                "generationConfig": {"temperature": 0.0, "maxOutputTokens": 1200},
            }
            resp = requests.post(url, params={"key": config.api_key}, json=payload, timeout=25)
            resp.raise_for_status()
            parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts).strip()

        if config.provider in ("openai", "openai_compatible"):
            base = config.base_url.rstrip("/") if config.base_url else "https://api.openai.com/v1"
            headers = {"Content-Type": "application/json"}
            if config.api_key:
                headers["Authorization"] = f"Bearer {config.api_key}"
            payload = {
                "model": config.model or "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": "Transcribe all visible text on this pesticide label accurately without inventing anything.",
                            },
                            {"type": "image_url", "image_url": {"url": image_data_url}},
                        ],
                    }
                ],
                "temperature": 0.0,
                "max_tokens": 1200,
            }
            resp = requests.post(f"{base}/chat/completions", headers=headers, json=payload, timeout=25)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return ""
    return ""


def process_analyze_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run extraction, translation, and explanation for an analyzed label payload."""
    raw_ocr_text = str(payload.get("ocr_text") or "").strip()
    image_data_url = str(payload.get("image_base64") or "").strip()
    language = str(payload.get("language") or "English").strip()
    if language not in SUPPORTED_LANGUAGES:
        language = "English"

    try:
        confidence = float(payload.get("confidence") or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0

    ai_cfg = load_ai_config()
    used_vision_fallback = False

    if len(raw_ocr_text) < 12 and image_data_url and ai_cfg.is_configured:
        vision_text = _vision_ocr_fallback(image_data_url, ai_cfg)
        if len(vision_text) >= 12:
            raw_ocr_text = vision_text
            used_vision_fallback = True
            confidence = max(confidence, 85.0)

    if len(raw_ocr_text) < 6:
        return {
            "success": False,
            "error": (
                "No readable text could be detected on this image. "
                "Please upload a sharper, well-lit photo focused directly on the label text."
            ),
        }

    extracted = extract_pesticide_info(raw_ocr_text)
    explanation_res = generate_explanation(
        extracted=extracted,
        raw_ocr_text=raw_ocr_text,
        target_language=language,
    )

    product_fields = extracted.product_dict()
    safety_fields = extracted.safety_dict()
    explanation_text = explanation_res.text
    translation_note = ""

    if language != "English":
        product_fields, translation_note = translate_fields(product_fields, language)
        safety_fields, _ = translate_fields(safety_fields, language)
        if explanation_res.mode != "ai":
            explanation_text = translate_text_block(explanation_text, language)

    localized_labels = {
        key: field_label(key, language)
        for key in list(PRODUCT_FIELD_LABELS.keys()) + list(SAFETY_FIELD_LABELS.keys())
    }

    return {
        "success": True,
        "language": language,
        "confidence": round(confidence, 1),
        "used_vision_fallback": used_vision_fallback,
        "raw_ocr_text": raw_ocr_text,
        "toxicity_level": extracted.toxicity_level,
        "detected_fields": extracted.detected_product_fields + extracted.detected_safety_fields,
        "product_info": product_fields,
        "safety_info": safety_fields,
        "field_labels": localized_labels,
        "not_detected_token": t("not_detected", language),
        "raw_not_detected": NOT_DETECTED,
        "explanation": explanation_text,
        "explanation_mode": explanation_res.mode,
        "explanation_source": explanation_res.provider_label,
        "explanation_warning": explanation_res.warning,
        "translation_note": translation_note,
        "disclaimer": t("ocr_disclaimer", language),
    }


class handler(BaseHTTPRequestHandler):
    """Handle CORS preflight and JSON POST requests on Vercel."""

    def _send_json(self, status_code: int, data: Dict[str, Any]) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send_json(200, {"ok": True})

    def do_POST(self) -> None:  # noqa: N802
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0:
                self._send_json(400, {"success": False, "error": "Empty request body."})
                return
            if content_length > 6 * 1024 * 1024:
                self._send_json(413, {"success": False, "error": "Payload too large (max 6 MB)."})
                return

            raw_body = self.rfile.read(content_length)
            payload = json.loads(raw_body.decode("utf-8"))
            if not isinstance(payload, dict):
                self._send_json(400, {"success": False, "error": "Invalid JSON object."})
                return

            result = process_analyze_payload(payload)
            status = 200 if result.get("success") else 422
            self._send_json(status, result)
        except json.JSONDecodeError:
            self._send_json(400, {"success": False, "error": "Malformed JSON payload."})
        except Exception as exc:
            self._send_json(500, {"success": False, "error": f"Server error: {exc}"})
