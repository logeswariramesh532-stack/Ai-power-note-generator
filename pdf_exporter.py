"""Academic-styled PDF exporter using ReportLab with tables and vector diagrams."""

from io import BytesIO
from typing import Any, Dict, List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from core.diagram_renderer import render_diagram_drawing


NAVY = colors.HexColor("#17365D")
BLUE = colors.HexColor("#2F75B5")
TINT = colors.HexColor("#F2F6FA")
BORDER = colors.HexColor("#CBD5E1")
TEXT = colors.HexColor("#1E293B")
MUTED = colors.HexColor("#64748B")


def _safe_p(text: Any) -> str:
    return escape(str(text or ""))


def _build_styles() -> Dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "NotesTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=NAVY,
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "meta": ParagraphStyle(
            "NotesMeta",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=MUTED,
            alignment=TA_CENTER,
            spaceAfter=14,
        ),
        "h1": ParagraphStyle(
            "NotesH1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=13.5,
            leading=17,
            textColor=NAVY,
            spaceBefore=12,
            spaceAfter=5,
        ),
        "h2": ParagraphStyle(
            "NotesH2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=BLUE,
            spaceBefore=8,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "NotesBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.8,
            leading=14,
            textColor=TEXT,
            alignment=TA_LEFT,
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "NotesBullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.6,
            leading=13.5,
            textColor=TEXT,
            leftIndent=14,
            firstLineIndent=-8,
            spaceAfter=3,
        ),
        "caption": ParagraphStyle(
            "NotesCaption",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8.8,
            leading=12,
            textColor=MUTED,
            alignment=TA_CENTER,
            spaceBefore=3,
            spaceAfter=8,
        ),
        "table_hdr": ParagraphStyle(
            "TableHdr",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=colors.white,
        ),
        "table_cell": ParagraphStyle(
            "TableCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.8,
            leading=12,
            textColor=TEXT,
        ),
    }


def _make_table(
    headers: List[str],
    rows: List[List[str]],
    styles: Dict[str, ParagraphStyle],
    avail_width: float,
) -> Table:
    col_count = max(1, len(headers))
    col_widths = [avail_width / col_count] * col_count
    data = [[Paragraph(_safe_p(h), styles["table_hdr"]) for h in headers]]
    for row in rows:
        data.append([Paragraph(_safe_p(cell), styles["table_cell"]) for cell in row[:col_count]])

    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, TINT]),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _draw_header_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, doc.pagesize[1] - 28, "AI-POWERED STUDY NOTES")
    canvas.drawCentredString(doc.pagesize[0] / 2, 24, f"Page {doc.page}")
    canvas.restoreState()


