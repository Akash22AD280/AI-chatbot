import io
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import requests
from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    send_file
)

from backend.file_utils import extract_text_from_upload
from backend.llm import stream_provider_response, validate_provider_payload
from backend.pdf_utils import build_chat_pdf
from backend.text_utils import build_export_text, clamp_history_for_export

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_CONTENT_LENGTH_MB", "25")) * 1024 * 1024
app.config["JSON_SORT_KEYS"] = False
app.secret_key = os.getenv("FLASK_SECRET_KEY", "ai-chatbot-dev-secret")

DEFAULT_MAX_OUTPUT_TOKENS = int(os.getenv("DEFAULT_MAX_OUTPUT_TOKENS", "2048"))
DEFAULT_TEMPERATURE = float(os.getenv("DEFAULT_TEMPERATURE", "0.7"))
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "120"))

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/health")
def health():
    return jsonify({"status": "ok", "time": datetime.utcnow().isoformat() + "Z"})

@app.post("/upload")
def upload():
    """Extract text from uploaded files so the UI can attach them to the next prompt."""
    if "files" not in request.files:
        return jsonify({"ok": False, "error": "No files uploaded."}), 400

    extracted = []
    for storage in request.files.getlist("files"):
        if not storage or not storage.filename:
            continue
        try:
            result = extract_text_from_upload(storage)
            extracted.append(result)
        except Exception as exc:  # noqa: BLE001
            extracted.append(
                {
                    "filename": storage.filename,
                    "status": "error",
                    "error": str(exc),
                    "text": "",
                    "mime_type": storage.mimetype,
                }
            )

    return jsonify({"ok": True, "files": extracted})

@app.post("/chat")
def chat():
    payload = request.get_json(force=True, silent=False) or {}
    provider_error = validate_provider_payload(payload)
    if provider_error:
        return jsonify({"ok": False, "error": provider_error}), 400

    provider = payload["provider"].strip().lower()
    api_key = payload["api_key"].strip()
    model = payload["model"].strip()
    messages = payload.get("messages", [])
    system_prompt = (payload.get("system_prompt") or "").strip()
    temperature = float(payload.get("temperature", DEFAULT_TEMPERATURE))
    max_tokens = int(payload.get("max_tokens", DEFAULT_MAX_OUTPUT_TOKENS))
    language = (payload.get("language") or "Auto").strip()
    attachments_text = (payload.get("attachments_text") or "").strip()
    stream = bool(payload.get("stream", True))

    if attachments_text:
        messages = list(messages) + [{"role": "user", "content": f"Attached file context:\n{attachments_text}"}]

    if language and language.lower() != "auto":
        lang_prompt = (
            f"Respond in {language}. "
            "If the user asks for code, keep the code in its natural syntax while surrounding explanation is in the selected language."
        )
        system_prompt = f"{system_prompt}\n\n{lang_prompt}".strip()

    start = time.time()

    try:
        generator = stream_provider_response(
            provider=provider,
            api_key=api_key,
            model=model,
            messages=messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=stream,
            request_timeout=REQUEST_TIMEOUT,
        )
    except Exception as exc:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)}), 400

    def ndjson_stream() -> Iterable[str]:
        try:
            for item in generator:
                yield json.dumps(item, ensure_ascii=False) + "\n"
        except requests.exceptions.RequestException as exc:
            yield json.dumps({"type": "error", "message": f"Network error: {exc}"}, ensure_ascii=False) + "\n"
        except Exception as exc:  # noqa: BLE001
            yield json.dumps({"type": "error", "message": str(exc)}, ensure_ascii=False) + "\n"
        finally:
            elapsed = round(time.time() - start, 3)
            yield json.dumps({"type": "done", "execution_time": elapsed}, ensure_ascii=False) + "\n"

    return Response(ndjson_stream(), mimetype="application/x-ndjson")

@app.post("/export/txt")
def export_txt():
    payload = request.get_json(force=True, silent=False) or {}
    history = clamp_history_for_export(payload.get("messages", []))
    title = payload.get("title") or "ai_chatbot_chat"
    export_text = build_export_text(title=title, messages=history, metadata=payload.get("metadata", {}))
    filename = f"{title.replace(' ', '_').lower()}.txt"
    return Response(
        export_text,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@app.post("/export/pdf")
def export_pdf():
    payload = request.get_json(force=True, silent=False) or {}
    history = clamp_history_for_export(payload.get("messages", []))
    title = payload.get("title") or "AI Chatbot Chat"
    metadata = payload.get("metadata", {})
    pdf_bytes = build_chat_pdf(title=title, messages=history, metadata=metadata)
    filename = f"{title.replace(' ', '_').lower()}.pdf"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "5000"))
    app.run(host=host, port=port, debug=True)
