"""Output schema normalization, adaptive filtering, and Markdown export."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.validators import NotesRequest, validate_url


SCHEMA_VERSION = "1.0"

SCHEMA_SPECIFICATION: Dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "supported_exports": ["interactive_web", "pdf", "markdown", "json"],
    "sections": [
        {"key": "introduction", "label": "Introduction", "adaptive": False},
        {"key": "definition", "label": "Definition", "adaptive": False},
        {"key": "detailed_explanation", "label": "Detailed Explanation", "adaptive": False},
        {"key": "types_and_classifications", "label": "Types and Classifications", "adaptive": True},
        {"key": "visualization_diagrams", "label": "Visualization Diagrams and Flowcharts", "adaptive": True},
        {"key": "working_principle", "label": "Working Principle", "adaptive": True},
        {"key": "examples", "label": "Examples", "adaptive": False},
        {"key": "advantages_and_disadvantages", "label": "Advantages and Disadvantages", "adaptive": True},
        {"key": "conclusion", "label": "Conclusion", "adaptive": False},
        {"key": "references", "label": "References", "adaptive": False},
    ],
}

SECTION_LABELS = {
    "introduction": "Introduction",
    "definition": "Definition",
    "detailed_explanation": "Detailed Explanation",
    "types_and_classifications": "Types and Classifications",
    "visualization_diagrams": "Visualization Diagrams and Flowcharts",
    "working_principle": "Working Principle",
    "examples": "Examples",
    "advantages_and_disadvantages": "Advantages and Disadvantages",
    "conclusion": "Conclusion",
    "references": "References",
}


def _as_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _as_str_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _normalize_table(raw_table: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw_table, dict):
        return None
    headers = _as_str_list(raw_table.get("headers"))
    raw_rows = raw_table.get("rows")
    if not headers or not isinstance(raw_rows, list):
        return None
    col_count = len(headers)
    rows: List[List[str]] = []
    for row in raw_rows:
        if not isinstance(row, list):
            continue
        cleaned = [str(cell).strip() if cell is not None else "" for cell in row[:col_count]]
        while len(cleaned) < col_count:
            cleaned.append("")
        if any(cleaned):
            rows.append(cleaned)
    if not rows:
        return None
    return {"headers": headers, "rows": rows}


def _normalize_diagrams(raw_section: Any) -> Dict[str, Any]:
    if not isinstance(raw_section, dict):
        return {"applicable": False, "diagrams": []}
    applicable = bool(raw_section.get("applicable", True))
    raw_diagrams = raw_section.get("diagrams")
    if not isinstance(raw_diagrams, list):
        raw_diagrams = []

    diagrams = []
    allowed_types = {"hierarchy", "flowchart", "block", "cycle"}
    for idx, diag in enumerate(raw_diagrams):
        if not isinstance(diag, dict):
            continue
        dtype = _as_str(diag.get("diagram_type"), "flowchart").lower()
        if dtype not in allowed_types:
            dtype = "flowchart"

        raw_nodes = diag.get("nodes") if isinstance(diag.get("nodes"), list) else []
        nodes = []
        seen_ids = set()
        for n_idx, node in enumerate(raw_nodes):
            if not isinstance(node, dict):
                continue
            nid = _as_str(node.get("id")) or f"n{n_idx + 1}"
            label = _as_str(node.get("label"))
            if not label or nid in seen_ids:
                continue
            seen_ids.add(nid)
            level = node.get("level", 0)
            try:
                level = max(0, int(level))
            except (TypeError, ValueError):
                level = 0
            nodes.append(
                {
                    "id": nid,
                    "label": label,
                    "sublabel": _as_str(node.get("sublabel")),
                    "level": level,
                }
            )

        if len(nodes) < 2:
            continue

        raw_edges = diag.get("edges") if isinstance(diag.get("edges"), list) else []
        edges = []
        for edge in raw_edges:
            if not isinstance(edge, dict):
                continue
            src = _as_str(edge.get("from"))
            dst = _as_str(edge.get("to"))
            if src in seen_ids and dst in seen_ids and src != dst:
                edges.append(
                    {
                        "from": src,
                        "to": dst,
                        "label": _as_str(edge.get("label")),
                    }
                )

        diagrams.append(
            {
                "diagram_title": _as_str(diag.get("diagram_title"), f"Diagram {idx + 1}"),
                "diagram_type": dtype,
                "caption": _as_str(diag.get("caption")),
                "nodes": nodes,
                "edges": edges,
            }
        )

    if not diagrams:
        applicable = False
    return {"applicable": applicable, "diagrams": diagrams}


def normalize_notes_payload(
    raw_data: Dict[str, Any],
    request: NotesRequest,
    provider_name: str,
    model_name: str,
) -> Dict[str, Any]:
    """Normalize raw LLM JSON output into the strict Notes Schema v1.0."""
    raw_sections = raw_data.get("sections") if isinstance(raw_data.get("sections"), dict) else raw_data
    normalized_title = _as_str(
        raw_data.get("normalized_title") or raw_data.get("title"),
        request.topic,
    )

    intro_raw = raw_sections.get("introduction") if isinstance(raw_sections.get("introduction"), dict) else {}
    def_raw = raw_sections.get("definition") if isinstance(raw_sections.get("definition"), dict) else {}
    exp_raw = raw_sections.get("detailed_explanation") if isinstance(raw_sections.get("detailed_explanation"), dict) else {}
    types_raw = raw_sections.get("types_and_classifications") if isinstance(raw_sections.get("types_and_classifications"), dict) else {}
    diag_raw = raw_sections.get("visualization_diagrams")
    work_raw = raw_sections.get("working_principle") if isinstance(raw_sections.get("working_principle"), dict) else {}
    ex_raw = raw_sections.get("examples") if isinstance(raw_sections.get("examples"), dict) else {}
    adv_raw = raw_sections.get("advantages_and_disadvantages") if isinstance(raw_sections.get("advantages_and_disadvantages"), dict) else {}
    conc_raw = raw_sections.get("conclusion") if isinstance(raw_sections.get("conclusion"), dict) else {}
    ref_raw = raw_sections.get("references") if isinstance(raw_sections.get("references"), dict) else {}

    # 1. Introduction
    introduction = {
        "applicable": True,
        "summary_text": _as_str(intro_raw.get("summary_text")),
    }

    # 2. Definition
    key_terms = []
    if isinstance(def_raw.get("key_terms"), list):
        for item in def_raw["key_terms"]:
            if isinstance(item, dict) and _as_str(item.get("term")):
                key_terms.append(
                    {
                        "term": _as_str(item.get("term")),
                        "meaning": _as_str(item.get("meaning")),
                    }
                )
    definition = {
        "applicable": True,
        "definition_text": _as_str(def_raw.get("definition_text")),
        "key_terms": key_terms,
    }

    # 3. Detailed Explanation
    subsections = []
    if isinstance(exp_raw.get("subsections"), list):
        for sub in exp_raw["subsections"]:
            if not isinstance(sub, dict):
                continue
            heading = _as_str(sub.get("heading"))
            content = _as_str(sub.get("content"))
            bullets = _as_str_list(sub.get("bullet_points"))
            table = _normalize_table(sub.get("table")) if request.include_tables else None
            if heading or content or bullets:
                subsections.append(
                    {
                        "heading": heading or "Core Concept",
                        "content": content,
                        "bullet_points": bullets,
                        "table": table,
                    }
                )
    detailed_explanation = {"applicable": True, "subsections": subsections}

    # 4. Types and Classifications
    type_items = []
    if isinstance(types_raw.get("items"), list):
        for item in types_raw["items"]:
            if isinstance(item, dict) and _as_str(item.get("name")):
                type_items.append(
                    {
                        "name": _as_str(item.get("name")),
                        "description": _as_str(item.get("description")),
                        "key_feature": _as_str(item.get("key_feature")),
                    }
                )
    types_table = _normalize_table(types_raw.get("comparison_table")) if request.include_tables else None
    types_applicable = bool(types_raw.get("applicable", bool(type_items))) and (
        bool(type_items) or types_table is not None
    )
    if request.section_mode == "custom" and not request.enabled_optional_sections.get("types_and_classifications", True):
        types_applicable = False
    types_and_classifications = {
        "applicable": types_applicable,
        "intro": _as_str(types_raw.get("intro")),
        "items": type_items,
        "comparison_table": types_table,
    }

    # 5. Visualization Diagrams
    visualization_diagrams = _normalize_diagrams(diag_raw)
    if request.section_mode == "custom" and not request.enabled_optional_sections.get("visualization_diagrams", True):
        visualization_diagrams["applicable"] = False

    # 6. Working Principle
    work_steps = []
    if isinstance(work_raw.get("steps"), list):
        for idx, step in enumerate(work_raw["steps"], start=1):
            if isinstance(step, dict) and (_as_str(step.get("stage")) or _as_str(step.get("description"))):
                try:
                    num = int(step.get("step_number", idx))
                except (TypeError, ValueError):
                    num = idx
                work_steps.append(
                    {
                        "step_number": num,
                        "stage": _as_str(step.get("stage"), f"Step {num}"),
                        "description": _as_str(step.get("description")),
                    }
                )
    work_applicable = bool(work_raw.get("applicable", bool(work_steps))) and bool(work_steps)
    if request.section_mode == "custom" and not request.enabled_optional_sections.get("working_principle", True):
        work_applicable = False
    working_principle = {
        "applicable": work_applicable,
        "overview": _as_str(work_raw.get("overview")),
        "steps": work_steps,
    }

    # 7. Examples
    example_items = []
    if isinstance(ex_raw.get("items"), list):
        for item in ex_raw["items"]:
            if isinstance(item, dict) and (_as_str(item.get("title")) or _as_str(item.get("explanation"))):
                example_items.append(
                    {
                        "title": _as_str(item.get("title"), "Example"),
                        "context": _as_str(item.get("context")),
                        "explanation": _as_str(item.get("explanation")),
                    }
                )
    apps_table = _normalize_table(ex_raw.get("applications_table")) if request.include_tables else None
    examples = {
        "applicable": True,
        "intro": _as_str(ex_raw.get("intro")),
        "items": example_items,
        "applications_table": apps_table,
    }

    # 8. Advantages and Disadvantages
    advantages = _as_str_list(adv_raw.get("advantages"))
    disadvantages = _as_str_list(adv_raw.get("disadvantages"))
    adv_applicable = bool(adv_raw.get("applicable", bool(advantages or disadvantages))) and bool(
        advantages or disadvantages
    )
    if request.section_mode == "custom" and not request.enabled_optional_sections.get("advantages_and_disadvantages", True):
        adv_applicable = False
    advantages_and_disadvantages = {
        "applicable": adv_applicable,
        "advantages": advantages,
        "disadvantages": disadvantages,
    }

    # 9. Conclusion
    conclusion = {
        "applicable": True,
        "summary": _as_str(conc_raw.get("summary")),
        "key_takeaways": _as_str_list(conc_raw.get("key_takeaways")),
    }

    # 10. References (sanitize URLs and deduplicate)
    ref_items = []
    seen_urls = set()
    if isinstance(ref_raw.get("items"), list):
        for item in ref_raw["items"]:
            if not isinstance(item, dict):
                continue
            title = _as_str(item.get("title"))
            source = _as_str(item.get("source"))
            url = _as_str(item.get("url"))
            category = _as_str(item.get("category"), "Educational Resource")
            if not title and not source:
                continue
            clean_url = url if validate_url(url) else ""
            dedup_key = clean_url or f"{title.lower()}::{source.lower()}"
            if dedup_key in seen_urls:
                continue
            seen_urls.add(dedup_key)
            ref_items.append(
                {
                    "title": title or source,
                    "source": source or title,
                    "url": clean_url,
                    "category": category,
                }
            )
    references = {"applicable": True, "items": ref_items}

    sections = {
        "introduction": introduction,
        "definition": definition,
        "detailed_explanation": detailed_explanation,
        "types_and_classifications": types_and_classifications,
        "visualization_diagrams": visualization_diagrams,
        "working_principle": working_principle,
        "examples": examples,
        "advantages_and_disadvantages": advantages_and_disadvantages,
        "conclusion": conclusion,
        "references": references,
    }

    # Sequentially number active sections so omitted adaptive sections leave no numbering gaps
    active_order = []
    num = 1
    for key in SECTION_LABELS:
        sec = sections[key]
        if sec.get("applicable", True):
            sec["title"] = f"{num}. {SECTION_LABELS[key]}"
            active_order.append(key)
            num += 1
        else:
            sec["title"] = SECTION_LABELS[key]

    return {
        "metadata": {
            "topic": request.topic,
            "normalized_title": normalized_title,
            "academic_level": request.academic_level,
            "detail_depth": request.detail_depth,
            "section_mode": request.section_mode,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "provider": provider_name,
            "model": model_name,
            "schema_version": SCHEMA_VERSION,
            "active_sections": active_order,
        },
        "sections": sections,
    }


def _table_to_markdown(table: Dict[str, Any]) -> str:
    headers = table.get("headers", [])
    rows = table.get("rows", [])
    if not headers or not rows:
        return ""
    lines = [
        "| " + " | ".join(h.replace("|", "\\|") for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |")
    return "\n".join(lines)


def diagram_to_mermaid(diagram: Dict[str, Any]) -> str:
    """Convert a structured diagram dictionary into a Mermaid code block string."""
    dtype = diagram.get("diagram_type", "flowchart")
    direction = "TD" if dtype in ("hierarchy", "flowchart") else "LR"
    lines = [f"flowchart {direction}"]
    for node in diagram.get("nodes", []):
        nid = node["id"]
        label = node["label"].replace('"', "'")
        sub = node.get("sublabel", "").replace('"', "'")
        text = f"{label}<br/>({sub})" if sub else label
        lines.append(f'    {nid}["{text}"]')
    for edge in diagram.get("edges", []):
        lbl = edge.get("label", "").replace('"', "'")
        if lbl:
            lines.append(f'    {edge["from"]} -->|"{lbl}"| {edge["to"]}')
        else:
            lines.append(f'    {edge["from"]} --> {edge["to"]}')
    return "\n".join(lines)


def notes_to_markdown(notes: Dict[str, Any]) -> str:
    """Render normalized study notes JSON into clean Markdown with Mermaid diagrams."""
    meta = notes["metadata"]
    sec = notes["sections"]
    out: List[str] = [
        f"# {meta['normalized_title']}",
        "",
        f"> **Topic:** {meta['topic']} | **Level:** {meta['academic_level']} | **Depth:** {meta['detail_depth']}",
        "",
    ]

    intro = sec["introduction"]
    out.extend([f"## {intro['title']}", "", intro["summary_text"], ""])

    defn = sec["definition"]
    out.extend([f"## {defn['title']}", "", defn["definition_text"], ""])
    if defn.get("key_terms"):
        out.append("### Key Terms")
        for kt in defn["key_terms"]:
            out.append(f"- **{kt['term']}:** {kt['meaning']}")
        out.append("")

    exp = sec["detailed_explanation"]
    out.extend([f"## {exp['title']}", ""])
    for sub in exp.get("subsections", []):
        out.extend([f"### {sub['heading']}", ""])
        if sub.get("content"):
            out.extend([sub["content"], ""])
        for bp in sub.get("bullet_points", []):
            out.append(f"- {bp}")
        if sub.get("bullet_points"):
            out.append("")
        if sub.get("table"):
            out.extend([_table_to_markdown(sub["table"]), ""])

    types_sec = sec["types_and_classifications"]
    if types_sec.get("applicable"):
        out.extend([f"## {types_sec['title']}", ""])
        if types_sec.get("intro"):
            out.extend([types_sec["intro"], ""])
        for item in types_sec.get("items", []):
            feat = f" *({item['key_feature']})*" if item.get("key_feature") else ""
            out.append(f"- **{item['name']}**{feat}: {item['description']}")
        if types_sec.get("items"):
            out.append("")
        if types_sec.get("comparison_table"):
            out.extend([_table_to_markdown(types_sec["comparison_table"]), ""])

    diag_sec = sec["visualization_diagrams"]
    if diag_sec.get("applicable"):
        out.extend([f"## {diag_sec['title']}", ""])
        for diag in diag_sec.get("diagrams", []):
            out.extend([f"### {diag['diagram_title']}", ""])
            if diag.get("caption"):
                out.extend([f"*{diag['caption']}*", ""])
            out.extend(["```mermaid", diagram_to_mermaid(diag), "```", ""])

    work_sec = sec["working_principle"]
    if work_sec.get("applicable"):
        out.extend([f"## {work_sec['title']}", ""])
        if work_sec.get("overview"):
            out.extend([work_sec["overview"], ""])
        if work_sec.get("steps"):
            step_table = {
                "headers": ["Step", "Stage", "Description"],
                "rows": [[str(s["step_number"]), s["stage"], s["description"]] for s in work_sec["steps"]],
            }
            out.extend([_table_to_markdown(step_table), ""])

    ex_sec = sec["examples"]
    out.extend([f"## {ex_sec['title']}", ""])
    if ex_sec.get("intro"):
        out.extend([ex_sec["intro"], ""])
    for item in ex_sec.get("items", []):
        ctx = f" ({item['context']})" if item.get("context") else ""
        out.append(f"- **{item['title']}**{ctx}: {item['explanation']}")
    if ex_sec.get("items"):
        out.append("")
    if ex_sec.get("applications_table"):
        out.extend([_table_to_markdown(ex_sec["applications_table"]), ""])

    adv_sec = sec["advantages_and_disadvantages"]
    if adv_sec.get("applicable"):
        out.extend([f"## {adv_sec['title']}", ""])
        max_len = max(len(adv_sec["advantages"]), len(adv_sec["disadvantages"]))
        rows = []
        for i in range(max_len):
            a = adv_sec["advantages"][i] if i < len(adv_sec["advantages"]) else ""
            d = adv_sec["disadvantages"][i] if i < len(adv_sec["disadvantages"]) else ""
            rows.append([a, d])
        out.extend([_table_to_markdown({"headers": ["Advantages", "Disadvantages"], "rows": rows}), ""])

    conc = sec["conclusion"]
    out.extend([f"## {conc['title']}", "", conc["summary"], ""])
    if conc.get("key_takeaways"):
        out.append("### Key Takeaways")
        for kt in conc["key_takeaways"]:
            out.append(f"- {kt}")
        out.append("")

    refs = sec["references"]
    out.extend([f"## {refs['title']}", ""])
    for ref in refs.get("items", []):
        link = f" — {ref['url']}" if ref.get("url") else ""
        out.append(f"- **{ref['title']}** ({ref['source']}){link}")
    out.append("")
    return "\n".join(out)
