"""audit - checks that a deck REALLY uses its template and is consistent from the first slide to the last.

inheritance_audit    every slide's layout belongs to the template; placeholders are inherited (no geometry override); text runs carry no hard-coded font / size / colour
consistency_audit    same layout -> same title position and size ladder; footer and slide number present where the layout has them; nothing outside the slide; overlapping media
content_preservation every title, paragraph, table cell, picture, chart and note of the source deck is present in the adapted deck
export_parity        the words of each slide in the .pptx are the words of the rendered PDF page
Nothing here calls a model.
"""
from __future__ import annotations

import hashlib
from collections import Counter
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deck  # noqa: E402
import nlib  # noqa: E402
import template as tpl  # noqa: E402

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"


def _eff_size(shape, layout_default):
    for p in shape.text_frame.paragraphs:
        for r in p.runs:
            if r.font.size:
                return r.font.size.pt
    return layout_default


def _norm_tokens(text):
    t = nlib.norm(text).lower()
    return re.findall(r"[a-z0-9µμ%.]+|[㐀-鿿]", t)


def inheritance_audit(prs, tm):
    layouts = {L["name"]: L for L in tm["layouts"]}
    slides, tot = [], {"explicit_font_runs": 0, "explicit_size_runs": 0, "explicit_color_runs": 0, "placeholder_geometry_overrides": 0, "text_shapes": 0, "placeholder_text_shapes": 0}
    fonts_seen = {}
    for i, sl in enumerate(prs.slides, 1):
        lay = sl.slide_layout.name
        rec = {"n": i, "layout": lay, "layout_in_template": lay in layouts, "geometry_overrides": [], "explicit_fonts": [], "explicit_sizes": 0, "explicit_colors": 0, "placeholders": 0, "text_shapes": 0}
        for sh in sl.shapes:
            if not sh.has_text_frame:
                continue
            if deck.shape_kind(sh) == "footer":
                rec["placeholders"] += 1
                continue
            has_text = bool(sh.text_frame.text.strip())
            if sh.is_placeholder:
                rec["placeholders"] += 1
                sp = sh._element.find("{%s}spPr" % P)
                if sp is not None and sp.find("{%s}xfrm" % A) is not None:
                    rec["geometry_overrides"].append(sh.name)
                    tot["placeholder_geometry_overrides"] += 1
            if has_text:
                rec["text_shapes"] += 1
                tot["text_shapes"] += 1
                if sh.is_placeholder:
                    tot["placeholder_text_shapes"] += 1
            for r in sh._element.iter("{%s}rPr" % A):
                if r.get("sz"):
                    rec["explicit_sizes"] += 1
                    tot["explicit_size_runs"] += 1
                for tag in ("latin", "ea", "cs"):
                    f = r.find("{%s}%s" % (A, tag))
                    if f is not None and f.get("typeface") and not f.get("typeface").startswith("+"):
                        rec["explicit_fonts"].append(f.get("typeface"))
                        fonts_seen[f.get("typeface")] = fonts_seen.get(f.get("typeface"), 0) + 1
                        tot["explicit_font_runs"] += 1
                if r.find("{%s}solidFill/{%s}srgbClr" % (A, A)) is not None:
                    rec["explicit_colors"] += 1
                    tot["explicit_color_runs"] += 1
        slides.append(rec)
    theme = (tm["theme"].get("fonts") or {})
    allowed = {v for d in theme.values() for v in (d or {}).values() if v}
    off_theme = {f: n for f, n in fonts_seen.items() if f not in allowed}
    tot["slides_with_layout_from_template"] = sum(1 for s in slides if s["layout_in_template"])
    tot["slides"] = len(slides)
    tot["inheritance_ratio"] = round(tot["placeholder_text_shapes"] / max(tot["text_shapes"], 1), 2)
    tot["fonts_off_theme"] = off_theme
    return {"per_slide": slides, "totals": tot, "theme_fonts": theme}


