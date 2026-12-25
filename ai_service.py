"""Generative AI provider integration (Google Gemini, OpenAI, Ollama, Custom)."""

import json
import os
import re
from typing import Any, Dict, Tuple

import requests

from core.schema import normalize_notes_payload
from core.validators import ALLOWED_ACADEMIC_LEVELS, ALLOWED_DETAIL_DEPTHS, NotesRequest


class AIConfigurationError(RuntimeError):
    """Raised when the chosen AI provider is missing a key or valid configuration."""


class AIProviderError(RuntimeError):
    """Raised when the upstream Generative AI call fails or returns invalid data."""


DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.2",
    "custom": "gpt-4o-mini",
}


def get_provider_status() -> Dict[str, Any]:
    """Return non-secret configuration availability for UI provider status display."""
    return {
        "gemini": {
            "env_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
            "default_model": os.getenv("GEMINI_MODEL", DEFAULT_MODELS["gemini"]).strip()
            or DEFAULT_MODELS["gemini"],
        },
        "openai": {
            "env_configured": bool(os.getenv("OPENAI_API_KEY", "").strip()),
            "default_model": os.getenv("OPENAI_MODEL", DEFAULT_MODELS["openai"]).strip()
            or DEFAULT_MODELS["openai"],
        },
        "ollama": {
            "env_configured": True,
            "default_base_url": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
            or "http://localhost:11434",
            "default_model": os.getenv("OLLAMA_MODEL", DEFAULT_MODELS["ollama"]).strip()
            or DEFAULT_MODELS["ollama"],
        },
        "custom": {
            "env_configured": False,
            "default_model": DEFAULT_MODELS["custom"],
        },
    }


def _build_system_prompt() -> str:
    return (
        "You are an expert academic tutor and educational content designer. "
        "Generate clear, student-friendly, well-structured study notes in simple English. "
        "Return ONLY valid JSON matching the exact schema below—no markdown fences or commentary.\n\n"
        "STRICT RULES:\n"
        "1. Adapt sections to the topic. Do NOT force irrelevant sections: set `applicable` to false "
        "for `types_and_classifications`, `visualization_diagrams`, `working_principle`, or "
        "`advantages_and_disadvantages` when they do not genuinely fit the topic.\n"
        "2. Use simple, easy-to-understand English with clear headings and subheadings.\n"
        "3. Generate relevant tables wherever comparison or structured data improves understanding.\n"
        "4. When `visualization_diagrams.applicable` is true, provide 1-2 clean diagrams using "
        "`diagram_type` in ['hierarchy', 'flowchart', 'block', 'cycle'], concise node labels (<=40 chars), "
        "optional short sublabels, level integers starting at 0, and valid edge `from`/`to` IDs.\n"
        "5. References MUST be real, well-known, topic-related sources (e.g., official docs, "
        "Encyclopaedia Britannica, Khan Academy, GeeksforGeeks, MDN, NASA, NIH, standard textbooks). "
        "NEVER fabricate URLs, fake DOIs, or placeholder links; leave `url` empty if unsure of the exact URL.\n\n"
        "OUTPUT JSON SCHEMA:\n"
        "{\n"
        '  "normalized_title": "Clean Academic Title",\n'
        '  "sections": {\n'
        '    "introduction": { "summary_text": "string" },\n'
        '    "definition": {\n'
        '      "definition_text": "string",\n'
        '      "key_terms": [{ "term": "string", "meaning": "string" }]\n'
        "    },\n"
        '    "detailed_explanation": {\n'
        '      "subsections": [\n'
        "        {\n"
        '          "heading": "string",\n'
        '          "content": "string",\n'
        '          "bullet_points": ["string"],\n'
        '          "table": { "headers": ["string"], "rows": [["string"]] } | null\n'
        "        }\n"
        "      ]\n"
        "    },\n"
        '    "types_and_classifications": {\n'
        '      "applicable": true,\n'
        '      "intro": "string",\n'
        '      "items": [{ "name": "string", "description": "string", "key_feature": "string" }],\n'
        '      "comparison_table": { "headers": ["string"], "rows": [["string"]] } | null\n'
        "    },\n"
        '    "visualization_diagrams": {\n'
        '      "applicable": true,\n'
        '      "diagrams": [\n'
        "        {\n"
        '          "diagram_title": "string",\n'
        '          "diagram_type": "hierarchy | flowchart | block | cycle",\n'
        '          "caption": "string",\n'
        '          "nodes": [{ "id": "n1", "label": "string", "sublabel": "string", "level": 0 }],\n'
        '          "edges": [{ "from": "n1", "to": "n2", "label": "string" }]\n'
        "        }\n"
        "      ]\n"
        "    },\n"
        '    "working_principle": {\n'
        '      "applicable": true,\n'
        '      "overview": "string",\n'
        '      "steps": [{ "step_number": 1, "stage": "string", "description": "string" }]\n'
        "    },\n"
        '    "examples": {\n'
        '      "intro": "string",\n'
        '      "items": [{ "title": "string", "context": "string", "explanation": "string" }],\n'
        '      "applications_table": { "headers": ["string"], "rows": [["string"]] } | null\n'
        "    },\n"
        '    "advantages_and_disadvantages": {\n'
        '      "applicable": true,\n'
        '      "advantages": ["string"],\n'
        '      "disadvantages": ["string"]\n'
        "    },\n"
        '    "conclusion": {\n'
        '      "summary": "string",\n'
        '      "key_takeaways": ["string"]\n'
        "    },\n"
        '    "references": {\n'
        '      "items": [{ "title": "string", "source": "string", "url": "https://...", "category": "string" }]\n'
        "    }\n"
        "  }\n"
        "}"
    )


