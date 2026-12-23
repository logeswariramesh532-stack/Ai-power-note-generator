"""Flask web server and REST API for the AI-Powered Notes Generator."""

from io import BytesIO
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_file

from core.ai_service import (
    AIConfigurationError,
    AIProviderError,
    generate_study_notes,
    get_provider_status,
)
from core.diagram_renderer import render_diagram_svg
from core.pdf_exporter import export_notes_to_pdf
from core.schema import SCHEMA_SPECIFICATION, notes_to_markdown
from core.validators import (
    ALLOWED_ACADEMIC_LEVELS,
    ALLOWED_DETAIL_DEPTHS,
    ValidationError,
    validate_notes_request,
)


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)


def _safe_filename(title: str, ext: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", (title or "study_notes")).strip("_").lower()
    slug = slug[:60] or "study_notes"
    return f"{slug}.{ext}"


def _attach_rendered_diagrams(notes: dict) -> dict:
    diag_sec = notes.get("sections", {}).get("visualization_diagrams", {})
    if diag_sec.get("applicable"):
        for diag in diag_sec.get("diagrams", []):
            diag["svg"] = render_diagram_svg(diag)
    return notes


@app.get("/")
def index():
    """Render the responsive AI-Powered Notes Generator web application."""
    return render_template("index.html")


@app.get("/api/health")
def api_health():
    """Return server status, available customization options, and provider status."""
    return jsonify(
        {
            "status": "ok",
            "providers": get_provider_status(),
            "academic_levels": ALLOWED_ACADEMIC_LEVELS,
            "detail_depths": ALLOWED_DETAIL_DEPTHS,
        }
    )


@app.get("/api/schema")
def api_schema():
    """Return the documented Supported Notes Output Format specification."""
    return jsonify(SCHEMA_SPECIFICATION)


@app.post("/api/generate")
def api_generate():
    """Validate input, call the Generative AI provider, and return structured notes."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid JSON request body."}), 400

    try:
        notes_req = validate_notes_request(payload)
        notes = generate_study_notes(notes_req)
        notes = _attach_rendered_diagrams(notes)
        return jsonify({"notes": notes})
    except ValidationError as exc:
        return jsonify({"error": str(exc), "error_type": "validation"}), 400
    except AIConfigurationError as exc:
        return jsonify({"error": str(exc), "error_type": "configuration"}), 400
    except AIProviderError as exc:
        return jsonify({"error": str(exc), "error_type": "provider"}), 502
    except Exception as exc:
        return jsonify({"error": f"Unexpected server error: {exc}", "error_type": "server"}), 500


@app.post("/api/export/pdf")
def api_export_pdf():
    """Export generated study notes as a formatted PDF download."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("notes"), dict):
        return jsonify({"error": "Missing valid 'notes' payload for PDF export."}), 400

    notes = payload["notes"]
    try:
        pdf_bytes = export_notes_to_pdf(notes)
    except Exception as exc:
        return jsonify({"error": f"Could not generate PDF: {exc}"}), 500

    title = notes.get("metadata", {}).get("normalized_title", "study_notes")
    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=_safe_filename(title, "pdf"),
    )


@app.post("/api/export/markdown")
def api_export_markdown():
    """Export generated study notes as a Markdown (.md) file."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("notes"), dict):
        return jsonify({"error": "Missing valid 'notes' payload for Markdown export."}), 400

    notes = payload["notes"]
    try:
        md_text = notes_to_markdown(notes)
    except Exception as exc:
        return jsonify({"error": f"Could not generate Markdown: {exc}"}), 500

    title = notes.get("metadata", {}).get("normalized_title", "study_notes")
    return send_file(
        BytesIO(md_text.encode("utf-8")),
        mimetype="text/markdown; charset=utf-8",
        as_attachment=True,
        download_name=_safe_filename(title, "md"),
    )


if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="127.0.0.1", port=port, debug=debug)
