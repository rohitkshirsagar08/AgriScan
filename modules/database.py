"""
SQLite persistence layer for AgriScan scan history.

Stores scanned pesticide product details, safety data, OCR text, AI explanations,
language preference, and saved image paths in a local SQLite database.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "database" / "agriscan.db"


def _connect(db_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory enabled."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Create the scans table if it does not already exist."""
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                product_name TEXT NOT NULL,
                active_ingredients TEXT NOT NULL,
                toxicity_level TEXT NOT NULL,
                image_path TEXT DEFAULT '',
                raw_ocr_text TEXT NOT NULL,
                ocr_confidence REAL DEFAULT 0.0,
                extracted_info_json TEXT NOT NULL,
                safety_info_json TEXT NOT NULL,
                ai_explanation TEXT DEFAULT '',
                language TEXT DEFAULT 'English'
            )
            """
        )
        conn.commit()


def save_scan(
    product_name: str,
    active_ingredients: str,
    toxicity_level: str,
    raw_ocr_text: str,
    ocr_confidence: float,
    extracted_info: Dict[str, str],
    safety_info: Dict[str, str],
    ai_explanation: str = "",
    language: str = "English",
    image_path: str = "",
    db_path: Path = DEFAULT_DB_PATH,
) -> int:
    """Insert a new scan record and return its database ID."""
    init_db(db_path)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO scans (
                created_at,
                product_name,
                active_ingredients,
                toxicity_level,
                image_path,
                raw_ocr_text,
                ocr_confidence,
                extracted_info_json,
                safety_info_json,
                ai_explanation,
                language
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                product_name or "Unknown Product",
                active_ingredients or "Not detected on label",
                toxicity_level or "Not specified on label",
                image_path,
                raw_ocr_text,
                float(ocr_confidence),
                json.dumps(extracted_info, ensure_ascii=False),
                json.dumps(safety_info, ensure_ascii=False),
                ai_explanation or "",
                language or "English",
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def _deserialize_row(row: sqlite3.Row) -> Dict[str, Any]:
    """Convert a SQLite Row into a Python dictionary with parsed JSON fields."""
    record = dict(row)
    try:
        record["extracted_info"] = json.loads(record.get("extracted_info_json") or "{}")
    except json.JSONDecodeError:
        record["extracted_info"] = {}
    try:
        record["safety_info"] = json.loads(record.get("safety_info_json") or "{}")
    except json.JSONDecodeError:
        record["safety_info"] = {}
    return record


def get_all_scans(
    search_query: str = "",
    limit: Optional[int] = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> List[Dict[str, Any]]:
    """Retrieve saved scans ordered newest-first, optionally filtered by search text."""
    init_db(db_path)
    query_sql = "SELECT * FROM scans"
    params: List[Any] = []

    cleaned_search = (search_query or "").strip()
    if cleaned_search:
        like_term = f"%{cleaned_search}%"
        query_sql += (
            " WHERE product_name LIKE ? "
            "OR active_ingredients LIKE ? "
            "OR raw_ocr_text LIKE ? "
            "OR extracted_info_json LIKE ? "
            "OR safety_info_json LIKE ?"
        )
        params.extend([like_term, like_term, like_term, like_term, like_term])

    query_sql += " ORDER BY id DESC"
    if limit is not None and limit > 0:
        query_sql += " LIMIT ?"
        params.append(int(limit))

    with _connect(db_path) as conn:
        rows = conn.execute(query_sql, params).fetchall()
    return [_deserialize_row(row) for row in rows]


def get_scan_by_id(scan_id: int, db_path: Path = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    """Fetch a single saved scan record by its primary key ID."""
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM scans WHERE id = ?", (int(scan_id),)).fetchone()
    return _deserialize_row(row) if row else None


def delete_scan(
    scan_id: int,
    remove_image_file: bool = True,
    db_path: Path = DEFAULT_DB_PATH,
) -> bool:
    """Delete a scan record by ID and optionally remove its stored upload image."""
    init_db(db_path)
    record = get_scan_by_id(scan_id, db_path=db_path)
    if not record:
        return False

    with _connect(db_path) as conn:
        cursor = conn.execute("DELETE FROM scans WHERE id = ?", (int(scan_id),))
        conn.commit()
        deleted = cursor.rowcount > 0

    if deleted and remove_image_file:
        img_path_str = record.get("image_path") or ""
        if img_path_str:
            img_path = Path(img_path_str)
            if img_path.is_file():
                try:
                    img_path.unlink()
                except OSError:
                    pass
    return deleted


def clear_all_scans(
    remove_image_files: bool = True,
    db_path: Path = DEFAULT_DB_PATH,
) -> int:
    """Delete all scan records and return the number of deleted rows."""
    init_db(db_path)
    records = get_all_scans(db_path=db_path)
    with _connect(db_path) as conn:
        cursor = conn.execute("DELETE FROM scans")
        conn.commit()
        count = cursor.rowcount

    if remove_image_files:
        for rec in records:
            img_path_str = rec.get("image_path") or ""
            if img_path_str:
                img_path = Path(img_path_str)
                if img_path.is_file():
                    try:
                        img_path.unlink()
                    except OSError:
                        pass
    return int(count)


def get_scan_stats(db_path: Path = DEFAULT_DB_PATH) -> Dict[str, Any]:
    """Return quick summary statistics for the dashboard."""
    init_db(db_path)
    with _connect(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM scans").fetchone()[0]
        latest = conn.execute(
            "SELECT product_name, created_at FROM scans ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return {
        "total_scans": int(total),
        "latest_product": latest["product_name"] if latest else "No scans yet",
        "latest_date": latest["created_at"] if latest else "—",
    }
