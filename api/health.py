"""
Vercel Python Serverless health-check endpoint: GET /api/health
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from modules.ai_explainer import load_ai_config  # noqa: E402


class handler(BaseHTTPRequestHandler):
    """Return service status and AI configuration state without leaking secrets."""

    def do_GET(self) -> None:  # noqa: N802
        ai_cfg = load_ai_config()
        payload = {
            "status": "ok",
            "service": "AgriScan Vercel API",
            "ai_configured": ai_cfg.is_configured,
            "ai_provider": ai_cfg.provider if ai_cfg.is_configured else "offline_fallback",
            "ai_model": ai_cfg.model if ai_cfg.is_configured else "",
            "env_has_key": bool(os.getenv("AI_API_KEY", "").strip()),
        }
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
