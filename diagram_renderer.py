"""Pure-Python diagram layout engine rendering structured diagrams to SVG and ReportLab."""

from dataclasses import dataclass
from html import escape
import math
import textwrap
from typing import Dict, List, Tuple

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors


LEVEL_PALETTE = [
    ("#17365D", "#FFFFFF", "#17365D"),  # Deep academic navy (root / primary)
    ("#EAF2FB", "#17365D", "#2F75B5"),  # Soft sky blue
    ("#F2F7F4", "#1B4332", "#40916C"),  # Soft sage green
    ("#FFF8EB", "#7A4B00", "#D97706"),  # Soft amber
]


@dataclass
class PositionedNode:
    id: str
    label: str
    sublabel: str
    level: int
    x: float
    y: float  # top-down coordinate (0 at top)
    w: float
    h: float


@dataclass
class DiagramLayout:
    width: float
    height: float
    nodes: Dict[str, PositionedNode]
    edges: List[Dict[str, str]]
    diagram_type: str


def _wrap_lines(text: str, width: int) -> List[str]:
    if not text:
        return []
    return textwrap.wrap(text, width=width, break_long_words=True) or [text]


def _group_hierarchy_levels(nodes: List[dict], edges: List[dict]) -> List[List[dict]]:
    """Group nodes into visual rows using explicit levels or BFS depth from roots."""
    explicit_levels = {n.get("level", 0) for n in nodes}
    if len(explicit_levels) > 1:
        buckets: Dict[int, List[dict]] = {}
        for n in nodes:
            buckets.setdefault(int(n.get("level", 0)), []).append(n)
        return [buckets[k] for k in sorted(buckets)]

    # Infer depth from edges when levels are uniform
    indegree = {n["id"]: 0 for n in nodes}
    children: Dict[str, List[str]] = {n["id"]: [] for n in nodes}
    by_id = {n["id"]: n for n in nodes}
    for e in edges:
        if e["from"] in children and e["to"] in indegree:
            children[e["from"]].append(e["to"])
            indegree[e["to"]] += 1

    roots = [nid for nid, deg in indegree.items() if deg == 0]
    if not roots:
        roots = [nodes[0]["id"]]

    depth: Dict[str, int] = {}
    queue = [(r, 0) for r in roots]
    while queue:
        nid, d = queue.pop(0)
        if nid in depth:
            continue
        depth[nid] = d
        for nxt in children.get(nid, []):
            if nxt not in depth:
                queue.append((nxt, d + 1))

    max_d = max(depth.values(), default=0)
    for n in nodes:
        if n["id"] not in depth:
            max_d += 1
            depth[n["id"]] = max_d

    buckets = {}
    for n in nodes:
        buckets.setdefault(depth[n["id"]], []).append(n)
    return [buckets[k] for k in sorted(buckets)]