def consistency_audit(prs, tm):
    issues = []
    groups = {}
    layout_geom = {L["name"]: {p["type"]: p for p in L["placeholders"]} for L in tm["layouts"]}
    for i, sl in enumerate(prs.slides, 1):
        lay = sl.slide_layout
        g = groups.setdefault(lay.name, [])
        rec = {"n": i, "title_geom": None, "title_pt": None, "body_pt": None}
        for sh in sl.shapes:
            k = deck.shape_kind(sh)
            if k == "title" and sh.has_text_frame:
                rec["title_geom"] = [int(sh.left), int(sh.top), int(sh.width), int(sh.height)]
                dflt = (layout_geom.get(lay.name, {}).get("TITLE") or layout_geom.get(lay.name, {}).get("CENTER_TITLE") or {}).get("font_pt")
                rec["title_pt"] = _eff_size(sh, dflt)
            elif k == "body" and sh.has_text_frame and sh.text_frame.text.strip():
                dflt = (layout_geom.get(lay.name, {}).get("OBJECT") or layout_geom.get(lay.name, {}).get("BODY") or {}).get("font_pt")
                rec["body_pt"] = _eff_size(sh, dflt) if rec["body_pt"] is None else rec["body_pt"]
        g.append(rec)
        # footer / slide number present where the layout has them
        want = {p["type"] for p in tm["layouts"][[L["name"] for L in tm["layouts"]].index(lay.name)]["placeholders"]} if lay.name in [L["name"] for L in tm["layouts"]] else set()
        have = {deck._ph_name(sh) for sh in sl.placeholders}
        is_title_layout = any(L["name"] == lay.name and L["kind"] == "title" for L in tm["layouts"])
        if not is_title_layout:
            if "SLIDE_NUMBER" in want and not any("SLIDE_NUMBER" in h for h in have):
                issues.append({"level": "warn", "code": "SLIDE_NUMBER_MISSING", "slide": i, "msg": "the layout has a slide-number placeholder, the slide does not"})
            if "FOOTER" in want and not any("FOOTER" in h for h in have):
                issues.append({"level": "warn", "code": "FOOTER_MISSING", "slide": i, "msg": "the layout has a footer placeholder, the slide does not"})
        # out of bounds / overlaps
        W, H = int(prs.slide_width), int(prs.slide_height)
        boxes = []
        for sh in sl.shapes:
            if sh.left is None or deck.shape_kind(sh) == "footer":
                continue
            l, t, w, h = int(sh.left), int(sh.top), int(sh.width), int(sh.height)
            if l < -20000 or t < -20000 or l + w > W + 20000 or t + h > H + 20000:
                issues.append({"level": "error", "code": "OUT_OF_BOUNDS", "slide": i, "msg": "'%s' extends beyond the slide" % sh.name})
            if deck.shape_kind(sh) in ("picture", "chart", "table", "group"):
                boxes.append((sh.name, l, t, w, h))
        for a in range(len(boxes)):
            for b in range(a + 1, len(boxes)):
                n1, l1, t1, w1, h1 = boxes[a]
                n2, l2, t2, w2, h2 = boxes[b]
                ix = max(0, min(l1 + w1, l2 + w2) - max(l1, l2))
                iy = max(0, min(t1 + h1, t2 + h2) - max(t1, t2))
                if ix * iy > 0.1 * min(w1 * h1, w2 * h2):
                    issues.append({"level": "warn", "code": "MEDIA_OVERLAP", "slide": i, "msg": "'%s' and '%s' overlap" % (n1, n2)})
    summary = []
    for name, recs in groups.items():
        if len(recs) < 2:
            continue
        geoms = {tuple(r["title_geom"]) for r in recs if r["title_geom"]}
        if len(geoms) > 1:
            issues.append({"level": "warn", "code": "TITLE_POSITION_VARIES", "slide": None, "msg": "layout '%s': title position differs between slides %s" % (name, ", ".join(str(r["n"]) for r in recs))})
        sizes = sorted({round(r["title_pt"]) for r in recs if r["title_pt"]})
        if len(sizes) > 3:
            issues.append({"level": "warn", "code": "TITLE_SIZE_LADDER", "slide": None, "msg": "layout '%s': %d different title sizes (%s pt): the fit steps went further than a ladder" % (name, len(sizes), ", ".join(str(x) for x in sizes))})
        bs = sorted({round(r["body_pt"]) for r in recs if r["body_pt"]})
        if len(bs) > 4:
            issues.append({"level": "warn", "code": "BODY_SIZE_LADDER", "slide": None, "msg": "layout '%s': body text uses %d different sizes (%s pt)" % (name, len(bs), ", ".join(str(x) for x in bs))})
        summary.append({"layout": name, "slides": [r["n"] for r in recs], "title_sizes_pt": sizes, "body_sizes_pt": bs, "title_positions": len(geoms)})
    small = []
    for i, sl in enumerate(prs.slides, 1):
        for sh in sl.shapes:
            if sh.has_text_frame and deck.shape_kind(sh) in ("body", "text") and sh.text_frame.text.strip() and not sh.name.startswith(("Source", "Caption")):
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.size and r.font.size.pt < 12:
                            small.append((i, sh.name, r.font.size.pt))
                            break
    if small:
        issues.append({"level": "info", "code": "SMALL_TEXT", "slide": None, "msg": "text below 12 pt on slides %s" % ", ".join(sorted({str(s[0]) for s in small}))})
    # theme contrast
    th = tm["theme"].get("colors", {})
    def lum(hexc):
        try:
            rgb = [int(hexc[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        except Exception:
            return None
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = [f(c) for c in rgb]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    l1, l2 = lum(th.get("dk1", "")) if th.get("dk1", "").isalnum() and len(th.get("dk1", "")) == 6 else None, lum(th.get("lt1", "")) if th.get("lt1", "").isalnum() and len(th.get("lt1", "")) == 6 else None
    ratio = None
    if l1 is not None and l2 is not None:
        hi, lo = max(l1, l2), min(l1, l2)
        ratio = round((hi + 0.05) / (lo + 0.05), 1)
        if ratio < 4.5:
            issues.append({"level": "warn", "code": "LOW_CONTRAST_THEME", "slide": None, "msg": "theme text/background contrast ratio %.1f is below 4.5" % ratio})
    return {"groups": summary, "issues": issues, "theme_contrast_ratio": ratio}


def deck_content(snap):
    """the comparable content of a deck snapshot / source model: titles, paragraphs, table cells, notes, counts of pictures and charts"""
    out = []
    for s in snap:
        out.append(s)
    return out


def chart_fingerprint(shape):
    """Identify chart instructions and the data object to which Edit Data resolves."""
    part = shape.chart.part
    xml_hash = hashlib.sha256(part.blob).hexdigest()
    rid = part._element.xlsx_part_rId
    if not rid:
        return (xml_hash, "cached values")
    if rid not in part.rels:
        return (xml_hash, "missing relationship")
    rel = part.rels[rid]
    data = rel.target_ref if rel.is_external else hashlib.sha256(rel.target_part.blob).hexdigest()
    return (xml_hash, data)


def content_preservation(src, prs_new, waived=None):
    """src = adapt.read_source() result, prs_new = Presentation of the adapted deck -> per slide missing items"""
    rows, miss_total = [], 0
    for i, s in enumerate(src["slides"]):
        if i >= len(prs_new.slides):
            rows.append({"id": s["id"], "missing": ["slide missing"], "pictures": (len(s["pictures"]), 0)})
            miss_total += 1
            continue
        nsl = prs_new.slides[i]
        new_text = " ".join(sh.text_frame.text for sh in nsl.shapes if sh.has_text_frame)
        for sh in nsl.shapes:
            if getattr(sh, "has_table", False) and sh.has_table:
                new_text += " " + " ".join(c.text for r in sh.table.rows for c in r.cells)
        new_notes = nsl.notes_slide.notes_text_frame.text if nsl.has_notes_slide else ""
        pool = set(_norm_tokens(new_text + " " + new_notes))
        missing = []
        want = [("title", s["title"]), ("subtitle", s["subtitle"])] + [("paragraph", p["text"]) for p in s["paras"]] + [("table cell", c) for t in s["tables"] for r in t["rows"] for c in r] + [("note", s["notes"])] + [("text box", f["text"]) for f in s["free"] if f["text"]]
        for what, txt in want:
            toks = _norm_tokens(txt)
            if toks:
                lost = [t for t in toks if t not in pool and t not in (waived or set())]
                if len(lost) > max(1, int(0.1 * len(toks))):
                    missing.append("%s: %s" % (what, txt[:60].replace("\n", " ")))
        npic = sum(1 for sh in nsl.shapes if deck.shape_kind(sh) == "picture")
        nch = sum(1 for sh in nsl.shapes if deck.shape_kind(sh) == "chart")
        ntb = sum(1 for sh in nsl.shapes if deck.shape_kind(sh) == "table")
        from adapt import group_fingerprint, merged_cells
        groups = Counter()
        for shape in nsl.shapes:
            if deck.shape_kind(shape) == "group":
                try:
                    groups[group_fingerprint(shape)] += 1
                except (ValueError, KeyError):
                    missing.append("unresolved references in output diagram: " + shape.name)
        for item in s.get("groups", []):
            try:
                signature = group_fingerprint(item["shape"])
            except (ValueError, KeyError):
                signature = None
            if not groups[signature]:
                missing.append("diagram structure, endpoints or media: " + item["name"])
            else:
                groups[signature] -= 1
        charts = Counter(chart_fingerprint(sh) for sh in nsl.shapes if sh.has_chart)
        for item in s["charts"]:
            fingerprint = chart_fingerprint(item["shape"])
            if fingerprint[1] == "missing relationship" or charts[fingerprint] == 0:
                missing.append("chart settings or linked data: %s" % item["name"])
            else:
                charts[fingerprint] -= 1
        grids = Counter((len(sh.table.rows), len(sh.table.columns), tuple(merged_cells(sh.table)))
                        for sh in nsl.shapes if sh.has_table)
        for item in s["tables"]:
            grid = (len(item["rows"]), len(item["widths"]), tuple(item["merges"]))
            if not grids[grid]:
                missing.append("table grid or merged cells: %s" % item["name"])
            else:
                grids[grid] -= 1
        if npic < len(s["pictures"]):
            missing.append("pictures: %d of %d" % (npic, len(s["pictures"])))
        if ntb < len(s["tables"]):
            missing.append("tables: %d of %d" % (ntb, len(s["tables"])))
        if nch < len(s["charts"]):
            # a chart replaced by a picture shows up as one more picture
            if npic < len(s["pictures"]) + (len(s["charts"]) - nch):
                missing.append("charts: %d of %d (and no replacement picture)" % (nch, len(s["charts"])))
        rows.append({"id": s["id"], "missing": missing, "pictures": (len(s["pictures"]), npic), "charts": (len(s["charts"]), nch), "tables": (len(s["tables"]), ntb)})
        miss_total += len(missing)
    return {"slides": rows, "missing_items": miss_total, "slides_src": len(src["slides"]), "slides_new": len(prs_new.slides)}


def export_parity(pptx_path, pdf_path):
    """per slide: share of the .pptx words found on the rendered PDF page, and PDF words that are in the page but not in the .pptx (besides footer / numbers)"""
    from pptx import Presentation
    import render
    mu = render._mu()
    if mu is None or not pdf_path or not os.path.exists(pdf_path):
        return {"ok": False, "slides": [], "error": "no rendered PDF"}
    prs = Presentation(pptx_path)
    doc = mu.open(pdf_path)
    rows = []
    for i, sl in enumerate(prs.slides):
        if i >= len(doc):
            break
        words = set(_norm_tokens(doc[i].get_text("text")))
        text = " ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame and deck.shape_kind(sh) != "footer")
        for sh in sl.shapes:
            if deck.shape_kind(sh) == "group":
                text += " " + " ".join(sh._element.xpath(".//a:t/text()"))
            if getattr(sh, "has_table", False) and sh.has_table:
                text += " " + " ".join(c.text for r in sh.table.rows for c in r.cells)
        toks = _norm_tokens(text)
        if not toks:
            rows.append({"n": i + 1, "ratio": 1.0, "missing": []})
            continue
        lost = [t for t in toks if t not in words]
        rows.append({"n": i + 1, "ratio": round(1 - len(lost) / len(toks), 3), "missing": sorted(set(lost))[:8]})
    return {"ok": True, "slides": rows, "min_ratio": min([r["ratio"] for r in rows] or [1.0])}
