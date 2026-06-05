from __future__ import annotations

import csv
import io
import json
import os
from dataclasses import dataclass
from typing import Dict

from pypdf import PdfReader
from werkzeug.datastructures import FileStorage

TEXT_MIME_TYPES = {
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/json",
    "application/xml",
    "text/xml",
    "application/x-yaml",
    "text/yaml",
}

MAX_CHARS_PER_FILE = int(os.getenv("MAX_FILE_TEXT_CHARS", "120000"))

def extract_text_from_upload(storage: FileStorage) -> Dict:
    filename = storage.filename or "uploaded_file"
    mime = (storage.mimetype or "").lower()
    raw = storage.read()
    storage.stream.seek(0)

    if not raw:
        return {
            "filename": filename,
            "status": "empty",
            "mime_type": mime,
            "text": "",
        }

    text = ""
    if mime == "application/pdf" or filename.lower().endswith(".pdf"):
        text = _extract_pdf(raw)
    elif mime in TEXT_MIME_TYPES or any(filename.lower().endswith(ext) for ext in [".txt", ".md", ".csv", ".json", ".log", ".xml", ".yaml", ".yml"]):
        text = _extract_text_file(raw, filename, mime)
    else:
        # Try a gentle utf-8 decode for generic files.
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = ""

    text = _trim_text(text)
    return {
        "filename": filename,
        "status": "ok" if text else "unsupported",
        "mime_type": mime,
        "text": text,
    }

def _extract_pdf(raw: bytes) -> str:
    reader = PdfReader(io.BytesIO(raw))
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001
            continue
    return "\n\n".join(pages)

def _extract_text_file(raw: bytes, filename: str, mime: str) -> str:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="ignore")

    if filename.lower().endswith(".csv") or mime == "text/csv":
        try:
            reader = csv.reader(io.StringIO(text))
            lines = []
            for row in reader:
                lines.append(" | ".join(row))
            return "\n".join(lines)
        except Exception:  # noqa: BLE001
            return text

    if filename.lower().endswith(".json") or mime == "application/json":
        try:
            obj = json.loads(text)
            return json.dumps(obj, indent=2, ensure_ascii=False)
        except Exception:  # noqa: BLE001
            return text

    return text

def _trim_text(text: str) -> str:
    text = (text or "").strip()
    if len(text) > MAX_CHARS_PER_FILE:
        return text[:MAX_CHARS_PER_FILE] + "\n\n[Truncated for context]"
    return text