def compute_diagram_layout(diagram: dict) -> DiagramLayout:
    """Compute crisp node positions and bounding canvas dimensions."""
    dtype = diagram.get("diagram_type", "flowchart")
    raw_nodes = diagram.get("nodes", [])
    edges = diagram.get("edges", [])

    if not raw_nodes:
        return DiagramLayout(400, 120, {}, [], dtype)

    node_w = 170.0
    h_gap = 34.0
    v_gap = 56.0
    pad_x = 36.0
    pad_y = 32.0

    positioned: Dict[str, PositionedNode] = {}

    if dtype == "cycle" and len(raw_nodes) >= 3:
        count = len(raw_nodes)
        radius = max(125.0, count * 28.0)
        box_w = 152.0
        box_h = 62.0
        canvas_w = radius * 2 + box_w + pad_x * 2
        canvas_h = radius * 2 + box_h + pad_y * 2
        cx = canvas_w / 2
        cy = canvas_h / 2
        for i, n in enumerate(raw_nodes):
            angle = -math.pi / 2 + (2 * math.pi * i) / count
            nx = cx + radius * math.cos(angle) - box_w / 2
            ny = cy + radius * math.sin(angle) - box_h / 2
            positioned[n["id"]] = PositionedNode(
                id=n["id"],
                label=n["label"],
                sublabel=n.get("sublabel", ""),
                level=i % len(LEVEL_PALETTE),
                x=nx,
                y=ny,
                w=box_w,
                h=box_h,
            )
        return DiagramLayout(canvas_w, canvas_h, positioned, edges, dtype)

    if dtype == "block":
        # Horizontal left-to-right columns by level, or clean 2-3 column grid
        rows = _group_hierarchy_levels(raw_nodes, edges)
        if len(rows) == 1 and len(raw_nodes) > 3:
            # Wrap into a clean 2-row flow
            mid = math.ceil(len(raw_nodes) / 2)
            rows = [raw_nodes[:mid], raw_nodes[mid:]]

        col_w = 176.0
        col_gap = 44.0
        row_gap = 32.0
        max_per_col = max(len(r) for r in rows)
        box_h = 68.0
        canvas_w = len(rows) * col_w + max(0, len(rows) - 1) * col_gap + pad_x * 2
        canvas_h = max_per_col * box_h + max(0, max_per_col - 1) * row_gap + pad_y * 2

        for c_idx, col_nodes in enumerate(rows):
            total_col_h = len(col_nodes) * box_h + max(0, len(col_nodes) - 1) * row_gap
            start_y = (canvas_h - total_col_h) / 2
            x = pad_x + c_idx * (col_w + col_gap)
            for r_idx, n in enumerate(col_nodes):
                y = start_y + r_idx * (box_h + row_gap)
                positioned[n["id"]] = PositionedNode(
                    id=n["id"],
                    label=n["label"],
                    sublabel=n.get("sublabel", ""),
                    level=c_idx % len(LEVEL_PALETTE),
                    x=x,
                    y=y,
                    w=col_w,
                    h=box_h,
                )
        return DiagramLayout(canvas_w, canvas_h, positioned, edges, dtype)

    # Default: hierarchy or top-down flowchart
    levels = _group_hierarchy_levels(raw_nodes, edges)
    max_cols = max(len(lvl) for lvl in levels)
    canvas_w = max(560.0, max_cols * node_w + max(0, max_cols - 1) * h_gap + pad_x * 2)

    cur_y = pad_y
    for lvl_idx, lvl_nodes in enumerate(levels):
        # Compute dynamic height for this row based on wrapped text
        row_h = 54.0
        for n in lvl_nodes:
            lines = len(_wrap_lines(n["label"], 22)) + len(_wrap_lines(n.get("sublabel", ""), 26))
            row_h = max(row_h, 24.0 + lines * 15.0)

        row_total_w = len(lvl_nodes) * node_w + max(0, len(lvl_nodes) - 1) * h_gap
        start_x = (canvas_w - row_total_w) / 2
        for col_idx, n in enumerate(lvl_nodes):
            x = start_x + col_idx * (node_w + h_gap)
            positioned[n["id"]] = PositionedNode(
                id=n["id"],
                label=n["label"],
                sublabel=n.get("sublabel", ""),
                level=lvl_idx % len(LEVEL_PALETTE),
                x=x,
                y=cur_y,
                w=node_w,
                h=row_h,
            )
        cur_y += row_h + v_gap

    canvas_h = cur_y - v_gap + pad_y
    return DiagramLayout(canvas_w, canvas_h, positioned, edges, dtype)


def _edge_endpoints(src: PositionedNode, dst: PositionedNode) -> Tuple[float, float, float, float]:
    """Choose clean box-border anchor points between two nodes."""
    scx, scy = src.x + src.w / 2, src.y + src.h / 2
    dcx, dcy = dst.x + dst.w / 2, dst.y + dst.h / 2
    dx, dy = dcx - scx, dcy - scy

    if abs(dy) >= abs(dx):
        if dy >= 0:
            return scx, src.y + src.h, dcx, dst.y
        return scx, src.y, dcx, dst.y + dst.h
    if dx >= 0:
        return src.x + src.w, scy, dst.x, dcy
    return src.x, scy, dst.x + dst.w, dcy


