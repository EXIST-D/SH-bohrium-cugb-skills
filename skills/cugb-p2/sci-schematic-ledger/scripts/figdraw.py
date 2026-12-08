"""figdraw - a figure spec (groups, nodes, edges, legend) -> Scene.

Visual vocabulary (colour-blind safe, one meaning per glyph):
  node kinds   gene (italic label) | protein | complex | molecule | process / step | device | material / input / output | cell / organelle | result | text
  edge types   activates  ->    inhibits  -|    binds  o-o    phosphorylates  -> with a P marker    transports / translocates  - - ->
               produces / flows / precedes  =>    feedback  - - ->  (grey)    part_of  ....    association  ....
Every drawn object is a <g> with an id built from the spec id and carries data-src = the evidence anchors it came from.
Nothing here calls a model.
"""
from __future__ import annotations

import math

import fk_text as T
import layout as LY
import scene as S

NODE_STYLE = {
    "gene": ("#E6F0FA", "#0072B2", 8, True), "protein": ("#FDEBD3", "#D55E00", 8, False), "complex": ("#EFE6F7", "#6A3D9A", 12, False), "molecule": ("#FFF6CC", "#B58A00", 16, False),
    "process": ("#E5F4EA", "#2E7D32", 6, False), "step": ("#E5F4EA", "#2E7D32", 6, False), "device": ("#EDEDED", "#444444", 2, False), "material": ("#E0F3F1", "#00796B", 18, False),
    "input": ("#E0F3F1", "#00796B", 18, False), "output": ("#E0F3F1", "#00796B", 18, False), "cell": ("#FCE4EC", "#C2185B", 22, False), "organelle": ("#FCE4EC", "#C2185B", 22, False),
    "result": ("#FFF3E0", "#EF6C00", 8, False), "text": (None, None, 0, False),
}
DEFAULT_NODE = ("#F2F2F2", "#666666", 8, False)
NODE_STYLE["decision"] = ("#FFF3D9", "#83530D", 0, False)
KIND_LABEL = {"gene": "Gene", "protein": "Protein", "complex": "Complex", "molecule": "Molecule / ligand", "process": "Process", "step": "Step", "device": "Device / unit", "material": "Material",
              "input": "Input", "output": "Output", "cell": "Cell", "organelle": "Organelle", "result": "Result"}
EDGE_STYLE = {
    "activates": ("#222222", None, "arrow", 2.0), "inhibits": ("#B71C1C", None, "tee", 2.0), "binds": ("#555555", None, "dots", 2.0), "interacts": ("#555555", None, "dots", 2.0),
    "phosphorylates": ("#6A1B9A", None, "arrow+P", 2.0), "transports": ("#0277BD", "7 5", "arrow", 2.0), "translocates": ("#0277BD", "7 5", "arrow", 2.0),
    "produces": ("#1565C0", None, "arrow", 2.6), "flows": ("#1565C0", None, "arrow", 2.6), "precedes": ("#1565C0", None, "arrow", 2.2), "feedback": ("#8D6E63", "7 5", "arrow", 1.8),
    "part_of": ("#777777", "2 4", "none", 1.6), "association": ("#777777", "2 4", "none", 1.6),
}
KIND_LABEL["decision"] = "Decision"
EDGE_LABEL = {"activates": "activates / promotes", "inhibits": "inhibits / represses", "binds": "binds / interacts", "interacts": "binds / interacts", "phosphorylates": "phosphorylates (P)",
              "transports": "transports / translocates", "translocates": "transports / translocates", "produces": "produces / flows to", "flows": "produces / flows to", "precedes": "next step", "feedback": "feedback", "part_of": "part of", "association": "association"}
BAND_FILL = ["#F4F8FC", "#FFF8EE", "#F3F9F3", "#FAF4FA", "#F6F6F0"]
EDGE_STYLE.update({
    "unknown_influence": ("#374151", None, "diamond", 2.0),
    "material_flow": ("#005C56", None, "arrow", 2.8),
    "signal_flow": ("#433880", "2 4", "arrow", 2.0),
    "energy_flow": ("#924500", "10 4", "arrow", 2.4),
})
EDGE_LABEL.update({
    "unknown_influence": "influence (sign unspecified)", "material_flow": "material flow",
    "signal_flow": "signal / data", "energy_flow": "energy transfer",
})


