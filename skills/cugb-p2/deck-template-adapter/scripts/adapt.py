"""adapt - rebuild an existing deck INSIDE a target template (master / layouts / placeholders / theme), content preserved.

read_source(path)        every slide of the starting deck -> title, paragraphs with levels and basic run formatting, pictures (blob + crop + alt), tables, charts, free shapes, notes
adapt_deck(...)          new deck from the template's layouts: titles and bullets go into placeholders (theme fonts and colours inherited, explicit fonts / sizes / colours of the old deck are NOT carried over),
                         pictures and tables are placed in the layout's media area with the aspect kept, charts are cloned (editable) or, if that fails, replaced by a render of the old slide region (flagged),
                         notes copied, footer and slide number from the layout, every deviation from the plain layout recorded per slide
Needs python-pptx + lxml (+ pymupdf for the chart fallback). Nothing here calls a model.
"""
from __future__ import annotations

import copy
import hashlib
import io
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402
import deck  # noqa: E402
import nlib  # noqa: E402
import template as tpl  # noqa: E402

EMU = 914400
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def merged_cells(table):
    return [(row, col, cell.span_height, cell.span_width)
            for row, cells in enumerate(table.rows) for col, cell in enumerate(cells.cells)
            if cell.is_merge_origin]


def picture_content(shape):
    """Read the editable picture payload and its visible region."""
    pr = shape._element.xpath("./p:nvPicPr/p:cNvPr")[0]
    transform = shape._element.xpath("./p:spPr/a:xfrm")
    return {
        "sha256": hashlib.sha256(shape.image.blob).hexdigest(),
        "crop": tuple(round(getattr(shape, "crop_" + edge), 5)
                      for edge in ("left", "top", "right", "bottom")),
        "alt": pr.get("descr", ""),
        "title": pr.get("title", ""),
        "rotation": float(shape.rotation or 0),
        "flip": tuple(transform[0].get(attr) in ("1", "true") for attr in ("flipH", "flipV"))
                if transform else (False, False),
    }