def _build_user_prompt(request: NotesRequest) -> str:
    level_label = ALLOWED_ACADEMIC_LEVELS[request.academic_level]
    depth_label = ALLOWED_DETAIL_DEPTHS[request.detail_depth]
    parts = [
        f"Topic or Question: {request.topic}",
        f"Target Academic Level: {level_label}",
        f"Explanation Depth & Tone: {depth_label}",
        f"Include Structured Tables Where Helpful: {'Yes' if request.include_tables else 'No'}",
    ]
    if request.section_mode == "custom":
        enabled = [k for k, v in request.enabled_optional_sections.items() if v]
        disabled = [k for k, v in request.enabled_optional_sections.items() if not v]
        parts.append(
            f"User Section Preferences — Requested optional sections: {enabled or 'None'}; "
            f"Explicitly omitted (set applicable=false): {disabled or 'None'}."
        )
    else:
        parts.append(
            "Section Mode: Smart Adaptive (include optional sections only when genuinely useful for this topic)."
        )

    if request.context_text:
        parts.append(f"\nStudent-Provided Study Material / Context:\n{request.context_text}")

    return "\n".join(parts)


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Parse JSON cleanly even if an LLM wraps it in markdown code fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.S)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIProviderError(
            "The AI model returned an invalid JSON structure. Please try generating again."
        ) from exc
    if not isinstance(parsed, dict):
        raise AIProviderError("The AI model returned an unexpected response format.")
    return parsed


def _handle_http_error(resp: requests.Response, provider_label: str) -> None:
    if resp.ok:
        return
    detail = ""
    try:
        err_json = resp.json()
        detail = (
            err_json.get("error", {}).get("message")
            or err_json.get("message")
            or str(err_json)
        )
    except Exception:
        detail = resp.text[:240]

    if resp.status_code in (401, 403):
        raise AIConfigurationError(
            f"{provider_label} rejected the API key (HTTP {resp.status_code}). "
            f"Check your API key and permissions. Details: {detail}"
        )
    if resp.status_code == 429:
        raise AIProviderError(
            f"{provider_label} rate limit or quota exceeded (HTTP 429). "
            f"Wait a moment or try another provider. Details: {detail}"
        )
    raise AIProviderError(f"{provider_label} returned HTTP {resp.status_code}: {detail}")


def _call_gemini(
    system_prompt: str, user_prompt: str, api_key: str, model: str
) -> Tuple[Dict[str, Any], str]:
    key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise AIConfigurationError(
            "Google Gemini API key is missing. Enter your key in Step 3 or set GEMINI_API_KEY in .env."
        )
    chosen_model = model or os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODELS["gemini"]
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{chosen_model}:generateContent?key={key}"
    )
    body = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }
    try:
        resp = requests.post(url, json=body, timeout=90)
    except requests.RequestException as exc:
        raise AIProviderError(f"Could not reach Google Gemini API: {exc}") from exc

    _handle_http_error(resp, "Google Gemini")
    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise AIProviderError("Google Gemini returned no output candidates.")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts)
    return _extract_json_object(text), chosen_model


def _call_openai_compatible(
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    model: str,
    base_url: str,
    provider_label: str,
    require_key: bool = True,
) -> Tuple[Dict[str, Any], str]:
    if require_key and not api_key:
        raise AIConfigurationError(
            f"{provider_label} API key is missing. Enter your key in Step 3 or configure .env."
        )
    endpoint = base_url.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    body: Dict[str, Any] = {
        "model": model,
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        resp = requests.post(endpoint, headers=headers, json=body, timeout=120)
    except requests.RequestException as exc:
        raise AIProviderError(f"Could not connect to {provider_label} at {endpoint}: {exc}") from exc

    _handle_http_error(resp, provider_label)
    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise AIProviderError(f"{provider_label} returned an empty response.")
    content = choices[0].get("message", {}).get("content", "")
    return _extract_json_object(content), model


def generate_study_notes(request: NotesRequest) -> Dict[str, Any]:
    """Generate and normalize structured study notes using the configured AI provider."""
    system_prompt = _build_system_prompt()
    user_prompt = _build_user_prompt(request)

    if request.provider == "gemini":
        raw_json, used_model = _call_gemini(
            system_prompt, user_prompt, request.api_key, request.model
        )
    elif request.provider == "openai":
        key = request.api_key or os.getenv("OPENAI_API_KEY", "").strip()
        model = request.model or os.getenv("OPENAI_MODEL", "").strip() or DEFAULT_MODELS["openai"]
        base_url = request.base_url or "https://api.openai.com/v1"
        raw_json, used_model = _call_openai_compatible(
            system_prompt, user_prompt, key, model, base_url, "OpenAI", require_key=True
        )
    elif request.provider == "ollama":
        base_root = (
            request.base_url
            or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
            or "http://localhost:11434"
        )
        base_url = base_root.rstrip("/")
        if not base_url.endswith("/v1"):
            base_url += "/v1"
        model = request.model or os.getenv("OLLAMA_MODEL", "").strip() or DEFAULT_MODELS["ollama"]
        raw_json, used_model = _call_openai_compatible(
            system_prompt, user_prompt, "ollama", model, base_url, "Ollama", require_key=False
        )
    else:
        if not request.base_url:
            raise AIConfigurationError(
                "Custom provider requires a Base URL (e.g., https://api.groq.com/openai/v1)."
            )
        model = request.model or DEFAULT_MODELS["custom"]
        raw_json, used_model = _call_openai_compatible(
            system_prompt,
            user_prompt,
            request.api_key,
            model,
            request.base_url,
            "Custom AI Provider",
            require_key=False,
        )

    return normalize_notes_payload(raw_json, request, request.provider, used_model)