def diamond(id, end, prev, color, size=12):
    triangle, middle = _arrow_head(end, prev, size / 2, size * 0.8)
    back = (2 * middle[0] - end[0], 2 * middle[1] - end[1])
    return S.polygon(id, [end, triangle[1], back, triangle[2]], fill="#ffffff", stroke=color, sw=1.8), back


def _arrow_head(pts_end, prev, size=12, width=9):
    (x, y), (px, py) = pts_end, prev
    dx, dy = x - px, y - py
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    bx, by = x - ux * size, y - uy * size
    nx, ny = -uy, ux
    return [(x, y), (bx + nx * width / 2.0, by + ny * width / 2.0), (bx - nx * width / 2.0, by - ny * width / 2.0)], (bx, by)


def _tee(pts_end, prev, half=10):
    (x, y), (px, py) = pts_end, prev
    dx, dy = x - px, y - py
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    return (x + nx * half, y + ny * half), (x - nx * half, y - ny * half)


def used_legend(nodes, edges, extra=None):
    kinds, types = [], []
    for n in nodes:
        k = n.get("kind") or "process"
        if k in KIND_LABEL and k not in kinds and not n.get("legend_hidden"):
            kinds.append(k)
    for e in edges:
        t = e["type"]
        if t in EDGE_STYLE and EDGE_LABEL[t] not in [EDGE_LABEL[x] for x in types]:
            types.append(t)
    return kinds, types


def caption_position(route, width, font, occupied, paths, canvas, line_count=1):
    """Choose a nearby free rectangle on either side of a routed segment."""
    segments = sorted(zip(route["pts"], route["pts"][1:]), key=lambda s: -math.dist(*s))
    height = font * 1.25 * line_count
    candidates = []
    for a, b in segments:
        for fraction in (0.5, 0.33, 0.67):
            x, y = (p + fraction * (q-p) for p, q in zip(a, b))
            if abs(b[0]-a[0]) < abs(b[1]-a[1]):
                positions = [(x+9, y-height/2), (x-width-9, y-height/2)]
            else:
                positions = [(x-width/2, y-height-5), (x-width/2, y+5)]
            dx, dy = b[0]-a[0], b[1]-a[1]
            if abs(dx) > 1 and abs(dy) > 1:
                # Clear the entire diagonal over the height of the caption, not only its midpoint.
                clearance = 5 + abs(dx/dy) * height/2
                positions += [(x-width-clearance, y-height/2), (x+clearance, y-height/2)]
            # A parallel channel can sit inside the height of its endpoint boxes.
            # Try the nearest clear strip beyond those boxes before accepting overlap.
            if abs(b[0]-a[0]) >= abs(b[1]-a[1]):
                positions.extend((x-width/2, edge_y) for step in (height, 2*height)
                                 for edge_y in (y-height-5-step, y+5+step))
            else:
                positions.extend((edge_x, y-height/2) for step in (font, 2*font)
                                 for edge_x in (x+9+step, x-width-9-step))
            for left, top in positions:
                left = max(2, min(left, canvas[0]-width-2))
                top = max(2, min(top, canvas[1]-height-2))
                box = (left, top, left+width, top+height)
                area = sum(max(0, min(box[2], r)-max(left, l)) * max(0, min(box[3], d)-max(top, t))
                           for l, t, r, d in occupied)
                bounds = dict(x=left, y=top, w=width, h=height)
                covered = sum(LY._seg_hits_box(p, q, bounds, pad=1) for p, q in paths)
                candidates.append(((area, covered), box))
                if not area and not covered:
                    return box
    return min(candidates, key=lambda candidate: candidate[0])[1]


