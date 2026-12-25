"""Input validation and normalization helpers for the Notes Generator."""

from dataclasses import dataclass, field
import re
from typing import Dict, Optional
from urllib.parse import urlparse


ALLOWED_ACADEMIC_LEVELS = {
    "school": "School (Grades 6-10)",
    "high_school": "High School (Grades 11-12)",
    "undergraduate": "Undergraduate / College",
    "exam_revision": "Exam Revision (Concise)",
}

ALLOWED_DETAIL_DEPTHS = {
    "simple": "Simple & Beginner-Friendly",
    "balanced": "Balanced Academic",
    "in_depth": "In-Depth Detailed",
}

ALLOWED_PROVIDERS = {"gemini", "openai", "ollama", "custom"}

OPTIONAL_SECTIONS = (
    "types_and_classifications",
    "visualization_diagrams",
    "working_principle",
    "advantages_and_disadvantages",
)


class ValidationError(ValueError):
    """Raised when user input or configuration fails validation."""


@dataclass
class NotesRequest:
    """Validated user request for generating structured study notes."""

    topic: str
    context_text: str = ""
    academic_level: str = "undergraduate"
    detail_depth: str = "simple"
    section_mode: str = "adaptive"
    include_tables: bool = True
    enabled_optional_sections: Dict[str, bool] = field(
        default_factory=lambda: {name: True for name in OPTIONAL_SECTIONS}
    )
    provider: str = "gemini"
    model: str = ""
    api_key: str = ""
    base_url: str = ""


def _clean_text(value: Optional[str]) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()


def validate_url(url: str) -> bool:
    """Return True if url is a safe http/https URL without placeholder domains."""
    if not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    host = parsed.netloc.lower()
    blocked_hosts = ("example.com", "example.org", "placeholder.com", "localhost")
    return not any(host == b or host.endswith("." + b) for b in blocked_hosts)


def validate_notes_request(payload: dict) -> NotesRequest:
    """Validate incoming JSON request payload and return a clean NotesRequest."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    topic = _clean_text(payload.get("topic"))
    if not topic:
        raise ValidationError("Please enter an academic topic or question.")
    if len(topic) < 2:
        raise ValidationError("Topic must be at least 2 characters long.")
    if len(topic) > 250:
        raise ValidationError("Topic must be 250 characters or fewer.")
    if not re.search(r"[A-Za-z0-9]", topic):
        raise ValidationError("Topic must contain letters or numbers.")

    raw_context = payload.get("context_text", "")
    if raw_context is None:
        raw_context = ""
    if not isinstance(raw_context, str):
        raise ValidationError("Additional study material must be plain text.")
    context_text = raw_context.strip()
    if len(context_text) > 8000:
        raise ValidationError("Additional study material cannot exceed 8,000 characters.")

    academic_level = str(payload.get("academic_level", "undergraduate")).strip().lower()
    if academic_level not in ALLOWED_ACADEMIC_LEVELS:
        raise ValidationError(
            f"Unsupported academic level '{academic_level}'. "
            f"Choose one of: {', '.join(ALLOWED_ACADEMIC_LEVELS)}."
        )

    detail_depth = str(payload.get("detail_depth", "simple")).strip().lower()
    if detail_depth not in ALLOWED_DETAIL_DEPTHS:
        raise ValidationError(
            f"Unsupported detail depth '{detail_depth}'. "
            f"Choose one of: {', '.join(ALLOWED_DETAIL_DEPTHS)}."
        )

    section_mode = str(payload.get("section_mode", "adaptive")).strip().lower()
    if section_mode not in ("adaptive", "custom"):
        raise ValidationError("Section mode must be either 'adaptive' or 'custom'.")

    include_tables = bool(payload.get("include_tables", True))

    raw_optional = payload.get("enabled_optional_sections") or {}
    if not isinstance(raw_optional, dict):
        raise ValidationError("enabled_optional_sections must be an object.")
    enabled_optional = {
        name: bool(raw_optional.get(name, True)) for name in OPTIONAL_SECTIONS
    }

    provider = str(payload.get("provider", "gemini")).strip().lower()
    if provider not in ALLOWED_PROVIDERS:
        raise ValidationError(
            f"Unsupported AI provider '{provider}'. "
            f"Choose one of: {', '.join(sorted(ALLOWED_PROVIDERS))}."
        )

    model = _clean_text(payload.get("model", ""))
    api_key = str(payload.get("api_key") or "").strip()
    base_url = str(payload.get("base_url") or "").strip()

    if base_url:
        parsed_base = urlparse(base_url)
        if parsed_base.scheme not in ("http", "https") or not parsed_base.netloc:
            raise ValidationError("Custom Base URL must be a valid http:// or https:// URL.")

    return NotesRequest(
        topic=topic,
        context_text=context_text,
        academic_level=academic_level,
        detail_depth=detail_depth,
        section_mode=section_mode,
        include_tables=include_tables,
        enabled_optional_sections=enabled_optional,
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
    )