def _runs(paragraph):
    """Read native runs in document order, including soft line breaks and fields."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.text.text import _Run

    out = []
    for child in paragraph._p:
        if child.tag == "{%s}br" % A:
            out.append({"break": True})
        elif child.tag == "{%s}fld" % A:
            out.append({"text": child.findtext("{%s}t" % A, "")})
        elif child.tag == "{%s}r" % A:
            run = _Run(child, paragraph)
            font = run.font
            prop = child.find("{%s}rPr" % A)
            baseline = prop.get("baseline") if prop is not None else None
            link = prop.find("{%s}hlinkClick" % A) if prop is not None else None
            relationship = run.part.rels.get(link.get("{%s}id" % REL_NS)) if link is not None else None
            href = relationship.target_ref if relationship and relationship.is_external else None
            target = relationship.target_part if relationship and relationship.reltype == RT.SLIDE and not relationship.is_external else None
            action = link.get("action") if link is not None else None
            out.append({"text": run.text, "b": font.bold, "i": font.italic, "u": font.underline,
                        "baseline": baseline, "strike": prop.get("strike") if prop is not None else None,
                        "href": href, "target": target, "action": action})
    return out


def _paragraphs(frame):
    return [{"level": p.level, "text": p.text, "runs": _runs(p)} for p in frame.paragraphs]


def read_source(path):
    from pptx import Presentation
    prs = Presentation(path)
    sw, sh = int(prs.slide_width), int(prs.slide_height)
    slides = []
    for i, sl in enumerate(prs.slides, 1):
        d = {"id": "s%d" % i, "n": i, "layout": sl.slide_layout.name, "title": "", "subtitle": "", "paras": [], "pictures": [], "tables": [], "charts": [], "groups": [], "free": [], "notes": "", "src": sl}
        for shp in sl.shapes:
            k = deck.shape_kind(shp)
            geom = [int(shp.left or 0), int(shp.top or 0), int(shp.width or 0), int(shp.height or 0)]
            if k == "title":
                d["title"] = shp.text_frame.text.strip()
                d["title_paras"] = _paragraphs(shp.text_frame)
                d["title_id"] = shp.shape_id
            elif k == "subtitle":
                d["subtitle"] = shp.text_frame.text.strip()
                d["subtitle_paras"] = _paragraphs(shp.text_frame)
                d["subtitle_id"] = shp.shape_id
            elif k == "body":
                d["paras"].extend(p for p in _paragraphs(shp.text_frame) if p["text"].strip())
            elif k == "picture":
                if not shp._element.xpath("./p:nvPicPr"):  # an empty picture placeholder has no image
                    continue
                try:
                    item = picture_content(shp)
                    item.update(blob=shp.image.blob, name=shp.name, geom=geom, shape_id=shp.shape_id)
                    d["pictures"].append(item)
                except (AttributeError, KeyError, ValueError, IndexError):
                    d["free"].append({"name": shp.name, "text": "", "geom": geom, "kind": "picture-unreadable"})
            elif k == "table":
                tbl = shp.table
                d["tables"].append({"rows": [[c.text for c in r.cells] for r in tbl.rows],
                                    "cell_paras": [[_paragraphs(c.text_frame) for c in r.cells] for r in tbl.rows],
                                    "merges": merged_cells(tbl), "widths": [col.width for col in tbl.columns],
                                    "first_row": tbl.first_row, "first_col": tbl.first_col,
                                    "geom": geom, "name": shp.name, "shape_id": shp.shape_id})
            elif k == "chart":
                d["charts"].append({"shape": shp, "geom": geom, "name": shp.name, "shape_id": shp.shape_id})
            elif k == "footer":
                continue
            elif k in ("text",) and shp.has_text_frame and shp.text_frame.text.strip():
                d["free"].append({"name": shp.name, "text": shp.text_frame.text.strip(),
                                  "paras": _paragraphs(shp.text_frame), "geom": geom, "kind": "text",
                                  "shape_id": shp.shape_id})
            elif k == "group":
                d["groups"].append({"name": shp.name, "shape": shp, "geom": geom})
            elif k == "other":
                d["free"].append({"name": shp.name, "text": "", "geom": geom, "kind": k})
        d["notes"] = sl.notes_slide.notes_text_frame.text if sl.has_notes_slide else ""
        slides.append(d)
    return {"file": os.path.basename(path), "slide_w": sw, "slide_h": sh, "slides": slides, "prs": prs}


def classify(s, first):
    media = len(s["pictures"]) + len(s["charts"]) + len(s["tables"]) + len(s["groups"])
    text = len(s["paras"])
    if first and (not media) and text <= 3:
        return "title"
    if not media and text == 0 and s["title"] and not s["free"]:
        return "section"
    if media and text:
        return "mixed"
    if media:
        return "media"
    return "text"


ROLE_FOR = {"title": "title", "section": "section", "text": "content", "mixed": "two", "media": "title_only"}

# Require a caption separator for generic PowerPoint text boxes. A sentence such
# as "Figure 2 shows the sample" is ordinary content even beside a picture.
CAPTION_PREFIX = re.compile(
    r"^\s*(?P<kind>fig(?:ure)?\.?|table|图|表)\s*"
    r"(?:[A-Za-z]?\d+(?:[.-]\d+)*[A-Za-z]?|[一二三四五六七八九十百]+)"
    r"\s*[:：.．、—–](?=\s|[^0-9.])\s*\S", re.IGNORECASE)


def media_captions(slide, media_items):
    """Associate a short, caption-like text box with nearby source media."""
    captions = {}
    for index, frame in enumerate(slide["free"]):
        if frame["kind"] != "text":
            continue
        text = frame["text"]
        if frame["name"].casefold().startswith("caption"):
            captions[index] = None
            continue
        prefix = CAPTION_PREFIX.match(text)
        if not prefix or len(text) > 220 or len(frame["paras"]) > 2:
            continue
        x, y, width, height = frame["geom"]
        candidates = []
        for media_index, (kind, media) in enumerate(media_items):
            if (prefix["kind"].lower() in ("table", "表")) != (kind == "table"):
                continue
            mx, my, mw, mh = media["geom"]
            gap_below = y - (my + mh)
            gap_above = my - (y + height)
            overlap = min(x + width, mx + mw) - max(x, mx)
            if min(width, mw, height, mh) <= 0 or overlap < .6 * min(width, mw):
                continue
            if not (-.04 * EMU <= gap_below <= .45 * EMU
                    or kind == "table" and -.04 * EMU <= gap_above <= .45 * EMU):
                continue
            above = kind == "table" and gap_above >= -.04 * EMU
            candidates.append((media_index, above))
        if len(candidates) == 1:
            captions[index] = candidates[0]
    return captions


def write_paras(tf, paras, size=None, ea_font=None, slide_links=None, bold_default=None):
    """Write semantic formatting and reuse the target template's visual styles."""
    from pptx.util import Pt
    from pptx.enum.text import MSO_AUTO_SIZE
    from lxml import etree
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    first = True
    for pr in paras:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.level = pr.get("level", 0)
        runs = pr.get("runs") or [{"text": pr["text"]}]
        for rr in runs:
            if rr.get("break"):
                p.add_line_break()
                continue
            r = p.add_run()
            r.text = rr["text"]
            if size:
                r.font.size = Pt(size)
            bold = rr.get("b")
            if bold is not None or bold_default is not None:
                r.font.bold = bold if bold is not None else bold_default
            if rr.get("i") is not None:
                r.font.italic = rr["i"]
            if rr.get("u") is not None:
                r.font.underline = rr["u"]
            if rr.get("href"):
                r.hyperlink.address = rr["href"]
            rPr = r._r.get_or_add_rPr()
            for key in ("baseline", "strike"):
                if rr.get(key) is not None:
                    rPr.set(key, rr[key])
            if rr.get("target") is not None and slide_links is not None:
                slide_links.append((r, rr["target"], rr.get("action")))
            elif rr.get("action") and (rr.get("href") or rr["action"].startswith("ppaction://hlinkshowjump?")):
                rPr.get_or_add_hlinkClick().set("action", rr["action"])
            if ea_font and nlib.CJK_RE.search(rr["text"]) and rPr.find("{%s}ea" % A) is None:
                e = etree.SubElement(rPr, "{%s}ea" % A)
                e.set("typeface", ea_font)