def render_diagram_svg(diagram: dict) -> str:
    """Render a structured diagram dictionary to a self-contained responsive SVG."""
    layout = compute_diagram_layout(diagram)
    w, h = layout.width, layout.height
    marker_id = "arrow-" + str(abs(hash(diagram.get("diagram_title", "diag"))) % 100000)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" '
        f'class="diagram-svg" role="img" aria-label="{escape(diagram.get("diagram_title", "Diagram"))}">',
        "<defs>",
        f'<marker id="{marker_id}" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />',
        "</marker>",
        "</defs>",
        f'<rect x="1" y="1" width="{w - 2:.0f}" height="{h - 2:.0f}" rx="12" fill="#F8FAFC" stroke="#E2E8F0" />',
    ]

    # Draw edges first so nodes sit cleanly on top
    for edge in layout.edges:
        src = layout.nodes.get(edge["from"])
        dst = layout.nodes.get(edge["to"])
        if not src or not dst:
            continue
        x1, y1, x2, y2 = _edge_endpoints(src, dst)
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="#64748B" stroke-width="2" marker-end="url(#{marker_id})" />'
        )
        lbl = edge.get("label", "").strip()
        if lbl:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            bw = max(46, len(lbl) * 6.5 + 12)
            parts.append(
                f'<rect x="{mx - bw / 2:.1f}" y="{my - 10:.1f}" width="{bw:.1f}" height="18" '
                'rx="4" fill="#FFFFFF" stroke="#CBD5E1" />'
            )
            parts.append(
                f'<text x="{mx:.1f}" y="{my + 3:.1f}" text-anchor="middle" '
                'font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">'
                f"{escape(lbl)}</text>"
            )

    # Draw nodes
    for node in layout.nodes.values():
        fill, text_color, border = LEVEL_PALETTE[node.level % len(LEVEL_PALETTE)]
        parts.append(
            f'<rect x="{node.x:.1f}" y="{node.y:.1f}" width="{node.w:.1f}" height="{node.h:.1f}" '
            f'rx="10" fill="{fill}" stroke="{border}" stroke-width="1.8" />'
        )
        label_lines = _wrap_lines(node.label, 22)
        sub_lines = _wrap_lines(node.sublabel, 26)
        total_lines = len(label_lines) + len(sub_lines)
        line_h = 14.5
        start_y = node.y + (node.h - total_lines * line_h) / 2 + 11.5
        cx = node.x + node.w / 2

        for idx, line in enumerate(label_lines):
            ly = start_y + idx * line_h
            parts.append(
                f'<text x="{cx:.1f}" y="{ly:.1f}" text-anchor="middle" '
                f'font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="600" '
                f'fill="{text_color}">{escape(line)}</text>'
            )
        sub_color = "#CBD5E1" if fill == "#17365D" else "#475569"
        for idx, line in enumerate(sub_lines):
            ly = start_y + (len(label_lines) + idx) * line_h
            parts.append(
                f'<text x="{cx:.1f}" y="{ly:.1f}" text-anchor="middle" '
                f'font-family="Segoe UI, Arial, sans-serif" font-size="10.5" '
                f'fill="{sub_color}">{escape(line)}</text>'
            )

    parts.append("</svg>")
    return "\n".join(parts)