def draw(spec, opts=None):
    """-> (Scene, layout dict, info dict)"""
    fig = spec["figure"]
    o = {"font": fig.get("font", 15), "max_w": fig.get("max_node_w", 170), "mode": fig.get("mode") or {"pathway": "bands", "apparatus": "lr", "route": "lr", "flow": "lr"}.get(fig.get("kind"), "tb")}
    if fig.get("direction") == "LR" and o["mode"] == "tb":
        o["mode"] = "lr"
    elif fig.get("direction") == "TB" and not fig.get("mode"):
        o["mode"] = "tb"
    o.update(opts or {})
    nodes, edges, groups = spec["nodes"], spec["edges"], spec["groups"]
    o["physical_ports"] = fig.get("kind") in ("apparatus", "route", "flow")
    if o["mode"] == "hierarchy" and (edges or not groups):
        o["mode"] = "tb"
    title = fig.get("title", "")
    title_size, title_line_height = o["font"] + 5, 1.25
    for n in nodes:
        if n.get("kind") == "gene" and n.get("italic") is None:
            n["italic"] = True
    bands = [g for g in groups if g.get("kind") in ("compartment", "band", "lane")]
    o["band_label_w"] = 0
    o.setdefault("min_width", 560)
    if fig.get("kind") == "schematic" and groups and not edges and not bands and not fig.get("mode"):
        o["mode"] = "hierarchy"
        o["min_width"] = 300
    if title and fig.get("kind") != "schematic":
        o["min_width"] = max(o["min_width"], T.width(title, title_size, "bold") + 90)
    title_lines = T.wrap(title, o["min_width"] - 40, title_size, "bold", markup=True) if title else []
    o["title_h"] = 44 + (len(title_lines) - 1) * title_size * title_line_height if title else 0
    lay = LY.layout(nodes, edges, groups, o)
    if (fig.get("kind") in ("apparatus", "flow", "route") and not fig.get("mode") and
            not fig.get("direction") and not bands and fig.get("width_mm")):
        # On a fixed-width page a long horizontal equipment train can shrink below the requested type size.
        max_width = (o["font"] - 2) * fig["width_mm"] * 72 / (25.4 * float(fig.get("min_font_pt") or 6))
        if lay["canvas"][0] > max_width:
            alt_width = max(300, min(400, max_width), T.width(title, o["font"]+5)+40)
            alt = LY.layout(nodes, edges, groups, dict(o, mode="tb", min_width=alt_width))
            if alt["canvas"][0] < lay["canvas"][0] and len(alt["issues"]) <= len(lay["issues"]):
                lay = alt
    W, H = lay["canvas"]
    sc = S.Scene(W, H, bg=fig.get("bg", "#ffffff"), title=title or "Figure", desc=fig.get("desc", ""), lang=fig.get("lang", "en"))
    gmap = {g["id"]: g for g in groups}
    size = o["font"]
    # ---- bands and container groups (back to front: parents first)
    order = sorted(groups, key=lambda g: len(LY._group_chain(g["id"], gmap)))
    bi = 0
    for g in order:
        b = lay["groups"].get(g["id"])
        if not b:
            continue
        if b.get("band"):
            fill = g.get("fill") or ("#EDE4DB" if g.get("place") == "membrane" or g.get("id") == "membrane" else BAND_FILL[bi % len(BAND_FILL)])
            bi += 1
            sc.add("groups", S.group("group-" + g["id"], [
                S.rect("group-%s-box" % g["id"], b["x"], b["y"], b["w"], b["h"], fill=fill, stroke="#B7C3D3", sw=1.2, rx=6),
                S.text("group-%s-label" % g["id"], b["x"] + 12, b["y"] + 20, g.get("label", g["id"]), size=size - 1, fill="#35506B", anchor="start", weight="bold")], src=g.get("anchors") or None, label=g.get("label"), role="group"))
        else:
            sc.add("groups", S.group("group-" + g["id"], [
                S.rect("group-%s-box" % g["id"], b["x"], b["y"], b["w"], b["h"], fill=g.get("fill") or "none", stroke="#8FA3BF", sw=1.4, rx=10, dash="7 5"),
                S.text("group-%s-label" % g["id"], b["x"] + 10, b["y"] + 17, g.get("label", g["id"]), size=size - 2, fill="#35506B", anchor="start", weight="bold")], src=g.get("anchors") or None, label=g.get("label"), role="group"))
    # ---- edges
    occupied = [S.text_box(obj) for obj in sc.walk() if obj["t"] == "text"]
    occupied += [(b["x"], b["y"], b["x"]+b["w"], b["y"]+b["h"]) for b in lay["nodes"].values()]
    title_text = None
    if title:
        title_text = S.text("title", W / 2.0, 30, title, size=title_size, fill="#111",
                            weight="bold", lines=title_lines, lh=title_line_height)
        occupied.append(S.text_box(title_text))
    paths = [segment for r in lay["edges"].values() for segment in zip(r["pts"], r["pts"][1:])]
    device_ports = {}
    for e in edges:
        r = lay["edges"].get(e["id"])
        if not r:
            continue
        color, dash, head, sw = EDGE_STYLE.get(e["type"], EDGE_STYLE["activates"])
        if fig.get("kind") == "pathway" and e.get("confidence") in ("weak", "inferred"):
            dash = "3 4"
        elif e.get("dashed"):
            dash = dash or "7 5"
        elif fig.get("kind") == "pathway" and e.get("route") == "feedback":
            dash = "10 4"
        if e.get("color"):
            color = e["color"]
        pts = [tuple(p) for p in r["pts"]]
        if o["physical_ports"]:
            for end, point in (("from",pts[0]), ("to",pts[-1])):
                name = e.get(end+"_port")
                if name:
                    ports = device_ports.setdefault(e[end], {})
                    ports.setdefault(name, point)
        kids = []
        end, prev = pts[-1], pts[-2]
        if head in ("arrow", "arrow+P"):
            poly, base = _arrow_head(end, prev)
            pts = pts[:-1] + [base]
            kids.append(S.polygon("edge-%s-head" % e["id"], poly, fill=color))
        elif head == "diamond":
            mark, base = diamond("edge-%s-head" % e["id"], end, prev, color)
            pts = pts[:-1] + [base]
            kids.append(mark)
        elif head == "tee":
            a, b = _tee(end, prev)
            kids.append(S.line("edge-%s-bar" % e["id"], a[0], a[1], b[0], b[1], stroke=color, sw=sw + 1.4))
        elif head == "dots":
            kids.append(S.circle("edge-%s-end" % e["id"], end[0], end[1], 4.5, fill=color, stroke=color, sw=1))
            kids.append(S.circle("edge-%s-start" % e["id"], pts[0][0], pts[0][1], 4.5, fill=color, stroke=color, sw=1))
        kids.insert(0, S.polyline("edge-%s-line" % e["id"], pts, stroke=color, sw=sw, dash=dash) if len(pts) > 2 else S.line("edge-%s-line" % e["id"], pts[0][0], pts[0][1], pts[1][0], pts[1][1], stroke=color, sw=sw, dash=dash))
        mx, my = r["mid"]
        if head == "arrow+P":
            kids.append(S.circle("edge-%s-P" % e["id"], mx, my, 9, fill="#ffffff", stroke=color, sw=1.6))
            kids.append(S.text("edge-%s-P-t" % e["id"], mx, my + 4.5, "P", size=12, fill=color, weight="bold"))
        port_text = ""
        if e.get("from_port") and e.get("to_port"):
            port_text = "%s → %s" % (e["from_port"], e["to_port"])
        elif e.get("from_port"):
            port_text = "from " + e["from_port"]
        elif e.get("to_port"):
            port_text = "to " + e["to_port"]
        caption = " / ".join(dict.fromkeys(x for x in (e.get("label"), e.get("condition"), port_text) if x))
        if caption:
            caption_font = size - 2
            lines = T.wrap(caption, min(W - 16, max(180, W * .66)), caption_font, markup=True)
            lw = max(T.runs_width(T.parse_runs(line), caption_font) for line in lines)
            if head == "arrow+P":
                occupied.append((mx-10, my-10, mx+10, my+10))
            box = caption_position(r, lw+6, caption_font, occupied, paths, (W,H), line_count=len(lines))
            occupied.append(box)
            bgx, top = box[:2]
            kids.append(S.rect("edge-%s-label-bg" % e["id"], bgx, top, lw + 6, box[3] - top,
                               fill=fig.get("bg", "#ffffff"), stroke="none", opacity=0.85))
            kids.append(S.text("edge-%s-label" % e["id"], bgx+3, top+caption_font*.95, caption,
                               size=caption_font, fill="#333", anchor="start", lines=lines))
        sc.add("edges", S.group("edge-" + e["id"], kids, src=" ".join(e.get("anchors") or []) or None, label="%s %s %s" % (e["from"], e["type"], e["to"]), role="edge"))
    # ---- nodes
    for n in nodes:
        b = lay["nodes"][n["id"]]
        fill, stroke, rx, ital = NODE_STYLE.get(n.get("kind"), DEFAULT_NODE)
        fill = n.get("fill") or fill
        stroke = n.get("stroke") or stroke
        kids = []
        if fill or stroke:
            sw = 2.6 if n.get("kind") == "complex" else 2.0
            if n.get("kind") == "decision":
                x, y, w, h = (b[k] for k in ("x","y","w","h"))
                kids.append(S.polygon("node-%s-box" % n["id"], [(x+w/2,y),(x+w,y+h/2),(x+w/2,y+h),(x,y+h/2)], fill=fill, stroke=stroke, sw=sw))
            else:
                kids.append(S.rect("node-%s-box" % n["id"], b["x"], b["y"], b["w"], b["h"], fill=fill or "none", stroke=stroke or "none", sw=sw, rx=min(rx, b["h"] / 2.0)))
            if n.get("kind") == "complex":
                kids.append(S.rect("node-%s-inner" % n["id"], b["x"] + 4, b["y"] + 4, b["w"] - 8, b["h"] - 8, fill="none", stroke=stroke, sw=1.0, rx=max(min(rx, b["h"] / 2.0) - 3, 0)))
        tcol = n.get("text_color") or "#1a1a1a"
        lines = b["lines"]
        tx = b["x"] + b["w"] / 2.0 + (size * 0.3 if n.get("badge") else 0)
        ty = b["y"] + (b["h"] - len(lines) * size * 1.25) / 2.0 + size * 1.0
        kids.append(S.text("node-%s-label" % n["id"], tx, ty, n["label"], size=size, fill=tcol, lines=lines, italic=bool(n.get("italic")) or (n.get("kind") == "gene" and ital)))
        if n.get("badge"):
            bs = max(12, size - 2)
            kids.append(S.circle("node-%s-badge" % n["id"], b["x"] + 4, b["y"] + 4, bs * 0.85, fill="#1F4E79", stroke="#ffffff", sw=1.5))
            kids.append(S.text("node-%s-badge-t" % n["id"], b["x"] + 4, b["y"] + 4 + bs * 0.36, str(n["badge"]), size=bs, fill="#ffffff", weight="bold"))
        for name, (px, py) in device_ports.get(n["id"], {}).items():
            port_id = "port-%s-%s" % (n["id"], name.encode("utf8").hex())
            kids.append(S.group(port_id, [S.circle(port_id+"-rim", px, py, 3, fill="none", stroke=stroke or "#444444", sw=1.25)],
                                label=name, role="port"))
        sc.add("nodes", S.group("node-" + n["id"], kids, src=" ".join(n.get("anchors") or []) or None, label=n["label"], role="node"))
    if fig.get("kind") == "schematic" and groups and not bands:
        # A vector editor selects the same subtree as the scientific containment tree.
        group_layer, node_layer = sc.layer("groups"), sc.layer("nodes")
        elements = {el["id"]: el for el in group_layer}
        node_groups = {n["id"]: n.get("group") for n in nodes}
        owners = {}
        for edge in edges:
            chain = LY._group_chain(node_groups.get(edge["from"]), gmap)
            other = LY._group_chain(node_groups.get(edge["to"]), gmap)
            owner = next((g for g in chain if g in other), None)
            if owner:
                owners["edge-"+edge["id"]] = "group-"+owner
        # A link wholly inside an assembly moves with it. Inter-assembly
        # links remain on the shared edges layer at their world coordinates.
        group_parents = {"group-"+g["id"]: "group-"+g["parent"] for g in groups if g.get("parent")}
        node_parents = {"node-"+k: "group-"+v for k,v in node_groups.items() if v}
        for layer, parents in ((group_layer, group_parents), (sc.layer("edges"), owners), (node_layer, node_parents)):
            for el in list(layer):
                parent = elements.get(parents.get(el["id"]))
                if parent is not None:
                    parent["kids"].append(el)
                    layer.remove(el)
        lay["nested_svg"] = True
    # ---- title and legend
    if title_text:
        sc.add("title", title_text)
    info = {"legend_items": [], "canvas": [W, H]}
    leg = spec.get("legend") or {}
    if leg.get("show", True) and (nodes or edges):
        kinds, types = used_legend(nodes, edges)
        items = []
        for k in kinds:
            st = NODE_STYLE.get(k, DEFAULT_NODE)
            items.append(("node", k, KIND_LABEL[k], st))
        for t in types:
            items.append(("edge", t, EDGE_LABEL[t], EDGE_STYLE[t]))
        if fig.get("kind") == "pathway":
            if any(e.get("confidence") in ("weak", "inferred") for e in edges):
                items.append(("edge", "qualified", "proposed / uncertain", ("#444444", "3 4", "none", 2)))
            if any(e.get("confidence") == "indirect" for e in edges):
                items.append(("edge", "indirect", "indirect relation", ("#444444", "7 5", "none", 2)))
            if any(e.get("route") == "feedback" and not e.get("dashed") for e in edges):
                items.append(("edge", "feedback-route", "feedback loop", ("#444444", "10 4", "none", 2)))
        for c in leg.get("extra", []):
            items.append(("custom", c.get("key", c.get("label")), c.get("label"), c))
        lf = size - 2
        left, right = 24.0, W - 24
        label_offset, item_gap = 44, 22
        row_height = 26.0
        x, y, height = left, H + 16, row_height
        placed = []
        for it in items:
            label = it[2]
            available = right - left - label_offset
            lines = T.wrap(label, available, lf, markup=True)
            label_width = max(T.runs_width(T.parse_runs(line), lf) for line in lines)
            item_width = label_offset + label_width + item_gap
            if x + item_width > right and x > left:
                x, y, height = left, y + height, row_height
            placed.append((it, x, y, lines))
            height = max(height, row_height + (len(lines) - 1) * lf * 1.25)
            x += item_width
        legend_h = (y + height) - H + 10
        newH = H + legend_h + 22
        sc.h = float(newH)
        leg_kids = [S.rect("legend-box", 12, H + 6, W - 24, legend_h, fill="#ffffff", stroke="#B7C3D3", sw=1.0, rx=6)]
        for (kind, key, label, st), x, y, label_lines in placed:
            if kind == "node":
                fill, stroke, rx, _ = st
                if key == "decision":
                    leg_kids.append(S.polygon("legend-decision-swatch", [(x,y+11),(x+15,y+2),(x+30,y+11),(x+15,y+20)], fill=fill, stroke=stroke, sw=1.6))
                else:
                    leg_kids.append(S.rect("legend-%s-swatch" % key, x, y + 3, 30, 17, fill=fill or "none", stroke=stroke or "none", sw=1.6, rx=min(rx, 8)))
            elif kind == "edge":
                color, dash, head, sw = st
                lines = [S.line("legend-%s-line" % key, x, y + 11, x + 28, y + 11, stroke=color, sw=sw, dash=dash)]
                if head in ("arrow", "arrow+P"):
                    poly, _ = _arrow_head((x + 36, y + 11), (x + 20, y + 11), 9, 7)
                    lines.append(S.polygon("legend-%s-head" % key, poly, fill=color))
                elif head == "diamond":
                    mark, _ = diamond("legend-%s-head" % key, (x + 36, y + 11), (x + 20, y + 11), color)
                    lines.append(mark)
                elif head == "tee":
                    a, b = _tee((x + 32, y + 11), (x + 20, y + 11), 7)
                    lines.append(S.line("legend-%s-bar" % key, a[0], a[1], b[0], b[1], stroke=color, sw=sw + 1.2))
                elif head == "dots":
                    lines.append(S.circle("legend-%s-d1" % key, x, y + 11, 3.5, fill=color, stroke=color, sw=1))
                    lines.append(S.circle("legend-%s-d2" % key, x + 28, y + 11, 3.5, fill=color, stroke=color, sw=1))
                leg_kids += lines
            else:
                leg_kids.append(S.rect("legend-%s-swatch" % key, x, y + 3, 30, 17, fill=st.get("fill", "#ddd"), stroke=st.get("stroke", "#666"), sw=1.4, rx=4))
            leg_kids.append(S.text("legend-%s-label" % key, x + label_offset, y + 16, label,
                                   size=lf, fill="#222", anchor="start", lines=label_lines))
            info["legend_items"].append({"kind": kind, "key": key, "label": label})
        sc.add("legend", S.group("legend", leg_kids, role="legend", label="Legend"))
        info["canvas"] = [W, newH]
    return sc, lay, info