def export_notes_to_pdf(notes: Dict[str, Any]) -> bytes:
    """Render normalized study notes JSON into an academic PDF byte buffer."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        leftMargin=0.68 * inch,
        rightMargin=0.68 * inch,
        title=notes.get("metadata", {}).get("normalized_title", "Study Notes"),
    )
    avail_w = doc.width
    styles = _build_styles()
    story = []

    meta = notes.get("metadata", {})
    sec = notes.get("sections", {})

    story.append(Paragraph(_safe_p(meta.get("normalized_title", "Study Notes")), styles["title"]))
    meta_line = (
        f"Topic: {meta.get('topic', '')} | "
        f"Level: {meta.get('academic_level', '').replace('_', ' ').title()} | "
        f"Depth: {meta.get('detail_depth', '').replace('_', ' ').title()}"
    )
    story.append(Paragraph(_safe_p(meta_line), styles["meta"]))

    # 1. Introduction
    intro = sec.get("introduction", {})
    if intro.get("summary_text"):
        story.append(Paragraph(_safe_p(intro.get("title", "Introduction")), styles["h1"]))
        story.append(Paragraph(_safe_p(intro["summary_text"]), styles["body"]))

    # 2. Definition
    defn = sec.get("definition", {})
    if defn.get("definition_text"):
        story.append(Paragraph(_safe_p(defn.get("title", "Definition")), styles["h1"]))
        story.append(Paragraph(_safe_p(defn["definition_text"]), styles["body"]))
        for kt in defn.get("key_terms", []):
            story.append(
                Paragraph(
                    f"&bull; <b>{_safe_p(kt.get('term'))}:</b> {_safe_p(kt.get('meaning'))}",
                    styles["bullet"],
                )
            )

    # 3. Detailed Explanation
    exp = sec.get("detailed_explanation", {})
    if exp.get("subsections"):
        story.append(Paragraph(_safe_p(exp.get("title", "Detailed Explanation")), styles["h1"]))
        for sub in exp["subsections"]:
            story.append(Paragraph(_safe_p(sub.get("heading")), styles["h2"]))
            if sub.get("content"):
                story.append(Paragraph(_safe_p(sub["content"]), styles["body"]))
            for bp in sub.get("bullet_points", []):
                story.append(Paragraph(f"&bull; {_safe_p(bp)}", styles["bullet"]))
            tbl = sub.get("table")
            if tbl and tbl.get("headers") and tbl.get("rows"):
                story.append(Spacer(1, 4))
                story.append(_make_table(tbl["headers"], tbl["rows"], styles, avail_w))
                story.append(Spacer(1, 6))

    # 4. Types and Classifications
    types_sec = sec.get("types_and_classifications", {})
    if types_sec.get("applicable"):
        story.append(Paragraph(_safe_p(types_sec.get("title", "Types and Classifications")), styles["h1"]))
        if types_sec.get("intro"):
            story.append(Paragraph(_safe_p(types_sec["intro"]), styles["body"]))
        if types_sec.get("comparison_table"):
            tbl = types_sec["comparison_table"]
            story.append(_make_table(tbl["headers"], tbl["rows"], styles, avail_w))
            story.append(Spacer(1, 6))
        elif types_sec.get("items"):
            rows = [
                [it.get("name", ""), it.get("description", ""), it.get("key_feature", "")]
                for it in types_sec["items"]
            ]
            story.append(_make_table(["Type", "Explanation", "Key Feature"], rows, styles, avail_w))
            story.append(Spacer(1, 6))

    # 5. Visualization Diagrams
    diag_sec = sec.get("visualization_diagrams", {})
    if diag_sec.get("applicable") and diag_sec.get("diagrams"):
        story.append(Paragraph(_safe_p(diag_sec.get("title", "Visualization Diagrams")), styles["h1"]))
        for diag in diag_sec["diagrams"]:
            story.append(Paragraph(_safe_p(diag.get("diagram_title", "Diagram")), styles["h2"]))
            drawing = render_diagram_drawing(diag, max_width=avail_w)
            story.append(drawing)
            if diag.get("caption"):
                story.append(Paragraph(_safe_p(diag["caption"]), styles["caption"]))

    # 6. Working Principle
    work_sec = sec.get("working_principle", {})
    if work_sec.get("applicable"):
        story.append(Paragraph(_safe_p(work_sec.get("title", "Working Principle")), styles["h1"]))
        if work_sec.get("overview"):
            story.append(Paragraph(_safe_p(work_sec["overview"]), styles["body"]))
        if work_sec.get("steps"):
            rows = [
                [str(s.get("step_number", "")), s.get("stage", ""), s.get("description", "")]
                for s in work_sec["steps"]
            ]
            story.append(_make_table(["Step", "Stage", "Description"], rows, styles, avail_w))
            story.append(Spacer(1, 6))

    # 7. Examples
    ex_sec = sec.get("examples", {})
    if ex_sec.get("items") or ex_sec.get("applications_table"):
        story.append(Paragraph(_safe_p(ex_sec.get("title", "Examples")), styles["h1"]))
        if ex_sec.get("intro"):
            story.append(Paragraph(_safe_p(ex_sec["intro"]), styles["body"]))
        for item in ex_sec.get("items", []):
            ctx = f" ({_safe_p(item.get('context'))})" if item.get("context") else ""
            story.append(
                Paragraph(
                    f"&bull; <b>{_safe_p(item.get('title'))}{ctx}:</b> {_safe_p(item.get('explanation'))}",
                    styles["bullet"],
                )
            )
        tbl = ex_sec.get("applications_table")
        if tbl and tbl.get("headers") and tbl.get("rows"):
            story.append(Spacer(1, 4))
            story.append(_make_table(tbl["headers"], tbl["rows"], styles, avail_w))
            story.append(Spacer(1, 6))

    # 8. Advantages and Disadvantages
    adv_sec = sec.get("advantages_and_disadvantages", {})
    if adv_sec.get("applicable"):
        story.append(Paragraph(_safe_p(adv_sec.get("title", "Advantages and Disadvantages")), styles["h1"]))
        advs = adv_sec.get("advantages", [])
        disadvs = adv_sec.get("disadvantages", [])
        rows = []
        for idx in range(max(len(advs), len(disadvs))):
            rows.append(
                [
                    advs[idx] if idx < len(advs) else "",
                    disadvs[idx] if idx < len(disadvs) else "",
                ]
            )
        if rows:
            story.append(_make_table(["Advantages", "Disadvantages"], rows, styles, avail_w))
            story.append(Spacer(1, 6))

    # 9. Conclusion
    conc = sec.get("conclusion", {})
    if conc.get("summary") or conc.get("key_takeaways"):
        story.append(Paragraph(_safe_p(conc.get("title", "Conclusion")), styles["h1"]))
        if conc.get("summary"):
            story.append(Paragraph(_safe_p(conc["summary"]), styles["body"]))
        for kt in conc.get("key_takeaways", []):
            story.append(Paragraph(f"&bull; {_safe_p(kt)}", styles["bullet"]))

    # 10. References
    refs = sec.get("references", {})
    if refs.get("items"):
        story.append(Paragraph(_safe_p(refs.get("title", "References")), styles["h1"]))
        for item in refs["items"]:
            url = item.get("url", "")
            url_html = f' &mdash; <font color="#2F75B5">{_safe_p(url)}</font>' if url else ""
            story.append(
                Paragraph(
                    f"&bull; <b>{_safe_p(item.get('title'))}</b> ({_safe_p(item.get('source'))}){url_html}",
                    styles["bullet"],
                )
            )

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return buf.getvalue()