def render_diagram_drawing(diagram: dict, max_width: float = 470.0) -> Drawing:
    """Render a structured diagram dictionary to a scaled ReportLab Drawing for PDF."""
    layout = compute_diagram_layout(diagram)
    scale = min(1.0, max_width / max(layout.width, 1.0))
    dw = layout.width * scale
    dh = layout.height * scale
    drawing = Drawing(dw, dh)

    def flip_y(top_y: float) -> float:
        return (layout.height - top_y) * scale

    # Background frame
    drawing.add(
        Rect(
            0,
            0,
            dw,
            dh,
            rx=8 * scale,
            ry=8 * scale,
            fillColor=colors.HexColor("#F8FAFC"),
            strokeColor=colors.HexColor("#E2E8F0"),
            strokeWidth=0.8,
        )
    )

    # Edges with arrowheads
    for edge in layout.edges:
        src = layout.nodes.get(edge["from"])
        dst = layout.nodes.get(edge["to"])
        if not src or not dst:
            continue
        x1, y1, x2, y2 = _edge_endpoints(src, dst)
        px1, py1 = x1 * scale, flip_y(y1)
        px2, py2 = x2 * scale, flip_y(y2)
        drawing.add(
            Line(px1, py1, px2, py2, strokeColor=colors.HexColor("#64748B"), strokeWidth=1.2)
        )
        # Simple vector arrowhead at (px2, py2)
        angle = math.atan2(py2 - py1, px2 - px1)
        ah = 6.0 * scale
        p_left = (px2 - ah * math.cos(angle - 0.45), py2 - ah * math.sin(angle - 0.45))
        p_right = (px2 - ah * math.cos(angle + 0.45), py2 - ah * math.sin(angle + 0.45))
        drawing.add(
            Polygon(
                [px2, py2, p_left[0], p_left[1], p_right[0], p_right[1]],
                fillColor=colors.HexColor("#475569"),
                strokeColor=colors.HexColor("#475569"),
            )
        )
        lbl = edge.get("label", "").strip()
        if lbl:
            mx, my = (px1 + px2) / 2, (py1 + py2) / 2
            drawing.add(
                String(
                    mx,
                    my + 3 * scale,
                    lbl[:24],
                    textAnchor="middle",
                    fontName="Helvetica",
                    fontSize=max(6.5, 8.0 * scale),
                    fillColor=colors.HexColor("#334155"),
                )
            )

    # Nodes
    for node in layout.nodes.values():
        fill_hex, text_hex, border_hex = LEVEL_PALETTE[node.level % len(LEVEL_PALETTE)]
        rx = node.x * scale
        ry = flip_y(node.y + node.h)
        rw = node.w * scale
        rh = node.h * scale
        drawing.add(
            Rect(
                rx,
                ry,
                rw,
                rh,
                rx=6 * scale,
                ry=6 * scale,
                fillColor=colors.HexColor(fill_hex),
                strokeColor=colors.HexColor(border_hex),
                strokeWidth=1.1,
            )
        )
        label_lines = _wrap_lines(node.label, 22)
        sub_lines = _wrap_lines(node.sublabel, 26)
        total = len(label_lines) + len(sub_lines)
        line_h = 12.0 * scale
        top_text_y = ry + rh / 2 + ((total - 1) * line_h) / 2 - 2 * scale
        cx = rx + rw / 2

        for idx, line in enumerate(label_lines):
            drawing.add(
                String(
                    cx,
                    top_text_y - idx * line_h,
                    line,
                    textAnchor="middle",
                    fontName="Helvetica-Bold",
                    fontSize=max(7.0, 9.5 * scale),
                    fillColor=colors.HexColor(text_hex),
                )
            )
        sub_hex = "#CBD5E1" if fill_hex == "#17365D" else "#475569"
        for idx, line in enumerate(sub_lines):
            drawing.add(
                String(
                    cx,
                    top_text_y - (len(label_lines) + idx) * line_h,
                    line,
                    textAnchor="middle",
                    fontName="Helvetica",
                    fontSize=max(6.0, 8.0 * scale),
                    fillColor=colors.HexColor(sub_hex),
                )
            )

    return drawing