def _fit(paras, w, h, base, floor, ind=0.4):
    lines = [line for p in paras for line in p["text"].split("\v")]
    return build.fit_size(lines or [""], w, h, base, floor, ind)


def _grid(box, n):
    L, T, W, H = box
    gap = int(0.12 * EMU)
    if n == 1:
        return [box]
    if n == 2:
        wide = W >= H
        if wide:
            w = (W - gap) // 2
            return [[L, T, w, H], [L + w + gap, T, w, H]]
        h = (H - gap) // 2
        return [[L, T, W, h], [L, T + h + gap, W, h]]
    cols = 2
    rows = (n + 1) // 2
    w, h = (W - gap) // cols, (H - gap * (rows - 1)) // rows
    return [[L + (i % cols) * (w + gap), T + (i // cols) * (h + gap), w, h] for i in range(n)]


def _group_ids(element, start, external=None):
    """Allocate IDs in source stacking order, including the outer and nested groups."""
    mapping = {}
    for offset, pr in enumerate(element.xpath(".//p:cNvPr")):
        old = pr.get("id")
        if old is None or old in mapping:
            raise ValueError("group contains duplicate or missing shape IDs")
        mapping[old] = str(start + offset)
        pr.set("id", mapping[old])
    for node in element.xpath(".//a:stCxn | .//a:endCxn"):
        old = node.get("id")
        target = mapping.get(old) or (external or {}).get(old)
        if target is None:
            raise ValueError("connector endpoint %s has no matching retained object" % old)
        node.set("id", target)
    return mapping


def _group_links(element):
    for node in element.iter():
        for attr, value in node.attrib.items():
            if attr.startswith("{%s}" % REL_NS):
                yield node, attr, value


def endpoint_keys(slide):
    """Identify top-level endpoints across the source and the adapted PPTX."""
    from collections import Counter
    keys = {}
    for shape in slide.shapes:
        kind = deck.shape_kind(shape)
        if kind in ("title", "subtitle"):
            key = kind
        elif shape.name in ("Title (no placeholder)", "Body (no placeholder)"):
            key = "title" if shape.name.startswith("Title") else "body"
        else:
            key = shape.name
        keys[str(shape.shape_id)] = key
    frequency = Counter(keys.values())
    return {sid: "outside:" + key for sid, key in keys.items() if frequency[key] == 1}


def group_fingerprint(shape, external=None):
    """A read-back check invariant to page IDs, package rIds and target-box placement."""
    from lxml import etree
    element = copy.deepcopy(shape._element)
    _group_ids(element, 1, external)
    for node in element.xpath("./p:grpSpPr/a:xfrm/a:off | ./p:grpSpPr/a:xfrm/a:ext"):
        node.getparent().remove(node)
    for node, attr, rid in _group_links(element):
        rel = shape.part.rels[rid]
        token = rel.target_ref if rel.is_external else hashlib.sha256(rel.target_part.blob).hexdigest()
        node.set(attr, token)
    return hashlib.sha256(etree.tostring(element, method="c14n", exclusive=True)).hexdigest()


def place_group(src_shape, dst_slide, box, endpoints=None):
    """Copy one native diagram, rebind images and hyperlinks and retain its child coordinate system."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    if not src_shape.width or not src_shape.height:
        raise ValueError("group has zero width or height")
    element = copy.deepcopy(src_shape._element)
    mapping = _group_ids(element, dst_slide.shapes._next_shape_id, endpoints)
    if element.xpath(".//p:oleObj | .//p:graphicFrame | .//p:ph"):
        raise ValueError("group contains an embedded frame or a layout-dependent placeholder")
    links = list(_group_links(element))
    for _, _, rid in links:
        rel = src_shape.part.rels[rid]
        if not ((rel.reltype == RT.IMAGE and not rel.is_external) or
                (rel.reltype == RT.HYPERLINK and rel.is_external)):
            raise ValueError("unsupported diagram dependency %s" % rel.reltype.rsplit("/", 1)[-1])
    for node, attr, rid in links:
        rel = src_shape.part.rels[rid]
        if rel.is_external:
            new_rid = dst_slide.part.relate_to(rel.target_ref, RT.HYPERLINK, is_external=True)
        else:
            _, new_rid = dst_slide.part.get_or_add_image_part(io.BytesIO(rel.target_part.blob))
        node.set(attr, new_rid)
    left, top, width, height = box
    angle = math.radians(src_shape.rotation or 0)
    cos, sin = abs(math.cos(angle)), abs(math.sin(angle))
    scale = min(width / (src_shape.width * cos + src_shape.height * sin),
                height / (src_shape.width * sin + src_shape.height * cos))
    w, h = max(1, round(src_shape.width * scale)), max(1, round(src_shape.height * scale))
    transform = element.grpSpPr.xfrm
    transform.off.x, transform.off.y = left + (width - w) // 2, top + (height - h) // 2
    transform.ext.cx, transform.ext.cy = w, h
    dst_slide.shapes._spTree.insert_element_before(element, "p:extLst")
    return mapping


def clone_chart(src_shape, dst_slide, box):
    """Copy the chart's OPC subtree. Cached values alone cannot support Edit Data."""
    from pptx.opc.packuri import PackURI
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml import parse_xml
    pkg = dst_slide.part.package
    taken = {p.partname for p in pkg.iter_parts()}
    copied = {}
    def copy_part(part):
        if part.partname in copied:
            return copied[part.partname]
        name = part.partname
        stem, suffix = os.path.splitext(name)
        index = 1
        while name in taken:
            name = PackURI("%s-adapt%d%s" % (stem, index, suffix))
            index += 1
        taken.add(name)
        clone = type(part).load(name, part.content_type, pkg, part.blob)
        copied[part.partname] = clone
        for rel in part.rels.values():
            if rel.is_external:
                continue
            kind = rel.reltype.rsplit("/", 1)[-1]
            if kind not in ("package", "image", "chartUserShapes", "chartStyle", "chartColorStyle", "themeOverride", "theme"):
                raise ValueError("unsupported chart dependency %s" % kind)
            copy_part(rel.target_part)
        # Keeping each part in its original directory lets the loader resolve
        # the source Targets using their original names, while storing cloned
        # part objects as targets and preserving the rIds used in the chart.
        clone.rels.load_from_xml(name.baseURI, parse_xml(part.rels.xml), copied)
        return clone

    src_chart = src_shape.chart.part
    clone = copy_part(src_chart)
    rid = dst_slide.part.relate_to(clone, RT.CHART)
    element = dst_slide.shapes._add_chart_graphicFrame(rid, *box)
    metadata = element.xpath(".//p:cNvPr")[0]
    original = src_shape._element.xpath(".//p:cNvPr")[0]
    for key in ("name", "title", "descr"):
        if original.get(key):
            metadata.set(key, original.get(key))
    return dst_slide.shapes[-1]


def adapt_deck(src, tpl_path, out_path, overrides=None, env=None, footer_text=None, before_pdf=None, crops_dir=None):
    from pptx import Presentation
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.util import Emu
    overrides = overrides or {}
    prs = Presentation(tpl_path)
    tm = tpl.analyze_prs(prs, tpl_path)
    designs = tpl.sample_designs(prs)
    prototype_assignments = {}
    for sid, override in overrides.items():
        if "prototype" not in override:
            continue
        layout, design = tpl.prototype_design(prs, override["prototype"], override.get("keep_shapes"))
        entry = next(L for L in tm["layouts"] if tpl.layout_obj(prs, L).part is layout.part)
        if "layout" in override:
            role = tm["roles"].get(override["layout"])
            if role is None or tpl.layout_obj(prs, role).part is not layout.part:
                raise ValueError("%s: selected prototype does not use the requested %s layout" % (sid, override["layout"]))
        prototype_assignments[sid] = (entry, design)
    if len(prs.slides):
        build._remove_slides(prs)
    zh = any(nlib.cjk_ratio(s["title"] + " ".join(p["text"] for p in s["paras"])) > 0.3 for s in src["slides"])
    ea_font, ea_src = (build.pick_ea_font(env, tm["theme"]) if zh else (None, None))
    sw, sh = tm["slide_w"], tm["slide_h"]
    sx, sy = sw / float(src["slide_w"]), sh / float(src["slide_h"])
    report = {"template": os.path.basename(tpl_path), "aspect": tm["aspect"], "source_aspect": "%.2f" % (src["slide_w"] / float(src["slide_h"])), "slides": [], "template_notes": tm["notes"], "ea_font": ea_font,
              "layout_use": {}, "fallbacks": [], "theme_fonts": tm["theme"].get("fonts")}
    slide_parts, slide_links = {}, []
    for idx, s in enumerate(src["slides"], 1):
        kind = classify(s, idx == 1)
        ov = overrides.get(s["id"], {})
        want = ov.get("layout") or ROLE_FOR[kind]
        prototype_entry, prototype_design = prototype_assignments.get(s["id"], (None, None))
        entry = prototype_entry or tm["roles"].get(want) or tm["roles"].get("content")
        if prototype_entry is not None:
            want = "prototype %d" % ov["prototype"]
        rec = {"id": s["id"], "source_n": s["n"], "kind": kind, "source_layout": s["layout"], "requested": want, "layout": None, "adjust": [], "overflow_risk": [], "fallbacks": [], "media": [], "free_shapes": [], "geometry_overrides": [], "explicit_runs_dropped": 0}
        if not prototype_entry and want not in tm["roles"]:
            rec["fallbacks"].append("layout '%s' missing in the template: used '%s'" % (want, entry["name"] if entry else "?"))
        if not entry:
            raise RuntimeError("template has no usable layout")
        layout = tpl.layout_obj(prs, entry)
        rec["layout"] = layout.name
        rec["layout_ref"] = {key: entry[key] for key in ("master", "index")}
        layout_info = next(L for L in tm["layouts"] if
                           (L["master"], L["index"]) == (entry["master"], entry["index"]))
        report["layout_use"][layout.name] = report["layout_use"].get(layout.name, 0) + 1
        sl = prs.slides.add_slide(layout)
        slide_parts[s["src"].part] = sl.part
        endpoint_ids = {}

        def mark_endpoint(source_id, dest):
            if source_id is not None:
                endpoint_ids[str(source_id)] = str(dest.shape_id)
        design = prototype_design or designs.get(layout.part.partname, ([], []))
        rec["template_sample_design"] = tpl.apply_sample_design(sl, design)
        if build.fix_inherited_geometry(sl, layout):
            rec["fallbacks"].append("layout '%s' gives two placeholders the same idx: the body's own box was written on the slide" % layout.name)
        phs = list(sl.placeholders)
        title_ph = next((p for p in phs if deck.shape_kind(p) == "title"), None)
        sub_ph = next((p for p in phs if deck.shape_kind(p) == "subtitle"), None)
        bodies = sorted([p for p in phs if deck.shape_kind(p) == "body"], key=lambda p: (p.left or 0, p.top or 0))
        pics_ph = [p for p in phs if deck.shape_kind(p) == "picture"]
        # ---- title
        base_t = next((i["font_pt"] for i in layout_info["placeholders"]
                       if i["type"] in ("TITLE", "CENTER_TITLE")), 32.0)
        title_paras = s.get("title_paras", []) if s["title"] else []
        paras = list(s["paras"])
        if not title_paras and kind in ("title", "section") and paras:
            title_paras = [paras.pop(0)]
        if title_ph is not None and title_paras:
            size, ok = _fit(title_paras, title_ph.width, title_ph.height, base_t, max(20.0, base_t * 0.6), 0.0)
            write_paras(title_ph.text_frame, title_paras, size if size < base_t else None, ea_font, slide_links)
            mark_endpoint(s.get("title_id"), title_ph)
            if size < base_t:
                rec["adjust"].append("title %.0f->%.0fpt" % (base_t, size))
            if not ok:
                rec["overflow_risk"].append("title does not fit at %.0fpt" % size)
        elif title_paras:
            rec["fallbacks"].append("layout has no title placeholder: title text placed in a text box")
            title_box = sl.shapes.add_textbox(int(0.5 * EMU), int(0.3 * EMU), sw - EMU, EMU)
            title_box.name = "Title (no placeholder)"
            write_paras(title_box.text_frame, title_paras, 28, ea_font, slide_links)
            mark_endpoint(s.get("title_id"), title_box)
        # ---- text
        if s["subtitle"]:
            paras = s.get("subtitle_paras", []) + paras
        text_target = sub_ph if kind in ("title", "section") else (bodies[0] if bodies else None)
        media_items = [("picture", x) for x in s["pictures"]] + [("chart", x) for x in s["charts"]] + [("table", x) for x in s["tables"]] + [("group", x) for x in s["groups"]]
        if kind in ("title", "section") and sub_ph is None and bodies:
            text_target = bodies[0]
        # media area
        media_box = None
        if media_items and kind not in ("title", "section"):
            if len(bodies) >= 2:
                mb = bodies[1]
                media_box = [mb.left, mb.top, mb.width, mb.height]
                mb._element.getparent().remove(mb._element)
            elif pics_ph:
                mb = pics_ph[0]
                media_box = [mb.left, mb.top, mb.width, mb.height]
                mb._element.getparent().remove(mb._element)
            elif bodies and not paras:
                mb = bodies[0]
                media_box = [mb.left, mb.top, mb.width, mb.height]
                mb._element.getparent().remove(mb._element)
                text_target = None
            elif bodies:
                L0, T0, W0, H0 = bodies[0].left, bodies[0].top, bodies[0].width, bodies[0].height
                gap = int(0.15 * EMU)
                tw = int((W0 - gap) * 0.46)
                build._set_geom(bodies[0], L0, T0, tw, H0)
                media_box = [L0 + tw + gap, T0, W0 - tw - gap, H0]
                rec["geometry_overrides"].append("%s resized on the slide (layout has no second area)" % bodies[0].name)
                rec["fallbacks"].append("layout '%s' has no media area: content placeholder split on the slide" % layout.name)
            else:
                cl = next((L for L in tm["layouts"] if L["kind"] == "content"), None)
                bph = next((p_ for p_ in (cl or {}).get("placeholders", []) if p_["type"] in ("BODY", "OBJECT")), None)
                media_box = list(bph["geom"]) if bph and bph.get("geom") else [int(0.6 * EMU), int(1.6 * EMU), sw - int(1.2 * EMU), sh - int(2.6 * EMU)]
                if want != "title_only":
                    rec["fallbacks"].append("layout '%s' has no body area: media placed in the content area of the template" % layout.name)
        # Captions and source lines belong with the remapped content even when
        # their coordinates in the starting deck cross the target title.
        annotation_boxes = {}
        captions = media_captions(s, media_items) if media_box else {}
        for family, box in (("caption", media_box), ("source", (
                [text_target.left, text_target.top, text_target.width, text_target.height]
                if text_target is not None else None))):
            if not box:
                continue
            items = [i for i, fr in enumerate(s["free"]) if fr["kind"] == "text"
                     and (i in captions and captions[i] is None if family == "caption"
                          else fr["name"].casefold() == "source line")]
            if not items:
                continue
            left, top, width, height = box
            band = min(int(height * 0.35), sum(max(int(0.32 * EMU), int(s["free"][i]["geom"][3] * sy)) for i in items))
            slot = band // len(items)
            for pos, i in enumerate(items):
                annotation_boxes[i] = (left, top + height - band + pos * slot, width, slot)
            if family == "caption":
                media_box = [left, top, width, height - band]
            else:
                build._set_geom(text_target, left, top, width, height - band)
                rec["geometry_overrides"].append(text_target.name + " shortened for the source line")
        if paras and text_target is not None:
            base = next((i["font_pt"] for i in layout_info["placeholders"]
                         if i["type"] in ("BODY", "OBJECT", "SUBTITLE")), 24.0)
            size, ok = _fit(paras, text_target.width, text_target.height, base, max(14.0, base * 0.6))
            write_paras(text_target.text_frame, paras, size if size < base else None, ea_font, slide_links)
            if not s["paras"]:
                mark_endpoint(s.get("subtitle_id"), text_target)
            if size < base:
                rec["adjust"].append("body %.0f->%.0fpt" % (base, size))
            if not ok:
                rec["overflow_risk"].append("body text does not fit at %.0fpt (%d paragraphs)" % (size, len(paras)))
        elif paras and text_target is None:
            rec["fallbacks"].append("no text area in layout '%s': %d paragraph(s) placed in a text box" % (layout.name, len(paras)))
            text_box = sl.shapes.add_textbox(int(0.6 * EMU), int(1.7 * EMU), sw - int(1.2 * EMU), sh - int(3 * EMU))
            text_box.name = "Body (no placeholder)"
            write_paras(text_box.text_frame, paras, 18, ea_font, slide_links)
        elif text_target is not None and kind not in ("title", "section") and not paras:
            text_target._element.getparent().remove(text_target._element)
        # remove an unused subtitle placeholder (empty placeholders show prompt text in some viewers)
        if sub_ph is not None and not (paras and text_target is sub_ph):
            try:
                sub_ph._element.getparent().remove(sub_ph._element)
            except Exception:
                pass
        # ---- media
        pending_groups = []
        if media_items and media_box:
            cells = _grid(media_box, len(media_items))
            for media_index, ((mk, item), cell) in enumerate(zip(media_items, cells)):
                associated = [(index, target[1]) for index, target in captions.items()
                              if target is not None and target[0] == media_index]
                if associated:
                    left, top, width, height = cell
                    bands = [max(int(.32 * EMU), int(s["free"][i]["geom"][3] * sy)) for i, _ in associated]
                    desired = sum(bands)
                    band = min(int(height * .35), desired)
                    boxes = [(index, above, max(1, int(band * requested / desired)))
                             for (index, above), requested in zip(associated, bands)]
                    top_used = sum(slot for _, above, slot in boxes if above)
                    bottom_used = sum(slot for _, above, slot in boxes if not above)
                    offsets = {True: top, False: top + height - bottom_used}
                    for index, above, slot in boxes:
                        annotation_boxes[index] = (left, offsets[above], width, slot)
                        offsets[above] += slot
                    cell = (left, top + top_used, width, height - top_used - bottom_used)
                L, T, W, H = cell
                if mk == "picture":
                    g = item["geom"]
                    cl, ct, cr, cb = item["crop"]
                    vis_ar = g[2] / float(g[3]) if g[2] and g[3] else 1.0
                    angle = math.radians(item["rotation"])
                    cos, sin = abs(math.cos(angle)), abs(math.sin(angle))
                    sc = min(W / (vis_ar * cos + sin), H / (vis_ar * sin + cos))
                    w, h = max(1, round(vis_ar * sc)), max(1, round(sc))
                    pic = sl.shapes.add_picture(io.BytesIO(item["blob"]), Emu(L + (W - w) // 2), Emu(T + (H - h) // 2), Emu(w), Emu(h))
                    pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = cl, ct, cr, cb
                    pic.name = item["name"]
                    pic.rotation = item["rotation"]
                    transform = pic._element.spPr.xfrm
                    for attr, on in zip(("flipH", "flipV"), item["flip"]):
                        if on:
                            transform.set(attr, "1")
                    if item["alt"]:
                        pic._element.nvPicPr.cNvPr.set("descr", item["alt"])
                    else:
                        pic._element.nvPicPr.cNvPr.attrib.pop("descr", None)
                    if item["title"]:
                        pic._element.nvPicPr.cNvPr.set("title", item["title"])
                    mark_endpoint(item["shape_id"], pic)
                    rec["media"].append({"kind": "picture", "name": item["name"], "scaled_to": [round(w / EMU, 2), round(h / EMU, 2)], "from": [round(g[2] / EMU, 2), round(g[3] / EMU, 2)]})
                elif mk == "group":
                    pending_groups.append((item, cell))
                elif mk == "table":
                    rows = item["rows"]
                    size = 14.0
                    while size > 9 and len(rows) * size * 1.9 > H / 12700.0:
                        size -= 1
                    frame = build._native_table(sl, rows, L, T, W, min(H, int(len(rows) * size * 1.9 * 12700)), size, item["name"], ea_font)
                    mark_endpoint(item["shape_id"], frame)
                    table = frame.table
                    total = sum(item["widths"])
                    if total:
                        for col, width in zip(table.columns, item["widths"]):
                            col.width = max(1, round(W * width / total))
                    table.first_row, table.first_col = item["first_row"], item["first_col"]
                    for row, col, height, width in item["merges"]:
                        table.cell(row, col).merge(table.cell(row + height - 1, col + width - 1))
                    for row, cells in enumerate(item["cell_paras"]):
                        for col, cell_paras in enumerate(cells):
                            cell = table.cell(row, col)
                            if not cell.is_spanned:
                                write_paras(cell.text_frame, cell_paras, size, ea_font, slide_links,
                                            bold_default=True if row == 0 else None)
                    if len(rows) * size * 1.9 > H / 12700.0:
                        rec["overflow_risk"].append("table '%s' (%d rows) may not fit its area at %.0fpt" % (item["name"], len(rows), size))
                    rec["media"].append({"kind": "table", "name": item["name"], "rows": len(rows), "font_pt": size, "merged_ranges": item["merges"]})
                else:
                    try:
                        gf = clone_chart(item["shape"], sl, [L, T, W, H])
                        mark_endpoint(item["shape_id"], gf)
                        rec["media"].append({"kind": "chart", "name": item["name"], "editable": True})
                    except Exception as e:  # noqa: BLE001
                        rec["fallbacks"].append("chart '%s' could not be cloned (%s): replaced by a picture of the old slide region (not editable)" % (item["name"], str(e)[:60]))
                        report["fallbacks"].append("slide %s: chart '%s' became a picture" % (s["id"], item["name"]))
                        placed = False
                        if before_pdf:
                            g = item["geom"]
                            sc_ = 72.0 / EMU
                            c = build.crop_png(before_pdf, s["n"], [g[0] * sc_, g[1] * sc_, (g[0] + g[2]) * sc_, (g[1] + g[3]) * sc_], os.path.join(crops_dir or ".", "chart-%s.png" % s["id"]), dpi=200, pad=0)
                            if c:
                                build._picture_in_box(sl, c["png"], L, T, W, H, "Chart " + item["name"], "chart picture (cloned render of the starting deck)")
                                placed = True
                        rec["media"].append({"kind": "chart", "name": item["name"], "editable": False, "picture": placed})
        # ---- free shapes (callouts, labels): kept as text boxes at their scaled position, theme font
        for free_index, fr in enumerate(s["free"]):
            if fr["kind"] == "text" and fr["text"]:
                g = fr["geom"]
                L, T, W, H = int(g[0] * sx), int(g[1] * sy), max(int(g[2] * sx), int(0.6 * EMU)), max(int(g[3] * sy), int(0.3 * EMU))
                L, T = max(0, min(L, sw - W)), max(0, min(T, sh - H))
                moved = free_index in annotation_boxes
                if moved:
                    L, T, W, H = annotation_boxes[free_index]
                callout = sl.shapes.add_textbox(L, T, W, H)
                callout.name = fr["name"]
                write_paras(callout.text_frame, fr["paras"], 10 if moved else 14, ea_font, slide_links)
                mark_endpoint(fr["shape_id"], callout)
                placement = {"name": fr["name"], "kept_as": "caption or source line next to its content" if moved else "text box at the scaled position"}
                association = captions.get(free_index)
                if moved and association is not None:
                    media_index, above = association
                    media_kind, source_media = media_items[media_index]
                    placement["attached_to"] = {"kind": media_kind, "name": source_media["name"],
                                                "side": "above" if above else "below"}
                rec["free_shapes"].append(placement)
            else:
                rec["free_shapes"].append({"name": fr["name"], "kept_as": "NOT carried over (%s)" % fr["kind"]})
                rec["fallbacks"].append("free shape '%s' (%s) could not be carried over" % (fr["name"], fr["kind"]))
        # Resolve outside endpoints only after the other slide objects exist.
        for item, box in pending_groups:
            try:
                ids = place_group(item["shape"], sl, box, endpoint_ids)
                rec["media"].append({"kind": "group", "name": item["name"], "editable": True, "shape_ids": ids})
            except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
                reason = "diagram '%s' could not be transferred as a group (%s)" % (item["name"], exc)
                rec["fallbacks"].append(reason)
                report["fallbacks"].append("%s: %s" % (s["id"], reason))
                crop = None
                if before_pdf:
                    x, y, w, h = item["geom"]
                    theta = math.radians(item["shape"].rotation or 0)
                    cos, sin = abs(math.cos(theta)), abs(math.sin(theta))
                    crop_w, crop_h = w * cos + h * sin, h * cos + w * sin
                    cx, cy = x + w / 2, y + h / 2
                    bbox = [v * 72.0 / EMU for v in (cx - crop_w / 2, cy - crop_h / 2,
                                                     cx + crop_w / 2, cy + crop_h / 2)]
                    path = os.path.join(crops_dir or ".", "diagram-%s-%s.png" % (s["id"], item["shape"].shape_id))
                    crop = build.crop_png(before_pdf, s["n"], bbox, path, dpi=200, pad=0)
                    if crop:
                        build._picture_in_box(sl, crop["png"], *box, item["name"], "Source diagram preview")
                rec["media"].append({"kind": "group", "name": item["name"], "editable": False, "picture": bool(crop)})
        # ---- notes, footer
        if s["notes"].strip():
            sl.notes_slide.notes_text_frame.text = s["notes"]
        if kind != "title":
            build._clone_footer_placeholders(sl, layout, footer_text)
        rec["required_placeholders"] = [
            {"idx": ph.placeholder_format.idx, "type": ph.placeholder_format.type.name}
            for ph in sl.placeholders if (
                ph.has_text_frame and ph.text_frame.text.strip() or
                deck.shape_kind(ph) == "footer")
        ]
        report["slides"].append(rec)
    for run, source_target, action in slide_links:
        destination = slide_parts.get(source_target)
        if destination is None:
            report["fallbacks"].append("a source text hyperlink could not be linked to an adapted slide")
            continue
        link = run._r.get_or_add_rPr().get_or_add_hlinkClick()
        link.set("{%s}id" % REL_NS, run.part.relate_to(destination, RT.SLIDE))
        link.set("action", action or "ppaction://hlinksldjump")
    cp = prs.core_properties
    import datetime
    cp.title = " ".join(src["slides"][0]["title"].split())[:200] if src["slides"] else ""
    cp.author = ""
    cp.last_modified_by = ""
    cp.created = cp.modified = datetime.datetime(2026, 1, 1)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    build.save_deck(prs, out_path)
    with open(out_path, "rb") as fh:
        report["sha256"] = hashlib.sha256(fh.read()).hexdigest()
    report["n_slides"] = len(report["slides"])
    return report
